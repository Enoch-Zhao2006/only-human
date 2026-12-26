"""Offline tests. Run python -m unittest test_director from the game folder."""
import http.server
import json
import os
import threading
import unittest
from unittest.mock import patch

import director


class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        self.server.calls.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        self.send_response(self.server.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Location", "/must-not-visit")
        self.end_headers()
        self.wfile.write(json.dumps({"choices": [{"message": {"content": self.server.reply}}]}).encode())


class DirectorTests(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        self.server.status = 200
        self.server.calls = []
        self.server.reply = "{}"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        base = "http://127.0.0.1:%s/v1/" % self.server.server_port
        env = patch.dict(os.environ, TABLE_MODEL="fake", TABLE_BASE_URL=base,
                         HTTP_PROXY="http://127.0.0.1:1", TABLE_API_KEY="dummy-secret")
        env.start()
        self.addCleanup(env.stop)
        self.history = [{"prompt": "早八怎么办", "lines": ["睡"] * 6, "host": "do-not-send"}]

    def ask(self, kind):
        return director.generate(kind, "继续", self.history, ["随和"] * 6)

    def test_batch_speech(self):
        self.server.reply = json.dumps({"1": " 睡\n啊 ", "2": 12, "3": "睡 啊",
                                        "5": "嗯" * 62, "6": "哈哈", "7": "出界"})
        self.assertEqual(self.ask("speak"), {0: "睡 啊", 4: "嗯" * 60, 5: "哈哈"})
        self.assertEqual(len(self.server.calls), 1)
        path, request = self.server.calls[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertNotIn("dummy-secret", str(request))
        self.assertNotIn("do-not-send", str(request))
        data = json.loads(request["messages"][1]["content"])
        self.assertEqual(data["记录"][0]["发言"], dict.fromkeys("123456", "睡"))

    def test_vote(self):
        self.server.reply = chr(96) * 3 + "json\n" + json.dumps({
            "1": {"target": 1, "reason": "自己"},
            "2": {"target": True, "reason": "不行"},
            "3": {"target": 9, "reason": "不行"},
            "4": {"target": "6", "reason": "睡得香"},
            "5": {"target": 4, "reason": ""},
            "6": {"target": 1, "reason": "他太累了"},
        }) + "\n" + chr(96) * 3
        self.assertEqual(self.ask("vote"), {3: (5, "睡得香"), 5: (0, "他太累了")})
        self.assertEqual(len(self.server.calls), 1)

    def test_loopback_only(self):
        for base in ("http://example.com/v1", "http://127.0.0.1@example.com/v1",
                     "http://user@localhost/v1", "file:///tmp"):
            with patch.dict(os.environ, TABLE_BASE_URL=base):
                self.assertEqual(director.model_name(), "")
        with patch.dict(os.environ, TABLE_MODEL=""):
            self.assertEqual(self.ask("vote"), {})
        self.assertEqual(len(self.server.calls), 0)

    def test_bad_reply(self):
        self.server.reply = "bad json"
        self.assertEqual(self.ask("speak"), {})
        self.server.status = 307
        self.assertEqual(self.ask("speak"), {})
        self.assertEqual(len(self.server.calls), 2)


if __name__ == "__main__":
    unittest.main()
