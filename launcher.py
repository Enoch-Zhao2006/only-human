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
from transport import Desk, interfaces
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
        self.text(615,24,'v0.1.0',13,MUTED,True,anchor='e')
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
        self.frame('remote','临时 HTTPS 邀请')
        binary=tunnel.find()
        self.text(322,157,'仅供测试  ·  房主须保持在线  ·  每次地址都会变化',16,MUTED,True)
        lines=['仅向外开放本桌访客页面。任何拿到邀请的人都可加入。',
               '对局数据经过 Cloudflare。请勿填写身份或隐私信息。',
               '点击「停止共享」会断开临时连接并解散房间。',
               '已找到校验通过的联网组件。' if binary else '本次将从 GitHub 下载并校验免费的 cloudflared 组件。']
        for i,line in enumerate(lines):
            self.text(322,213+37*i,line,15)
        def agree():
            self.pending=tunnel.QuickTunnel(binary or tunnel.tool_path())
            self.open_room('remote',binary=binary)
        self.button(69,362,503,57,'同意并开启临时共享' if binary else '同意下载组件并开启临时共享',agree,GOLD,18)
        self.button(188,446,264,43,'取消并返回',self.home)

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
        self.text(320,225,'请稍候，完成后会自动返回。',17,MUTED)
        for i in range(6):
            self.canvas.create_image(125+i*78,300,image=self.big[i])
        if self.pending:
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

    def open_room(self,kind,ip=None,binary=None):
        self.kind=kind
        def create():
            if kind=='remote' and binary is None:
                tunnel.download(tunnel.tool_path())
            desk=Desk(1 if kind=='solo' else 2)
            try:
                if kind=='lan':
                    desk.lan(ip)
                elif kind=='remote':
                    desk.online(self.pending)
                return desk
            except BaseException:
                desk.close()
                raise
        def done(desk):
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
            self.button(74,309,234,51,'复制玩家邀请',lambda:self.copy('play'),MINT)
            self.button(332,309,234,51,'复制观众邀请',lambda:self.copy('watch'))
            self.tip=self.text(320,391,'二维码在浏览器的等候室中。停止共享会解散本桌。',14,MUTED)
        else:
            for i in range(6):
                self.canvas.create_image(125+i*78,355,image=self.big[i])
        self.button(74,438,234,49,'结束本桌' if self.kind=='solo' else '停止共享',self.stop,PINK)
        self.button(332,438,234,49,'退出应用',self.exit)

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
                self.pending=None
                self.home()
                messagebox.showerror('操作未完成',error)
            else:
                done(result)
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
                status=self.desk.tunnel.status if self.desk.tunnel else label+'     '+counts
                self.canvas.itemconfigure(self.room_status,text=self.desk.error or status)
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
