"""Offline coverage for the opt-in public entry. Never starts a real tunnel."""
import http.client
import json
import socket
import threading
import unittest
from unittest.mock import Mock, patch

import funnel
import share
import transport
import tunnel


ORIGIN = 'https://game-test.trycloudflare.com'
HOST = 'demo.example.ts.net'


def response(status, data):
    reply = Mock(status=status)
    reply.read.return_value = data
    return reply


class Preflight(unittest.TestCase):
    def test_checked_page_then_proof_no_credentials(self):
        with patch('tunnel.http.client.HTTPSConnection') as client:
            pipe = client.return_value
            pipe.getresponse.side_effect = [
                response(200, b'<title>Only Human</title>'),
                response(200, b'{"probe":"one-listener"}')]
            tunnel.round_trip(ORIGIN, 'one-listener')
            client.assert_called_once_with('game-test.trycloudflare.com', 443, timeout=5)
            get, post = pipe.request.call_args_list
            self.assertEqual(get.args, ('GET', '/'))
            self.assertEqual(post.args[:2], ('POST', '/api'))
            self.assertEqual(json.loads(post.args[2]), {'op': 'probe'})
            self.assertEqual(post.args[3]['Origin'], ORIGIN)
            pipe.close.assert_called_once()

    def test_redirect_foreign_page_and_wrong_table_fail(self):
        for replies in ([response(302, b'')], [response(200, b'some other app')],
                        [response(200, b'Only Human'), response(200, b'{"probe":"old"}')]):
            with self.subTest(responses=len(replies)), patch('tunnel.http.client.HTTPSConnection') as client:
                pipe = client.return_value
                pipe.getresponse.side_effect = replies
                with self.assertRaises(tunnel.RouteError):
                    tunnel.round_trip(ORIGIN, 'new')
                self.assertEqual(pipe.request.call_count, len(replies))
                pipe.close.assert_called_once()

    def test_dns_unavailable_is_not_a_success_or_a_hard_failure(self):
        stop = Mock()
        stop.wait.return_value = False
        with patch('tunnel.http.client.HTTPSConnection') as client, patch('tunnel.round_trip') as verify:
            client.return_value.request.side_effect = OSError()
            tunnel.QuickTunnel('unused', stop).check_landing(ORIGIN, 'probe-id')
            verify.assert_called_once_with(ORIGIN, 'probe-id')
            self.assertNotIn('probe-id', str(client.return_value.request.call_args))
            client.return_value.close.assert_called_once()

    def test_network_errors_have_bounded_retries(self):
        stop = Mock()
        stop.wait.return_value = False
        with patch('tunnel.round_trip', side_effect=[OSError(), ValueError(), None]) as verify:
            tunnel.verify_route(ORIGIN, 'id', stop)
            self.assertEqual(verify.call_count, 3)
        with patch('tunnel.round_trip', side_effect=OSError()) as verify:
            with self.assertRaises(tunnel.RouteError):
                tunnel.verify_route(ORIGIN, 'id', stop)
            self.assertEqual(verify.call_count, 3)

    def test_cancel_before_any_connection(self):
        stop = threading.Event()
        stop.set()
        with patch('tunnel.http.client.HTTPSConnection') as client:
            for fn in (lambda: tunnel.wait_dns('sample', stop),
                       lambda: tunnel.verify_route(ORIGIN, 'id', stop)):
                with self.assertRaisesRegex(ValueError, '取消'):
                    fn()
            client.assert_not_called()
        with patch('tunnel.download') as download:
            request = share.Opening('cloudflare')
            request.cancel.set()
            with self.assertRaisesRegex(ValueError, '取消'):
                request.start(Mock())
            download.assert_not_called()


