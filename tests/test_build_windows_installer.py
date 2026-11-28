"""Offline build checks: never execute PyInstaller or import device transports."""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch

import build_windows_installer as b


class BuildTests(unittest.TestCase):
    def test_prerelease_is_explicit_and_does_not_claim_full_acceptance(self):
        with patch.object(b,'sha',return_value='digest'):
            result=b.receipt(Path('preview.zip'),1,acceptance=True,prerelease='0.1.0-preview.1')
            self.assertTrue(result['public_release'])
            self.assertFalse(result['device_acceptance_complete'])
            self.assertEqual(result['release_channel'],'prerelease')
            with self.assertRaises(ValueError):b.receipt(Path('x'),1,prerelease='0.1.0-preview.1')
            with self.assertRaises(ValueError):b.receipt(Path('x'),1,acceptance=True,prerelease='../bad')

    def test_fixed_inputs_exist(self):
        paths = b.checked_inputs()
        self.assertIn('capture.py', paths)
        self.assertIn('installer_device.py', paths)
        self.assertIn('runtime/launcher/launch.elf', paths)
        self.assertIn('support/property-sizes.json', paths)
        self.assertIn('transport_vendor/read_session.py', paths)
        self.assertIn('THIRD_PARTY_LICENSES/python-sha1/LICENSE.txt', paths)

    def test_no_recursive_user_or_private_inputs(self):
        names = b.source_names()
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertNotIn('..', Path(name).parts)
            self.assertFalse(set(Path(name).parts) & {'private', 'backups', '.git', '.venv', '__pycache__'})
            self.assertNotIn(Path(name).suffix.lower(), ('.arw', '.jpg', '.log', '.exe', '.zip', '.dll'))
        self.assertNotIn('preview.py', names)
        self.assertNotIn('build_windows.py', names)

    def test_missing_inputs_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(RuntimeError, 'Missing or escaped'):
                b.checked_inputs(Path(d))

    def test_command_is_inspect_only_with_own_usb_hook(self):
        source, out = Path('source'), Path('out')
        cmd = b.build_command(source, out)
        self.assertEqual(cmd[-1], str(source / 'inspect_app.py'))
        self.assertEqual(cmd[cmd.index('--name') + 1], 'NativeLooksDeviceCheck')
        self.assertEqual(cmd[cmd.index('--additional-hooks-dir') + 1], str(source / 'hooks'))
        self.assertIn('usb.backend.libusb0', cmd)
        for backend in ('usb.backend.libusb1', 'usb.backend.openusb'):
            self.assertIn(backend, cmd)
            self.assertEqual(cmd[cmd.index(backend) - 1], '--hidden-import')
        self.assertIn('Cryptodome.Hash.SHA256', cmd)
        self.assertNotIn('--collect-all', cmd)
        self.assertNotIn('--collect-submodules', cmd)
        self.assertEqual(cmd.count('--add-data'), len(b.resource_names()))

    def test_usb_hook_does_not_probe(self):
        source = (b.ROOT / 'hooks/hook-usb.py').read_text('utf-8')
        tree = ast.parse(source)
        self.assertFalse(any(isinstance(node, ast.Call) for node in ast.walk(tree)))
        self.assertEqual(b.build_environment()['PYINSTALLER_USB_HOOK_SKIP_PYUSB_DISCOVERY'], '1')

    def test_acceptance_requires_separate_build_switch_and_name(self):
        command = b.build_command(Path('source'), Path('out'), acceptance=True)
        self.assertEqual(command[-1], str(Path('source') / 'installer_acceptance_app.py'))
        self.assertEqual(command[command.index('--name') + 1], 'NativeLooksInstallerAcceptance')

    def test_build_module_does_not_import_camera_or_usb(self):
        tree = ast.parse((b.ROOT / 'build_windows_installer.py').read_text('utf-8'))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module.split('.')[0])
        self.assertFalse(imported & {'usb', 'app', 'camera_io', 'capture', 'hardware', 'transport_vendor'})

    def test_existing_output_never_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'build'
            b.create_destination(out)
            marker = out / 'keep'
            marker.write_bytes(b'keep')
            with self.assertRaisesRegex(RuntimeError, 'Output exists'):
                b.create_destination(out)
            self.assertEqual(marker.read_bytes(), b'keep')

    def test_license_collection_and_version_check(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'LICENSE.txt').write_text('python')
            (root / 'LICENSE.rst').write_text('dep')
            def dist(name):
                return Mock(version=b.DEPENDENCIES[name], files=[Path('LICENSE.rst')],
                            locate_file=lambda _: root / 'LICENSE.rst')
            licenses = b.dependency_licenses(dist, root)
            self.assertEqual(len(licenses), len(b.DEPENDENCIES) + 1)
            bad = Mock(version='other', files=[])
            with self.assertRaisesRegex(RuntimeError, 'require'):
                b.dependency_licenses(lambda _: bad, root)

    def test_missing_license_fails(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'LICENSE.txt').write_text('python')
            with self.assertRaisesRegex(RuntimeError, 'full license files missing'):
                b.dependency_licenses(lambda name: Mock(version=b.DEPENDENCIES[name], files=[]), root)

    def test_receipt_does_not_claim_device_validation(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'test.zip'
            path.write_bytes(b'zip')
            result = b.receipt(path, 10)
            self.assertEqual(result['zip_sha256'], hashlib.sha256(b'zip').hexdigest())
            for key in ('camera_accessed_by_build', 'real_installation_enabled',
                        'device_acceptance_complete', 'public_release'):
                self.assertIs(result[key], False)

    def test_real_source_process_startup_no_camera(self):
        with tempfile.TemporaryDirectory() as d:
            report = Path(d) / 'startup.json'
            subprocess.run([sys.executable, str(b.ROOT / 'inspect_app.py'),
                            '--startup-check', str(report)], check=True, timeout=20)
            result = json.loads(report.read_text('utf-8'))
            self.assertTrue(result['ok'])
            self.assertEqual(result['usb_calls'], 0)
            self.assertTrue(result['install_preview_rejected'])
            self.assertEqual(list(Path(d).glob('*.tmp')), [])

    def test_frozen_runner_rejects_source_only_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            report = Path(d) / 'startup.json'
            report.write_text(json.dumps(dict(ok=True, frozen=False, usb_calls=0)))
            with patch.object(b.subprocess, 'run') as execute:
                with self.assertRaisesRegex(RuntimeError, 'Frozen startup smoke failed'):
                    b.run_frozen_smoke(Path('app.exe'), report)
                self.assertEqual(execute.call_args.args[0][1], '--startup-smoke')

    def test_acceptance_process_startup_is_offline(self):
        with tempfile.TemporaryDirectory() as d:
            report = Path(d) / 'startup.json'
            subprocess.run([sys.executable, str(b.ROOT / 'installer_acceptance_app.py'),
                            '--startup-check', str(report)], check=True, timeout=20)
            result = json.loads(report.read_text('utf-8'))
            self.assertTrue(result['ok'])
            self.assertTrue(result['real_installation_enabled'])
            self.assertEqual(result['usb_calls'], 0)
            self.assertTrue(result['install_preview_rejected'])

    def test_inspect_entry_cannot_be_switched_to_install(self):
        result = subprocess.run([sys.executable, str(b.ROOT / 'inspect_app.py'),
                                 '--installer-acceptance', '--no-browser'],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 2)

    def test_complete_packaging_flow_preserves_application_root(self):
        # Exercise every copy loop and final ZIP creation, with only compilation
        # and executable launch substituted. No camera or build tools execute.
        for acceptance in (False, True):
            with self.subTest(acceptance=acceptance), tempfile.TemporaryDirectory() as d:
                out = Path(d) / 'new-build'
                expected = b.ACCEPTANCE_NAME if acceptance else b.NAME
                def compile_fixture(command, **kwargs):
                    app_name = command[command.index('--name') + 1]
                    target = Path(command[command.index('--distpath') + 1]) / app_name
                    target.mkdir(parents=True)
                    (target / (app_name + '.exe')).write_bytes(b'offline fake executable')
                argv = ['build', '--output', str(out)] + (['--acceptance'] if acceptance else [])
                with patch.object(b.sys, 'argv', argv), patch.object(b.sys, 'platform', 'win32'), \
                     patch.object(b.platform, 'machine', return_value='AMD64'), \
                     patch.object(b, 'dependency_licenses', return_value={}), \
                     patch.object(b.subprocess, 'run', side_effect=compile_fixture), \
                     patch.object(b, 'run_frozen_smoke', return_value=dict(ok=True, frozen=True, usb_calls=0)), \
                     contextlib.redirect_stdout(io.StringIO()):
                    b.main()
                archive = next(out.glob('*.zip'))
                with zipfile.ZipFile(archive) as z:
                    names = z.namelist()
                    self.assertEqual({name.split('/')[0] for name in names}, {expected})
                    self.assertIn(expected + '/' + expected + '.exe', names)
                    self.assertIn(expected + '/ACKNOWLEDGEMENTS.md', names)
                    self.assertIn(expected + '/SHA256SUMS.json', names)


if __name__ == '__main__':
    unittest.main()
