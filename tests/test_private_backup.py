import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import private_backup as backup
import color_sources


class PrivateBackupTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = dict(identity={'model': 'test'}, fingerprint='a' * 64,
                             boot_id='test', regions={'one': b'\0\xff'},
                             settings={123: b'\1'}, scene=b'\2', style=b'\3')
        self.snapshot['regions'].update({r['name']:bytes(r['size'])
            for r in backup.first_install_plan.required_regions() if r['name'] in color_sources.BLOCKS})
        self.sources = {k: bytes(size) for k, (_, size) in color_sources.BLOCKS.items()}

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
            backup.save(path, self.snapshot, b'original', None, self.sources)
            self.assertEqual(backup.load(path, 'a' * 64), ('plan', b'original', None))
            self.assertEqual(backup.load_color_sources(path, 'a' * 64), self.sources)
            with self.assertRaises(ValueError): backup.load(path, 'b' * 64)
            with self.assertRaises(FileExistsError): backup.save(path, self.snapshot, b'original', None, self.sources)
            value = json.loads(path.read_bytes())
            value['payload']['startup_hex'] = b'changed'.hex()
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError): backup.load(path, 'a' * 64)

    def test_legacy_receipt_is_readable_but_not_usable_for_automatic_source_restore(self):
        import hashlib
        with tempfile.TemporaryDirectory() as directory, patch.object(backup.first_install_plan,'build_plan',return_value='plan'):
            path=Path(directory)/'private.json'
            backup.save(path,self.snapshot,b'original',None,self.sources)
            value=json.loads(path.read_bytes());payload=value['payload']
            payload['schema']=backup.LEGACY_SCHEMA;del payload['color_sources']
            value['sha256']=hashlib.sha256(backup.canonical(payload)).hexdigest()
            path.write_bytes(backup.canonical(value))
            self.assertEqual(backup.load(path,'a'*64),('plan',b'original',None))
            with self.assertRaisesRegex(ValueError,'旧版备份'):
                backup.load_color_sources(path,'a'*64)

    def test_source_prefix_mismatch_rejected_before_creating_receipt(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(backup.first_install_plan,'build_plan',return_value='plan'):
            path=Path(directory)/'private.json';bad=dict(self.sources)
            bad['config']=b'x'+bad['config'][1:]
            with self.assertRaisesRegex(RuntimeError,'original RAM'):
                backup.save(path,self.snapshot,b'original',None,bad)
            self.assertFalse(path.exists())


if __name__ == '__main__': unittest.main()
