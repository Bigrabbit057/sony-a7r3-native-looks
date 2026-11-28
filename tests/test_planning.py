"""Synthetic data only: no Sony firmware arrays or private captures."""
import copy
from dataclasses import replace
import hashlib
import importlib.util
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('native_looks_planning', Path(__file__).parents[1] / 'planning.py')
p = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = p
spec.loader.exec_module(p)


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.regions = {name: bytes((i * 17 + 5) % 256 for i in range(size))
                        for name, (size, _) in p.FACTORY_REGIONS.items()}
        gamma = bytearray(self.regions['gamma-creative-map'])
        gamma[24:26] = gamma[28:30] = b'\0\x0a'
        self.regions['gamma-creative-map'] = bytes(gamma)
        sha = lambda b: hashlib.sha256(b).hexdigest()
        chroma = self.regions['config'][0x900:0x930]
        self.recipes, hashes = {}, {}
        for n, name in enumerate(('CC', 'RVP')):
            recipe = dict(schema='sony-a7r3-fitted-look/1', name=name,
                          matrix_s16=[100 + n + i for i in range(9)],
                          grid_s7=[(i + n) % 128 - 64 for i in range(1215)],
                          gamma_choice=[0, 10],
                          chroma_source=dict(region='config', offset=2304, size=48, sha256=sha(chroma)))
            body = bytearray(1296)
            body[:18] = struct.pack('<9h', *recipe['matrix_s16'])
            body[20:68] = chroma
            body[68:1283] = struct.pack('<1215b', *recipe['grid_s7'])
            body[1284:1286] = b'\0\x0a'
            hashes[name] = sha(body)
            self.recipes[name] = recipe
        profile = {name: (len(b), sha(b)) for name, b in self.regions.items()}
        for key, value in (('FACTORY_REGIONS', profile), ('CHROMA_SHA256', sha(chroma)), ('RECORD_SHA256', hashes)):
            mock = patch.object(p, key, value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_layout_and_exact_rollback(self):
        plan = p.build_plan(self.regions, self.recipes)
        after = plan.apply(self.regions)
        self.assertEqual(plan.rollback(after), self.regions)
        self.assertEqual(after['config'][0x150:0x160], self.regions['config'][0x150:0x160])
        self.assertEqual(len(plan.patches), 6)
        for name in set(self.regions) - {'config', 'table1', 'table2'}:
            self.assertEqual(after[name], self.regions[name])
        allowed = set(range(0x2d8, 0x2ea)) | set(range(0x2ea, 0x2fc)) | set(range(0xb70, 0xba0)) | set(range(0xba0, 0xbd0))
        changed = {i for i, (a, b) in enumerate(zip(self.regions['config'], after['config'])) if a != b}
        self.assertLessEqual(changed, allowed)
        self.assertEqual(after['config'][0xb70:0xba0], self.regions['config'][0x900:0x930])

    def test_wrong_factory_hash_size_extra_missing_and_mutable(self):
        for kind in ('hash', 'size', 'extra', 'missing', 'mutable'):
            with self.subTest(kind=kind):
                bad = dict(self.regions)
                if kind == 'hash': bad['config'] = bytes([bad['config'][0] ^ 1]) + bad['config'][1:]
                if kind == 'size': bad['config'] = bad['config'][:-1]
                if kind == 'extra': bad['other'] = b''
                if kind == 'missing': del bad['table0']
                if kind == 'mutable': bad['config'] = bytearray(bad['config'])
                with self.assertRaises(p.PlanError): p.build_plan(bad, self.recipes)

    def test_recipe_tamper_and_bounds(self):
        changes = [('matrix_s16', 0, 32768), ('matrix_s16', 0, True),
                   ('matrix_s16', 0, 101), ('grid_s7', 0, -65),
                   ('grid_s7', 0, 64), ('grid_s7', 0, 0.0), ('gamma_choice', 1, 9)]
        for field, at, value in changes:
            with self.subTest(field=field, value=value):
                recipes = copy.deepcopy(self.recipes)
                recipes['CC'][field][at] = value
                with self.assertRaises(p.PlanError): p.build_plan(self.regions, recipes)
        for offset in (-1, 4608, 0, True):
            recipes = copy.deepcopy(self.recipes)
            recipes['CC']['chroma_source']['offset'] = offset
            with self.assertRaises(p.PlanError): p.build_plan(self.regions, recipes)

    def test_repeated_apply_and_unknown_rollback_refused(self):
        plan = p.build_plan(self.regions, self.recipes)
        after = plan.apply(self.regions)
        with self.assertRaises(p.PlanError): plan.apply(after)
        with self.assertRaises(p.PlanError): plan.rollback(self.regions)
        for method, state in ((plan.apply, self.regions), (plan.rollback, after)):
            bad = dict(state)
            bad['table0'] = bytes([bad['table0'][0] ^ 1]) + bad['table0'][1:]
            with self.assertRaises(p.PlanError): method(bad)

    def test_plan_payload_and_patch_tamper_refused(self):
        plan = p.build_plan(self.regions, self.recipes)
        first = plan.patches[0]
        for altered in (replace(plan, after=plan.before),
                        replace(plan, patches=(replace(first, offset=99999),) + plan.patches[1:]),
                        replace(plan, patches=plan.patches[:-1]),
                        replace(plan, recipes_json='{}'),
                        replace(plan, before=plan.before + (plan.before[0],))):
            with self.assertRaises(p.PlanError): altered.apply(self.regions)

    def test_caller_mutation_cannot_change_plan(self):
        plan = p.build_plan(self.regions, self.recipes)
        expected = plan.apply(self.regions)
        self.recipes['CC']['grid_s7'][0] = 12
        self.assertEqual(plan.apply(self.regions), expected)
        expected['config'] = b''
        self.assertNotEqual(plan.apply(self.regions)['config'], b'')


if __name__ == '__main__':
    unittest.main()
