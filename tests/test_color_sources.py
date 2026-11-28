import copy
import re
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import color_sources as c
import test_first_install_plan as fixtures


class PacketTests(unittest.TestCase):
    def camera(self, name='config', size=None, sequence=65535, response=0):
        count = c.BLOCKS[name][1]
        body = bytes(i % 256 for i in range(count))
        packet = bytearray(c.HEADER.pack(count if size is None else size, 0x40, sequence, 3, 0, 0, response) + body)
        def read(n):
            count = min(n, 71)
            data = bytes(packet[:count]); del packet[:count]
            return data
        driver=SimpleNamespace(getId=lambda:(0x054c,0x0336),write=Mock(),read=read)
        return SimpleNamespace(dev=SimpleNamespace(driver=driver,_sequence=sequence)), body

    def test_full_read_fragmentation_and_sequence_wrap(self):
        camera,body=self.camera()
        self.assertEqual(c.read_block(camera,'config'),body)
        self.assertEqual(camera.dev._sequence,0)
        self.assertEqual(len(camera.dev.driver.write.call_args.args[0]),c.HEADER.size+8)

    def test_wrong_size_and_status_stop_without_consuming_as_valid(self):
        for options in ({'size':4607},{'response':1}):
            camera,_=self.camera(**options)
            with self.assertRaisesRegex(RuntimeError,'response'):c.read_block(camera,'config')
            self.assertEqual(camera.dev._sequence,65535)

    def test_unknown_id_never_sends(self):
        camera,_=self.camera()
        with self.assertRaisesRegex(RuntimeError,'Unapproved'):c.read_block(camera,'anything')
        camera.dev.driver.write.assert_not_called()


class SourceRestoreTests(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.FirstInstallTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        plan=fixture.build()
        self.factory=plan.states[0].as_dict()['regions'];self.target=plan.states[-1].as_dict()['regions']
        self.original={name:c.prefix(self.factory,name)+(bytes(range(65)) if name!='config' else b'') for name in c.BLOCKS}
        self.current={name:c.prefix(self.target,name)+self.original[name][len(c.prefix(self.target,name)):] for name in c.BLOCKS}
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.files={};self.writes=[];self.failed_write=False;self.corrupt_save=False
        def put(path,data):self.files[path]=data
        def command(label,cmd,*args,**kwargs):
            if label=='bk-original-source-write':
                filename=re.search(r'cat ([^)]*)',cmd).group(1)
                ident=int(re.search(r'bk\.elf w 0x([0-9a-f]+)',cmd).group(1),16)
                tokens=self.files[filename].split()
                count=int(re.search(r'\[ "\$#" = ([0-9]+) \]',cmd).group(1))
                self.assertEqual(len(tokens),count)
                self.assertTrue(all(re.fullmatch(rb'[0-9a-f]{2}',x) for x in tokens))
                name=next(k for k,(i,_) in c.BLOCKS.items() if i==ident)
                self.writes.append(name)
                if not self.failed_write:self.current[name]=bytes(int(x,16) for x in tokens)
                return b'BK_SOURCE_RETURN:255\n'
            return b'BK_INPUT_CLEAN\n'
        self.t=SimpleNamespace(md5=Mock(return_value=c.BK_MD5),mkdir=Mock(),put=put,
            command=command,delete=Mock(side_effect=lambda path,expected:self.files.pop(path)))
        rows=c.first.required_regions()
        def ram_read(domain,address,size):
            row=next(r for r in rows if r['address']==address and r['size']==size)
            return self.factory[row['name']]
        def sync():
            if self.corrupt_save:self.current['config']=b'x'+self.current['config'][1:]
        self.io=SimpleNamespace(uncertain=False,camera=object(),guard=Mock(),t=self.t,
            record=Mock(),path=Path(self.tmp.name),read=ram_read,sync_settings=Mock(side_effect=sync))
        self.adapter=c.ColorSources(self.io)
        p=patch.object(c,'read_block',side_effect=lambda camera,name:self.current[name]);p.start();self.addCleanup(p.stop)

    def restore(self):self.adapter.restore(self.original,self.factory,self.target)

    def test_restore_preserves_full_tails_and_untouched_table_and_saves(self):
        self.restore()
        self.assertEqual(self.current,self.original)
        self.assertEqual(self.writes,list(c.WRITABLE))
        self.io.sync_settings.assert_called_once()
        self.assertFalse(self.adapter.uncertain)
        self.assertEqual(self.files,{})
        self.assertEqual(self.t.delete.call_count,3)

    def test_already_original_skips_writes_but_verifies_save(self):
        self.current=copy.deepcopy(self.original)
        self.restore()
        self.assertEqual(self.writes,[]);self.t.mkdir.assert_not_called()
        self.io.sync_settings.assert_called_once()

    def test_unknown_tail_stops_before_write_or_save(self):
        self.current['table2']=self.current['table2'][:-1]+b'x'
        with self.assertRaisesRegex(RuntimeError,'Unknown color source'):self.restore()
        self.assertEqual(self.writes,[]);self.io.sync_settings.assert_not_called()

    def test_cli_return_without_effect_is_failure_no_later_write_save_or_cleanup(self):
        self.failed_write=True
        with self.assertRaisesRegex(RuntimeError,'readback differs'):self.restore()
        self.assertEqual(self.writes,['config']);self.assertTrue(self.adapter.uncertain)
        self.io.sync_settings.assert_not_called();self.t.delete.assert_not_called()

    def test_save_overwrite_is_detected_and_evidence_kept(self):
        self.corrupt_save=True
        with self.assertRaisesRegex(RuntimeError,'Saved color sources differ'):self.restore()
        self.assertTrue(self.adapter.uncertain);self.t.delete.assert_not_called()

    def test_wrong_ram_or_original_tool_refuses_write(self):
        self.t.md5.return_value='wrong'
        with self.assertRaisesRegex(RuntimeError,'tool differs'):self.restore()
        self.assertEqual(self.writes,[])
        self.t.md5.return_value=c.BK_MD5
        self.io.read=lambda *args:b'wrong'
        with self.assertRaisesRegex(RuntimeError,'Original color RAM'):self.restore()
        self.assertEqual(self.writes,[])


if __name__=='__main__':unittest.main()
