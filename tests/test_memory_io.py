"""Native/UI I/O guards with mocks only; no camera discovery or execution."""
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, MagicMock, patch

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
        with patch.object(self.io,'read',return_value=b'bad!') as read, patch.object(self.io,'_run') as run:
            with self.assertRaisesRegex(RuntimeError,'preimage'):self.io.write(self.address,b'old!',b'new!')
        read.assert_called_once_with(self.address,4)
        run.assert_not_called()
    def test_valid_read_then_write_and_cleanup(self):
        self.t.read.side_effect=[self.frame(),self.frame(last=b'new!',write=True)]
        with patch.object(m.ui_templates,'fill',return_value=b'helper'):
            self.io.write(self.address,b'old!',b'new!')
        self.assertEqual(self.t.delete.call_count,2)  # Receipts released before end-of-session cleanup.
        self.assertEqual(self.io.outputs,{})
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
        local=list(Path(self.temp.name).glob('ui-frame-*.bin'))
        self.assertEqual([p.read_bytes() for p in local],[b'truncated'])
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

    def test_multiple_instances_never_overwrite_local_frames(self):
        other=m.UIIO(self.t,Path(self.temp.name),self.inputs,self.record)
        self.t.read.side_effect=[self.frame(),self.frame(first=b'else')]
        with patch.object(m.ui_templates,'fill',return_value=b'helper'), patch.object(m.os,'fsync') as sync:
            self.assertEqual(self.io.read(self.address,4),b'old!')
            self.assertEqual(other.read(self.address,4),b'else')
        self.assertEqual(sync.call_count,2)
        files=sorted(Path(self.temp.name).glob('ui-frame-*.bin'))
        self.assertEqual(len(files),2)
        self.assertEqual({p.read_bytes() for p in files},{self.frame(),self.frame(first=b'else')})
        self.assertNotEqual(self.io.instance_id,other.instance_id)
        self.assertEqual(self.t.delete.call_count,2)

    def test_loop_receipt_space_bounded_to_one_frame(self):
        remote={};peak=0
        self.t.put.side_effect=lambda p,b:remote.__setitem__(p,b)
        def command(label,line,*args):
            nonlocal peak
            if label=='ui-run':
                output=re.search(r'>(\S+)',line).group(1)
                remote[output]=self.frame()
                peak=max(peak,sum(len(v) for p,v in remote.items() if '/result-' in p))
        def delete(path,expected):
            self.assertEqual(remote[path],expected)
            del remote[path]
        self.t.command.side_effect=command
        self.t.read.side_effect=lambda p:remote[p]
        self.t.delete.side_effect=delete
        with patch.object(m.ui_templates,'fill',return_value=b'helper'):
            for _ in range(200):
                self.assertEqual(self.io.read(self.address,4),b'old!')
                self.assertFalse(any('/result-' in p for p in remote))
                self.assertEqual(self.io.outputs,{})
        self.assertEqual(peak,len(self.frame()))
        self.assertEqual(len(list(Path(self.temp.name).glob('ui-frame-*.bin'))),200)

    def test_fsync_failure_preserves_remote_and_stops(self):
        self.t.read.return_value=self.frame()
        with patch.object(m.ui_templates,'fill',return_value=b'helper'), \
             patch.object(m.os,'fsync',side_effect=OSError('disk sync failed')):
            with self.assertRaisesRegex(OSError,'disk sync failed'):
                self.io.read(self.address,4)
        self.assertTrue(self.io.uncertain)
        self.assertEqual(len(self.io.outputs),1)
        self.t.delete.assert_not_called()
        with self.assertRaisesRegex(RuntimeError,'Uncertain'):
            self.io.cleanup()

    def test_short_local_write_preserves_remote(self):
        self.t.read.return_value=self.frame()
        stream=MagicMock()
        stream.__enter__.return_value=stream
        stream.write.return_value=1
        with patch.object(m.ui_templates,'fill',return_value=b'helper'), \
             patch.object(Path,'open',return_value=stream):
            with self.assertRaisesRegex(RuntimeError,'Short local'):
                self.io.read(self.address,4)
        self.assertTrue(self.io.uncertain)
        self.t.delete.assert_not_called()

    def test_existing_local_frame_is_never_overwritten(self):
        path=Path(self.temp.name)/f'ui-frame-{self.io.instance_id}-1.bin'
        path.write_bytes(b'keep')
        self.t.read.return_value=self.frame()
        with patch.object(m.ui_templates,'fill',return_value=b'helper'):
            with self.assertRaises(FileExistsError):
                self.io.read(self.address,4)
        self.assertEqual(path.read_bytes(),b'keep')
        self.assertTrue(self.io.uncertain)
        self.t.delete.assert_not_called()

    def test_delete_failure_keeps_durable_copy_and_stops_with_elf_retained(self):
        self.t.read.return_value=self.frame()
        self.t.delete.side_effect=RuntimeError('delete not confirmed')
        with patch.object(m.ui_templates,'fill',return_value=b'helper'):
            with self.assertRaisesRegex(RuntimeError,'delete not confirmed'):
                self.io.read(self.address,4)
            with self.assertRaisesRegex(RuntimeError,'uncertain'):
                self.io.read(self.address,4)
        self.assertTrue(self.io.uncertain)
        self.assertEqual(len(self.io.outputs),1)
        self.assertEqual(len(self.io.staged),1)
        self.assertEqual([p.read_bytes() for p in Path(self.temp.name).glob('ui-frame-*.bin')],[self.frame()])
        self.assertEqual(self.t.delete.call_count,1)

    def test_local_readback_or_saved_journal_failure_preserves_remote(self):
        for failure in ('readback','journal'):
            with self.subTest(failure=failure):
                obj=m.UIIO(self.t,Path(self.temp.name),self.inputs,self.record)
                self.t.read.return_value=self.frame()
                self.t.delete.reset_mock()
                if failure=='journal':
                    def record(event,*args):
                        if event=='ui_frame_saved':raise OSError('journal failed')
                    obj.record=record
                    patcher=patch.object(m.ui_templates,'fill',return_value=b'helper')
                    with patcher, self.assertRaisesRegex(OSError,'journal failed'):
                        obj.read(self.address,4)
                else:
                    with patch.object(m.ui_templates,'fill',return_value=b'helper'), \
                         patch.object(Path,'read_bytes',return_value=b'bad'), \
                         self.assertRaisesRegex(RuntimeError,'readback differs'):
                        obj.read(self.address,4)
                self.assertTrue(obj.uncertain)
                self.t.delete.assert_not_called()


if __name__=='__main__':unittest.main()
