"""Synthetic factory captures only; no complete Sony firmware or body backups."""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
import planning as data
import first_install_plan as install


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class FirstInstallTests(unittest.TestCase):
    def setUp(self):
        manifest = install.load_manifest()
        payloads = {name: bytes((i * 7 + 11) % 256 for i in range(size))
                    for name, (size, _) in data.FACTORY_REGIONS.items()}
        gamma = bytearray(payloads['gamma-creative-map'])
        gamma[24:26] = gamma[28:30] = b'\0\x0a'
        payloads['gamma-creative-map'] = bytes(gamma)
        chroma = payloads['config'][0x900:0x930]
        recipes, hashes = {}, {}
        for n, name in enumerate(('CC', 'RVP')):
            matrix = [100 + n + i for i in range(9)]
            grid = [(i + n) % 128 - 64 for i in range(1215)]
            recipe = dict(schema='sony-a7r3-fitted-look/1', name=name, matrix_s16=matrix,
                          grid_s7=grid, gamma_choice=[0, 10],
                          chroma_source=dict(region='config', offset=2304, size=48, sha256=sha(chroma)))
            record = bytearray(1296)
            record[:18] = struct.pack('<9h', *matrix)
            record[20:68] = chroma
            record[68:1283] = struct.pack('<1215b', *grid)
            record[1284:1286] = b'\0\x0a'
            hashes[name], recipes[name] = sha(record), recipe
        profile = {n: (len(b), sha(b)) for n, b in payloads.items()}
        for module, key, value in ((data, 'FACTORY_REGIONS', profile),
                                   (data, 'CHROMA_SHA256', sha(chroma)),
                                   (data, 'RECORD_SHA256', hashes)):
            mock = patch.object(module, key, value)
            mock.start()
            self.addCleanup(mock.stop)
        target = data.build_plan(payloads, recipes).apply(payloads)
        regions = {}
        for row in manifest['regions']:
            name, size = row['name'], row['captured_size']
            before = payloads.get(name, bytes((i * 13 + 1) % 256 for i in range(size)))
            after = target.get(name, before)
            if 'word_patches' in row:
                after = bytearray(before)
                for word in row['word_patches']:
                    at = word['payload_offset']
                    count = len(bytes.fromhex(word['after_hex']))
                    old = before[at:at + count]
                    new = bytes(b ^ 0x55 for b in old)
                    word['before_hex'], word['after_hex'] = old.hex(), new.hex()
                    after[at:at + count] = new
                after = bytes(after)
            elif 'after_hex' in row:
                after = bytes(b ^ 0x55 for b in before)
                row['after_hex'] = after.hex()
            row['factory_sha256'], row['target_sha256'] = sha(before), sha(after)
            offset = row['captured_address'] - row['address']
            regions[name] = b'\xa5' * offset + before + b'\x5a' * (row['size'] - size - offset)
        settings = {**install.REQUIRED_SETTINGS, **{k: b'\x03' for k in install.SLOT_TARGET}, 0x999: b'ab'}
        layout = {str(k): len(v) for k, v in settings.items()}
        for key, value in (('SETTINGS_COUNT', len(settings)),
                           ('SETTINGS_LAYOUT_SHA256', sha(install._canonical(layout)))):
            mock = patch.object(install, key, value)
            mock.start()
            self.addCleanup(mock.stop)
        mock = patch.object(install, 'load_manifest', return_value=manifest)
        mock.start()
        self.addCleanup(mock.stop)
        self.recipes = recipes
        self.manifest = manifest
        self.snapshot = dict(identity=dict(install.SCOPE), fingerprint='a' * 64,
                             boot_id='synthetic-boot', regions=regions, settings=settings,
                             scene=struct.pack('<3I', 3, 0, 7), style=bytes(44))

    def build(self):
        return install.build_plan(self.snapshot, copy.deepcopy(self.snapshot), self.recipes)

    def test_complete_plan_order_and_exact_prefix_undo(self):
        plan = self.build()
        self.assertEqual(plan.classify(self.snapshot), 0)
        self.assertEqual(plan.summary()['memory_bytes'], 9054)
        phases = [s.phase for s in plan.steps]
        self.assertEqual(phases, sorted(phases, key=['recipe-data', 'native-routing', 'name-cave', 'slot-settings', 'ui-publication'].index))
        for step in plan.steps:
            if step.domain == 'native':
                self.assertEqual(step.address % 4, 0)
                self.assertEqual(len(step.before), 4)
                self.assertEqual(len(step.after), 4)
        self.assertEqual(plan.steps[-1].region, 'names-entry')
        for i in (0, 10, len(plan.steps) // 2, len(plan.steps) - 1):
            start = plan.states[i].as_dict()
            end = plan.advance(start, i)
            self.assertEqual(plan.undo(end, i + 1), start)
        self.assertEqual(dict(plan.states[-1].settings), {**self.snapshot['settings'], **install.SLOT_TARGET})

    def test_alignment_neighbours_and_standard_sources_preserved(self):
        plan = self.build()
        after = dict(plan.states[-1].regions)
        for row in self.manifest['regions']:
            before = self.snapshot['regions'][row['name']]
            offset = row['captured_address'] - row['address']
            end = offset + row['captured_size']
            self.assertEqual(after[row['name']][:offset], before[:offset])
            self.assertEqual(after[row['name']][end:], before[end:])
        for name in ('table0', 'gamma-normal-map', 'gamma-creative-map'):
            self.assertEqual(after[name], self.snapshot['regions'][name])
        self.assertEqual(plan.states[-1].scene, self.snapshot['scene'])
        self.assertEqual(plan.states[-1].style, self.snapshot['style'])

    def test_unknown_preimage_and_nonidentical_double_capture_rejected(self):
        for name in ('config', 'table1', 'selector-branches', 'names-entry'):
            bad = copy.deepcopy(self.snapshot)
            raw = bad['regions'][name]
            row = next(r for r in self.manifest['regions'] if r['name'] == name)
            at = row['captured_address'] - row['address']
            bad['regions'][name] = raw[:at] + bytes([raw[at] ^ 1]) + raw[at + 1:]
            with self.assertRaises((install.InstallPlanError, data.PlanError)):
                install.build_plan(bad, bad, self.recipes)
            with self.assertRaises(install.InstallPlanError):
                install.build_plan(self.snapshot, bad, self.recipes)

    def test_wrong_context_and_missing_settings_rejected(self):
        for field, value in (('scene', struct.pack('<3I', 1, 0, 7)),
                             ('fingerprint', ''), ('style', b'\x01' + bytes(43))):
            bad = copy.deepcopy(self.snapshot)
            bad[field] = value
            with self.assertRaises(install.InstallPlanError): install.build_plan(bad, bad, self.recipes)
        bad = copy.deepcopy(self.snapshot)
        del bad['settings'][0x999]
        with self.assertRaises(install.InstallPlanError): install.build_plan(bad, bad, self.recipes)

    def test_unknown_change_during_apply_or_rollback_refused(self):
        plan = self.build()
        for index in (0, len(plan.steps)):
            bad = plan.states[index].as_dict()
            bad['settings'][0x999] = b'cd'
            with self.assertRaises(install.InstallPlanError): plan.classify(bad)
        bad = plan.states[1].as_dict()
        bad['boot_id'] = 'different-boot'
        with self.assertRaises(install.InstallPlanError): plan.undo(bad, 1)
        with self.assertRaises(install.InstallPlanError): plan.advance(plan.states[1].as_dict(), 0)

    def test_modified_plan_rejected(self):
        plan = self.build()
        bad = replace(plan, steps=(replace(plan.steps[0], address=0),) + plan.steps[1:])
        with self.assertRaises(install.InstallPlanError): bad.advance(self.snapshot, 0)


if __name__ == '__main__':
    unittest.main()
