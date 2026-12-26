"""Optional foreground Tailscale Funnel on an unused HTTPS port.

Only runs with the local host's explicit consent, on an already enabled device.
Never request enablement, --yes, background mode, 'off', 'reset' or port 443.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.parse import parse_qs,urlsplit

from tunnel import bind_lifetime, verify_route


PORTS=(8443,10000)
HIDDEN=getattr(subprocess,'CREATE_NO_WINDOW',0)


def installed():
    if os.name!='nt':
        return None
    for key in ('ProgramW6432','ProgramFiles'):
        if os.environ.get(key):
            path=Path(os.environ[key])/'Tailscale'/'tailscale.exe'
            if path.is_file():
                return path
    return None


def query(binary,*args):
    try:
        output=subprocess.run([str(binary),*args],stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,
                              timeout=5,creationflags=HIDDEN)
        value=json.loads(output.stdout)
        if isinstance(value,dict):
            return value
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    raise ValueError('无法读取 Tailscale 状态。请检查服务和本机操作权限。')


def config(binary):
    return query(binary,'funnel','status','--json')


def resources(settings):
    """Account for both permanent and temporary listeners."""
    yield settings
    for field in ('Foreground','Services'):
        for entry in (settings.get(field) or {}).values():
            yield from resources(entry)


def in_use(settings):
    ports=set()
    for entry in resources(settings):
        for group in ('TCP','Web','AllowFunnel'):
            for key in (entry.get(group) or {}):
                port=key.rsplit(':',1)[-1]
                if port.isdigit():
                    ports.add(int(port))
    return ports


def select(status,settings):
    device=status.get('Self') or {}
    host=device.get('DNSName','').rstrip('.').lower()
    certs=[c.rstrip('.').lower() for c in status.get('CertDomains') or []]
    if (status.get('BackendState')!='Running' or not device.get('Online') or host not in certs
            or not re.fullmatch(r'(?:[a-z0-9-]+\.)+ts\.net',host)):
        raise ValueError('本机尚无可用的 Tailscale HTTPS 域名，请选择 Cloudflare。')
    allowed=set()
    for value in device.get('Capabilities') or []:
        if value.startswith('https://tailscale.com/cap/funnel-ports?'):
            for spec in parse_qs(urlsplit(value).query).get('ports',[]):
                allowed.update(int(v) for v in spec.split(',') if v.isdigit())
    # Restrict the integration to a machine that already publishes a Funnel.
    # No config of another service is copied into the app or sent to a guest.
    if not any(active and addr.rsplit(':',1)[0].lower()==host
               for entry in resources(settings) for addr,active in (entry.get('AllowFunnel') or {}).items()):
        raise ValueError('此设备目前没有已启用的 Funnel。游戏不会代为激活，请选 Cloudflare。')
    for port in PORTS:
        if port in allowed and port not in in_use(settings):
            return host,port
    raise ValueError('没有可用的 Tailscale 备用端口。已有服务会保留，请选 Cloudflare。')


def owns_session(settings,host,port,target):
    """Confirm this is a foreground proxy pointing to the requested guest port."""
    address=f'{host}:{port}'
    for item in (settings.get('Foreground') or {}).values():
        web=(item.get('Web') or {}).get(address,{})
        handler=(web.get('Handlers') or {}).get('/',{})
        if ((item.get('AllowFunnel') or {}).get(address)
                and (item.get('TCP') or {}).get(str(port),{}).get('HTTPS')
                and handler.get('Proxy','').rstrip('/')==target):
            return True
    return False


class Funnel:
    label='Tailscale'
    def __init__(self,binary,cancel=None,progress=None):
        self.binary=Path(binary)
        self.cancel=cancel or threading.Event()
        self.progress=progress or (lambda _:None)
        self.process=self.free=self.origin=None
        self.status='正在检查已有 Funnel 服务…'

    def connect(self,port):
        self.progress(self.status)
        status=query(self.binary,'status','--peers=false','--json')
        host,self.port=select(status,config(self.binary))
        if self.cancel.is_set():
            raise ValueError('已取消共享。')
        self.target=f'http://127.0.0.1:{port}'
        self.host=host
        self.origin=f'https://{host}:{self.port}'
        self.progress('仅在空闲端口启用本次访客入口…')
        self.process=subprocess.Popen(
            [str(self.binary),'funnel','--bg=false',f'--https={self.port}',self.target],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=HIDDEN)
        self.free=bind_lifetime(self.process)
        deadline=time.monotonic()+14
        while time.monotonic()<deadline and not self.cancel.wait(.45):
            if self.failed():
                raise ValueError('Funnel 未能启动。请检查本机权限和服务状态，或改用 Cloudflare。')
            if owns_session(config(self.binary),host,self.port,self.target):
                return self.origin
        if self.cancel.is_set():
            raise ValueError('已取消共享。')
        raise ValueError('未能确认本次临时 Funnel，已取消。现有服务保持原样。')

    def check_landing(self,address,proof):
        if not self.origin or self.origin!=address:
            raise ValueError('Funnel 入口无效。')
        self.progress('检查 HTTPS 页面和本桌访客接口…')
        verify_route(address,proof,self.cancel)
        self.status='本机 HTTPS 回访通过。房主须在线，邀请包含本机公共域名。'

    def failed(self):
        return self.process is None or self.process.poll() is not None

    def stop(self):
        # The foreground config is owned by this CLI connection. Ending the
        # connection removes only its own entry, even if the parent crashes.
        try:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
        finally:
            if self.free:
                self.free()
                self.free=None
            self.process=None
