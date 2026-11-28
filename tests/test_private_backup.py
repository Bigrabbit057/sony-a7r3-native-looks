import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import private_backup as backup


class PrivateBackupTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = dict(identity={'model': 'test'}, fingerprint='a' * 64,
                             boot_id='test', regions={'one': b'\0\xff'},
                             settings={123: b'\1'}, scene=b'\2', style=b'\3')

    def test_snapshot_roundtrip(self):
        self.assertEqual(backup.decode_snapshot(backup.encode_snapshot(self.snapshot)), self.snapshot)

    def test_noncanonical_and_missing_fields_rejected(self):
        raw = backup.encode_snapshot(self.snapshot)
        raw['regions']['one'] = '00FF'
        with self.assertRaises(ValueError): backup.decode_snapshot(raw)
        raw.pop('scene')
        with self.assertRaises(ValueError): backup.decode_snapshot(raw)

    def test_bound_receipt_integrity_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(backup.first_install_plan, 'build_plan', return_value='plan'):
            path = Path(directory) / 'private.json'
            backup.save(path, self.snapshot, b'original', None)
            self.assertEqual(backup.load(path, 'a' * 64), ('plan', b'original', None))
            with self.assertRaises(ValueError): backup.load(path, 'b' * 64)
            with self.assertRaises(FileExistsError): backup.save(path, self.snapshot, b'original', None)
            value = json.loads(path.read_bytes())
            value['payload']['startup_hex'] = b'changed'.hex()
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError): backup.load(path, 'a' * 64)


if __name__ == '__main__': unittest.main()
