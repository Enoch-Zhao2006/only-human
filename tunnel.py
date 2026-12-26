"""Optional, consent-only Cloudflare Quick Tunnel for one guest listener."""
from pathlib import Path
import ctypes
import hashlib
import json
from urllib.parse import urlsplit
import http.client
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
import urllib.request
import uuid

VERSION = '2026.12.2'
SHA256 = '6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264'
SOURCE = ('https://github.com/cloudflare/cloudflared/releases/download/'
          + VERSION + '/cloudflared-windows-amd64.exe')
URL = re.compile(r'https://[a-z0-9-]+\.trycloudflare\.com(?=[\s|/]|$)')


def tool_path():
    return Path(os.environ['LOCALAPPDATA'])/'OnlyHuman'/'Tools'/VERSION/'cloudflared.exe'


def verified(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest() == SHA256


def find():
    # Do not search the working directory or load an unverified adjacent program.
    candidates=[tool_path()]
    for var in ('ProgramFiles','ProgramFiles(x86)'):
        if var in os.environ:
            candidates.append(Path(os.environ[var])/'cloudflared'/'cloudflared.exe')
    for path in candidates:
        try:
            if path.is_file() and verified(path):
                return path
        except OSError:
            continue
    return None


def download(path, cancel=None):
    """Only called after separate native consent. Never executed from a web request."""
    path.parent.mkdir(parents=True,exist_ok=True)
    stage=path.with_name(uuid.uuid4().hex+'.part')
    try:
        with urllib.request.urlopen(SOURCE,timeout=18) as stream, stage.open('xb') as f:
            if not stream.geturl().startswith('https://'):
                raise ValueError('下载连接不安全，已停止。')
            for chunk in iter(lambda:stream.read(262144),b''):
                if cancel is not None and cancel.is_set():
                    raise ValueError('已取消共享。')
                f.write(chunk)
                if f.tell()>128*1024*1024:
                    raise ValueError('下载文件异常，已停止。')
        if not verified(stage):
            raise ValueError('联网组件校验失败，请稍后重试。')
        if path.exists():
            if not verified(path):
                raise ValueError('已有同名组件校验失败。请检查 OnlyHuman 工具目录。')
        else:
            stage.rename(path)
    except OSError:
        raise ValueError('无法下载联网组件。请检查 GitHub 连接，或按使用说明离线放置组件。') from None
    finally:
        stage.unlink(missing_ok=True)
    return path


def bind_lifetime(process):
    """Close only the child we created if the desktop process is terminated."""
    if os.name!='nt':
        return None
    from ctypes import wintypes as wt
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateJobObjectW.argtypes=[ctypes.c_void_p,wt.LPCWSTR]
    kernel.CreateJobObjectW.restype=wt.HANDLE
    kernel.SetInformationJobObject.argtypes=[wt.HANDLE,ctypes.c_int,ctypes.c_void_p,wt.DWORD]
    kernel.AssignProcessToJobObject.argtypes=[wt.HANDLE,wt.HANDLE]
    kernel.CloseHandle.argtypes=[wt.HANDLE]
    job=kernel.CreateJobObjectW(None,None)
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, Windows x64. LimitFlags at offset 16.
    info=(ctypes.c_uint32*36)()
    info[4]=0x2000
    if not job or not kernel.SetInformationJobObject(job,9,ctypes.byref(info),ctypes.sizeof(info)) or \
            not kernel.AssignProcessToJobObject(job,wt.HANDLE(int(process._handle))):
        if job:
            kernel.CloseHandle(job)
        raise ValueError('无法建立独立的共享进程。已取消，请关闭其他沙箱后重试。')
    return lambda:kernel.CloseHandle(job)


class RouteError(ValueError):
    """A fresh address may help. The failed route must be closed first."""


def wait_dns(host, cancel):
    """Give a newly registered Quick Tunnel time to publish its DNS records.

    Only the temporary public host name is sent to its own provider. The game
    uses the system's regular resolver for the eventual HTTPS requests.
    """
    for delay in (4,2):
        if cancel.wait(delay):
            raise ValueError('已取消共享。')
        conn=http.client.HTTPSConnection('cloudflare-dns.com',timeout=3)
        try:
            conn.request('GET','/dns-query?name='+host+'&type=A',headers={'Accept':'application/dns-json'})
            response=conn.getresponse()
            if response.status!=200:
                break
            reply=json.loads(response.read(16384))
            if reply.get('Status')==0 and any(item.get('type')==1 for item in reply.get('Answer',[])):
                break
        except (OSError,http.client.HTTPException,ValueError,TypeError,AttributeError):
            # DNS-over-HTTPS can be unavailable even when normal DNS works.
            break
        finally:
            conn.close()
    if cancel.wait(2):
        raise ValueError('已取消共享。')


def round_trip(origin, proof):
    """Verify the page and a session-free POST routed back to our own listener."""
    addr=urlsplit(origin)
    if addr.scheme!='https' or not proof:
        raise ValueError('临时入口地址无效')
    client=http.client.HTTPSConnection(addr.hostname,addr.port or 443,timeout=5)
    try:
        client.request('GET','/',headers={'Cache-Control':'no-cache'})
        resp=client.getresponse()
        if resp.status!=200 or b'Only Human' not in resp.read(16384):
            raise RouteError('访客页面未就绪')
        client.request('POST','/api',b'{"op":"probe"}',
                       {'Content-Type':'application/json','Origin':origin,'Sec-Fetch-Site':'same-origin'})
        resp=client.getresponse()
        if resp.status!=200 or json.loads(resp.read(1024))!={'probe':proof}:
            raise RouteError('未连接到本桌访客接口')
    finally:
        client.close()


def verify_route(origin, proof, cancel):
    last='无法连接临时网址'
    for delay in (0,2,3):
        if cancel.wait(delay):
            raise ValueError('已取消共享。')
        try:
            round_trip(origin,proof)
            return
        except RouteError as exc:
            last=str(exc)
        except (OSError,http.client.HTTPException,ValueError):
            last='未能完成 HTTPS 页面和接口验证'
    raise RouteError(last+'。请检查网络或改用另一种邀请方式。')


class QuickTunnel:
    label='Cloudflare'

    def __init__(self, binary, cancel=None, progress=None):
        self.binary=Path(binary)
        self.process=None
        self.free=None
        self.folder=None
        self.cancel=cancel or threading.Event()
        self.progress=progress or (lambda _:None)
        self.status='正在获取临时 HTTPS 地址…'

    def connect(self, port):
        if not verified(self.binary):
            raise ValueError('联网组件未通过校验。')
        if self.cancel.is_set():
            raise ValueError('已取消共享。')
        self.folder=tempfile.TemporaryDirectory(prefix='OnlyHuman-')
        folder=Path(self.folder.name)
        settings=folder/'isolated.yml'
        settings.write_text('{}\n',encoding='ascii')
        env={k:os.environ[k] for k in ('SystemRoot','WINDIR','TEMP','TMP','SystemDrive') if k in os.environ}
        env.update(HOME=str(folder),USERPROFILE=str(folder),APPDATA=str(folder),LOCALAPPDATA=str(folder))
        command=[str(self.binary),'tunnel','--config',str(settings),'--no-autoupdate',
                 '--metrics','127.0.0.1:0','--no-chunked-encoding','--url',f'http://127.0.0.1:{port}']
        self.process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                      stderr=subprocess.STDOUT,cwd=folder,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.free=bind_lifetime(self.process)
        events=queue.Queue(maxsize=12)
        proc=self.process

        def process_messages():
            while True:
                try:
                    raw=proc.stdout.readline()
                except (ValueError,OSError):
                    break
                if not raw:
                    break
                text=raw.decode('utf-8','replace')
                match=URL.search(text)
                if match and match.group(0)!='https://api.trycloudflare.com' and not events.full():
                    events.put(match.group(0))
                if 'Registered tunnel connection' in text and not events.full():
                    events.put('ready')
        threading.Thread(target=process_messages,daemon=True).start()
        deadline=time.monotonic()+30
        address=None
        ready=False
        while time.monotonic()<deadline and not self.cancel.is_set():
            if self.failed():
                raise RouteError('临时连接未能启动。请检查网络是否允许 Cloudflare 临时隧道。')
            try:
                event=events.get(timeout=.25)
            except queue.Empty:
                continue
            if event=='ready':
                ready=True
            else:
                address=event
            if address and ready:
                return address
        if self.cancel.is_set():
            raise ValueError('已取消共享。')
        raise RouteError('连接临时服务超时。请检查网络或换用其他入口。')

    def check_landing(self, address, proof=None):
        if not URL.fullmatch(address) or not proof:
            raise ValueError('临时入口地址无效')
        self.progress('等待临时域名生效…')
        wait_dns(urlsplit(address).hostname,self.cancel)
        self.progress('正在验证游戏页面和本桌访客接口…')
        verify_route(address,proof,self.cancel)
        if self.failed():
            raise RouteError('临时连接已断开。')
        self.status='本机 HTTPS 回访通过。请保持房主在线，重新开房会更换网址。'

    def failed(self):
        return self.process is not None and self.process.poll() is not None

    def stop(self):
        if self.process:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
            self.process.stdout.close()
            self.process=None
        if self.free:
            self.free()
            self.free=None
        if self.folder:
            self.folder.cleanup()
            self.folder=None
