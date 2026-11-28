"""Capture adapter tests use fake transports only. No USB session is opened."""
import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import capture as c


class Backend:
    def __init__(self):
        self.values = {int(k, 16): bytes.fromhex(v) for k, v in c.settings_spec().items()}
        self.writes = []
        self.read_count = 0
        self.fail_write = self.fail_sync = False
        self.sync_count = 0

    def readBackup(self, key):
        self.read_count += 1
        return self.values[key]

    def writeBackup(self, key, value):
        self.writes.append((key, value))
        if self.fail_write:
            raise RuntimeError('transport lost')
        self.values[key] = value

    def syncBackup(self):
        self.sync_count += 1
        if self.fail_sync:
            raise RuntimeError('sync not acknowledged')


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.t = Mock()
        self.t.boot_id.return_value = '11111111-2222-3333-4444-555555555555'
        self.t.ticks.return_value = 125
        self.camera = Mock()
        self.camera.readMemory.side_effect = lambda a, n: bytes(n)
        self.backend = Backend()
        self.record = Mock()
        self.io = c.CaptureIO(self.camera, self.backend, c.plan.SCOPE, 'a' * 64,
                              self.t, Path(self.temp.name), self.record)

    def initialize(self):
        rows = copy.deepcopy(c.plan.load_manifest())
        for row in rows['regions'][12:]:
            row['factory_sha256'] = hashlib.sha256(bytes(row['size'])).hexdigest()
        self.t.md5.return_value = c.SO_MD5
        sizes = {str(i) + '.bin': r['size'] for i, r in enumerate(rows['regions'][12:], 31)}
        self.t.read.side_effect = lambda path: bytes(sizes[path.rsplit('/', 1)[-1]])
        fake_ui = Mock()
        fake_ui.uncertain = False
        fake_ui.read.side_effect = lambda a, n: bytes(n)
        fake_ui.inputs = {}
        with patch.object(c, 'SO_MD5', self.t.md5.return_value), \
             patch.object(c.plan, 'load_manifest', return_value=rows), \
             patch.object(c.ui_templates, 'fill', return_value=b'fixed helper'), \
             patch.object(c.memory_io, 'UIIO', return_value=fake_ui):
            self.io.initialize()
        return fake_ui

    def test_constructor_is_passive(self):
        self.assertEqual(self.t.mock_calls, [])
        self.assertEqual(self.camera.mock_calls, [])
        self.assertEqual(self.backend.read_count, 0)

    def test_real_fixed_settings_layout_has_exact_6987_keys(self):
        self.assertEqual(len(c.settings_spec()), 6987)

    def test_initialize_guards_before_read_and_rejects_changed_boot(self):
        self.t.boot_id.side_effect = [self.t.boot_id.return_value, 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee']
        with self.assertRaisesRegex(RuntimeError, 'Boot changed'):
            self.initialize()
        names = [call[0] for call in self.t.mock_calls]
        self.assertLess(names.index('mounts'), names.index('read'))
        self.assertLess(names.index('hardware'), names.index('read'))
        self.assertFalse(self.backend.writes)

    def test_capture_complete_repeated_and_no_cleanup_or_writes(self):
        ui = self.initialize()
        one = self.io.capture()
        two = self.io.capture()
        self.assertEqual(one, two)
        self.assertEqual(len(one['settings']), 6987)
        self.assertEqual(len(one['regions']), 17)
        self.assertEqual(len(one['scene']), 12)
        self.assertEqual(len(one['style']), 44)
        self.assertFalse(self.backend.writes)
        self.camera.writeMemory.assert_not_called()
        ui.cleanup.assert_not_called()
        self.io.cleanup()
        ui.cleanup.assert_called_once()

    def test_initialize_transfers_only_five_small_source_slices(self):
        self.initialize()
        names = [call.args[0] for call in self.t.read.call_args_list]
        self.assertEqual(len(names), 5)
        self.assertNotIn(c.SO, names)
        self.assertTrue(all(name.startswith('/tmp_bt/r3-ui-source-') for name in names))
        self.assertEqual(sum(len(call.args[1]) for call in self.t.delete.call_args_list), 322)
        self.assertEqual(self.t.md5.call_count, 2)
        commands = [call.args[1] for call in self.t.command.call_args_list]
        self.assertEqual(sum(' dd ' in cmd for cmd in commands), 5)
        self.assertEqual(sum(' rmdir ' in cmd for cmd in commands), 1)

    def test_capture_rejects_source_motion(self):
        self.initialize()
        original = self.io.native.read
        count = 0
        def read(address, size):
            nonlocal count
            if address == c.plan.SOURCE_READS[0][1]:
                count += 1
                return bytes([count]) + bytes(11)
            return original(address, size)
        with patch.object(self.io.native, 'read', side_effect=read):
            with self.assertRaisesRegex(RuntimeError, 'mode/style changed'):
                self.io.capture()

    def test_capture_rejects_settings_drift(self):
        self.initialize()
        first = dict(self.backend.values)
        second = dict(first)
        second[next(iter(second))] = b'\xff'
        with patch.object(self.io, '_read_settings', side_effect=[first, second]):
            with self.assertRaisesRegex(RuntimeError, 'Settings changed'):
                self.io.capture()

    def test_kernel_double_read_and_hash(self):
        self.initialize()
        self.io.kernel_rows = [dict(r, sha256=hashlib.sha256(bytes(r['size'])).hexdigest()) for r in self.io.kernel_rows]
        self.assertEqual(len(self.io.kernel_capture()), 7)
        self.io.kernel_rows[0]['sha256'] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'Kernel guard differs'):
            self.io.kernel_capture()

    def test_property_write_exact_full_readback_and_sync(self):
        self.initialize()
        self.io.capture()
        key = next(iter(c.plan.SLOT_TARGET))
        self.io.write('property', key, b'\0', c.plan.SLOT_TARGET[key])
        self.assertEqual(self.backend.writes, [(key, c.plan.SLOT_TARGET[key])])
        self.io.sync_settings()
        self.assertEqual(self.backend.sync_count, 1)
        self.assertFalse(self.io.uncertain)
        self.io.write('property', key, c.plan.SLOT_TARGET[key], b'\0')
        self.assertEqual(self.backend.values[key], b'\0')

    def test_property_limits_and_changed_baseline_never_write(self):
        self.initialize()
        self.io.capture()
        key = next(iter(c.plan.SLOT_TARGET))
        for address, after in [(0x01070175, b'\0'), (key, b'\xff')]:
            with self.assertRaises(RuntimeError):
                self.io.write('property', address, b'\0', after)
        self.backend.values[0x01070175] = b'\xff'
        with self.assertRaisesRegex(RuntimeError, 'preimage changed'):
            self.io.write('property', key, b'\0', c.plan.SLOT_TARGET[key])
        self.assertFalse(self.backend.writes)

    def test_readonly_source_and_kernel_ranges_cannot_be_written(self):
        self.initialize()
        for address in (c.plan.SOURCE_READS[0][1], c.plan.SOURCE_READS[1][1],
                        self.io.kernel_rows[0]['address']):
            with self.assertRaisesRegex(RuntimeError, 'outside fixed installation'):
                self.io.write('native', address, bytes(4), b'1234')
        self.camera.writeMemory.assert_not_called()

    def test_uncertain_write_stops_all_further_writes_and_cleanup(self):
        ui = self.initialize()
        self.io.capture()
        self.backend.fail_write = True
        key = next(iter(c.plan.SLOT_TARGET))
        with self.assertRaisesRegex(RuntimeError, 'transport lost'):
            self.io.write('property', key, b'\0', c.plan.SLOT_TARGET[key])
        self.assertTrue(self.io.uncertain)
        with self.assertRaises(RuntimeError):
            self.io.write('property', key, b'\0', c.plan.SLOT_TARGET[key])
        with self.assertRaises(RuntimeError):
            self.io.cleanup()
        self.assertEqual(len(self.backend.writes), 1)
        ui.cleanup.assert_not_called()

    def test_uncertain_sync_stops_writes(self):
        self.initialize()
        self.io.capture()
        self.backend.fail_sync = True
        with self.assertRaisesRegex(RuntimeError, 'sync not acknowledged'):
            self.io.sync_settings()
        self.assertTrue(self.io.uncertain)

    def test_ui_augmentation_adds_fixed_restore(self):
        self.initialize()
        pair = dict(before=b'abcd', after=b'efgh')
        with patch.object(c.ui_templates, 'fill', return_value=b'fixed helper'):
            self.io.set_ui_inputs({'apply-35': pair})
        self.assertEqual(self.io.ui.inputs['restore-35'], dict(before=b'efgh', after=b'abcd'))

    def test_light_guard_avoids_firmware_hash_and_checks_source(self):
        self.initialize()
        self.io.capture()
        self.t.reset_mock()
        self.io.guard()
        self.t.hardware.assert_not_called()
        self.t.mounts.assert_not_called()
        self.t.ticks.assert_called_once_with(158)
        self.camera.readMemory.side_effect = lambda a, n: b'\xff' * n
        with self.assertRaisesRegex(RuntimeError, 'mode/style changed'):
            self.io.guard()

    def test_restore_plan_allows_saved_original_without_resetting_baseline(self):
        self.initialize()
        self.backend.values.update(c.plan.SLOT_TARGET)
        self.io.capture()
        current = dict(self.io._settings)
        original = dict(current)
        key = next(iter(c.plan.SLOT_TARGET))
        original[key] = b'\x03'
        state = c.plan.FrozenSnapshot(tuple(sorted(c.plan.SCOPE.items())), 'a' * 64,
                                     'previous-boot', (), tuple(sorted(original.items())), bytes(12), bytes(44))
        saved = c.plan.Plan('manifest', '{}', (), (state,))
        with patch.object(c.plan.Plan, 'validate', return_value={}) as validate:
            self.io.set_restore_plan(saved)
            validate.assert_called_once()
        self.assertEqual(self.io._settings, current)
        self.io.write('property', key, c.plan.SLOT_TARGET[key], b'\x03')
        self.assertEqual(self.backend.values[key], b'\x03')

    def test_restore_plan_rejects_foreign_body_and_arbitrary_mapping(self):
        self.initialize()
        with self.assertRaisesRegex(RuntimeError, 'validated fixed plan'):
            self.io.set_restore_plan(dict(c.plan.SLOT_TARGET))
        state = c.plan.FrozenSnapshot(tuple(sorted(c.plan.SCOPE.items())), 'b' * 64,
                                     'old-boot', (), tuple(c.plan.SLOT_TARGET.items()), bytes(12), bytes(44))
        with patch.object(c.plan.Plan, 'validate', return_value={}):
            with self.assertRaisesRegex(RuntimeError, 'another body'):
                self.io.set_restore_plan(c.plan.Plan('manifest', '{}', (), (state,)))

    def test_public_summary_contains_no_private_identifier_or_arrays(self):
        self.initialize()
        snapshot = self.io.capture()
        result = c.summary(snapshot)
        self.assertEqual(result['installation'], 'unsupported')
        self.assertNotIn('fingerprint', result)
        self.assertNotIn('boot_id', result)
        self.assertNotIn('regions', result)


if __name__ == '__main__':
    unittest.main()
