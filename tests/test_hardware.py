"""Mocks only: these tests never enumerate/open USB or execute camera commands."""
import contextlib
import importlib
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parents[1]))
import hardware as h


class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.raw = dict(model='ILCE-7RM3', firmware='3.10', region='CX62001_CN2', serial='12345678')
        self.lock = patch.object(h, 'usb_lock', side_effect=contextlib.nullcontext)
        self.driver = patch.object(h, '_driver_check')
        self.lock.start()
        self.driver.start()
        self.addCleanup(self.lock.stop)
        self.addCleanup(self.driver.stop)

    def test_construct_and_import_do_not_access_usb(self):
        with patch.object(h, '_read_transport') as transport:
            h.Device()
            transport.assert_not_called()

    def test_identity_success_is_not_install_verification(self):
        with patch.object(h, '_read_transport', side_effect=lambda callback: callback(self.raw)):
            dev = h.Device()
            result = dev.read()
        self.assertFalse(result['compatible'])
        self.assertEqual(result['installation'], 'unverified')
        self.assertEqual(result['slots'], [])
        self.assertEqual(result['boot_state'], '未核对')
        self.assertEqual(len(dev._fingerprint), 64)
        self.assertNotIn('serial', result)
        self.assertNotIn('fingerprint', result)
        self.assertNotIn(self.raw['serial'], str(result))

    def test_unknown_identity_rejected(self):
        for key, val in (('model', 'ILCE-7RM3A'), ('firmware', '3.01'), ('region', 'CX62001_CE3'), ('serial', '')):
            with self.subTest(key=key):
                raw = dict(self.raw, **{key: val})
                with patch.object(h, '_read_transport', side_effect=lambda cb: cb(raw)):
                    dev = h.Device()
                    with self.assertRaises(h.HardwareError): dev.read()
                    self.assertIsNone(dev._fingerprint)

    def test_disconnect_no_callback_and_exit_failure_not_success(self):
        def stop_failed(callback):
            callback(self.raw)
            raise RuntimeError('stop failed')
        for action in (lambda cb: None, stop_failed):
            with patch.object(h, '_read_transport', side_effect=action):
                dev = h.Device()
                with self.assertRaises(h.HardwareError): dev.read()
                self.assertIsNone(dev._fingerprint)

    def test_callback_duplicate_is_rejected(self):
        def twice(cb):
            cb(self.raw)
            cb(self.raw)
        with patch.object(h, '_read_transport', side_effect=twice):
            with self.assertRaises(h.HardwareError): h.Device().read()

    def test_transport_exception_not_exposed_to_frontend(self):
        with patch.object(h, '_read_transport', side_effect=RuntimeError('serial=12345678')):
            with self.assertRaises(h.HardwareError) as caught: h.Device().read()
        self.assertNotIn('12345678', str(caught.exception))


class SessionCleanupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Importing this module only defines transport classes. No driver context
        # or USB enumeration happens until read_identity is explicitly called.
        cls.session = importlib.import_module('transport_vendor.read_session')

    def test_transport_import_does_not_enumerate(self):
        import usb.core
        with patch.object(usb.core, 'find') as find:
            importlib.reload(self.session)
            h.Device()
            find.assert_not_called()

    def test_service_stop_after_success_read_error_and_callback_rejection(self):
        s = self.session
        for failure in ('none', 'read', 'callback', 'auth'):
            with self.subTest(failure=failure):
                auth = Mock()
                if failure == 'auth': auth.authenticate.side_effect = RuntimeError('auth')
                props = Mock()
                props.getProp.side_effect = RuntimeError('read') if failure == 'read' else lambda key: key
                callback = Mock(side_effect=RuntimeError('reject') if failure == 'callback' else None)
                device = Mock(driver=object())
                with patch.object(s, 'GenericUsbDriver', object), \
                     patch.object(s, 'SonySenserAuthDevice', return_value=auth), \
                     patch.object(s, 'SonySenserCamera'), \
                     patch.object(s, 'SenserPlatformBackend') as backend, \
                     patch.object(s, 'PropertyInterface', return_value=props):
                    if failure == 'none':
                        s._read_service(device, callback)
                        callback.assert_called_once()
                        self.assertEqual(set(callback.call_args.args[0]), {'model', 'firmware', 'region', 'serial'})
                    else:
                        with self.assertRaises(RuntimeError): s._read_service(device, callback)
                    auth.stop.assert_called_once()
                    backend.return_value.interactiveShell.assert_not_called()
                    backend.return_value.writeBackup.assert_not_called()
                    backend.return_value.writeFile.assert_not_called()

    def test_no_camera_and_multiple_cameras_never_authenticate(self):
        s = self.session
        with patch.object(s, 'SonySenserAuthDevice') as auth:
            with patch.object(s, '_devices', return_value=[]):
                s.read_identity(Mock())
            with patch.object(s, '_devices', return_value=[object(), object()]):
                with self.assertRaises(RuntimeError): s.read_identity(Mock())
            auth.assert_not_called()

    def test_mode_switch_timeout_attempts_stop(self):
        s = self.session
        class Msc:
            driver = object()
        auth = Mock()
        with patch.object(s, 'SonyMscExtCmdDevice', Msc), \
             patch.object(s, 'GenericUsbDriver', object), \
             patch.object(s, '_devices', side_effect=[[Msc()]] + [[]] * 10), \
             patch.object(s, 'SonySenserAuthDevice', return_value=auth), \
             patch.object(s.time, 'sleep') as sleep:
            with self.assertRaises(RuntimeError): s.read_identity(Mock())
            self.assertEqual(sleep.call_count, 10)
            auth.stop.assert_called_once()


if __name__ == '__main__':
    unittest.main()
