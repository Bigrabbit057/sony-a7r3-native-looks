"""Native/UI I/O guards with mocks only; no camera discovery or execution."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import memory_io as m


class NativeTests(unittest.TestCase):
    ADDRESS=0x04624000
    def setUp(self):
        self.camera=Mock();self.record=Mock()
        self.io=m.NativeIO(self.camera,[(self.ADDRESS,1200)],self.record)
    def test_construct_is_passive_and_ranges_bounded(self):
        self.assertEqual(self.camera.mock_calls,[])
        for ranges in ([(0,4)],[(self.ADDRESS,0)],[(self.ADDRESS,20000)]):
            with self.assertRaises(RuntimeError):m.NativeIO(self.camera,ranges,self.record)
    def test_chunked_read_avoids_512_boundary(self):
        self.camera.readMemory.side_effect=lambda a,n:b'x'*n
        self.assertEqual(self.io.read(self.ADDRESS,1200),b'x'*1200)
        self.assertEqual([x.args[1] for x in self.camera.readMemory.call_args_list],[511,511,178])
    def test_unknown_preimage_and_outside_range_do_not_write(self):
        self.camera.readMemory.return_value=b'bad!'
        with self.assertRaisesRegex(RuntimeError,'preimage'):self.io.write(self.ADDRESS,b'old!',b'new!')
        with self.assertRaises(RuntimeError):self.io.write(self.ADDRESS+1200,b'old!',b'new!')
        self.camera.writeMemory.assert_not_called()
    def test_exact_write_records_before_and_after(self):
        self.camera.readMemory.side_effect=[b'old!',b'new!']
        self.io.write(self.ADDRESS,b'old!',b'new!')
        self.camera.writeMemory.assert_called_once_with(self.ADDRESS,b'new!')
        self.assertEqual([x.args[0] for x in self.record.call_args_list],['native_write_intent','native_write_verified'])
    def test_failed_write_blocks_subsequent_writes_but_permits_read(self):
        self.camera.readMemory.return_value=b'old!'
        self.camera.writeMemory.side_effect=RuntimeError('USB lost')
        with self.assertRaisesRegex(RuntimeError,'USB lost'):self.io.write(self.ADDRESS,b'old!',b'new!')
        self.assertTrue(self.io.uncertain)
        with self.assertRaisesRegex(RuntimeError,'uncertain'):self.io.write(self.ADDRESS,b'old!',b'new!')
        self.assertEqual(self.io.read(self.ADDRESS,4),b'old!')
        self.camera.writeMemory.assert_called_once()
    def test_failed_readback_not_verified(self):
        self.camera.readMemory.side_effect=[b'old!',b'bad!']
        with self.assertRaisesRegex(RuntimeError,'readback'):self.io.write(self.ADDRESS,b'old!',b'new!')
        self.assertTrue(self.io.uncertain)
        self.assertNotIn('native_write_verified',[x.args[0] for x in self.record.call_args_list])


class UITests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.t=Mock();self.record=Mock()
        self.info=patch.object(m.ui_templates,'template_info',side_effect=lambda name:{'address':0x151d6000+int(name.split('-')[1])*4,'target_bytes':4})
        self.info.start();self.addCleanup(self.info.stop)
        self.address=0x151d6000+31*4
        self.inputs={'read-31':dict(before=b'old!',after=b'old!'),'apply-31':dict(before=b'old!',after=b'new!'),'restore-31':dict(before=b'new!',after=b'old!')}
        self.io=m.UIIO(self.t,Path(self.temp.name),self.inputs,self.record)
    def frame(self,first=b'old!',last=bytes(4),write=False):
        return struct.pack('<8i',3,self.address,4,1 if write else 0,4 if write else 0,4 if write else 0,0,0)+first+last
    def test_constructor_and_unknown_target_never_touch_transport(self):
        self.assertEqual(self.t.mock_calls,[])
        with self.assertRaisesRegex(RuntimeError,'Unknown UI'):self.io.write(self.address,b'old!',b'bad!')
        self.assertEqual(self.t.mock_calls,[])
    def test_changed_preimage_never_runs_writer(self):
        with patch.object(self.io,'_run',return_value=self.frame(first=b'bad!')) as run:
            with self.assertRaisesRegex(RuntimeError,'preimage'):self.io.write(self.address,b'old!',b'new!')
        run.assert_called_once_with('read-31')
    def test_valid_read_then_write_and_cleanup(self):
        self.t.read.side_effect=[self.frame(),self.frame(last=b'new!',write=True)]
        with patch.object(m.ui_templates,'fill',return_value=b'helper'):
            self.io.write(self.address,b'old!',b'new!')
        self.io.cleanup()
        self.assertEqual(self.t.delete.call_count,4)
        self.assertIn('ui_write_verified',[x.args[0] for x in self.record.call_args_list])
    def test_malformed_frame_preserved_and_blocks_future_helpers(self):
        self.t.read.return_value=b'truncated'
        with patch.object(m.ui_templates,'fill',return_value=b'helper'):
            with self.assertRaisesRegex(RuntimeError,'frame length'):self.io.read(self.address,4)
            self.assertTrue(self.io.uncertain)
            with self.assertRaisesRegex(RuntimeError,'uncertain'):self.io.read(self.address,4)
        with self.assertRaisesRegex(RuntimeError,'Uncertain'):self.io.cleanup()
        self.t.delete.assert_not_called()
    def test_execution_error_marks_uncertain(self):
        def command(label,*args):
            if label=='ui-run':raise RuntimeError('response missing')
        self.t.command.side_effect=command
        with patch.object(m.ui_templates,'fill',return_value=b'helper'):
            with self.assertRaisesRegex(RuntimeError,'response missing'):self.io.read(self.address,4)
        self.assertTrue(self.io.uncertain)
        self.t.delete.assert_not_called()
    def test_reader_rejects_hidden_write_fields(self):
        with self.assertRaisesRegex(RuntimeError,'Unexpected write'):
            self.io._decode(self.frame(last=b'new!',write=True),self.address,4)


if __name__=='__main__':unittest.main()
