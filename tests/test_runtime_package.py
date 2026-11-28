import pathlib
import hashlib
import json
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import runtime_package as package


class RuntimeTests(unittest.TestCase):
    def test_completion_sound_uses_the_same_target_as_reconstruction(self):
        files = package.static_resources()
        worker, runner, bridge = (files[n].decode('ascii') for n in ('worker.sh', 'runner.sh', 'bridge.sh'))
        revision = json.loads((package.ROOT.parent / 'ui_templates/public-two-slot-revision.json').read_bytes())
        sound = re.findall(r'file_ok "\$W/run/complete\.bin" (\d+) ([0-9a-f]{32}); then', worker)
        completed = re.findall(r'36\) file_ok "\$R/complete\.bin" (\d+) ([0-9a-f]{32}) ;;', runner)
        self.assertEqual(sound, [('9054', revision['target9054_md5'])])
        self.assertEqual(completed, sound)
        self.assertIn('whole 36 && whole 36 || fail final', runner)
        self.assertEqual(revision['runtime_manifest_sha256'], package.MANIFEST_SHA256)
        # A corrected sound gate must also remain reachable through the pinned
        # bridge -> worker -> runner chain, including the cached runner copy.
        for script, name in ((bridge, 'worker.sh'), (worker, 'runner.sh')):
            pins = re.findall(r'file_ok "\$(?:P|W/pkg)/' + re.escape(name)
                              + r'" (\d+) ([0-9a-f]{32})', script)
            self.assertTrue(pins)
            self.assertEqual(set(pins), {(str(len(files[name])), hashlib.md5(files[name]).hexdigest())})

    def test_static_files_and_expected_complete_inventory(self):
        files = package.static_resources()
        self.assertEqual(set(files), set(package.STATIC))
        manifest = package.manifest()
        self.assertEqual(len(manifest['files']), 18)
        self.assertFalse(manifest['standalone_installer'])
        self.assertTrue(manifest['device_inputs_required'])

    def test_missing_or_extra_inputs_refused(self):
        with self.assertRaises(ValueError):
            package.assemble({}, {})
        with self.assertRaises(ValueError):
            package.assemble(dict(apply={}, restore={}), {})
        with self.assertRaises(ValueError):
            package.assemble(dict(apply={'guard': b'', 'words': b''}, restore={}),
                             {k: {} for k in package.UI})


if __name__ == '__main__':
    unittest.main()
