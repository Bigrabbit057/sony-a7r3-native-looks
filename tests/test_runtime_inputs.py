"""Offline input contract checks; optional local fixture never checked into git.

R3_RUNTIME_INPUT_FIXTURE may name a directory containing regions/<name>.bin and
kernel/<name>.bin captured by the caller. Do not publish these original bytes.
"""
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import runtime_inputs as ri
import runtime_package


class RuntimeInputsTests(unittest.TestCase):
    def test_pinned_layout_is_complete(self):
        m = ri.manifest()
        self.assertEqual(len(m['regions']), 17)
        self.assertEqual(sum(r['size'] for r in m['regions']), 9054)
        self.assertEqual(sum(r['size'] for r in m['regions'][:12]), 8732)
        self.assertEqual(sum(r['size'] for r in m['kernel_regions']), 1784)
        self.assertEqual(len(m['native_steps']), 31)
        for r in m['regions']:
            self.assertNotIn('before_hex', r)
            self.assertNotIn('after_hex', r)
            self.assertNotIn('word_patches', r)

    def test_incomplete_input_refused(self):
        with self.assertRaises(ValueError):
            ri.derive({}, {}, {})

    def test_zero_arrays_not_accepted_as_factory(self):
        m = ri.manifest()
        regions = {r['name']: bytes(r['size']) for r in m['regions']}
        kernel = {r['name']: bytes(r['size']) for r in m['kernel_regions']}
        with self.assertRaises(ValueError):
            ri.derive(regions, kernel, {'CC': {}, 'RVP': {}})

    def test_public_name_scope(self):
        m = ri.manifest()
        row = next(r for r in m['regions'] if r['name'] == 'names')
        raw = ri._replacement(row, bytes(200))
        self.assertEqual(raw[38:40], b'\x02\x28')
        self.assertEqual(raw[-64:], bytes(64))
        self.assertEqual(raw[104:107], b'CC\0')
        self.assertEqual(raw[120:124], b'RVP\0')

    @unittest.skipUnless(os.environ.get('R3_RUNTIME_INPUT_FIXTURE'), 'Local original fixture not supplied')
    def test_local_fixture_and_single_byte_corruption(self):
        f = Path(os.environ['R3_RUNTIME_INPUT_FIXTURE'])
        m = ri.manifest()
        regions = {r['name']: (f / 'regions' / (r['name'] + '.bin')).read_bytes() for r in m['regions']}
        kernel = {r['name']: (f / 'kernel' / (r['name'] + '.bin')).read_bytes() for r in m['kernel_regions']}
        recipes = {n: json.loads((ROOT / 'recipes' / (n + '.json')).read_bytes()) for n in ('CC', 'RVP')}
        native, ui = ri.derive(regions, kernel, recipes)
        self.assertEqual(len(runtime_package.assemble(native, ui)), 18)
        for container in ('regions', 'kernel'):
            source = regions if container == 'regions' else kernel
            for name, data in source.items():
                changed = dict(source)
                changed[name] = bytes([data[0] ^ 1]) + data[1:]
                with self.subTest(container=container, name=name), self.assertRaises(ValueError):
                    ri.derive(changed if container == 'regions' else regions,
                              changed if container == 'kernel' else kernel, recipes)


if __name__ == '__main__':
    unittest.main()
