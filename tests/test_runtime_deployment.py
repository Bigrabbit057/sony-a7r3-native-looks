"""In-memory filesystem and launcher responses; no device or firmware inputs."""
import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import runtime_deployment as d
import runtime_package


class Transport:
    def __init__(self):
        self.files={};self.directories=set();self.commands=[];self.puts=[];self.deletes=[]
        self.probe_codes=[0];self.fail_upload=None;self.unknown_object=False
    def exists(self,path):return path in self.files or path in self.directories
    def read(self,path):return self.files[path]
    def mkdir(self,path):
        if self.exists(path):raise RuntimeError('exists')
        self.directories.add(path)
    def put(self,path,body):
        if self.exists(path):raise RuntimeError('exists')
        if path==self.fail_upload:raise RuntimeError('upload interrupted')
        self.puts.append(path);self.files[path]=body
    def delete(self,path,before):
        if self.files[path]!=before:raise RuntimeError('changed before delete')
        self.deletes.append(path);del self.files[path]
    def command(self,label,command,expected=None,timeout=12):
        if len(command)>=850:raise RuntimeError('Terminal command too long')
        self.commands.append((label,command))
        if label=='runtime-inventory':
            result=b'R3_DEPLOY_UNKNOWN\n' if self.unknown_object else b''
            return result+b''.join(('R3_DEPLOY_FILE='+p.rsplit('/',1)[-1]+'\n').encode() for p in self.files if p.startswith(d.DIRECTORY+'/'))
        if label=='runtime-idle':
            if d.ENABLED in self.files:raise AssertionError('Idle probe ran while enabled')
            code=self.probe_codes.pop(0) if len(self.probe_codes)>1 else self.probe_codes[0]
            return f'R3_DEPLOY_IDLE={code}\n'.encode()
        if label=='runtime-rmdir':
            if any(p.startswith(d.DIRECTORY+'/') for p in self.files):raise RuntimeError('not empty')
            self.directories.remove(d.DIRECTORY)
        return (expected+'\n').encode() if expected else b''


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.t=Transport();self.record=Mock()
        names=runtime_package.manifest()['files']
        self.package={name:('synthetic test fixture: '+name+'\n').encode() for name in names}
        self.package['enabled.template']=b'R3_SIMPLE_BOOT_REBUILD_20261128\n'
        metadata={'files':{name:{'size':len(body),'sha256':hashlib.sha256(body).hexdigest()} for name,body in self.package.items()}}
        self.meta=patch.object(runtime_package,'manifest',return_value=metadata)
        self.meta.start();self.addCleanup(self.meta.stop)
        self.interval=patch.object(d,'IDLE_INTERVAL',0)
        self.interval.start();self.addCleanup(self.interval.stop)
    def populated(self,enabled=False):
        self.t.directories.add(d.DIRECTORY)
        self.t.files.update({d.DIRECTORY+'/'+name:body for name,body in self.package.items()})
        if enabled:self.t.files[d.ENABLED]=self.package['enabled.template']
    def test_stage_is_disabled_and_does_not_touch_startup(self):
        result=d.stage(self.t,self.package,self.record)
        self.assertEqual(result['directory'],d.DIRECTORY)
        self.assertNotIn(d.ENABLED,self.t.files)
        self.assertEqual(len(self.t.files),18)
        self.assertTrue(all(path.startswith(d.DIRECTORY+'/') for path in self.t.puts))
        self.assertFalse(any('/usr/' in cmd or ' /setting/cs ' in cmd for _,cmd in self.t.commands))
    def test_activate_is_last_file_and_does_not_launch_enabled_worker(self):
        d.stage(self.t,self.package,self.record)
        result=d.activate(self.t,self.package,self.record)
        self.assertTrue(result['enabled']);self.assertFalse(result['automatic_launch'])
        self.assertEqual(self.t.puts[-1],d.ENABLED)
        count=len(self.t.commands)
        result=d.activate(self.t,self.package,self.record)
        self.assertTrue(result['already_enabled'])
        self.assertNotIn('runtime-idle',[label for label,_ in self.t.commands[count:]])
    def test_incomplete_package_refused_before_device(self):
        bad=dict(self.package);bad.pop('runner.sh')
        with self.assertRaises(RuntimeError):d.stage(self.t,bad,self.record)
        self.assertEqual(self.t.commands,[]);self.assertEqual(self.t.puts,[])
    def test_changed_package_hash_refused(self):
        bad=dict(self.package);bad['worker.sh']=b'different'
        with self.assertRaises(ValueError):d.stage(self.t,bad,self.record)
        self.assertEqual(self.t.commands,[])
    def test_unknown_file_rejected_without_disabling_or_deleting(self):
        self.populated(True);self.t.files[d.DIRECTORY+'/research.log']=b'old research'
        for action in (d.stage,d.cleanup):
            with self.assertRaisesRegex(RuntimeError,'Unknown runtime files'):action(self.t,self.package,self.record)
        self.assertIn(d.ENABLED,self.t.files);self.assertEqual(self.t.deletes,[])
    def test_old_research_worker_rejected_before_marker_removed(self):
        self.populated(True);self.t.files[d.DIRECTORY+'/worker.sh']=b'previous research version'
        with self.assertRaisesRegex(RuntimeError,'differs'):d.stage(self.t,self.package,self.record)
        self.assertIn(d.ENABLED,self.t.files);self.assertEqual(self.t.puts,[])
    def test_symlink_or_directory_entry_rejected(self):
        self.populated(True);self.t.unknown_object=True
        with self.assertRaisesRegex(RuntimeError,'unknown objects'):d.cleanup(self.t,self.package,self.record)
        self.assertEqual(self.t.deletes,[])
    def test_running_worker_bounded_wait_then_resume(self):
        self.populated(True);self.t.probe_codes=[75,75,0]
        d.stage(self.t,self.package,self.record)
        self.assertNotIn(d.ENABLED,self.t.files)
        self.assertEqual(self.t.deletes,[d.ENABLED])
        self.assertEqual(self.t.puts,[])
        self.assertEqual(sum(label=='runtime-idle' for label,_ in self.t.commands),3)
    def test_busy_timeout_leaves_files_disabled_and_preserved(self):
        self.populated(True);self.t.probe_codes=[75]
        with self.assertRaisesRegex(RuntimeError,'still busy'):d.stage(self.t,self.package,self.record)
        self.assertEqual(len(self.t.files),18)
        self.assertNotIn(d.ENABLED,self.t.files)
        self.assertEqual(sum(label=='runtime-idle' for label,_ in self.t.commands),20)
    def test_unexpected_launcher_exit_stops(self):
        self.populated(True);self.t.probe_codes=[76]
        with self.assertRaisesRegex(RuntimeError,'rejected state'):d.cleanup(self.t,self.package,self.record)
        self.assertEqual(len(self.t.files),18)
        self.assertEqual(self.t.deletes,[d.ENABLED])
    def test_interrupted_stage_resumes_only_matching_files(self):
        self.t.fail_upload=d.DIRECTORY+'/native-apply.elf'
        with self.assertRaisesRegex(RuntimeError,'interrupted'):d.stage(self.t,self.package,self.record)
        self.assertNotIn(d.ENABLED,self.t.files)
        existing=set(self.t.files);self.t.fail_upload=None
        self.t.puts=[]
        d.stage(self.t,self.package,self.record)
        self.assertFalse(existing.intersection(self.t.puts))
        self.assertEqual(len(self.t.files),18)
    def test_activation_refuses_partial_staging(self):
        self.t.directories.add(d.DIRECTORY)
        self.t.files[d.DIRECTORY+'/worker.sh']=self.package['worker.sh']
        with self.assertRaisesRegex(RuntimeError,'incomplete'):d.activate(self.t,self.package,self.record)
        self.assertEqual(self.t.puts,[])
    def test_cleanup_only_exact_files_and_preserves_unrelated_paths(self):
        self.populated(True);self.t.files['/setting/cs']=b'bridge owned by upper layer'
        result=d.cleanup(self.t,self.package,self.record)
        self.assertTrue(result['removed'])
        self.assertEqual(self.t.files,{'/setting/cs':b'bridge owned by upper layer'})
        self.assertEqual(self.t.deletes[-2:],[d.DIRECTORY+'/worker.sh',d.DIRECTORY+'/launch.elf'])
    def test_missing_probe_requires_resume_before_cleanup(self):
        self.t.directories.add(d.DIRECTORY)
        self.t.files[d.DIRECTORY+'/runner.sh']=self.package['runner.sh']
        with self.assertRaisesRegex(RuntimeError,'resume stage'):d.cleanup(self.t,self.package,self.record)
        self.assertEqual(self.t.deletes,[])


if __name__=='__main__':unittest.main()
