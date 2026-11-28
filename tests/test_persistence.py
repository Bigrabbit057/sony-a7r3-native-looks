import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import persistence as p


def fixture_original():
    raw = bytearray(b'X' * 1283)
    raw[44:63] = b'    # echo "normal"'.ljust(19)
    raw[391:409] = b'    # echo "debug"'.ljust(18)
    return bytes(raw)


class Terminal:
    def __init__(self, bundle=None):
        self.bundle=bundle
        self.files={p.SCRIPT:bundle['states'][0]} if bundle else {}
        self.commands=[]
        self.mount_modes=[]
        self.fail_step=None
    def exists(self,name): return name in self.files
    def read(self,name): return self.files[name]
    def mkdir(self,name): self.files[name]=None
    def put(self,name,data):
        if name in self.files: raise RuntimeError('Already exists')
        self.files[name]=data
    def delete(self,name,expected):
        if self.files[name]!=expected: raise RuntimeError('Preimage')
        del self.files[name]
    def replace(self,name,expected,data):
        if self.files[name]!=expected: raise RuntimeError('Preimage')
        self.files[name]=data
    def mounts(self,mode='ro'): self.mount_modes.append(mode)
    def command(self,label,command,expected=None,timeout=12):
        self.commands.append((label,command))
        if label==self.fail_step:
            self.fail_step=None
            raise RuntimeError('Injected command failure')
        match=re.fullmatch(r'startup-(do|undo)-(\d)',label)
        if match:
            back,i=match[1]=='undo',int(match[2])
            self.files[p.SCRIPT]=self.bundle['states'][i if back else i+1]
        return b''


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.original=fixture_original()
        self.hash_patch=patch.object(p,'SCRIPT_SHA',p.digest(self.original))
        self.hash_patch.start()
        self.addCleanup(self.hash_patch.stop)
    def test_six_states_and_reconstruction(self):
        states,steps=p.startup_states(self.original)
        self.assertEqual(steps,[(44,1),(391,1),(44,19),(391,18),(44,1),(391,1)])
        self.assertEqual(states[-1][44:63],b'sh /setting/cs &'.ljust(19))
        self.assertEqual(p.original_script(states[-1]),(self.original,True))
        for state in states[1:-1]:
            with self.assertRaises(RuntimeError):p.original_script(state)
        with self.assertRaises(RuntimeError):p.startup_states(b'bad')
    def test_templates_fill_all_fields_without_firmware_payload(self):
        bundle=p.startup_bundle(self.original,'a'*32)
        self.assertEqual(len(bundle['helpers']),13)
        metadata=json.loads((p.TEMPLATES/'manifest.json').read_text())['persist-44-1-0']
        blob=bundle['helpers']['do-0']
        for field in metadata['fields']:
            value={'before':self.original,'after':bundle['states'][1],'run':b'a'*32}[field['name']]
            self.assertEqual(blob[field['offset']:field['offset']+len(value)],value)
        with self.assertRaises(RuntimeError):p.startup_bundle(self.original,'x/y')
    def test_forward_reverse_and_exact_readback(self):
        bundle=p.startup_bundle(self.original,'b'*32)
        t=Terminal(bundle)
        self.assertTrue(p.edit_startup(t,bundle)['readback_verified'])
        self.assertEqual(t.read(p.SCRIPT),bundle['states'][-1])
        # Simulate removal of the owned staging directory by rmdir.
        t.files.pop('/tmp_bt/csboot-install-'+'b'*32,None)
        self.assertTrue(p.edit_startup(t,bundle,reverse=True)['readback_verified'])
        self.assertEqual(t.read(p.SCRIPT),self.original)
        self.assertEqual(t.mount_modes[-1],'ro')
        self.assertFalse(t.exists(bundle['gate']))
    def test_forward_failure_rolls_back_and_remounts(self):
        bundle=p.startup_bundle(self.original,'c'*32)
        t=Terminal(bundle);t.fail_step='startup-do-3'
        with self.assertRaisesRegex(RuntimeError,'Injected'):p.edit_startup(t,bundle)
        self.assertEqual(t.read(p.SCRIPT),self.original)
        self.assertEqual(t.mount_modes[-1],'ro')
        self.assertFalse(t.exists(bundle['gate']))
    def test_tampered_bundle_refused_before_transport(self):
        bundle=p.startup_bundle(self.original,'d'*32)
        t=Terminal(bundle);bundle['helpers']['do-0']=b'bad'
        with self.assertRaises(RuntimeError):p.edit_startup(t,bundle)
        self.assertEqual(t.commands,[])


