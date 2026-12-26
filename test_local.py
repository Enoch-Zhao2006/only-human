"""Offline tests for the optional model picker and three-phase integration."""
import json
import os
import time
import unittest
from unittest.mock import patch
import threading
from http.server import ThreadingHTTPServer
import choose_model
import game
from test_director import Fake

class Local(Fake):
    def do_GET(self):
        assert self.path == '/v1/models'
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({'data':[{'id':x} for x in ['local-test','example-embed','example:cloud']]}).encode())

class LiveProtocol(unittest.TestCase):
    def test_model_picker_and_whole_round(self):
        server = ThreadingHTTPServer(('127.0.0.1',0), Local)
        server.status=200
        server.calls=[]
        threading.Thread(target=server.serve_forever,args=(.02,),daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch.dict(os.environ,{}),patch.object(choose_model,'SERVICES',[(server.server_port,'Mock')]),patch('builtins.input',return_value='1'),patch('builtins.print'),patch.object(game,'ROOMS',{}):
            self.assertEqual(choose_model.models(server.server_port),['local-test'])
            self.assertTrue(choose_model.choose())
            session=game.action({'op':'create','mode':1})
            def op(name,**kwargs):
                nonlocal session
                data={k:session[k] for k in ['code','token','serial']}
                session=game.action(dict(data,op=name,**kwargs))
            def settle():
                for _ in range(150):
                    op('state')
                    if not session['busy']:return
                    time.sleep(.02)
                self.fail("fake model never settled")
            server.reply=json.dumps({i:'第一轮'+str(i) for i in range(1,7)})
            op('start')
            settle()
            server.reply='broken response'
            op('submit',text='真人发言一')
            settle()
            self.assertEqual(session['used'],5)
            self.assertEqual(session['history'][0]['lines'][session['me']],'真人发言一')
            server.reply=json.dumps({i:{'target':i%6+1,'reason':'测试短评'} for i in range(1,7)})
            op('submit',text='真人发言二')
            settle()
            op('submit',target=(session['me']+1)%6)
            self.assertEqual(session['used'],10)
            self.assertEqual(session['total'],15)
            self.assertEqual(session['result']['via'].count('本地模型'),5)
            self.assertEqual(session['stage'],'end')
            self.assertEqual(len(server.calls),3)
            self.assertNotIn(session['token'],str(server.calls))
            for _,data in server.calls:
                self.assertEqual(set(json.loads(data['messages'][1]['content'])),{'语气','记录','本轮问题'})

if __name__=='__main__':
    unittest.main()
