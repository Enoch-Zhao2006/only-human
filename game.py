"""全桌只有我是真人 · trusted-LAN game server (Python 3.9+, standard library)."""
from __future__ import annotations
import argparse
import ipaddress
import json
import mimetypes
import os
import random
import secrets
import socket
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import cast
import director

ROOT = Path(__file__).resolve().parent
FILES = {'/':'index.html','/index.html':'index.html','/style.css':'style.css',
         '/animals.js':'animals.js','/ui.js':'ui.js','/icon.svg':'icon.svg'}
LETTERS = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'
NAMES = ['水豚','海豹','企鹅','狐狸','黑猫','兔子']
MAX_OBSERVERS = 12
ROOMS = {}
LOCK = threading.RLock()
MODEL_SLOT = threading.Semaphore(1)
SPEAK, VOTE = 90, 75
def now():
    return time.monotonic()
def check(ok, reason):
    if not ok:
        raise ValueError(reason)
def clean(t, limit):
    check(isinstance(t, str), '文字格式有误')
    t.encode('utf-8')
    t = ' '.join(t.split())
    check(0 < len(t) <= limit, f'请填写 1 到 {limit} 个字')
    return t
def pick(v):
    check(type(v) is int and 0 <= v < 6, '请先选择一个座位')
    return v
def local_addresses():
    addresses = []
    try:
        for addr in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = ipaddress.ip_address(addr[4][0])
            if not ip.is_loopback and ip.is_private and not ip.is_link_local and str(ip) not in addresses:
                addresses.append(str(ip))
    except OSError:
        pass
    return addresses

