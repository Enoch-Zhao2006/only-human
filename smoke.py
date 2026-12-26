"""Opt-in packaged check. No log files, external requests or real LAN bindings."""
import http.client
import json
import socket

import game
import transport


def verify():
    def require(value):
        if not value:
            raise RuntimeError('Portable smoke test failed')

    def request(server, payload=None, asset=None):
        conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=6)
        try:
            if asset:
                conn.request('GET',asset)
            else:
                conn.request('POST','/api',json.dumps(payload),{'Content-Type':'application/json'})
            res=conn.getresponse()
            data=res.read()
            require(res.status==200 and data)
            return data if asset else json.loads(data)
        finally:
            conn.close()

    def send(server,view,op,**kw):
        return request(server,dict(token=view['token'],op=op,serial=view.get('serial'),**kw))

    require(len(game.cast.TOPICS)==14)
    for mode in (1,2):
        with socket.socket() as busy:
            busy.bind(('127.0.0.1',0))
            busy.listen()
            port=busy.getsockname()[1]
            desk=transport.Desk(mode,port)
            try:
                host=desk.local
                require(host.server_port!=port)
                for path in transport.FILES:
                    require(len(request(host,asset=path))>80)
                require(len(transport.qr_matrix('offline'))>20)
                if mode==2:
                    desk._share('127.0.0.1',None)
                    guest=desk.guest
                    def join(role):
                        return request(guest,dict(op='join',invite=desk.links()[role].split('=')[-1]))
                    p=join('play')
                    fan=join('watch')
                h=send(host,{'token':desk.owner},'state')
                h=send(host,h,'start')
                for text in ['你也来上早八？','我还以为今天周六']:
                    h=send(host,h,'submit',text=text)
                    if mode==2:
                        p=send(guest,p,'state')
                        require(text not in json.dumps(p['history'][-1:] if p['history'] else [],ensure_ascii=False))
                        p=send(guest,p,'submit',text='我还没睡醒')
                        h=send(host,h,'state')
                require(h['stage']=='vote' and len(h['history'])==2)
                h=send(host,h,'submit',target=(h['me']+1)%6)
                if mode==2:
                    p=send(guest,p,'submit',target=h['me'])
                    fan=send(guest,fan,'state')
                    fan=send(guest,fan,'submit',target=h['me'],star=p['me'])
                    require(sum(fan['result']['stars'])==1)
                    h=send(host,h,'state')
                require(h['stage']=='end' and sum(h['result']['counts'])==6)
                require(h['used']==0 and h['total']==(6-mode)*3)
                h=send(host,h,'back')
                if mode==2:
                    require(send(guest,{'token':p['nextToken']},'state')['stage']=='lobby')
                require(send(host,h,'start')['game']==2)
            finally:
                desk.close()
            for server in [host]+([guest] if mode==2 else []):
                with socket.socket() as test:
                    test.settimeout(1)
                    require(test.connect_ex(('127.0.0.1',server.server_port))!=0)


if __name__=='__main__':
    import choose_model
    choose_model.configure()
    verify()
