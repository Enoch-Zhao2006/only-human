"""Release invariants across the browser, authority and optional local service."""
import http.client
import json
import os
import socket
import time
import unittest
from unittest.mock import patch

import director
import game
import transport
import tunnel


class DesktopTests(unittest.TestCase):
    def setUp(self):
        clean=patch.dict(os.environ,TABLE_MODEL='')
        clean.start()
        self.addCleanup(clean.stop)
        self.d=transport.Desk(2,0)
        self.addCleanup(self.d.close)
        self.d._share('127.0.0.1',None)
        self.local=self.d.local
        self.guest=self.d.guest
        self.owner=self.d.owner
        self.links=self.d.links()

    def view(self,token=None,op='state',**kw):
        return self.d.dispatch(self.local if token is None else self.guest,
                               dict(op=op,token=token or self.owner,**kw))

    def join(self,role='play',**extra):
        return self.d.dispatch(self.guest,dict(op='join',invite=self.links[role].split('=')[1],**extra))

    def http(self,body=None,headers=None,path='/api'):
        conn=http.client.HTTPConnection('127.0.0.1',self.guest.server_port,timeout=4)
        try:
            if body is None:
                conn.request('GET',path)
            else:
                conn.request('POST',path,body,{'Content-Type':'application/json',**(headers or {})})
            res=conn.getresponse()
            return res.status,res.read()
        finally:
            conn.close()

    def test_static_and_bounded_requests(self):
        for path in ['/game.py','/director.py','/assets/0.png','/README.md','/.env','/../game.py']:
            self.assertEqual(self.http(path=path)[0],404)
        for body,headers in [(b'{}',{'Origin':'https://wrong.invalid'}),(b'{}',{'Content-Type':'text/plain'}),
                             (b'{}',{'Host':'unrelated.invalid'}),(b'{}',{'Sec-Fetch-Site':'cross-site'}),
                             (b'x'*4097,{}),(b'\xff',{}),(b'['*1100+b']'*1100,{})]:
            self.assertIn(self.http(body,headers)[0],(400,403))
        self.assertEqual(self.http(path='/')[0],200)

    def test_dropped_join_reply_reuses_only_the_original_seat(self):
        first=self.join(joinId='a'*32)
        again=self.join(joinId='a'*32)
        self.assertEqual(first['token'],again['token'])
        self.assertEqual(first['nextToken'],again['nextToken'])
        with self.assertRaises(ValueError):
            self.join(joinId='b'*32)
        fan=self.join('watch',joinId='a'*32)
        self.assertNotEqual(fan['token'],first['token'])
        self.assertTrue(fan['watch'])
        self.assertEqual(len(self.d.room.players),3)
        self.view(op='start',serial=1)
        current=self.join(joinId='a'*32)
        self.assertEqual(current['me'],self.view(first['token'])['me'])
        self.assertEqual(current['stage'],'speak')
        self.view(op='renew')
        self.assertFalse(self.d.pending_joins)
        with self.assertRaises(ValueError):
            self.join(joinId='a'*32)

    def test_bad_or_retired_join_id(self):
        self.assertEqual(self.http(path='/?from=share')[0],200)
        for invalid in ('',[],34,'q'*32,'a'*33):
            with self.assertRaises(ValueError):
                self.join(joinId=invalid)
        player=self.join(joinId='a'*32)
        self.view(player['token'],'leave')
        other=self.join(joinId='a'*32)
        self.assertNotEqual(player['token'],other['token'])

    def test_no_guest_control_or_model_config(self):
        self.d.room.model='private-model'
        guest=self.join('watch',watch=False)
        self.assertTrue(guest['watch'])
        raw=json.dumps(guest)
        for value in ('private-model','127.0.0.1',self.owner,'links','addresses','styles','human','answers'):
            self.assertNotIn(value,raw)
        for op in ['info','create','start','back','models','qr','renew','state','leave']:
            with self.assertRaises(ValueError):
                self.view(self.owner,op)
        with self.assertRaises(ValueError):
            self.d.dispatch(self.local,dict(op='state',token=guest['token']))
        with self.assertRaises(ValueError):
            self.d.dispatch(self.guest,dict(op='join',code=self.d.code))

    def test_expiration_renewal_and_termination(self):
        p=self.join()
        self.d.expiry=game.now()-1
        with self.assertRaises(ValueError):
            self.join('watch')
        self.links=self.d.links()
        self.view(op='renew')
        with self.assertRaises(ValueError):
            self.join('watch')
        self.assertFalse(self.view(p['token'])['watch'])
        self.d.close()
        with self.assertRaises(ValueError):
            self.view(p['token'])
        self.assertNotIn(self.d.code,game.ROOMS)

    def test_replay_invalidates_tokens(self):
        p=self.join()
        host=self.view()
        host=self.view(op='start',serial=host['serial'])
        for _ in range(2):
            self.view(op='submit',serial=host['serial'],text='我不信')
            p=self.view(p['token'],'submit',serial=host['serial'],text='那怎么办')
            host=self.view()
        self.view(op='submit',serial=host['serial'],target=p['me'])
        p=self.view(p['token'],'submit',serial=p['serial'],target=host['me'])
        self.assertEqual(p['stage'],'end')
        host=self.view(op='back',serial=p['serial'])
        with self.assertRaises(ValueError):
            self.view(p['token'])
        with self.assertRaises(ValueError):
            self.view()
        with self.assertRaises(ValueError):
            self.join('watch')
        self.assertNotEqual(self.owner,host['token'])
        self.assertEqual(self.view(p['nextToken'])['stage'],'lobby')

    def test_observer_cannot_reenter_to_revote(self):
        p=self.join()
        f=self.join('watch')
        s=self.view(op='start',serial=1)
        for _ in range(2):
            self.view(op='submit',serial=s['serial'],text='不太对')
            s=self.view(p['token'],'submit',serial=s['serial'],text='室友的锅')
        self.view(f['token'],'submit',serial=s['serial'],target=1,star=2)
        for op in ('leave','submit'):
            with self.assertRaises(ValueError):
                self.view(f['token'],op,serial=s['serial'],target=2,star=3)
        self.assertEqual(list(self.d.room.stars.values()),[2])

    def test_authoritative_clock_without_requests(self):
        self.join()
        self.view(op='start',serial=1)
        room=self.d.room
        for next_stage in ['speak','vote','end']:
            with game.LOCK:
                old=room.serial
                room.deadline=game.now()-.01
            deadline=time.monotonic()+3
            while old==room.serial and time.monotonic()<deadline:
                time.sleep(.02)
            self.assertEqual(room.serial,old+1)
            self.assertEqual(room.stage,next_stage)
        outcome=room.result
        for _ in range(6):
            game.sweep()
        self.assertIs(outcome,room.result)
        self.assertEqual(sum(outcome['counts']),4)
        self.assertEqual(len(room.history),2)

    def test_host_absence_and_reconnect(self):
        p=self.join()
        self.d.room.players[self.d.room.host]['seen']-=35
        self.assertFalse(self.view(p['token'])['hostOnline'])
        self.assertTrue(self.view()['hostOnline'])
        self.d.room.players[self.d.room.host]['seen']-=601
        game.sweep()
        with self.assertRaises(ValueError):
            self.view(p['token'])

    def test_rate_limiter_and_port_fallback(self):
        limit=transport.Throttle()
        self.assertTrue(limit.allow('n',1))
        self.assertFalse(limit.allow('n',1))
        other=transport.Desk(1,self.local.server_port)
        self.addCleanup(other.close)
        self.assertNotEqual(other.local.server_port,self.local.server_port)
        self.assertEqual(self.view()['stage'],'lobby')

    def test_renew_qr_and_14_topics(self):
        matrix=self.view(op='qr',role='play')
        self.assertEqual(matrix['link'],self.links['play'])
        self.assertEqual(len(matrix['matrix']),len(matrix['matrix'][0]))
        self.assertEqual(len(game.cast.TOPICS),14)

    def test_public_proxy_contract_and_stop(self):
        class Proxy:
            status='testing'
            stopped=False
            def connect(self,port):
                self.port=port
                return 'https://mock-guest.trycloudflare.com'
            def check_landing(self,origin,proof):
                self.address=origin
            def failed(self):
                return False
            def stop(self):
                self.stopped=True

        proxy=Proxy()
        desk=transport.Desk(2,0)
        self.addCleanup(desk.close)
        desk.online(proxy)
        ticket=desk.links()['play'].split('=')[-1]
        def send(payload):
            conn=http.client.HTTPConnection('127.0.0.1',proxy.port,timeout=3)
            try:
                conn.request('POST','/api',json.dumps(payload),
                             {'Content-Type':'application/json','Origin':proxy.address,
                              'Host':'mock-guest.trycloudflare.com','Sec-Fetch-Site':'same-origin'})
                r=conn.getresponse()
                return r.status,json.loads(r.read())
            finally:
                conn.close()
        self.assertEqual(send({'op':'create','mode':1})[0],400)
        self.assertEqual(send({'op':'state','token':desk.owner})[0],400)
        status,player=send({'op':'join','invite':ticket})
        self.assertEqual(status,200)
        self.assertNotIn('127.0.0.1',json.dumps(player))
        self.assertNotIn('links',player)
        desk.close()
        self.assertTrue(proxy.stopped)
        self.assertEqual(desk.links(),{})
        with self.assertRaises(OSError):
            send({'op':'join','invite':ticket})

    def test_no_redirect_after_tunnel_failure(self):
        self.d.close()
        desk=transport.Desk(2,0)
        self.addCleanup(desk.close)
        class Broken:
            stopped=False
            def connect(self,port):
                self.port=port
                raise ValueError('test')
            def stop(self):
                self.stopped=True
        tunnel_stub=Broken()
        with self.assertRaises(ValueError):
            desk.online(tunnel_stub)
        self.assertTrue(tunnel_stub.stopped)
        self.assertEqual(desk.links(),{})
        with socket.socket() as sock:
            sock.settimeout(.5)
            self.assertNotEqual(sock.connect_ex(('127.0.0.1',tunnel_stub.port)),0)