class Room:
    def __init__(self, code, mode):
        self.code, self.mode = code, mode
        self.players = {}
        self.stage = 'lobby'
        self.game = 0
        self.serial = 1
        self.updated = now()
        self.deck = []
        self.history = []
        self.answers = {}
        self.stars = {}
        self.host = ''
        self.deadline = self.model_deadline = 0
        self.model_busy = False
        self.model_used = self.bot_count = 0
        self.prompt = ''
        self.result = None
        self.bot_values = {}
        self.model = director.model_name()

    def active(self):
        return [k for k,v in self.players.items() if not v['watch']]

    def add(self, watch):
        if watch:
            check(len(self.players)-len(self.active()) < MAX_OBSERVERS,'观众席已满')
        else:
            check(self.stage == 'lobby','本局已开始，欢迎先观战')
            check(len(self.active()) < self.mode,'玩家席已满，可以选择观战')
        tok = secrets.token_urlsafe(24)
        self.players[tok] = {'watch':watch,'seat':None,'seen':now()}
        if not self.host:
            self.host = tok
        return tok

    def advance(self):
        self.serial += 1
        self.answers, self.bot_values, self.stars = {}, {}, {}
        self.model_busy = False
        self.deadline = self.model_deadline = 0
        self.prompt = ''

    def start(self):
        check(self.stage == 'lobby', '本局已经开始')
        humans = self.active()
        check(len(humans)==self.mode,'还差一位真人，邀请朋友加入玩家席吧')
        check(all(now()-self.players[k]['seen'] < 25 for k in humans),'有玩家掉线，请等对方重新连接')
        self.game += 1
        self.history = []
        self.result = None
        self.model_used = self.bot_count = 0
        self.human = {k:s for k,s in zip(humans, random.sample(range(6), self.mode))}
        self.bots = [s for s in range(6) if s not in self.human.values()]
        for k,s in self.human.items():
            self.players[k]['seat'] = s
        if not self.deck:
            self.deck = list(range(len(cast.TOPICS)))
            random.shuffle(self.deck)
            if len(self.deck)>1 and self.deck[-1]==getattr(self, 'topic', None):
                self.deck[0],self.deck[-1] = self.deck[-1],self.deck[0]
        self.topic = self.deck.pop()
        self.styles = random.sample(range(6), 6)
        self.begin('speak')

    def begin(self, stage):
        self.advance()
        self.stage = stage
        self.deadline = now() + (SPEAK if stage=='speak' else VOTE)
        self.prompt = cast.TOPICS[self.topic][len(self.history)] if stage=='speak' else '找出最像真人的玩家'
        self.model_busy = bool(self.model)
        if self.model_busy:
            version, question, history = self.serial, self.prompt, list(self.history)
            self.model_deadline = now() + 27
            styles = [cast.PERSONAS[x] for x in self.styles]
            def work():
                values = {}
                if MODEL_SLOT.acquire(blocking=False):
                    try:
                        values = director.generate(stage, question, history, styles)
                    except Exception:
                        pass  # A local model is optional. Never expose its errors to clients.
                    finally:
                        MODEL_SLOT.release()
                with LOCK:
                    if version==self.serial and self.model_busy:
                        self.bot_values = values or {}
                        self.model_busy = False
            threading.Thread(target=work,daemon=True).start()

    def submit(self, tok, data):
        p = self.players[tok]
        check(self.stage in ('speak','vote') and data.get('serial')==self.serial, '本轮已结束，请查看下一轮')
        check(tok not in self.answers,'本轮已经提交')
        if self.stage=='speak':
            check(not p['watch'],'观众只能在投票时竞猜')
            self.answers[tok] = clean(data.get('text'), 60)
        else:
            seat = pick(data.get('target'))
            if p['watch']:
                self.stars[tok] = pick(data.get('star'))
                self.answers[tok] = seat
            else:
                check(seat!=p['seat'],'不能投给自己')
                why = data.get('why') or ''
                why = clean(why, 45) if why.strip() else '直觉选的'
                self.answers[tok] = (seat,why)

    def tick(self):
        t = now()
        if self.stage=='lobby':
            for k in list(self.players):
                if k!=self.host and t-self.players[k]['seen']>120:
                    del self.players[k]
        if self.stage not in ('speak','vote'):
            return
        if self.model_busy and t>=self.model_deadline:
            self.model_busy = False
        need = [k for k,p in self.players.items() if (not p['watch'] or
                   (self.stage=='vote' and t-p['seen']<15))]
        if t<self.deadline and (self.model_busy or not all(k in self.answers for k in need)):
            return
        self.model_busy = False
        self.bot_count += len(self.bots)
        self.model_used += sum(i in self.bot_values for i in self.bots)
        if self.stage=='speak':
            lines = ['（本轮沉默）']*6
            for k,i in self.human.items():
                lines[i] = self.answers.get(k,lines[i])
            for i in self.bots:
                lines[i] = self.bot_values.get(i) or cast.reply(self.topic,len(self.history)+1,self.styles[i],self.history,i)
            self.history.append({'prompt':self.prompt,'lines':lines,'order':random.sample(range(6),6)})
            self.begin('vote' if len(self.history)==2 else 'speak')
        else:
            votes = [(None,'弃票')]*6
            via = ['真人']*6
            for k,i in self.human.items():
                votes[i] = self.answers.get(k, votes[i])
            for i in self.bots:
                votes[i] = self.bot_values.get(i) or cast.vote(self.history,i,self.styles[i])
                via[i] = '本地模型' if i in self.bot_values else '规则模拟'
            count = [sum(x==i for x,_ in votes) for i in range(6)]
            ties = [i for i,n in enumerate(count) if n==max(count)]
            out = random.choice(ties)
            self.result = {'humans':sorted(self.human.values()), 'out':out,'counts':count,
                'ties':ties, 'votes':votes,'via':via,
                'stars':[list(self.stars.values()).count(i) for i in range(6)],
                'predict':[sum(self.answers[k]==i for k in self.stars) for i in range(6)]}
            self.stage='end'
            self.serial += 1
            self.deadline = 0
            self.prompt = ''

    def back(self):
        check(self.stage=='end', '游戏还未结束')
        self.advance()
        self.stage='lobby'
        self.history=[]
        self.result = None
        self.model_used = self.bot_count = 0
        for p in self.players.values():
            p['seat'] = None

    def view(self, tok):
        t = now()
        p = self.players[tok]
        data = {'code':self.code, 'mode':self.mode,'host':tok==self.host,
                'watch':p['watch'],'me':p['seat'],'stage':self.stage,'serial':self.serial,
                'game':self.game,'n':len(self.active()),'observers':len(self.players)-len(self.active()),
                'online':sum(t-self.players[k]['seen']<25 for k in self.active()),
                'prompt':self.prompt,'history':self.history,'sent':tok in self.answers,
                'remaining':max(0,int(self.deadline-t+0.99)), 'busy':self.model_busy,
                'model':self.model,'used':self.model_used,'total':self.bot_count,
                'result':self.result}
        if self.stage=='end' and p['watch']:
            data['guess']=self.answers.get(tok)
            data['favorite']=self.stars.get(tok)
        return data

