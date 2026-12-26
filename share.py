"""Opt-in connection plan for one table. Never changes providers on its own."""
import threading

import funnel
import tunnel


class Opening:
    def __init__(self,provider,binary=None):
        if provider not in ('cloudflare','tailscale'):
            raise ValueError('请先选择异地邀请方式。')
        self.provider=provider
        self.binary=binary
        self.cancel=threading.Event()
        self.progress='正在准备本桌的访客入口…'
        self.attempt=0

    def notice(self,text):
        if self.provider=='cloudflare' and self.attempt:
            self.progress=f'第 {self.attempt} / 3 次  ·  '+text
        else:
            self.progress=text

    def check_cancel(self):
        if self.cancel.is_set():
            raise ValueError('已取消共享。')

    def start(self,desk):
        self.check_cancel()
        if self.provider=='tailscale':
            if self.binary is None:
                raise ValueError('未安装 Tailscale，请先使用 Cloudflare。')
            desk.online(funnel.Funnel(self.binary,self.cancel,self.notice))
            return
        if self.binary is None:
            self.notice('正在下载并校验 Cloudflare 联网组件…')
            self.binary=tunnel.download(tunnel.tool_path(),self.cancel)
        for i in (1,2,3):
            self.check_cancel()
            self.attempt=i
            self.notice('正在连接 Cloudflare…')
            route=tunnel.QuickTunnel(self.binary,self.cancel,self.notice)
            try:
                desk.online(route)
                return
            except tunnel.RouteError as exc:
                # Desk has already revoked and closed the failed listener.
                self.check_cancel()
                if i==3:
                    raise ValueError('连续三次未能验证可用入口。'+str(exc)) from None
                self.notice('该地址未通过检查，已关闭，准备重试…')
                self.cancel.wait(1)
