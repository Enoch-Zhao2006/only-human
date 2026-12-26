"""Protocol and scoring tests. No network, model calls or wall-clock delays."""
import json
import unittest
from unittest.mock import patch
import game


class TableTests(unittest.TestCase):
    def setUp(self):
        self.t = 1000.0
        for stub in (patch.object(game, 'ROOMS', {}),
                     patch.object(game, 'now', lambda: self.t),
                     patch.object(game.director, 'model_name', return_value=''),
                     patch.object(game.director, 'generate', side_effect=AssertionError('unexpected model'))):
            stub.start()
            self.addCleanup(stub.stop)

    def create(self, mode=2):
        host = game.action({'op': 'create', 'mode': mode})
        self.code = host['code']
        self.assertEqual(len(self.code), 6)
        return host

    def join(self, watch=False):
        return game.action({'op': 'join', 'code': self.code.lower(), 'watch': watch})

    def send(self, player, op='state', **payload):
        # Only send fields a browser knows. A response is a snapshot, never
        # an alias of the live room, even when the test bypasses HTTP.
        body = dict(op=op, code=self.code, token=player['token'], serial=player['serial'])
        body.update(payload)
        return json.loads(json.dumps(game.action(body)))

    def hidden(self, view, *other_players):
        self.assertIsNone(view['result'])
        for key in ('players', 'human', 'humans', 'bots', 'votes', 'answers',
                    'via', 'stars', 'guess', 'favorite', 'styles', 'bot_values'):
            self.assertNotIn(key, view)
        for other in other_players:
            self.assertNotIn(other['token'], json.dumps(view))

    def test_two_humans_and_audience(self):
        a = self.create()
        b = self.join()
        fan = self.join(True)
        a = self.send(a, 'start')
        b, fan = self.send(b), self.send(fan)
        self.assertNotEqual(a['me'], b['me'])
        self.assertIsNone(fan['me'])
        self.assertEqual((fan['n'], fan['observers']), (2, 1))
        self.hidden(a, b, fan)
        self.hidden(b, a, fan)
        self.hidden(fan, a, b)
        with self.assertRaises(ValueError):
            self.send(fan, 'submit', text='观众发言')
        for i in (1, 2):
            self.assertEqual(a['stage'], 'speak')
            text = f'闹钟响了{i}次'
            a = self.send(a, 'submit', text=text)
            self.assertTrue(a['sent'])
            self.assertTrue(self.send(a)['sent'])
            self.assertEqual(self.send(a)['me'], a['me'])
            self.assertNotIn(text, json.dumps(self.send(b), ensure_ascii=False))
            self.assertNotIn(text, json.dumps(self.send(fan), ensure_ascii=False))
            with self.assertRaises(ValueError):
                self.send(a, 'submit', text='重发')
            b = self.send(b, 'submit', text='再睡十分钟')
            with self.assertRaises(ValueError):
                self.send(a, 'submit', text='过期')
            a, fan = self.send(a), self.send(fan)
            for view in (a, b, fan):
                self.hidden(view)
                self.assertEqual(len(view['history']), i)
                rnd = view['history'][-1]
                self.assertEqual(sorted(rnd['order']), list(range(6)))
                self.assertEqual(rnd['lines'][a['me']], text)
                self.assertEqual(rnd['lines'][b['me']], '再睡十分钟')
                self.assertTrue(all(rnd['lines']))
        self.assertEqual(fan['stage'], 'vote')
        with self.assertRaises(ValueError):
            self.send(a, 'submit', target=a['me'])
        self.send(a, 'submit', target=b['me'], why='太能睡了')
        self.send(b, 'submit', target=a['me'])
        fan = self.send(fan)
        self.hidden(fan, a, b)
        self.assertNotIn('太能睡了', json.dumps(fan, ensure_ascii=False))
        self.assertEqual(fan['stage'], 'vote')
        fan = self.send(fan, 'submit', target=a['me'], star=b['me'])
        self.assertEqual(fan['stage'], 'end')
        self.assertEqual((fan['guess'], fan['favorite']), (a['me'], b['me']))
        r = fan['result']
        self.assertEqual(r, self.send(a)['result'])
        self.assertEqual(r['humans'], sorted([a['me'], b['me']]))
        self.assertEqual(r['votes'][a['me']], [b['me'], '太能睡了'])
        self.assertEqual(r['via'].count('真人'), 2)
        self.assertEqual(r['via'].count('规则模拟'), 4)
        self.assertEqual(sum(r['counts']), 6)
        for key, seat in [('stars', b['me']), ('predict', a['me'])]:
            self.assertEqual(sum(r[key]), 1)
            self.assertEqual(r[key][seat], 1)
        self.assertIn(r['out'], r['ties'])
        self.assertEqual(r['counts'][r['out']], max(r['counts']))
        with self.assertRaises(ValueError):
            self.send(fan, 'back')
        a = self.send(self.send(a), 'back')
        self.assertEqual(a['stage'], 'lobby')
        for p in (a, b, fan):
            clean = self.send(p)
            self.hidden(clean)
            self.assertIsNone(clean['me'])
            self.assertFalse(clean['sent'])
            self.assertEqual(clean['history'], [])
        again = self.send(a, 'start')
        self.assertEqual(again['game'], 2)
        self.assertEqual(again['stage'], 'speak')

    def test_solo_draw_uses_only_table_votes(self):
        a = self.send(self.create(1), 'start')
        for phrase in ('先吃再说', '一碗面'):
            a = self.send(a, 'submit', text=phrase)
        self.assertEqual(a['stage'], 'vote')
        with patch.object(game.cast, 'vote', lambda h, s, p: ((s+1) % 6, '猜的')):
            a = self.send(a, 'submit', target=(a['me'] + 1) % 6)
        self.assertEqual(a['result']['counts'], [1] * 6)
        self.assertEqual(a['result']['ties'], list(range(6)))
        self.assertIn(a['result']['out'], range(6))

    def test_lobby_permissions_and_limits(self):
        a = self.create()
        with self.assertRaises(ValueError):
            self.send(a, 'start')
        b = self.join()
        with self.assertRaises(ValueError):
            self.join()
        with self.assertRaises(ValueError):
            self.send(b, 'start')
        with self.assertRaises(ValueError):
            self.send(a, token='not-a-member')
        a = self.send(a, 'start')
        with self.assertRaises(ValueError):
            self.join()
        with self.assertRaises(ValueError):
            self.send(b, 'leave')
        for bad in ('', ' \t ', '啊'*61):
            with self.assertRaises(ValueError):
                self.send(a, 'submit', text=bad)
        self.assertTrue(self.join(True)['watch'])
        self.send(a, 'leave')
        with self.assertRaises(ValueError):
            self.send(b)

    def test_deadlines_and_expiry(self):
        a = self.create()
        b = self.join()
        self.t += 26
        with self.assertRaises(ValueError):
            self.send(a, 'start')  # second player offline
        self.t += 100
        self.assertEqual(self.send(a)['n'], 1)
        with self.assertRaises(ValueError):
            self.send(b)
        self.join()
        a = self.send(a, 'start')
        self.t += game.SPEAK + 1
        a = self.send(a)
        self.assertEqual(a['history'][0]['lines'][a['me']], '（本轮沉默）')
        self.t += game.SPEAK + 1
        self.assertEqual(self.send(a)['stage'], 'vote')
        self.t += game.VOTE + 1
        r = self.send(a)['result']
        self.assertEqual(sum(r['counts']), 4)
        self.assertEqual(r['votes'][a['me']][0], None)
        self.t += 3*3600 + 1
        with self.assertRaises(ValueError):
            self.send(a)

    def test_disconnected_observer_does_not_block(self):
        a = self.send(self.create(1), 'start')
        for phrase in ('不去', '再见'):
            a = self.send(a, 'submit', text=phrase)
        self.join(True)
        a = self.send(a, 'submit', target=(a['me'] + 1) % 6)
        self.assertEqual(a['stage'], 'vote')
        self.t += 16
        self.assertEqual(self.send(a)['stage'], 'end')


if __name__ == '__main__':
    unittest.main()
