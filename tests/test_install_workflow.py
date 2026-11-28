"""Synthetic plan + real RAM transaction + mocked persistence integration."""
import copy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import install_workflow as w
import installer_transaction as tx
import test_first_install_plan as fixtures
from test_installer_transaction import FakeIO


class Terminal:
    def __init__(self):self.files={w.persistence.SCRIPT:b'stock'};self.deleted=[]
    def exists(self,path):return path in self.files
    def read(self,path):return self.files[path]
    def delete(self,path,expected):
        if self.files[path]!=expected:raise RuntimeError('delete preimage changed')
        self.deleted.append(path);del self.files[path]


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.FirstInstallTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.plan=self.fixture.build()
        self.io=FakeIO(self.fixture.snapshot,self.fixture.manifest['regions'])
        self.sources = {name: w.color_sources.prefix(self.fixture.snapshot['regions'], name)
                        + (bytes([87]) * 65 if name != 'config' else b'') for name in w.color_sources.BLOCKS}
        self.io.color_sources=SimpleNamespace(uncertain=False, read=Mock(return_value=self.sources), restore=Mock())
        self.io.kernel_capture=Mock(return_value={});self.io.set_ui_inputs=Mock()
        self.io.set_restore_plan=Mock()
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name);self.t=Terminal();self.record=Mock()
        self.package={'bridge.sh':b'public bridge'}
        self.mocks={}
        pairs=[(w.private_backup,'recipes',dict(return_value=self.fixture.recipes)),
               (w.private_backup,'save',dict(return_value=self.plan)),
               (w.private_backup,'load_color_sources',dict(return_value=self.sources)),
               (w.runtime_inputs,'derive',dict(return_value=({},{}))),
               (w.runtime_package,'assemble',dict(return_value=self.package)),
               (w.persistence,'original_script',dict(side_effect=lambda raw:(b'stock',raw==b'hook'))),
               (w.persistence,'startup_bundle',dict(return_value={'states':[b'stock',b'hook']})),
               (w.persistence,'full_backup',dict(return_value=(b'stock',{}))),
               (w.persistence,'replace_bridge',dict(side_effect=self.bridge)),
               (w.persistence,'edit_startup',dict(side_effect=self.startup)),
               (w.runtime_deployment,'stage',dict(return_value={})),
               (w.runtime_deployment,'disable',dict(return_value={})),
               (w.runtime_deployment,'activate',dict(return_value={})),
               (w.runtime_deployment,'cleanup',dict(return_value={}))]
        for module,name,kwargs in pairs:
            patcher=patch.object(module,name,**kwargs);self.mocks[name]=patcher.start();self.addCleanup(patcher.stop)
        self.fail_startup=False;self.unknown_startup=False
    def bridge(self,t,expected,replacement):t.files[w.persistence.BRIDGE]=replacement
    def startup(self,t,bundle,reverse=False):
        t.files[w.persistence.SCRIPT]=b'stock' if reverse else b'hook'
        if not reverse and self.fail_startup:
            if self.unknown_startup:t.files[w.persistence.SCRIPT]=b'unknown'
            raise RuntimeError('startup failed')
    def install(self):return w.install_first(self.io,self.t,object(),self.path,lambda _:None,self.record)
    def target(self):
        self.io.snapshot=self.plan.states[-1].as_dict()
        self.t.files[w.persistence.SCRIPT]=b'hook'
        self.t.files[w.persistence.BRIDGE]=self.package['bridge.sh']
    def test_success_complete_readback_and_acceptance_not_overclaimed(self):
        result=self.install()
        self.assertTrue(result['ok']);self.assertFalse(result['cold_boot_verified']);self.assertFalse(result['photo_verified'])
        self.assertEqual(self.io.snapshot,self.plan.states[-1].as_dict())
        self.mocks['save'].assert_called_once();self.mocks['full_backup'].assert_called_once();self.mocks['activate'].assert_called_once()
        self.assertEqual(self.t.files[w.persistence.SCRIPT],b'hook')
    def test_ram_failure_refuses_later_bridge_startup_activation(self):
        self.io.fail_at=12;self.io.failure_kind='before'
        result=self.install()
        self.assertFalse(result['ok']);self.assertFalse(result['needs_recovery'])
        self.mocks['replace_bridge'].assert_not_called();self.mocks['edit_startup'].assert_not_called();self.mocks['activate'].assert_not_called()
        self.assertEqual(self.io.snapshot,self.fixture.snapshot)
    def test_startup_error_after_known_hook_rolls_back_hook_bridge_ram(self):
        self.fail_startup=True
        result=self.install()
        self.assertEqual(result['status'],'failed-original-restored')
        self.assertEqual(self.t.files,{w.persistence.SCRIPT:b'stock'})
        self.assertEqual(self.io.snapshot,self.fixture.snapshot)
        self.assertTrue(self.mocks['edit_startup'].call_args.kwargs['reverse'])
    def test_unknown_startup_failure_preserves_state(self):
        self.fail_startup=self.unknown_startup=True
        result=self.install()
        self.assertTrue(result['needs_recovery'])
        self.assertEqual(self.mocks['edit_startup'].call_count,1)
        self.assertEqual(self.t.deleted,[])
        self.assertEqual(self.io.snapshot,self.plan.states[-1].as_dict())
    def test_uncertain_ram_stops_all_recovery_writes(self):
        self.io.fail_at=12;self.io.failure_kind='uncertain'
        result=self.install()
        self.assertTrue(result['needs_recovery'])
        self.mocks['disable'].assert_not_called();self.mocks['replace_bridge'].assert_not_called();self.mocks['edit_startup'].assert_not_called()
    def test_uncertain_child_adapter_blocks_persistent_stage(self):
        self.io.native=SimpleNamespace(uncertain=True)
        result=self.install()
        self.assertTrue(result['needs_recovery'])
        self.mocks['stage'].assert_not_called();self.mocks['disable'].assert_not_called()
    def test_unsaved_transaction_receipt_blocks_startup(self):
        with patch.object(w.transaction,'execute',return_value={'ok':True,'applied':True,'receipt_journal_saved':False}):
            result=self.install()
        self.assertTrue(result['needs_recovery']);self.mocks['replace_bridge'].assert_not_called()
        self.mocks['disable'].assert_not_called()
    def test_bridge_write_then_validation_error_rolls_back_exact_new_bridge(self):
        def failed(t,expected,replacement):
            self.bridge(t,expected,replacement);raise RuntimeError('syntax response failed')
        self.mocks['replace_bridge'].side_effect=failed
        result=self.install()
        self.assertEqual(result['status'],'failed-original-restored')
        self.assertNotIn(w.persistence.BRIDGE,self.t.files)
        self.assertEqual(self.io.snapshot,self.fixture.snapshot)
    def test_uninstall_preserves_current_non_slot_settings(self):
        self.target();self.io.snapshot['settings'][0x999]=b'zz';self.io.snapshot['boot_id']='later-boot'
        self.io.snapshot['fingerprint']=self.fixture.snapshot['fingerprint']
        with patch.object(w.private_backup,'load',return_value=(self.plan,b'stock',None)):
            result=w.uninstall(self.io,self.t,self.path/'receipt.json',self.record)
        self.assertTrue(result['ok']);self.assertTrue(result['non_slot_settings_preserved'])
        self.io.set_restore_plan.assert_called_once_with(self.plan)
        self.assertEqual(self.io.snapshot['settings'][0x999],b'zz')
        self.assertEqual(self.io.snapshot['boot_id'],'later-boot')
        self.assertEqual(self.io.snapshot['regions'],self.fixture.snapshot['regions'])
        self.mocks['cleanup'].assert_called_once()
        self.io.color_sources.restore.assert_called_once_with(self.sources,
            self.plan.states[0].as_dict()['regions'], self.plan.states[-1].as_dict()['regions'])
        self.assertTrue(result['color_sources_restored'])
        self.assertFalse(result['cold_boot_verified'])
    def test_uninstall_without_receipt_stops_before_mutation(self):
        self.target()
        with self.assertRaises(FileNotFoundError):w.uninstall(self.io,self.t,self.path/'absent.json',self.record)
        self.mocks['disable'].assert_not_called();self.mocks['edit_startup'].assert_not_called()
        self.assertEqual(self.io.writes,[])
    def test_uninstall_uncertain_restore_never_removes_startup(self):
        self.target()
        with patch.object(w.private_backup,'load',return_value=(self.plan,b'stock',None)),patch.object(w.transaction,'restore',return_value={'ok':False,'needs_recovery':True}):
            result=w.uninstall(self.io,self.t,self.path/'receipt.json',self.record)
        self.assertTrue(result['needs_recovery']);self.assertFalse(result['ram_restored'])
        self.mocks['edit_startup'].assert_not_called();self.mocks['cleanup'].assert_not_called()

    def test_missing_source_backup_stops_before_disabling_runtime(self):
        self.target()
        self.mocks['load_color_sources'].side_effect=ValueError('missing source backup')
        with patch.object(w.private_backup,'load',return_value=(self.plan,b'stock',None)):
            with self.assertRaisesRegex(ValueError,'missing source'):
                w.uninstall(self.io,self.t,self.path/'receipt.json',self.record)
        self.mocks['disable'].assert_not_called()
        self.assertEqual(self.io.writes,[])

    def test_failed_source_restore_cannot_report_uninstalled_or_remove_startup(self):
        self.target()
        self.io.color_sources.restore.side_effect=RuntimeError('source readback failed')
        with patch.object(w.private_backup,'load',return_value=(self.plan,b'stock',None)):
            result=w.uninstall(self.io,self.t,self.path/'receipt.json',self.record)
        self.assertFalse(result['ok']);self.assertTrue(result['ram_restored'])
        self.assertFalse(result['color_sources_restored']);self.assertTrue(result['needs_recovery'])
        self.mocks['edit_startup'].assert_not_called();self.mocks['cleanup'].assert_not_called()

    def test_install_saves_sources_and_rechecks_before_staging(self):
        self.install()
        self.assertEqual(self.mocks['save'].call_args.args[-1],self.sources)
        self.assertGreaterEqual(self.io.color_sources.read.call_count,3)

    def test_unknown_source_before_uninstall_causes_no_writes(self):
        self.target()
        bad=dict(self.sources);bad['table1']=bad['table1'][:-1]+b'x'
        self.io.color_sources.read.return_value=bad
        with patch.object(w.private_backup,'load',return_value=(self.plan,b'stock',None)):
            with self.assertRaisesRegex(RuntimeError,'Unknown color source'):
                w.uninstall(self.io,self.t,self.path/'receipt.json',self.record)
        self.mocks['disable'].assert_not_called();self.assertEqual(self.io.writes,[])

    def test_final_uninstall_mismatch_records_actual_capture_without_retry(self):
        self.target()
        snapshots = []
        capture = self.io.capture
        def observed():
            value = capture()
            snapshots.append(copy.deepcopy(value))
            return value
        self.io.capture = observed
        def changed_after_cleanup(*args):
            name = next(iter(self.io.snapshot['regions']))
            raw = self.io.snapshot['regions'][name]
            self.io.snapshot['regions'][name] = bytes([raw[0] ^ 1]) + raw[1:]
        self.mocks['cleanup'].side_effect = changed_after_cleanup
        with patch.object(w.private_backup,'load',return_value=(self.plan,b'stock',None)):
            result = w.uninstall(self.io,self.t,self.path/'receipt.json',self.record)
        self.assertFalse(result['ok'])
        self.assertTrue(result['needs_recovery'])
        failures = [c.args[1] for c in self.record.call_args_list if c.args[0]=='checkpoint_mismatch']
        self.assertEqual(len(failures),1)
        self.assertEqual(failures[0]['message'],'Final uninstall RAM/settings readback changed')
        self.assertEqual([d['group'] for d in failures[0]['differences']],['regions'])
        self.assertNotIn('hex',str(failures[0]))
        self.assertEqual(snapshots[-1],self.io.snapshot)
        self.mocks['cleanup'].assert_called_once()


if __name__=='__main__':unittest.main()
