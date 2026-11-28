"""Offline UI-to-adapter acceptance wiring; no transport is invoked."""
import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from app import Studio, Server
from installer_device import Device


class Fixture:
    def __init__(self):
        self.status = 'factory'
        self.compatible = True
        self.calls = []
        self.receipt = False
        self.outcome = dict(ok=True, status='installed-readback-verified', cold_boot_verified=False)
        self.wait = None

    def read(self):
        self.calls.append('read')
        return dict(model='ILCE-7RM3', firmware='3.10', region='CX62001_CN2',
                    installation=self.status, compatible=self.compatible,
                    message='mock read', slots=[])

    def preview(self, operation):
        self.calls.append('preview-' + operation)
        if operation == 'uninstall' and not self.receipt:
            raise RuntimeError('缺少本机成功安装记录')
        return dict(title='mock ' + operation, changes=['fixed action'], warnings=[], confirm_phrase='')

    def install(self):
        self.calls.append('install')
        if self.wait:
            self.wait.wait(5)
        if self.outcome['ok']:
            self.status, self.receipt = 'installed', True
        return copy.deepcopy(self.outcome)

    def uninstall(self):
        self.calls.append('uninstall')
        self.status = 'factory'
        return dict(ok=True, status='uninstalled-readback-verified')


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fixture = Fixture()
        with patch('installer_device.Device', return_value=self.fixture):
            self.app = Studio(self.tmp.name, acceptance=True)

    def tearDown(self):
        if self.fixture.wait:
            self.fixture.wait.set()
        self.wait()
        self.tmp.cleanup()

    def wait(self):
        for _ in range(500):
            if not self.app.state()['busy']:
                return
            time.sleep(.01)
        self.fail('Mock operation remained busy')

    def read(self):
        self.app.action('read', {})
        self.wait()

    def execute(self, operation):
        p = self.app.action('preview', dict(operation=operation))['preview']
        self.app.action('execute', dict(token=p['token'], ack=True, phrase=''))
        self.wait()
        return p

    def test_no_implicit_read_and_flag_visible(self):
        self.assertEqual(self.fixture.calls, [])
        self.assertTrue(self.app.state()['acceptance'])
        self.assertTrue(self.app.state()['write_enabled'])

    def test_authenticated_http_preview_and_execute_reach_fixed_adapter(self):
        server = Server(self.app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def send(action, payload=None, token=None):
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            try:
                connection.request('POST', '/api/action',
                    json.dumps(dict(action=action, payload=payload or {})),
                    {'Content-Type': 'application/json', 'X-Token': server.token if token is None else token})
                reply = connection.getresponse()
                return reply.status, json.loads(reply.read())
            finally:
                connection.close()
        try:
            self.assertEqual(send('read', token='bad')[0], 403)
            self.assertEqual(self.fixture.calls, [])
            self.assertEqual(send('read')[0], 200)
            self.wait()
            code, data = send('preview', dict(operation='install'))
            self.assertEqual(code, 200)
            preview = data['preview']
            self.assertEqual(send('execute', dict(token=preview['token'], ack=False))[0], 400)
            self.assertEqual(send('execute', dict(token=preview['token'], ack=True))[0], 200)
            self.wait()
            self.assertEqual(self.fixture.calls, ['read', 'preview-install', 'install'])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)

    def test_complete_install_read_uninstall(self):
        self.read()
        p = self.execute('install')
        self.assertEqual(self.fixture.calls, ['read', 'preview-install', 'install'])
        self.assertIsNone(self.app.state()['camera'])  # no hidden USB read after writing
        self.assertIn('冷启动与实拍仍需单独验收', self.app.state()['result']['message'])
        with self.assertRaises(ValueError):
            self.app.action('execute', dict(token=p['token'], ack=True))
        self.read()
        self.execute('uninstall')
        self.assertEqual(self.fixture.calls[-3:], ['read', 'preview-uninstall', 'uninstall'])

    def test_research_unknown_and_wrong_operation_rejected(self):
        for status in ('research-existing', 'unsupported'):
            self.fixture.status, self.fixture.compatible = status, False
            self.read()
            for op in ('install', 'uninstall'):
                with self.assertRaises(ValueError):
                    self.app.action('preview', dict(operation=op))
        self.fixture.status, self.fixture.compatible = 'installed', True
        self.read()
        with self.assertRaises(ValueError):
            self.app.action('preview', dict(operation='install'))
        self.assertNotIn('install', self.fixture.calls)

    def test_installed_without_receipt_cannot_preview_uninstall(self):
        self.fixture.status = 'installed'
        self.read()
        with self.assertRaisesRegex(ValueError, '成功安装记录'):
            self.app.action('preview', dict(operation='uninstall'))
        self.assertIsNone(self.app.preview)
        self.assertNotIn('uninstall', self.fixture.calls)

    def test_ack_expiry_and_concurrent_calls(self):
        self.read()
        p = self.app.action('preview', dict(operation='install'))['preview']
        with self.assertRaises(ValueError):
            self.app.action('execute', dict(token=p['token'], ack=False))
        self.app._expires = 0
        with self.assertRaises(ValueError):
            self.app.action('execute', dict(token=p['token'], ack=True))
        p = self.app.action('preview', dict(operation='install'))['preview']
        self.fixture.wait = threading.Event()
        self.app.action('execute', dict(token=p['token'], ack=True))
        for action in ('read', 'shutdown', 'preview', 'execute'):
            with self.assertRaisesRegex(ValueError, '进行中'):
                self.app.action(action, {})
        self.fixture.wait.set()
        self.wait()

    def test_uncertain_and_restored_failures_do_not_auto_retry_or_read(self):
        for recovery in (True, False):
            self.fixture.outcome = dict(ok=False, needs_recovery=recovery, error='fixture failure')
            self.read()
            self.execute('install')
            state = self.app.state()
            self.assertFalse(state['result']['ok'])
            self.assertTrue(state['error'])
            self.assertIsNone(state['camera'])
            self.assertEqual(self.fixture.calls[-1], 'install')

    def test_execute_live_preimage_rejection_does_not_retry(self):
        self.read()
        with patch.object(self.fixture, 'install', side_effect=RuntimeError('相机状态已改变')) as install:
            self.execute('install')
            self.assertEqual(install.call_count, 1)
            self.assertIn('状态已改变', self.app.state()['error'])
            self.assertIsNone(self.app.state()['camera'])

    def test_inspect_stays_read_only_and_modes_are_exclusive(self):
        with patch('installer_device.Device', return_value=self.fixture):
            inspect = Studio(Path(self.tmp.name) / 'inspect', inspect=True)
        self.assertFalse(inspect.state()['write_enabled'])
        for action in ('preview', 'execute'):
            with self.assertRaises(ValueError):
                inspect.action(action, {})
        with self.assertRaises(ValueError):
            Studio(self.tmp.name, inspect=True, acceptance=True)

    def test_real_device_requires_successful_same_body_receipt(self):
        device = Device(self.tmp.name)
        folder = Path(self.tmp.name) / 'backups' / 'fixture'
        folder.mkdir(parents=True)
        backup = folder / 'installation-original.json'
        backup.write_text('{}')
        journal = folder / 'journal.jsonl'
        journal.write_text(json.dumps(dict(event='installation_complete', details=dict(ok=False))))
        with patch('private_backup.load') as load:
            with self.assertRaisesRegex(RuntimeError, '成功安装'):
                device._find_backup('body')
            load.assert_not_called()
        journal.write_text(json.dumps(dict(event='installation_complete', details=dict(ok=True))))
        with patch('private_backup.load', side_effect=ValueError('different body')):
            with self.assertRaisesRegex(RuntimeError, '成功安装'):
                device._find_backup('body')
        with patch('private_backup.load') as load:
            self.assertEqual(device._find_backup('body'), backup)
            load.assert_called_once_with(backup, 'body')


if __name__ == '__main__':
    unittest.main()