class LocalOnly(unittest.TestCase):
    def test_model_disconnect(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        with patch.dict(os.environ,TABLE_MODEL='offline-demo',TABLE_BASE_URL=f'http://127.0.0.1:{port}/v1'):
            self.assertEqual(director.generate('speak','继续',[],['a']*6),{})
            self.assertTrue(director.last_error())

    def test_cloud_name_rejected(self):
        with patch.dict(os.environ,TABLE_MODEL='example:cloud'):
            self.assertFalse(director.model_name())

    def test_timeout(self):
        with patch.object(director,'_TIMEOUT',.04),patch.dict(os.environ,TABLE_MODEL='offline'),\
             patch.object(director,'_request',side_effect=lambda *_:time.sleep(.12)):
            self.assertEqual(director.generate('speak','继续',[],['a']*6),{})
            self.assertIn('超时',director.last_error())

    def test_public_check_refuses_non_tunnel_host(self):
        client=tunnel.QuickTunnel('not-used')
        with self.assertRaises(ValueError):
            client.check_landing('https://wrong.invalid')
        with self.assertRaises(ValueError):
            client.check_landing('https://abc.trycloudflare.com/wrong')

    def test_tunnel_hostname(self):
        for text in ('https://other.invalid/','http://name.trycloudflare.com','https://name.trycloudflare.com.invalid'):
            self.assertIsNone(tunnel.URL.search(text))
        self.assertTrue(tunnel.URL.search('| https://name.trycloudflare.com |'))


if __name__=='__main__':
    unittest.main()