def action(data):
    with LOCK:
        op = data.get('op')
        t = now()
        for c in list(ROOMS):
            if t-ROOMS[c].updated > 3*3600:
                del ROOMS[c]
        if op=='info':
            return {'model':director.model_name()}
        if op=='create':
            check(len(ROOMS)<150,'房间数量达到上限，请稍后再试')
            mode = data.get('mode')
            check(type(mode) is int and mode in (1,2),'请选择人数')
            while True:
                code = ''.join(secrets.choice(LETTERS) for _ in range(6))
                if code not in ROOMS:
                    break
            room=ROOMS[code]=Room(code,mode)
            tok=room.add(False)
        else:
            code=str(data.get('code','')).strip().upper()
            room=ROOMS.get(code)
            check(room is not None,'房间不存在或已关闭')
            room.tick()
            if op=='join':
                tok=room.add(data.get('watch') is True)
            else:
                tok=str(data.get('token',''))
                check(tok in room.players,'座位已失效，请重新加入')
                room.players[tok]['seen']=t
                if op=='leave':
                    if tok==room.host:
                        del ROOMS[code]
                    elif room.players[tok]['watch'] or room.stage in ('lobby','end'):
                        room.players.pop(tok)
                        if room.stage=='vote':
                            room.stars.pop(tok,None)
                            room.answers.pop(tok,None)
                    else:
                        raise ValueError('请等本局结束后再退出')
                    return {'left':True}
                elif op in ('start','back'):
                    check(tok==room.host,'只有房主可以操作')
                    check(data.get('serial')==room.serial,'房间状态已更新')
                    if op=='start':
                        room.start()
                    else:
                        room.back()
                elif op=='submit':
                    room.submit(tok,data)
                else:
                    check(op=='state','无此操作')
        room.updated=t
        room.tick()
        return dict(room.view(tok),token=tok)

class Handler(BaseHTTPRequestHandler):
    server_version = 'Table/1'
    def log_message(self, *args):
        pass
    def send_bytes(self, value, mime, status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(value)))
        self.end_headers()
        try:
            self.wfile.write(value)
        except (BrokenPipeError, ConnectionResetError):
            pass
    def send_json(self, obj, status=200):
        self.send_bytes(json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8',status)
    def do_GET(self):
        file = FILES.get(urlsplit(self.path).path)
        if not file:
            return self.send_bytes(b'404','text/plain',404)
        mt = 'text/javascript' if file.endswith('.js') else mimetypes.guess_type(file)[0]
        self.send_bytes((ROOT/file).read_bytes(),(mt or 'text/plain')+'; charset=utf-8')
    def do_POST(self):
        if self.path!='/api':
            return self.send_bytes(b'404','text/plain',404)
        try:
            check(self.headers.get_content_type()=='application/json','请求格式不正确')
            check(self.headers.get('Sec-Fetch-Site') not in ('cross-site','same-site'),'请从游戏页面操作')
            size = int(self.headers.get('Content-Length','0'))
            check(0<size<=4096,'请求过长或为空')
            data=json.loads(self.rfile.read(size))
            check(isinstance(data,dict),'请求格式不正确')
            result = action(data)
            result['addresses']=self.server.addresses
            self.send_json(result)
        except (ValueError,TypeError,AttributeError,UnicodeError) as exc:
            self.send_json({'error':str(exc) if type(exc)==ValueError else '请检查提交内容'},400)

class TableServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32
    def get_request(self):
        sock,adr=super().get_request()
        sock.settimeout(12)
        return sock,adr

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--lan',action='store_true',help='Allow trusted LAN clients')
    p.add_argument('--open',action='store_true',help='Open a browser')
    p.add_argument('--port',type=int,default=int(os.environ.get('PORT','8876')))
    args=p.parse_args()
    port=args.port
    try:
        httpd=TableServer(('0.0.0.0' if args.lan else '127.0.0.1',port),Handler)
    except OSError as exc:
        sys.exit(f'Cannot open port {port} ({exc}). Try: python game.py --port 8877 --open --lan')
    local=f'http://127.0.0.1:{port}'
    httpd.addresses = [f'http://{a}:{port}' for a in local_addresses()] if args.lan else []
    print('Local:',local,flush=True)
    if args.lan:
        print('LAN (trusted network only):',*httpd.addresses,flush=True)
    print('Mode:',director.model_name() or 'offline scripted players',flush=True)
    print('Ctrl+C to stop. Keep this window open.',flush=True)
    if args.open:
        threading.Timer(.4, lambda:webbrowser.open(local)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()

if __name__=='__main__':
    main()
