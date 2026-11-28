import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import runtime_package as package


class RuntimeTests(unittest.TestCase):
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