class BackupTests(unittest.TestCase):
    def fixture(self):
        original=fixture_original(); size=262144
        t=Terminal();t.files[p.SCRIPT]=original
        block=b'a'*size
        deleted=[]; bounded=[]
        def ordinary_read(name):
            self.assertEqual(name,p.SCRIPT,'Large chunk must never use ordinary read')
            return t.files[name]
        t.read=ordinary_read
        t.delete=lambda *args: self.fail('Terminal.delete must not re-read the large chunk')
        t.regular=lambda name:self.assertIsInstance(t.files[name],bytes)
        def delete(name):
            deleted.append(name);del t.files[name]
        camera=SimpleNamespace(deleteFile=delete)
        def command(label,command,expected=None,timeout=12):
            t.commands.append(label)
            if label=='backup-chunk':
                path=re.search(r'of=(\S+)',command)[1]
                t.files[path]=block+b'X\n'
                return (hashlib.md5(t.files[path]).hexdigest()+'  '+path+'\n').encode()
            if label=='chunk-delete':
                t.files.pop(command.split()[2])
            return b''
        t.command=command
        fs={'target':{'inode':39074,'mode':'0o100755','uid':57285,'gid':1000,'links':1,'blocks':[163689,163690]}}
        def reader(c,name,count):
            self.assertIs(c,camera);bounded.append((name,count))
            return t.files[name],None
        return original,size,t,block,camera,fs,reader,bounded,deleted

    def test_two_pass_backup_and_cleanup_use_only_bounded_reads(self):
        original,size,t,block,camera,fs,reader,bounded,deleted=self.fixture()
        with tempfile.TemporaryDirectory() as folder, patch.object(p,'PARTITION_SIZE',size), patch.object(p,'SCRIPT_SHA',p.digest(original)),patch.object(p,'inspect_ext2',return_value=(fs,original)):
            result=p.full_backup(t,camera,folder,lambda x:None,reader)
            self.assertEqual(result,(original,fs))
            self.assertEqual((Path(folder)/'usr-original.bin').read_bytes(),block)
            self.assertTrue(json.loads((Path(folder)/'partition-backup.json').read_text())['twice_identical'])
            self.assertEqual(len(bounded),3)
            self.assertEqual([count for _,count in bounded],[size+2]*3)
            self.assertEqual(deleted,[bounded[-1][0]])
            self.assertEqual(t.commands[-1],'backup-clean')

    def test_changed_chunk_preserved_after_valid_backup(self):
        original,size,t,block,camera,fs,reader,bounded,deleted=self.fixture()
        def changed(c,name,count):
            if len(bounded)==2:t.files[name]=b'unknown'
            return reader(c,name,count)
        with tempfile.TemporaryDirectory() as folder, patch.object(p,'PARTITION_SIZE',size), patch.object(p,'SCRIPT_SHA',p.digest(original)),patch.object(p,'inspect_ext2',return_value=(fs,original)):
            with self.assertRaisesRegex(RuntimeError,'changed'):
                p.full_backup(t,camera,folder,lambda x:None,changed)
            self.assertEqual(deleted,[])
            self.assertEqual(t.files[bounded[-1][0]],b'unknown')
            self.assertNotIn('backup-clean',t.commands)
            self.assertTrue(json.loads((Path(folder)/'partition-backup.json').read_text())['complete'])
            self.assertFalse(json.loads((Path(folder)/'partition-backup-cleanup.json').read_text())['cleanup_complete'])

    def test_unreceived_replacement_kept_and_primary_exception_preserved(self):
        original,size,t,block,camera,fs,reader,bounded,deleted=self.fixture()
        failure=TimeoutError('second pass receive failed')
        def fail_second(c,name,count):
            if bounded:raise failure
            return reader(c,name,count)
        with tempfile.TemporaryDirectory() as folder, patch.object(p,'PARTITION_SIZE',size), patch.object(p,'SCRIPT_SHA',p.digest(original)):
            with self.assertRaises(TimeoutError) as caught:
                p.full_backup(t,camera,folder,lambda x:None,fail_second)
            self.assertIs(caught.exception,failure)
            self.assertEqual(deleted,[])
            self.assertIn(bounded[0][0],t.files)
            self.assertNotIn('backup-clean',t.commands)
            self.assertIn('Unverified',failure.__notes__[0])

    def test_cleanup_receive_failure_preserves_primary_exception(self):
        original,size,t,block,camera,fs,reader,bounded,deleted=self.fixture()
        failure=RuntimeError('progress failed')
        def progress(_):raise failure
        def fail_cleanup(c,name,count):
            if bounded:raise TimeoutError('cleanup receive failed')
            return reader(c,name,count)
        with tempfile.TemporaryDirectory() as folder, patch.object(p,'PARTITION_SIZE',size), patch.object(p,'SCRIPT_SHA',p.digest(original)):
            with self.assertRaises(RuntimeError) as caught:
                p.full_backup(t,camera,folder,progress,fail_cleanup)
            self.assertIs(caught.exception,failure)
            self.assertEqual(deleted,[])
            self.assertIn('cleanup receive failed',failure.__notes__[0])
            self.assertIn('progress failed',json.loads((Path(folder)/'partition-backup-cleanup.json').read_text())['primary_error'])

    def test_deletion_not_confirmed_stops_directory_cleanup(self):
        original,size,t,block,camera,fs,reader,bounded,deleted=self.fixture()
        camera.deleteFile=lambda name:deleted.append(name)
        with tempfile.TemporaryDirectory() as folder, patch.object(p,'PARTITION_SIZE',size), patch.object(p,'SCRIPT_SHA',p.digest(original)),patch.object(p,'inspect_ext2',return_value=(fs,original)):
            with self.assertRaisesRegex(RuntimeError,'deletion not confirmed'):
                p.full_backup(t,camera,folder,lambda x:None,reader)
            self.assertEqual(len(deleted),1)
            self.assertIn(deleted[0],t.files)
            self.assertNotIn('backup-clean',t.commands)
    def test_ext2_rejects_invalid_image(self):
        with self.assertRaises(ValueError):p.inspect_ext2(lambda at,n:bytes(n),314572800)


