"""Authoritative in-memory engine. The desktop owns one room and one clock."""
from __future__ import annotations
import random
import secrets
import threading
import time
import cast
import director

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
        self.stages = []
        self.closed = False

    def close(self):
        self.closed = True
        self.advance()
        self.players.clear()
        self.history.clear()
        self.result = None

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
        self.stages = []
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
        self.model_error = ''
        if self.model_busy:
            version, question, history = self.serial, self.prompt, list(self.history)
            self.model_deadline = now() + 27
            styles = [cast.PERSONAS[x] for x in self.styles]
            def work():
                values = {}
                error = "模型正忙，已使用规则补足"
                if MODEL_SLOT.acquire(blocking=False):
                    try:
                        values = director.generate(stage, question, history, styles)
                        error = director.last_error()
                    except Exception:
                        pass  # A local model is optional. Never expose its errors to clients.
                    finally:
                        MODEL_SLOT.release()
                with LOCK:
                    if version==self.serial and self.model_busy:
                        self.bot_values = values or {}
                        self.model_error = error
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
                why = data.get('why', '')
                check(isinstance(why,str),'投票理由格式有误')
                why = clean(why, 45) if why.strip() else '直觉选的'
                self.answers[tok] = (seat,why)

    def tick(self):
        t = now()
        if self.stage in ('lobby','end'):
            for k in list(self.players):
                if k!=self.host and t-self.players[k]['seen']>120:
                    del self.players[k]
        if self.stage not in ('speak','vote'):
            return
        if self.model_busy and t>=self.model_deadline:
            self.model_busy = False
            self.model_error = '生成超时'
        need = [k for k,p in self.players.items() if (not p['watch'] or
                   (self.stage=='vote' and t-p['seen']<15))]
        if t<self.deadline and (self.model_busy or not all(k in self.answers for k in need)):
            return
        self.model_busy = False
        self.bot_count += len(self.bots)
        used = sum(i in self.bot_values for i in self.bots)
        self.model_used += used
        self.stages.append({'used':used,'total':len(self.bots),
                            'error': self.model_error if self.model and used < len(self.bots) else ''})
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
        self.stages=[]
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
                'hostOnline':t-self.players[self.host]['seen']<25,
                'waiting':sum(k not in self.answers for k in self.active()),
                'audienceWaiting':sum(v['watch'] and k not in self.answers and t-v['seen']<15
                                      for k,v in self.players.items()) if self.stage=='vote' else 0,
                'phases':self.stages if self.stage=='end' else [],
                'result':self.result}
        if self.stage=='end' and p['watch']:
            data['guess']=self.answers.get(tok)
            data['favorite']=self.stars.get(tok)
        return data

def sweep():
    # Run even when no tabs are open. Visitors cannot extend an absent host's lease.
    with LOCK:
        t = now()
        for c, room in list(ROOMS.items()):
            if t-room.updated > 3*3600 or t-room.players[room.host]['seen'] > 600:
                room.close()
                del ROOMS[c]
            else:
                room.tick()


def action(data):
    with LOCK:
        op = data.get('op')
        t = now()
        sweep()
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
                        room.close()
                        del ROOMS[code]
                    elif room.players[tok]['watch'] or room.stage in ('lobby','end'):
                        # Once a ballot is sealed, leaving must not allow a second star.
                        check(tok not in room.stars or room.stage!='vote','已提交竞猜，揭晓后即可离开')
                        room.players.pop(tok)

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


if __name__ == '__main__':
    from launcher import main
    main()
