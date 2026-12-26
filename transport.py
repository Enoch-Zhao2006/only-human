"""One table, two listeners. Only the native launcher can create rooms or share them."""
from __future__ import annotations
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ipaddress
import json
import secrets
import socket
import threading
from urllib.parse import urlsplit

import game
from game import check

ROOT = Path(__file__).resolve().parent
FILES = {'/': 'index.html', '/index.html': 'index.html', '/style.css': 'style.css',
         '/animals.js': 'animals.js', '/ui.js': 'ui.js', '/icon.svg': 'icon.svg'}
MIME = {'.html':'text/html', '.js':'text/javascript', '.css':'text/css', '.svg':'image/svg+xml'}
NETWORKS = [ipaddress.ip_network(c) for c in
            ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','100.64.0.0/10')]
TTL = 30 * 60


def interfaces():
    import psutil
    entries = []
    status = psutil.net_if_stats()
    for name, addrs in psutil.net_if_addrs().items():
        if name not in status or not status[name].isup:
            continue
        for a in addrs:
            if a.family != socket.AF_INET:
                continue
            if any(ipaddress.ip_address(a.address) in net for net in NETWORKS):
                entries.append((name, a.address))
    return sorted(entries, key=lambda x: (not x[0].lower().startswith(
        ('wlan','wi-fi','无线','以太网','ethernet')),x))


def qr_matrix(link):
    import qrcode
    qr = qrcode.QRCode(border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(link)
    qr.make(fit=True)
    return [''.join('1' if bit else '0' for bit in row) for row in qr.get_matrix()]


class Throttle:
    def __init__(self):
        self.requests = {}

    def allow(self, bucket, count, span=10):
        with game.LOCK:
            now = game.now()
            if len(self.requests)>512:
                self.requests = {k:v for k,v in self.requests.items() if v and v[-1]>now-60}
                if len(self.requests)>512 and bucket not in self.requests:
                    return False
            arrivals = self.requests.setdefault(bucket, deque())
            while arrivals and arrivals[0] <= now-span:
                arrivals.popleft()
            if len(arrivals)>=count:
                return False
            arrivals.append(now)
            return True


class TableServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 36
    allow_reuse_address = False

    def __init__(self, address, desk, owner):
        self.desk, self.owner = desk, owner
        self.capacity = threading.BoundedSemaphore(36)
        self.limit = Throttle()
        self.origin = ''
        # Not a room credential. This identifies the exact guest listener during
        # the HTTPS round trip before any real invitation has been created.
        self.probe_id = key()
        super().__init__(address, Handler)
        self.origin = f'http://{address[0]}:{self.server_port}'

    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # Avoid reverse DNS lookups on startup.
        socket.socket.bind(self.socket,self.server_address)
        self.server_address = self.socket.getsockname()
        self.server_name,self.server_port = self.server_address

    def process_request(self, request, address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        request.settimeout(6)
        try:
            super().process_request(request, address)
        except Exception:
            self.capacity.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.capacity.release()

    def handle_error(self, *args):
        pass  # Never write tracebacks containing invite paths or headers.

    def begin(self):
        threading.Thread(target=self.serve_forever, args=(.1,),daemon=True).start()
        return self

    def stop(self):
        self.shutdown()
        self.server_close()


class Handler(BaseHTTPRequestHandler):
    server_version = 'OnlyHuman'
    sys_version = ''

    def log_message(self, *args):
        pass

    def send_bytes(self, value, mime, status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(value)))
        self.end_headers()
        self.wfile.write(value)

    def reply(self, data, status=200):
        self.send_bytes(json.dumps(data,ensure_ascii=False).encode(), 'application/json', status)

    def permitted(self):
        server = self.server
        if not server.origin or self.headers.get_all('Host') != [urlsplit(server.origin).netloc]:
            self.reply({'error':'入口无效，请使用房主发来的链接'},403)
            return False
        # All public requests come from the local tunnel process. Limit the whole
        # listener as well as each authenticated seat, never trust forwarded IPs.
        if not server.limit.allow('all',480) or not server.limit.allow(
                ('client',self.client_address[0]),400 if server.origin.startswith('https:') else 180):
            self.reply({'error':'操作太快，请稍后重试'},429)
            return False
        return True

    def do_GET(self):
        if not self.permitted():
            return
        # Messaging apps may append tracking parameters before the fragment.
        # Credentials are never accepted from the query string.
        name = FILES.get(self.path.split('?', 1)[0])
        if not name:
            return self.send_bytes(b'404','text/plain',404)
        path = ROOT/name
        self.send_bytes(path.read_bytes(), MIME[path.suffix])

    def do_POST(self):
        # Consume at most one bounded body before a negative response. Windows
        # can reset the socket when closing it with unread client bytes.
        lengths=self.headers.get_all('Content-Length',[])
        size=0
        if (len(lengths)==1 and 'Transfer-Encoding' not in self.headers
                and lengths[0].isascii() and lengths[0].isdigit() and len(lengths[0])<=4):
            size=int(lengths[0])
        raw=self.rfile.read(min(size,4097))
        if not self.permitted():
            return
        if self.path!='/api':
            return self.reply({'error':'入口不存在'},404)
        try:
            check(self.headers.get_content_type()=='application/json','请求格式不正确')
            check(self.headers.get('Origin',self.server.origin)==self.server.origin and
                  self.headers.get('Sec-Fetch-Site','same-origin')=='same-origin','请从游戏页面操作')
            check(0<size<=4096 and len(raw)==size,'请求过长或为空')
            data=json.loads(raw.decode('utf-8'))
            check(isinstance(data,dict),'请求格式不正确')
            if data.get('op')=='probe':
                check(not self.server.owner and self.server.origin.startswith('https://'),'无此权限')
                answer={'probe':self.server.probe_id}
            else:
                answer=self.server.desk.dispatch(self.server, data)
        except (json.JSONDecodeError, UnicodeError, RecursionError, TypeError, AttributeError):
            return self.reply({'error':'请检查提交内容'},400)
        except ValueError as exc:
            return self.reply({'error':str(exc)},400)
        self.reply(answer)


def key():
    return secrets.token_urlsafe(24)


class Desk:
    """Browser capabilities are distinct from private engine tokens."""
    def __init__(self, mode, preferred=8876):
        self.guest = self.tunnel = None
        self.closing = threading.Event()
        self.invites = {}
        self.qrs = {}
        self.expiry = 0
        self.sessions = {}
        self.pending_joins = {}
        self.link = ''
        self.error = ''
        self.public_ready = False
        try:
            self.local = TableServer(('127.0.0.1',preferred),self,True)
        except OSError:
            self.local = TableServer(('127.0.0.1',0),self,True)
        data=game.action({'op':'create','mode':mode})
        self.code = data['code']
        self.room = game.ROOMS[self.code]
        self.owner = self.new_session(data['token'])
        self.local.begin()
        self.timer=threading.Thread(target=self._clock,daemon=True)
        self.timer.start()

    def new_session(self, internal):
        token=key()
        self.sessions[token]=(internal,key())
        return token

    def _clock(self):
        while not self.closing.wait(.25):
            game.sweep()
            with game.LOCK:
                if self.room.closed:
                    break
                self.sessions = {k:v for k,v in self.sessions.items() if v[0] in self.room.players}
                self.pending_joins = {k:t for k,t in self.pending_joins.items() if t in self.sessions}
                if self.link and self.expiry<=game.now():
                    self.refresh()
                if self.tunnel and self.tunnel.failed():
                    self.error='临时连接已断开。请停止共享后重新邀请。'
                    self.link=''
                    self.public_ready=False
                    self.invites.clear()
                    self.pending_joins.clear()

    @property
    def host_url(self):
        return self.local.origin+'/#seat='+self.owner

    def refresh(self):
        self.invites = {key():watch for watch in (False,True)} if self.link else {}
        self.qrs.clear()
        self.pending_joins.clear()
        self.expiry = game.now()+TTL

    def links(self):
        with game.LOCK:
            if not self.link or self.room.closed:
                return {}
            if self.expiry<=game.now():
                self.refresh()
            return {('watch' if watch else 'play'):self.link+'/#invite='+ticket
                    for ticket,watch in self.invites.items()}

    def lan(self, address):
        check(address in [ip for _,ip in interfaces()],'网卡已断开，请重新选择')
        self._share(address, None)

    def online(self, tunnel):
        self._share('127.0.0.1', tunnel)

    def _share(self, address, tunnel):
        check(not self.guest and not self.closing.is_set(),'已在共享或房间已关闭')
        guest=TableServer((address,0),self,False)
        serving=False
        try:
            if tunnel:
                guest.origin = ''
                guest.origin = tunnel.connect(guest.server_port)
            guest.begin()
            serving=True
            # Public visitors can only fetch assets and the inert probe until
            # the actual HTTPS route proves that it reaches THIS listener.
            if tunnel:
                tunnel.check_landing(guest.origin,guest.probe_id)
            with game.LOCK:
                check(not self.closing.is_set() and not self.room.closed,'房间已关闭')
                if tunnel:
                    check(not tunnel.failed(),'临时连接已断开，请重试。')
                self.guest=guest
                self.link=guest.origin
                self.tunnel=tunnel
                self.public_ready=bool(tunnel)
                self.refresh()
        except BaseException:
            if serving:
                guest.stop()
            else:
                guest.server_close()
            if tunnel:
                tunnel.stop()
            raise

    def dispatch(self,server,payload):
        with game.LOCK:
            game.sweep()
            check(not self.room.closed and not self.closing.is_set() and
                  server in (self.guest,self.local),'房间已关闭，请向房主要新邀请')
            op=payload.get('op')
            local=server is self.local
            if not local and self.tunnel:
                check(self.public_ready and self.link,'共享已关闭，请向房主要新链接')
            if not local and op in ('preview','join'):
                ticket=payload.get('invite')
                check(isinstance(ticket,str) and self.link and ticket in self.invites
                      and game.now()<self.expiry,'邀请已失效，请向房主要新链接')
                watch=self.invites[ticket]
                if op=='preview':
                    return {'watch':watch,'code':self.code,'ai':bool(self.room.model)}
                check(server.limit.allow('join',32,60),'加入太频繁，请稍后重试')
                # A cell connection can lose a successful HTTP response. Only a
                # retry holding the same invite AND random per-tab id can resume.
                request=payload.get('joinId')
                if request is not None:
                    check(isinstance(request,str) and len(request)==32 and
                          all(ch in '0123456789abcdef' for ch in request),'入座请求无效')
                token=self.pending_joins.get((ticket,request))
                if token in self.sessions and self.sessions[token][0] in self.room.players:
                    view=game.action({'op':'state','code':self.code,'token':self.sessions[token][0]})
                else:
                    view=game.action({'op':'join','code':self.code,'watch':watch})
                    token=self.new_session(view['token'])
                    if request is not None:
                        self.pending_joins[ticket,request]=token
            else:
                check(op in ('state','submit','leave') or
                      (local and op in ('start','back','renew','qr')),'无此权限')
                token=payload.get('token')
                check(isinstance(token,str) and token in self.sessions and
                      local==(token==self.owner),'座位已失效，请重新加入')
                check(server.limit.allow(('session',token),48),'操作太快，请稍后重试')
                internal=self.sessions[token][0]
                if op=='qr':
                    role=payload.get('role')
                    link=self.links().get(role)
                    check(link,'当前没有可用的邀请')
                    if role not in self.qrs:
                        self.qrs[role]=qr_matrix(link)
                    return {'matrix':self.qrs[role],'link':link}
                if op=='renew':
                    self.refresh()
                data=dict(payload,code=self.code,token=internal,op='state' if op=='renew' else op)
                view=game.action(data)
                if op=='leave':
                    self.sessions.pop(token,None)
                    self.pending_joins={k:t for k,t in self.pending_joins.items() if t!=token}
                    return view
                if op=='back':
                    # New tokens were delivered only to their respective clients.
                    self.owner=token=self.sessions[self.owner][1]
                    self.sessions={n:(i,key()) for i,n in self.sessions.values() if i in self.room.players}
                    self.refresh()
            view['token']=token
            view['nextToken']=self.sessions[token][1]
            if local:
                view.update(links=self.links(),ttl=max(0,int(self.expiry-game.now())),
                            remote=bool(self.tunnel),shareError=self.error,
                            provider=getattr(self.tunnel,'label',''),
                            reachability=self.tunnel.status if self.tunnel else '')
            else:
                view['model']='已启用' if view['model'] else ''
                view['phases']=[{'used':p['used'],'total':p['total']} for p in view['phases']]
            return view

    def close(self):
        # Revoke first, then shut down listeners without holding the engine lock.
        with game.LOCK:
            if self.closing.is_set():
                return
            self.closing.set()
            self.link=''
            self.public_ready=False
            self.invites.clear()
            self.sessions.clear()
            self.pending_joins.clear()
            if game.ROOMS.get(self.code) is self.room:
                game.ROOMS.pop(self.code)
                self.room.close()
        if self.guest:
            self.guest.stop()
        if self.tunnel:
            self.tunnel.stop()
        self.local.stop()
        self.timer.join(1)
