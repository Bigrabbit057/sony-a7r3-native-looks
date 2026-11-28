"""Pure mocked transport tests. Never enumerate or open camera USB."""
import contextlib
import importlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import camera_io as c
from support import packet


class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.camera=Mock();self.backend=Mock()
        self.t=c.Terminal(self.camera,self.backend,Path(self.tmp.name))

    def test_constructor_does_not_contact_device(self):
        self.assertEqual(self.camera.mock_calls,[])
        self.assertEqual(self.backend.mock_calls,[])

    def test_unknown_file_preimage_stops_replace_and_delete(self):
        for op in ('replace','delete'):
            with patch.object(self.t,'read',return_value=b'unknown'),patch.object(self.t,'put') as put:
                with self.assertRaises(RuntimeError):
                    if op=='replace':self.t.replace('/setting/cs',b'known',b'new')
                    else:self.t.delete('/setting/cs',b'known')
                put.assert_not_called()
        self.camera.deleteFile.assert_not_called()
        self.backend.writeFile.assert_not_called()

    def test_invalid_paths_rejected_before_transport(self):
        for value in ('/setting/../usr/a','/setting/a;reboot','/setting/a\n','relative','/etc/passwd'):
            with self.subTest(value=value),self.assertRaises(RuntimeError):self.t.put(value,b'x')
        self.assertEqual(self.camera.mock_calls,[])

    def test_invalid_command_never_sent(self):
        for command in ('echo ok\nreboot','echo ok\0','a'*850,'非ASCII'):
            with self.assertRaises(RuntimeError):self.t.command('test',command)
        self.camera.dev.writeTerminal.assert_not_called()

    def test_enable_response_failure_still_disables_in_finally(self):
        def enable(value):
            if value:raise RuntimeError('response lost after enable')
        self.camera.setTerminalEnable.side_effect=enable
        with patch.object(self.t,'receive',return_value=b''),self.assertRaises(RuntimeError):
            try:self.t.open()
            finally:self.t.close()
        self.assertEqual([call.args[0] for call in self.camera.setTerminalEnable.call_args_list],[False,True,False])
        self.assertFalse(self.t.enabled)

    def test_unknown_shell_is_closed(self):
        with patch.object(self.t,'receive',side_effect=[b'',b'unknown shell']),self.assertRaises(RuntimeError):
            try:self.t.open()
            finally:self.t.close()
        self.assertFalse(self.t.enabled)
        self.assertEqual(self.camera.setTerminalEnable.call_args.args,(False,))

    def test_upload_readback_failure_is_not_success(self):
        with patch.object(self.t,'exists',return_value=False),patch.object(self.t,'read',return_value=b'wrong'):
            with self.assertRaises(RuntimeError):self.t.put('/tmp_bt/test.bin',b'expected')
        self.backend.writeFile.assert_called_once()


class InstallerSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=importlib.import_module('transport_vendor.read_session')

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.props=Mock()
        vals={'modelName':'ILCE-7RM3','firmwareVersion':'3.10','backupRegion':'CX62001_CN2','serialNumber':'mock-body'}
        self.props.getProp.side_effect=lambda k:vals[k]
        self.vals=vals

    def invoke(self, callback, transport=None, terminal=None):
        camera,backend=Mock(),Mock()
        transport=transport or (lambda cb:cb(camera,backend,self.props))
        with patch.object(c,'usb_lock',side_effect=contextlib.nullcontext),patch.object(c,'_driver_check'),patch.object(self.s,'run_session',side_effect=transport),patch.object(c,'Terminal',return_value=terminal or Mock()) as factory:
            result=c.Session(self.tmp.name).run('test',callback)
            return result,factory

    def test_import_and_construct_never_enumerate(self):
        with patch.object(self.s,'_devices') as devices,patch.object(c,'_driver_check') as driver:
            importlib.reload(c);c.Session(self.tmp.name)
            devices.assert_not_called();driver.assert_not_called()

    def test_callback_exception_closes_terminal_and_is_recorded(self):
        terminal=Mock()
        with self.assertRaisesRegex(RuntimeError,'callback'):
            self.invoke(Mock(side_effect=RuntimeError('callback')),terminal=terminal)
        terminal.close.assert_called_once()
        log=next(Path(self.tmp.name).rglob('journal.jsonl')).read_text(encoding='utf8')
        self.assertIn('session_failed',log)

    def test_unknown_identity_never_opens_terminal(self):
        self.vals['firmwareVersion']='unknown'
        terminal=Mock();callback=Mock()
        with self.assertRaisesRegex(RuntimeError,'Only ILCE'):
            self.invoke(callback,terminal=terminal)
        terminal.open.assert_not_called();callback.assert_not_called()

    def test_duplicate_callback_and_no_callback_are_failures(self):
        def twice(cb):
            cb(Mock(),Mock(),self.props)
            cb(Mock(),Mock(),self.props)
        for transport in (twice,lambda cb:None):
            with self.subTest(transport=transport),self.assertRaises(RuntimeError):self.invoke(Mock(),transport)

    def test_hardware_rejection_and_close_failure_never_return_success(self):
        for field in ('hardware','close'):
            terminal=Mock();getattr(terminal,field).side_effect=RuntimeError(field)
            with self.subTest(field=field),self.assertRaisesRegex(RuntimeError,field):self.invoke(Mock(),terminal=terminal)
            terminal.close.assert_called_once()

    def test_primary_failure_survives_terminal_close_failure(self):
        terminal=Mock();terminal.close.side_effect=RuntimeError('close USB lost')
        primary=ValueError('primary capture short read')
        with self.assertRaises(ValueError) as caught:
            self.invoke(Mock(side_effect=primary),terminal=terminal)
        self.assertIs(caught.exception,primary)
        self.assertIn('Terminal disable NOT confirmed',str(getattr(primary,'__notes__',[])))
        log=next(Path(self.tmp.name).rglob('journal.jsonl')).read_text(encoding='utf8')
        rows=[json.loads(line) for line in log.splitlines()]
        self.assertIn('terminal_close_failed',[row['event'] for row in rows])
        self.assertNotIn('terminal_closed',[row['event'] for row in rows])
        self.assertNotIn('service_exit_requested',[row['event'] for row in rows])
        self.assertIn('primary capture short read',log)

    def test_context_service_exit_on_auth_backend_or_callback_failure(self):
        s=self.s
        for failure in ('auth','backend','callback',None):
            auth,backend,callback=Mock(),Mock(),Mock(return_value='result')
            if failure=='auth':auth.authenticate.side_effect=RuntimeError('auth')
            if failure=='backend':backend.start.side_effect=RuntimeError('backend')
            if failure=='callback':callback.side_effect=RuntimeError('callback')
            with self.subTest(failure=failure),patch.object(s,'GenericUsbDriver',object),patch.object(s,'SonySenserAuthDevice',return_value=auth),patch.object(s,'SonySenserCamera'),patch.object(s,'SenserPlatformBackend',return_value=backend),patch.object(s,'PropertyInterface',return_value=self.props):
                if failure:
                    with self.assertRaises(RuntimeError):s._context_service(SimpleNamespace(driver=object()),callback)
                else:self.assertEqual(s._context_service(SimpleNamespace(driver=object()),callback),'result')
                auth.stop.assert_called_once()
                backend.interactiveShell.assert_not_called()

    def test_context_primary_error_survives_service_stop_failure(self):
        s=self.s;auth=Mock();auth.stop.side_effect=RuntimeError('stop USB lost')
        primary=ValueError('original callback failure')
        with patch.object(s,'GenericUsbDriver',object),patch.object(s,'SonySenserAuthDevice',return_value=auth),patch.object(s,'SonySenserCamera'),patch.object(s,'SenserPlatformBackend'),patch.object(s,'PropertyInterface',return_value=self.props):
            with self.assertRaises(ValueError) as caught:s._context_service(SimpleNamespace(driver=object()),Mock(side_effect=primary))
        self.assertIs(caught.exception,primary)
        self.assertIn('Service exit NOT confirmed',str(getattr(primary,'__notes__',[])))


class PacketTests(unittest.TestCase):
    PATH='/tmp_bt/csboot-full-'+'a'*32+'/chunk.bin'
    def camera(self,sequence=65535,header=None):
        body=b'x'*514
        raw=header or packet.HEADER.pack(514,0xff01,sequence,3,0,0,1)
        driver=Mock();driver.getId.return_value=(0x054c,0x0336)
        driver.read.side_effect=[raw,body]
        return SimpleNamespace(dev=SimpleNamespace(driver=driver,_sequence=sequence)),body
    def test_sequence_wrap_and_no_speculative_read(self):
        camera,body=self.camera()
        got,report=packet.read_staged_file(camera,self.PATH,514)
        self.assertEqual(got,body);self.assertEqual(camera.dev._sequence,0)
        self.assertEqual(camera.dev.driver.read.call_count,2)
        self.assertFalse(report['extra_padding_read'])
    def test_unknown_path_and_size_rejected_before_usb(self):
        camera,_=self.camera()
        for path,size in (('/setting/cs',514),(self.PATH,512),(self.PATH,262658)):
            with self.assertRaises(ValueError):packet.read_staged_file(camera,path,size)
        self.assertEqual(camera.dev.driver.mock_calls,[])
    def test_header_mismatch_stops_before_body(self):
        camera,_=self.camera(header=packet.HEADER.pack(514,0xff01,123,3,0,0,1))
        with self.assertRaises(ValueError):packet.read_staged_file(camera,self.PATH,514)
        self.assertEqual(camera.dev.driver.read.call_count,1)
        self.assertEqual(camera.dev._sequence,65535)
    def test_empty_packets_bounded_and_oversize_rejected(self):
        for parts in ([b'']*17,[b'xx']):
            driver=Mock();driver.read.side_effect=parts
            with self.assertRaises(ValueError):packet.exact(driver,1)


if __name__=='__main__':unittest.main()
