"""Injected in-memory transport only; never connects to a camera."""
import copy
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1]))
import installer_transaction as tx
import test_first_install_plan as fixtures


class FakeIO:
    def __init__(self, snapshot, rows):
        self.snapshot = copy.deepcopy(snapshot)
        self.rows = rows
        self.events = []
        self.writes = []
        self.syncs = 0
        self.captures = 0
        self.uncertain = False
        self.fail_at = None
        self.failure_kind = None
        self.guard_calls = 0
        self.fail_sync = None

    def capture(self):
        self.captures += 1
        return copy.deepcopy(self.snapshot)

    def guard(self):
        self.guard_calls += 1
        return True

    def record(self, event, details):
        self.events.append((event, details))

    def sync_settings(self):
        self.syncs += 1
        if self.syncs == self.fail_sync:
            raise RuntimeError('injected sync failure')

    def _locate(self, domain, address, size):
        return next((r, address - r['address']) for r in self.rows
                    if r['domain'] == domain and r['address'] <= address
                    and address + size <= r['address'] + r['size'])

    def read(self, domain, address, size):
        if domain == 'property':
            return self.snapshot['settings'][address]
        row, offset = self._locate(domain, address, size)
        return self.snapshot['regions'][row['name']][offset:offset + size]

    def write(self, domain, address, before, after):
        assert self.read(domain, address, len(before)) == before
        self.writes.append((domain, address, before, after))
        fail = len(self.writes) == self.fail_at
        if fail and self.failure_kind == 'before':
            raise RuntimeError('injected failure before transfer')
        value = after
        if fail and self.failure_kind == 'partial':
            value = bytes([after[0] ^ 0x7f]) + after[1:]
        if domain == 'property':
            self.snapshot['settings'][address] = value
        else:
            row, offset = self._locate(domain, address, len(before))
            raw = self.snapshot['regions'][row['name']]
            self.snapshot['regions'][row['name']] = raw[:offset] + value + raw[offset + len(before):]
        if fail:
            if self.failure_kind == 'uncertain':
                self.uncertain = True
                raise RuntimeError('adapter uncertain')
            if self.failure_kind == 'explicit-uncertain':
                raise tx.OutcomeUncertain('explicit no further writes')
            if self.failure_kind == 'changed-boot':
                self.snapshot['boot_id'] = 'new-boot-during-transfer'
            raise RuntimeError('injected failure after transfer')


class InstallerTransactionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.FirstInstallTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.plan = self.fixture.build()
        self.io = FakeIO(self.fixture.snapshot, self.fixture.manifest['regions'])

    def test_success_and_explicit_restore(self):
        result = tx.execute(self.plan, self.io)
        self.assertTrue(result['ok'])
        self.assertTrue(result['applied'])
        self.assertFalse(result['cold_boot_verified'])
        self.assertEqual(self.io.snapshot, self.plan.states[-1].as_dict())
        self.assertEqual(self.io.syncs, 2)
        self.assertGreaterEqual(self.io.captures, 10)
        forward = list(self.io.writes)
        result = tx.restore(self.plan, self.io)
        self.assertTrue(result['restored'])
        self.assertEqual(self.io.snapshot, self.fixture.snapshot)
        self.assertEqual(self.io.syncs, 4)
        self.assertEqual(self.io.writes[len(forward):], [(d, a, after, before) for d, a, before, after in reversed(forward)])

    def test_restore_checkpoint_records_rejected_capture_and_stops(self):
        io = FakeIO(self.plan.states[-1].as_dict(), self.fixture.manifest['regions'])
        rebound = tx.rebind_for_restore(self.plan, io.snapshot, copy.deepcopy(io.snapshot))
        capture = io.capture
        rejected = {}

        def mismatch():
            snapshot = capture()
            if io.captures == 4:  # First reverse phase has just finished.
                snapshot['boot_id'] = 'unexpected-boot'
                snapshot['regions']['config'] = bytes([snapshot['regions']['config'][0] ^ 1]) + snapshot['regions']['config'][1:]
                snapshot['settings'][0x999] = b'XY'
                rejected.update(copy.deepcopy(snapshot))
            return snapshot

        io.capture = mismatch
        result = tx.restore(rebound, io)
        self.assertTrue(result['needs_recovery'])
        self.assertEqual(io.captures, 4)  # No diagnostic re-read or retry.
        phase_writes = sum(s.phase == self.plan.steps[-1].phase for s in self.plan.steps)
        self.assertEqual(len(io.writes), phase_writes)
        events = [d for name, d in io.events if name == 'checkpoint_mismatch']
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['index'], len(self.plan.steps) - phase_writes)
        changes = {(d['group'], d['key']): d for d in events[0]['differences']}
        self.assertEqual(set(changes), {('fields', 'boot_id'), ('regions', 'config'), ('settings', '0x00000999')})
        self.assertEqual(changes['regions', 'config']['actual']['sha256'],
                         hashlib.sha256(rejected['regions']['config']).hexdigest())
        expected = rebound.states[events[0]['index']].as_dict()
        self.assertEqual(changes['regions', 'config']['expected']['sha256'],
                         hashlib.sha256(expected['regions']['config']).hexdigest())
        self.assertEqual(changes['settings', '0x00000999']['actual']['sha256'], hashlib.sha256(b'XY').hexdigest())
        self.assertNotIn('raw', str(events[0]))

    def test_checkpoint_diagnostic_failure_preserves_original_error(self):
        self.io.snapshot['boot_id'] = 'unexpected-boot'
        try:
            self.plan.classify(self.io.snapshot)
        except BaseException as exc:
            expected_error = (type(exc), str(exc))

        def broken_journal(event, details):
            self.assertEqual(event, 'checkpoint_mismatch')
            raise OSError('diagnostic journal unavailable')

        self.io.record = broken_journal
        with self.assertRaises(expected_error[0]) as caught:
            tx._checkpoint(self.plan, self.io, 0)
        self.assertEqual(str(caught.exception), expected_error[1])
        self.assertEqual(self.io.captures, 1)
        self.assertEqual(self.io.writes, [])

    def test_fail_before_and_after_known_word_rolls_back(self):
        for kind in ('before', 'after'):
            with self.subTest(kind=kind):
                io = FakeIO(self.fixture.snapshot, self.fixture.manifest['regions'])
                io.fail_at, io.failure_kind = 12, kind
                result = tx.execute(self.plan, io)
                self.assertFalse(result['ok'])
                self.assertTrue(result['restored'])
                self.assertFalse(result['needs_recovery'])
                self.assertEqual(io.snapshot, self.fixture.snapshot)

    def test_unknown_partial_boot_change_and_uncertain_refuse_rollback(self):
        for kind in ('partial', 'changed-boot', 'uncertain', 'explicit-uncertain'):
            with self.subTest(kind=kind):
                io = FakeIO(self.fixture.snapshot, self.fixture.manifest['regions'])
                io.fail_at, io.failure_kind = 12, kind
                result = tx.execute(self.plan, io)
                self.assertTrue(result['needs_recovery'])
                self.assertFalse(result['restored'])
                self.assertEqual(len(io.writes), 12)

    def test_property_sync_failure_restores_original_properties(self):
        self.io.fail_sync = 2
        result = tx.execute(self.plan, self.io)
        self.assertTrue(result['restored'])
        self.assertEqual(self.io.snapshot, self.fixture.snapshot)
        self.assertEqual(self.io.syncs, 4)

    def test_unavailable_intent_journal_stops_before_write(self):
        def record(event, details):
            if event == 'write_intent':
                raise OSError('disk full')
        self.io.record = record
        result = tx.execute(self.plan, self.io)
        self.assertFalse(result['applied'])
        self.assertEqual(self.io.writes, [])
        self.assertEqual(self.io.snapshot, self.fixture.snapshot)

    def test_already_installed_is_not_automatically_uninstalled(self):
        io = FakeIO(self.plan.states[-1].as_dict(), self.fixture.manifest['regions'])
        result = tx.execute(self.plan, io)
        self.assertEqual(result['status'], 'rejected-before-write')
        self.assertFalse(result['restored'])
        self.assertEqual(io.writes, [])
        self.assertEqual(io.snapshot, self.plan.states[-1].as_dict())

    def test_uninstall_rebind_keeps_current_non_slot_settings_and_boot(self):
        current = self.plan.states[-1].as_dict()
        current['boot_id'] = 'later-boot'
        current['settings'][0x999] = b'XY'  # representative unrelated WB/exposure setting
        rebound = tx.rebind_for_restore(self.plan, current, copy.deepcopy(current))
        io = FakeIO(current, self.fixture.manifest['regions'])
        receipt = tx.restore(rebound, io)
        self.assertTrue(receipt['restored'])
        self.assertEqual(io.snapshot['regions'], self.fixture.snapshot['regions'])
        self.assertEqual(io.snapshot['boot_id'], 'later-boot')
        self.assertEqual(io.snapshot['settings'][0x999], b'XY')
        for key in tx.first.SLOT_TARGET:
            self.assertEqual(io.snapshot['settings'][key], self.fixture.snapshot['settings'][key])
        with self.assertRaises(tx.TransactionError):
            other = copy.deepcopy(current)
            other['fingerprint'] = 'b' * 64
            tx.rebind_for_restore(self.plan, other, other)


if __name__ == '__main__':
    unittest.main()
