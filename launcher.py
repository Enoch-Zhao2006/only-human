"""Only Human desktop launcher. No management RPC is exposed to browsers."""
from pathlib import Path
import ctypes
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

import choose_model
import game
from transport import Desk, interfaces, qr_matrix
import funnel
from share import Opening
import tunnel

TITLE='全桌只有我是真人  ·  Only Human'
ROOT=Path(__file__).resolve().parent
INK='#201f33'
CREAM='#fffdf4'
PURPLE='#c1afff'
GOLD='#ffda50'
MINT='#73e5bf'
PINK='#ffa0ae'
MUTED='#504474'


class App:
    def __init__(self, root):
        self.root=root
        root.title(TITLE)
        root.resizable(False,False)
        root.iconbitmap(str(ROOT/'assets'/'OnlyHuman.ico'))
        root.configure(bg=PURPLE)
        root.protocol('WM_DELETE_WINDOW',self.exit)
        root.report_callback_exception=self.unexpected
        self.canvas=tk.Canvas(root,width=644,height=554,bg=PURPLE,highlightthickness=0)
        self.canvas.pack()
        self.faces=[tk.PhotoImage(file=str(ROOT/'assets'/f'{i}.png')) for i in range(6)]
        self.big=[face.zoom(2) for face in self.faces]
        self.events=queue.Queue()
        self.desk=None
        self.busy=False
        self.pending=None
        self.selected=None
        self.choices=[]
        self.discovery='尚未检测'
        self.probe_result='尚未测试'
        self.detail='无'
        self.widgets=[]
        self.model_status=''
        self.qr_window=None
        self.room_status=''
        self.view='home'
        self.home()
        self.root.after(100,self.pump)

    def unexpected(self,*_):
        messagebox.showerror('操作未完成','请重试。若仍未恢复，请停止共享后重新开房。',parent=self.root)

    def text(self,x,y,value,size=15,fg=INK,bold=False,**kwargs):
        return self.canvas.create_text(x,y,text=value,font=('Microsoft YaHei UI',-size,'bold' if bold else 'normal'),
                                       fill=fg,**kwargs)

    def rect(self,x,y,w,h,color,shadow=True):
        for offset,bg in ([(4,INK)] if shadow else [])+[(0,color)]:
            a,b=x+offset,y+offset
            points=(a+8,b,a+w-8,b,a+w-8,b+4,a+w-4,b+4,a+w-4,b+8,a+w,b+8,
                    a+w,b+h-8,a+w-4,b+h-8,a+w-4,b+h-4,a+w-8,b+h-4,a+w-8,b+h,
                    a+8,b+h,a+8,b+h-4,a+4,b+h-4,a+4,b+h-8,a,b+h-8,a,b+8,a+4,b+8,a+4,b+4,a+8,b+4)
            shape=self.canvas.create_polygon(*points,outline=INK,width=2,fill=bg)
        return shape

    def button(self,x,y,w,h,label,cmd,color=CREAM,size=16):
        tag=self.rect(x,y,w,h,color)
        b=tk.Button(self.root,text=label,command=cmd,font=('Microsoft YaHei UI',-size,'bold'),
                    relief='flat',borderwidth=0,highlightthickness=0,activeforeground=INK,fg=INK,
                    activebackground='#ffed96',bg=color,cursor='hand2',takefocus=True,padx=0,pady=0)
        b.bind('<Return>',lambda e:b.invoke())
        b.bind('<Enter>',lambda e:b.configure(bg='#ffed96'))
        b.bind('<Leave>',lambda e:b.configure(bg=color))
        self.widgets.append(b)
        self.canvas.create_window(x+w/2,y+h/2,window=b,width=w-10,height=h-10)
        # Make the border and corners clickable too.
        self.canvas.tag_bind(tag,'<Button-1>',lambda e:b.invoke())
        return b

    def frame(self,view,title=None):
        if self.qr_window:
            self.close_qr()
        self.view=view
        for widget in self.widgets:
            widget.destroy()
        self.widgets.clear()
        c=self.canvas
        c.delete('all')
        for i in range(0,645,32):
            c.create_line(i,0,i,554,fill='#d2c5ff')
        for i in range(0,555,32):
            c.create_line(0,i,644,i,fill='#d2c5ff')
        self.text(27,24,'★   伪装俱乐部    /    ONLY HUMAN',14,INK,True,anchor='w')
        self.text(615,24,'v0.1.1',13,MUTED,True,anchor='e')
        if title:
            self.rect(30,52,580,470,CREAM)
            self.text(320,98,title,26,INK,True)
            c.create_image(78,98,image=self.faces[4])
            c.create_image(556,98,image=self.faces[5])

    def home(self):
        self.frame('home')
        self.text(322,77,'全桌只有我是真人',39,INK,True)
        self.text(322,117,'六个座位，两轮发言。藏好身份，认出朋友。',15,MUTED,True)
        c=self.canvas
        c.create_oval(113,159,531,258,fill='#a85f40',outline=INK,width=3)
        c.create_oval(113,149,531,248,fill='#ffac59',outline=INK,width=3)
        c.create_oval(121,156,523,240,fill='#4fd5ac',outline=INK,width=3)
        c.create_oval(148,168,496,230,dash=(4,4),outline='#26896e',width=2)
        for n,(x,y) in enumerate([(185,168),(110,208),(226,228),(454,165),(533,209),(419,232)]):
            c.create_image(x,y,image=self.big[n])
        self.rect(301,174,40,50,GOLD)
        self.text(321,199,'?',30,INK,True)
        self.button(44,279,267,67,'单人试玩   →',lambda:self.open_room('solo'),GOLD,20)
        self.button(332,279,267,67,'局域网开房',self.lan,MINT,20)
        self.button(44,364,267,67,'异地邀请  ·  测试',self.internet,CREAM,18)
        self.button(332,364,267,67,'模型设置',self.settings,CREAM,18)
        self.text(322,464,self.mode(),15,INK,True,width=574,justify='center')
        self.text(38,510,'开局后自动打开浏览器。请保留此窗口。',14,MUTED,anchor='w')
        self.button(493,490,105,38,'退出',self.exit,CREAM,14)

    def mode(self):
        return '本机模型　'+self.selected[2][:45] if self.selected else '规则模拟　·　离线可玩，无需模型'

    def combo(self,y,values,index=0):
        box=ttk.Combobox(self.root,values=values,state='readonly',font=('Microsoft YaHei UI',-16))
        self.widgets.append(box)
        if values:
            box.current(index)
        self.canvas.create_window(320,y,window=box,width=490,height=38)
        return box

    def lan(self):
        self.frame('lan','和朋友连同一张网')
        self.text(320,158,'选择朋友手机也能访问的网卡。优先使用 WLAN 或以太网。',15)
        adapters=interfaces()
        box=self.combo(215,[f'{n}   ·   {ip}' for n,ip in adapters])
        self.text(320,263,'只在所选网卡上开放访客入口。' if adapters else '未检测到局域网，请连接 Wi-Fi 后刷新。',15,MUTED)
        self.text(320,299,'校园网可能隔离设备。连不上时，试试个人热点。',15,MUTED)
        if adapters:
            self.button(75,347,490,59,'开房并显示邀请',lambda:self.open_room('lan',adapters[box.current()][1]),MINT,19)
        self.button(75,433,230,45,'刷新网卡',self.lan)
        self.button(335,433,230,45,'返回首页',self.home)

    def internet(self):
        self.frame('remote','异地邀请 · 临时 HTTPS')
        binary=tunnel.find()
        backup=funnel.installed()
        self.text(322,146,'仅开放本桌访客页。房主保持在线，朋友用手机浏览器即可。',15,MUTED,True)
        self.text(322,189,'每次开房网址会变。页面和接口检查失败时，最多尝试三个地址。',15)
        self.text(322,219,'数据经 Cloudflare 中转。'+('已校验联网组件。' if binary else '首次需从 GitHub 下载并校验免费组件。'),14,MUTED)
        def agree():
            self.pending=Opening('cloudflare',binary)
            self.open_room('remote')
        self.button(73,246,494,56,'同意并开启 Cloudflare 邀请' if binary else '同意下载组件并开启 Cloudflare 邀请',agree,GOLD,17)
        if backup:
            self.button(73,325,494,48,'备用方式   ·   查看 Tailscale Funnel',lambda:self.funnel_info(backup),MINT,16)
        else:
            self.text(322,351,'首次连接可能需要几分钟。只把邀请发给信任的朋友。',15,MUTED)
        self.text(322,408,'仅邀请可信的人，请勿输入隐私信息。停止共享后邀请和座位失效。',14,MUTED)
        self.button(188,442,264,44,'取消并返回',self.home)

    def funnel_info(self,binary):
        self.frame('funnel','使用已有的 Tailscale Funnel')
        self.text(320,151,'仅适用于已启用公网 Funnel 的房主。朋友无需安装软件。',15,MUTED,True)
        for i,text in enumerate((
            '邀请会包含本机的 Tailscale 域名。请只发给可信任的人。',
            '地址可能复用，每次开房的邀请凭据都会更换。',
            '仅使用空闲的 8443 或 10000 端口，保留已有服务和 443。',
            '只开放本桌的访客页。关闭共享后，本次转发随之停止。')):
            self.text(320,202+35*i,text,15)
        def agree():
            self.pending=Opening('tailscale',binary)
            self.open_room('remote')
        self.button(72,351,494,54,'同意并开启临时 Funnel',agree,MINT,18)
        self.button(188,438,264,44,'返回选择',self.internet)

    def settings(self):
        self.frame('models','本地模型设置')
        self.text(320,143,'仅检测本机 Ollama 和 LM Studio。请选择离线聊天模型。',14,MUTED)
        self.text(320,179,self.discovery,14,INK,True)
        options=[f'{service}   ·   {name}' for port,service,name in self.choices]
        box=self.combo(220,options,self.choices.index(self.selected) if self.selected in self.choices else 0)
        def select(probe=False):
            if box.current()<0:
                messagebox.showinfo('未找到模型','请先运行本地模型服务，再点击刷新。也可以直接使用规则模拟。')
                return
            selection=self.choices[box.current()]
            if self.selected!=selection:
                self.probe_result='尚未测试'
                self.detail='无'
            self.selected=selection
            choose_model.configure(selection[0],selection[2])
            if probe:
                def done(result):
                    count,err=result
                    self.probe_result=f'生成成功 {count} / 6 席' if count else '未生成有效发言'
                    self.detail=err or '无'
                    self.settings()
                self.work('正在测试真实生成…',choose_model.probe,done)
            else:
                self.home()
        def off():
            self.selected=None
            choose_model.configure()
            self.probe_result='尚未测试'
            self.detail='无'
            self.home()
        self.button(75,262,148,45,'刷新列表',self.scan)
        self.button(246,262,148,45,'测试生成',lambda:select(True),MINT)
        self.button(417,262,148,45,'使用所选',select,GOLD)
        self.text(320,341,'当前  ·  '+self.mode(),14,INK,True,width=500)
        self.text(320,376,'生成测试  ·  '+self.probe_result,14)
        self.text(320,403,'最近异常  ·  '+self.detail,14,MUTED,width=515)
        self.button(75,443,225,44,'关闭模型',off)
        self.button(340,443,225,44,'返回首页',self.home)
        if not self.choices and self.discovery=='尚未检测':
            self.scan()

    def scan(self):
        def find():
            return [(p,s,*choose_model.discover(p)) for p,s in choose_model.SERVICES]
        def complete(rows):
            self.discovery='     '.join(f'{s} · {label}' for p,s,names,label in rows)
            self.choices=[(p,s,n) for p,s,names,label in rows for n in names]
            self.settings()
        self.work('正在检测本机服务…',find,complete)

    def work(self,title,fn,done):
        self.busy=True
        self.frame('busy',title)
        self.progress_item=self.text(320,225,'请稍候，完成后会自动返回。',16,MUTED,width=510,justify='center')
        for i in range(6):
            self.canvas.create_image(125+i*78,300,image=self.big[i])
        if self.pending:
            self.text(320,363,'连接可能需要几分钟。检查通过后会自动打开房主页面。',14,MUTED)
            self.button(186,398,274,48,'取消临时共享',self.pending.cancel.set)
        def runner():
            try:
                result=fn()
                self.events.put((done,result,''))
            except ValueError as exc:
                self.events.put((None,None,str(exc)))
            except OSError as exc:
                self.events.put((None,None,'无法启动服务，请检查网卡和端口后重试。系统错误 '+str(exc.errno)))
            except Exception:
                self.events.put((None,None,'操作未完成，请检查组件与网络后重试。'))
        threading.Thread(target=runner,daemon=True).start()

    def open_room(self,kind,ip=None):
        self.kind=kind
        pending=self.pending
        def create():
            desk=Desk(1 if kind=='solo' else 2)
            try:
                if kind=='lan':
                    desk.lan(ip)
                elif kind=='remote':
                    pending.start(desk)
                    pending.check_cancel()
                return desk
            except BaseException:
                desk.close()
                raise
        def done(desk):
            if pending and pending.cancel.is_set():
                desk.close()
                self.pending=None
                self.internet()
                return
            self.desk=desk
            self.pending=None
            self.room_page()
            self.reopen()
        self.work('正在连接临时入口…' if kind=='remote' else '正在准备牌桌…',create,done)

    def reopen(self):
        try:
            if os.name=='nt':
                os.startfile(self.desk.host_url)
            elif not webbrowser.open(self.desk.host_url):
                raise OSError()
        except OSError:
            messagebox.showerror('打开失败','请设置默认浏览器，然后点击「重新打开游戏」。')

    def room_page(self):
        self.frame('room',{'solo':'单人潜伏','lan':'局域网开房','remote':'异地邀请 · 临时测试'}[self.kind])
        self.text(320,152,'房间  '+self.desk.code+'     /     正在运行',17,MUTED,True)
        self.room_status=self.text(320,196,'',15)
        self.button(74,233,492,55,'重新打开游戏',self.reopen,GOLD,18)
        if self.kind!='solo':
            self.button(74,309,234,44,'复制玩家邀请',lambda:self.copy('play'),MINT)
            self.button(332,309,234,44,'复制观众邀请',lambda:self.copy('watch'))
            self.button(74,366,234,38,'玩家二维码',lambda:self.qr('play'),CREAM,14)
            self.button(332,366,234,38,'观众二维码',lambda:self.qr('watch'),CREAM,14)
            tip='请和朋友连接同一张网。停止共享会解散本桌。'
            if self.kind=='remote':
                tip='本机回访通过。请保持在线，停止共享会解散本桌。'
            self.tip=self.text(320,426,tip,13,MUTED)
        else:
            for i in range(6):
                self.canvas.create_image(125+i*78,355,image=self.big[i])
        self.button(74,452,234,45,'结束本桌' if self.kind=='solo' else '停止共享',self.stop,PINK)
        self.button(332,452,234,45,'退出应用',self.exit)

    def close_qr(self):
        if self.qr_window is not None:
            self.qr_window.destroy()
            self.qr_window=None

    def qr(self,role):
        self.close_qr()
        url=self.desk.links().get(role)
        if not url:
            self.canvas.itemconfigure(self.tip,text='入口已关闭，请重新邀请。')
            return
        win=tk.Toplevel(self.root)
        self.qr_window=win
        win.title('玩家邀请' if role=='play' else '观众邀请')
        win.transient(self.root)
        win.resizable(False,False)
        win.configure(bg=CREAM)
        win.protocol('WM_DELETE_WINDOW',self.close_qr)
        win.bind('<Escape>',lambda _:self.close_qr())
        tk.Label(win,text='扫码坐上牌桌' if role=='play' else '扫码进入观众席',
                 font=('Microsoft YaHei UI',-21,'bold'),fg=INK,bg=CREAM).pack(pady=12)
        rows=qr_matrix(url)
        unit=max(3,min(8,370//len(rows)))
        c=tk.Canvas(win,width=unit*len(rows),height=unit*len(rows),bg='white',highlightthickness=0)
        c.pack(padx=24)
        for y,row in enumerate(rows):
            for x,v in enumerate(row):
                if v=='1':
                    c.create_rectangle(x*unit,y*unit,(x+1)*unit,(y+1)*unit,width=0,fill='#151526')
        note='使用手机相机扫码，在浏览器打开' if self.kind=='remote' else '请先连接房主所在的 Wi-Fi'
        tk.Label(win,text=note,font=('Microsoft YaHei UI',-15),fg=MUTED,bg=CREAM).pack(pady=12)
        tk.Button(win,text='关闭二维码',font=('Microsoft YaHei UI',-15,'bold'),fg=INK,bg=GOLD,
                  command=self.close_qr,padx=20,pady=5).pack(pady=(0,15))
        def validate():
            if self.qr_window is not win:
                return
            if not self.desk or self.desk.links().get(role)!=url:
                self.close_qr()
                if self.desk:
                    self.canvas.itemconfigure(self.tip,text='邀请已变更，请重新打开二维码。')
                return
            win.after(650,validate)
        validate()

    def copy(self,role):
        value=self.desk.links().get(role)
        if value:
            self.root.clipboard_clear()
            self.root.clipboard_append(value)
            self.canvas.itemconfigure(self.tip,text='玩家邀请已复制' if role=='play' else '观众邀请已复制')
        else:
            self.canvas.itemconfigure(self.tip,text='暂无可用链接。请重新开房。')

    def pump(self):
        try:
            done,result,error=self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy=False
            if error:
                pending=self.pending
                self.pending=None
                if pending:
                    self.internet()
                else:
                    self.home()
                if not pending or not pending.cancel.is_set():
                    messagebox.showerror('操作未完成',error)
            else:
                done(result)
        if self.pending and self.busy:
            text='正在取消并关闭临时连接…' if self.pending.cancel.is_set() else self.pending.progress
            self.canvas.itemconfigure(self.progress_item,text=text)
        if self.desk and self.view=='room':
            room=self.desk.room
            with game.LOCK:
                for phase in room.stages:
                    if phase['error']:
                        self.detail=phase['error']
                counts=f'真人 {len(room.active())} / {room.mode}   ·   观众 {len(room.players)-len(room.active())}'
                label={'lobby':'等待开局','speak':'发言中','vote':'投票中','end':'复盘中'}[room.stage]
                closed=room.closed
            if closed:
                self.stop(ask=False)
            else:
                prefix=(self.desk.tunnel.label+'  ·  ') if self.desk.tunnel else ''
                status=prefix+label+'     '+counts
                self.canvas.itemconfigure(self.room_status,text=self.desk.error or status)
                if self.desk.error:
                    self.canvas.itemconfigure(self.tip,text='旧邀请已失效。请停止共享，重新开房。')
        self.root.after(180,self.pump)

    def stop(self,ask=True):
        if self.desk:
            if ask and not messagebox.askyesno('结束对局？','仍有房间在运行。结束后会解散本桌，所有邀请和座位立即失效。'):
                return False
            self.desk.close()
            self.desk=None
            self.home()
        return True

    def exit(self):
        if self.busy:
            if self.pending:
                self.pending.cancel.set()
            messagebox.showinfo('正在处理','操作仍在结束中，请稍候再退出。')
            return
        if self.stop():
            self.root.destroy()


def instance():
    if os.name!='nt':
        return True
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.restype=wintypes.HANDLE
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
    handle=kernel.CreateMutexW(None,False,r'Local\OnlyHuman-Desktop-2b44fa8e')
    if handle and ctypes.get_last_error()==183:
        ui=ctypes.windll.user32
        ui.FindWindowW.restype=wintypes.HWND
        hwnd=ui.FindWindowW(None,TITLE)
        if hwnd:
            ui.ShowWindow(wintypes.HWND(hwnd),9)
            ui.SetForegroundWindow(wintypes.HWND(hwnd))
        return False
    if not handle:
        raise OSError()
    return True


def main():
    choose_model.configure()
    if sys.argv[1:]==['--self-test']:
        from smoke import verify
        try:
            verify()
        except Exception:
            raise SystemExit(1) from None
        return
    app=None
    try:
        if not instance():
            return
        root=tk.Tk()
        app=App(root)
        root.mainloop()
    except Exception:
        if os.name=='nt':
            ctypes.windll.user32.MessageBoxW(None,'无法启动游戏，请完整解压便携包后重试。',TITLE,16)
        else:
            raise
    finally:
        if app and app.desk:
            app.desk.close()


if __name__=='__main__':
    main()