class MigrationTests(unittest.TestCase):
    def test_unknown_bridge_is_not_overwritten(self):
        t=Terminal();t.files[p.BRIDGE]=b'unknown'
        with self.assertRaises(RuntimeError):p.inspect_legacy(t)
        self.assertEqual(t.files[p.BRIDGE],b'unknown')
    def test_generated_studio_not_trusted_from_self_manifest(self):
        t=Terminal();t.files[p.LEGACY_P]=None;t.files[p.LEGACY_P+'/studio.json']=b'{}'
        with self.assertRaisesRegex(RuntimeError,'Custom Creative Studio'):p.inspect_legacy(t)
    def test_pause_refuses_pid_reuse_and_does_not_replace_bridge(self):
        t=Terminal(); t.files.update({p.LEGACY_P+'/enabled':p.LEGACY_TOKEN,p.LEGACY_R+'/run.sh':b'learner',p.LEGACY_R+'/boot-id':b'boot',p.BRIDGE:b'old'})
        expected={'revision':'test','files':{'learner.sh':{'sha256':p.digest(b'learner')}},'bridge':b'old'}
        t.boot_id=lambda:'boot';t.pid=lambda name:1 if name.endswith('learner.pid') else 2
        values=iter([100,200,101,200]);t.ticks=lambda pid:next(values)
        with patch.object(p,'inspect_legacy',return_value=expected):
            with self.assertRaisesRegex(RuntimeError,'PID reused'):
                p.migrate_legacy_bridge(t,expected,b'#!/bin/ash\nexit 0\n',sleep=lambda _:None)
        self.assertFalse(t.exists(p.LEGACY_P+'/enabled'))
        self.assertEqual(t.read(p.BRIDGE),b'old')
    def test_known_exit_before_bridge_replace(self):
        t=Terminal(); t.files.update({p.LEGACY_P+'/enabled':p.LEGACY_TOKEN,p.LEGACY_R+'/run.sh':b'learner',p.LEGACY_R+'/boot-id':b'boot',p.LEGACY_R+'/boot.log':b'CSBOOT_DONE\n',p.LEGACY_R+'/trace.txt':b'CS_DONE\n',p.BRIDGE:b'old'})
        expected={'revision':'test','files':{'learner.sh':{'sha256':p.digest(b'learner')}},'bridge':b'old'}
        t.boot_id=lambda:'boot';t.pid=lambda name:1 if name.endswith('learner.pid') else 2
        values=iter([100,200,None,None]);t.ticks=lambda pid:next(values)
        with patch.object(p,'inspect_legacy',return_value=expected):
            result=p.migrate_legacy_bridge(t,expected,b'#!/bin/ash\nexit 0\n',sleep=lambda _:None)
        self.assertTrue(result['paused']);self.assertFalse(result['old_files_deleted'])
        self.assertEqual(t.read(p.BRIDGE),b'#!/bin/ash\nexit 0\n')


if __name__=='__main__':unittest.main()
