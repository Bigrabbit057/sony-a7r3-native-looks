"""No device access: authenticated local API and demo lifecycle checks."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Studio, Server


class AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.studio = Studio(self.tmp.name, demo=True)
        self.server = Server(self.studio)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
        self.tmp.cleanup()

    def request(self, path='/api/state', data=None, headers=None):
        h = {'X-Token': self.server.token, 'Content-Type': 'application/json'}
        h.update(headers or {})
        r = Request(self.server.origin + path, None if data is None else json.dumps(data).encode(), h)
        try:
            with urlopen(r, timeout=5) as response:
                return response.status, response.read()
        except HTTPError as exc:
            return exc.code, exc.read()

    def action(self, action, **payload):
        code, body = self.request('/api/action', dict(action=action, payload=payload))
        self.assertEqual(code, 200, body)
        for _ in range(100):
            if not self.studio.state()['busy']:
                return json.loads(body)
            time.sleep(.01)
        self.fail('Job did not finish')

    def test_auth_host_and_origin(self):
        self.assertEqual(self.request(headers={'X-Token': ''})[0], 403)
        self.assertEqual(self.request(headers={'Host': 'external.example'})[0], 403)
        self.assertEqual(self.request(headers={'Origin': 'http://external.example'})[0], 403)
        self.assertEqual(self.request()[0], 200)

    def test_complete_demo_and_replay_rejected(self):
        self.action('read')
        preview = self.action('preview', operation='install')['preview']
        self.action('execute', token=preview['token'], ack=True, phrase='')
        state = self.studio.state()
        self.assertEqual([r['name'] for r in state['camera']['slots']], ['CC', 'RVP'])
        code, _ = self.request('/api/action', dict(action='execute', payload=dict(token=preview['token'], ack=True)))
        self.assertEqual(code, 400)
        preview = self.action('preview', operation='uninstall')['preview']
        self.action('execute', token=preview['token'], ack=True, phrase='')
        self.assertEqual(self.studio.state()['camera']['installation'], 'stock')

    def test_no_real_adapter_and_no_arbitrary_paths(self):
        actual = Studio(Path(self.tmp.name) / 'real', demo=False)
        with self.assertRaisesRegex(ValueError, '不能安装或卸载'):
            actual.action('preview', {'operation': 'install'})
        with self.assertRaisesRegex(ValueError, '不能安装或卸载'):
            actual.action('execute', {'ack': True})
        self.assertEqual(self.request('/../app.py')[0], 404)
        self.assertEqual(self.request('/api/action', dict(action='shell', payload={}))[0], 400)

    def test_real_read_contract_without_transport(self):
        actual = Studio(Path(self.tmp.name) / 'identity', demo=False)
        class IdentityFixture:
            def read(self):
                return dict(model='ILCE-7RM3', firmware='3.10', region='CX62001_CN2',
                            compatible=False, installation='unverified', slots=[],
                            boot_state='未核对', message='mock identity only')
        actual.device = IdentityFixture()
        actual.action('read', {})
        for _ in range(100):
            if not actual.state()['busy']:
                break
            time.sleep(.01)
        self.assertEqual(actual.state()['camera']['identity']['model'], 'ILCE-7RM3')
        self.assertFalse(actual.state()['camera']['compatible'])

    def test_expiry_ack_and_busy(self):
        self.action('read')
        p = self.action('preview', operation='install')['preview']
        with self.assertRaises(ValueError):
            self.studio.action('execute', dict(token=p['token'], ack=False))
        self.studio._expires = 0
        with self.assertRaises(ValueError):
            self.studio.action('execute', dict(token=p['token'], ack=True))
        self.studio.busy = True
        with self.assertRaises(ValueError):
            self.studio.action('shutdown', {})
        self.studio.busy = False


if __name__ == '__main__':
    unittest.main()