class ConnectionPlan(unittest.TestCase):
    def test_failed_route_is_closed_before_next_offer(self):
        desk = transport.Desk(2, 0)
        self.addCleanup(desk.close)
        routes = []
        case = self

        class FakeRoute:
            status = 'testing'
            label = 'test'

            def __init__(self, *args):
                if routes:
                    case.assertTrue(routes[-1].stopped)
                self.stopped = False
                routes.append(self)

            def connect(self, port):
                self.port = port
                return ORIGIN

            def check_landing(self, origin, proof):
                case.assertEqual(desk.links(), {})
                case.assertIsNone(desk.guest)
                case.assertFalse(desk.public_ready)
                case.assertNotIn(proof, desk.sessions)
                for operation, status in [('probe', 200), ('join', 400)]:
                    conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=3)
                    try:
                        conn.request('POST', '/api', json.dumps({'op': operation, 'invite': proof}),
                                     {'Content-Type': 'application/json', 'Origin': origin,
                                      'Host': 'game-test.trycloudflare.com'})
                        reply = conn.getresponse()
                        case.assertEqual(reply.status, status)
                        payload = json.loads(reply.read())
                        if status == 200:
                            case.assertEqual(payload, {'probe': proof})
                    finally:
                        conn.close()
                if len(routes) == 1:
                    raise tunnel.RouteError('retry')

            def failed(self):
                return False

            def stop(self):
                self.stopped = True
                with socket.socket() as sock:
                    sock.settimeout(1)
                    case.assertNotEqual(sock.connect_ex(('127.0.0.1', self.port)), 0)

        request = share.Opening('cloudflare', 'test')
        with patch('tunnel.QuickTunnel', FakeRoute), patch.object(request.cancel, 'wait', return_value=False):
            request.start(desk)
        self.assertEqual(request.attempt, 2)
        self.assertTrue(desk.public_ready)
        self.assertEqual(set(desk.links()), {'play', 'watch'})
        self.assertFalse(routes[-1].stopped)
        desk.close()
        self.assertTrue(routes[-1].stopped)
        self.assertFalse(desk.public_ready)
        self.assertFalse(desk.links())

    def test_never_auto_switches_provider(self):
        request = share.Opening('cloudflare', 'test')
        desk = Mock()
        desk.online.side_effect = tunnel.RouteError('unavailable')
        with patch.object(request.cancel, 'wait', return_value=False), patch('funnel.Funnel') as backup:
            with self.assertRaisesRegex(ValueError, '三次'):
                request.start(desk)
            self.assertEqual(desk.online.call_count, 3)
            backup.assert_not_called()
        with patch('tunnel.download') as download:
            with self.assertRaisesRegex(ValueError, '未安装'):
                share.Opening('tailscale').start(desk)
            download.assert_not_called()

    def test_cancel_after_attempt_stops_retry(self):
        request = share.Opening('cloudflare', 'test')
        desk = Mock()
        def aborted(route):
            request.cancel.set()
            raise tunnel.RouteError('cancelled')
        desk.online.side_effect = aborted
        with self.assertRaisesRegex(ValueError, '取消'):
            request.start(desk)
        self.assertEqual(desk.online.call_count, 1)


class ExistingFunnel(unittest.TestCase):
    def setUp(self):
        self.status = {'BackendState': 'Running', 'CertDomains': [HOST], 'Self': {
            'DNSName': HOST + '.', 'Online': True,
            'Capabilities': ['https://tailscale.com/cap/funnel-ports?ports=443,8443,10000']}}
        self.settings = {'TCP': {'443': {'HTTPS': True}}, 'AllowFunnel': {HOST+':443': True}}

    def test_only_unused_secondary_ports(self):
        self.assertEqual(funnel.select(self.status, self.settings), (HOST, 8443))
        self.settings['Foreground'] = {'one': {'Web': {HOST+':8443': {}}}}
        self.assertEqual(funnel.select(self.status, self.settings), (HOST, 10000))
        self.settings['Services'] = {'two': {'TCP': {'10000': {}}}}
        with self.assertRaisesRegex(ValueError, '备用端口'):
            funnel.select(self.status, self.settings)

    def test_no_activation_or_fallback_to_443(self):
        with self.assertRaisesRegex(ValueError, '启用'):
            funnel.select(self.status, {})
        self.status['Self']['Capabilities'] = ['https://tailscale.com/cap/funnel-ports?ports=443']
        with self.assertRaisesRegex(ValueError, '备用端口'):
            funnel.select(self.status, self.settings)
        self.status['Self']['Online'] = False
        with self.assertRaises(ValueError):
            funnel.select(self.status, self.settings)

    def test_must_match_foreground_proxy_target(self):
        address = HOST + ':8443'
        target = 'http://127.0.0.1:9876'
        entry = {'TCP': {'8443': {'HTTPS': True}}, 'AllowFunnel': {address: True},
                 'Web': {address: {'Handlers': {'/': {'Proxy': target}}}}}
        self.assertFalse(funnel.owns_session(entry, HOST, 8443, target))
        live = {'Foreground': {'session': entry}}
        self.assertFalse(funnel.owns_session(live, HOST, 8443, target + '1'))
        self.assertTrue(funnel.owns_session(live, HOST, 8443, target))


if __name__ == '__main__':
    unittest.main()
