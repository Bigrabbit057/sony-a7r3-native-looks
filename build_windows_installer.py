"""Build DEVICE CHECK by default; --acceptance selects a separate dev installer.

This module never imports camera code, enumerates USB, installs drivers, or
downloads dependencies. It launches the frozen executable only in offline
startup-check mode. Root runs the build.
The immutable source snapshot bundled with the executable is its build input.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
NAME = 'NativeLooksDeviceCheck'
ACCEPTANCE_NAME = 'NativeLooksInstallerAcceptance'
DEPENDENCIES = {'PyInstaller': '6.16.0', 'pyusb': '1.3.1', 'pycryptodomex': '3.24.1',
                'altgraph': '0.17.5', 'packaging': '26.3', 'pefile': '2023.2.7',
                'pywin32-ctypes': '0.2.3', 'pyinstaller-hooks-contrib': '2026.9',
                'setuptools': '84.2.1'}
MODULES = tuple('app camera_io capture color_sources first_install_plan frozen_smoke hardware_lock hardware '
                'inspect_app installer_acceptance_app install_workflow installer_device installer_transaction '
                'memory_io native_templates persistence planning private_backup '
                'runtime_deployment runtime_inputs runtime_package settings_transaction '
                'ui_templates'.split())
SUPPORT = ('support/__init__.py', 'support/ext2.py', 'support/packet.py')
VENDOR = ('__init__.py', 'read_session.py', 'pmca/__init__.py', 'pmca/util/__init__.py',
          'pmca/backup/__init__.py', 'pmca/platform/__init__.py',
          'pmca/platform/backup.py', 'pmca/platform/properties.py',
          'pmca/platform/backend/__init__.py', 'pmca/platform/backend/senser.py',
          'pmca/usb/__init__.py', 'pmca/usb/sony.py', 'pmca/usb/constants.py',
          'pmca/usb/crypto.py', 'pmca/usb/driver/__init__.py',
          'pmca/usb/driver/generic/__init__.py', 'pmca/usb/driver/generic/libusb.py',
          'SOURCE_FILES.json', 'LICENSE.txt')
DOCUMENTS = ('README.md', 'LICENSE', 'ACKNOWLEDGEMENTS.md', 'THIRD_PARTY_NOTICES.md',
             'DEPENDENCIES.md', 'DEVELOPMENT.md', 'docs/FITTING.md', 'docs/INSTALLER.md',
             'docs/RUNTIME_DEPLOYMENT.md', 'docs/VALIDATION.md', 'docs/WINDOWS_DEVICE_CHECK.md',
             'docs/WINDOWS_INSTALLER_ACCEPTANCE.md', 'docs/EARLY_PREVIEW.md')
PROJECT_LICENSES = (
    'THIRD_PARTY_LICENSES/look-package-3.0.3/LICENSE',
    'THIRD_PARTY_LICENSES/look-package-3.0.3/NOTICE.txt',
    'THIRD_PARTY_LICENSES/look-package-3.0.3/credits.json',
    'THIRD_PARTY_LICENSES/look-package-3.0.3/README.txt',
    'THIRD_PARTY_LICENSES/python-sha1/LICENSE.txt',
    'THIRD_PARTY_LICENSES/python-sha1/SOURCE.md',
)


def resource_names():
    """Fixed files only: never recursively include user backups or RAM snapshots."""
    names = ['static/index.html', 'static/style.css', 'static/app.js',
             'first_install_patches.json', 'runtime_inputs_manifest.json',
             'support/property-sizes.json', 'recipes/CC.json', 'recipes/RVP.json',
             'recipes/provenance.json', 'recipes/README.md', 'recipes/verification.json',
             'native_templates/manifest.json', 'native_templates/README.md',
             'ui_templates/manifest.json', 'ui_templates/README.md',
             'persistence_templates/manifest.json', 'persistence_templates/legacy-hashes.json',
             'persistence_templates/README.md', 'runtime/manifest.json', 'runtime/README.md',
             'runtime/bridge.sh', 'runtime/runner.sh', 'runtime/worker.sh',
             'runtime/enabled.template', 'runtime/settings.expected',
             'runtime/launcher/launch.elf', 'runtime/launcher/launcher.c',
             'runtime/launcher/link.ld', 'runtime/launcher/start.S']
    for action in ('apply', 'restore'):
        names += [f'native_templates/{action}.elf.template', f'native_templates/{action}.s']
    for action in ('read', 'apply', 'restore'):
        for slot in range(31, 36):
            names += [f'ui_templates/{action}-{slot}.elf.template', f'ui_templates/{action}-{slot}.s']
    for stem in ('391-1-0', '391-18-0', '44-1-0', '44-1-1', '44-19-0'):
        names += [f'persistence_templates/persist-{stem}.bin', f'persistence_templates/persist-{stem}.s']
    return tuple(sorted(names))


def source_names():
    return tuple(sorted(set(resource_names() + DOCUMENTS + PROJECT_LICENSES + SUPPORT +
        tuple(name + '.py' for name in MODULES) +
        tuple('transport_vendor/' + name for name in VENDOR) +
        ('build_windows_installer.py', 'requirements-device-build.txt', 'hooks/hook-usb.py',
         'tests/test_build_windows_installer.py'))))


def checked_inputs(root=ROOT):
    root = root.resolve()
    paths = {}
    for name in source_names():
        path = root / name
        # Reject symlink/reparse-point escapes, not only lexical '..'.
        if not path.is_file() or not path.resolve().is_relative_to(root):
            raise RuntimeError('Missing or escaped build input: ' + name)
        paths[name] = path
    return paths


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def dependency_licenses(distribution=importlib.metadata.distribution, base_prefix=None):
    """Inspect distribution metadata, without importing USB/native packages."""
    base = Path(sys.base_prefix if base_prefix is None else base_prefix)
    python_license = base / 'LICENSE.txt'
    if not python_license.is_file():
        raise RuntimeError('Python LICENSE.txt missing')
    result = {'python/LICENSE.txt': python_license}
    for name, version in DEPENDENCIES.items():
        dist = distribution(name)
        if dist.version != version:
            raise RuntimeError(f'{name}: require {version}, found {dist.version}')
        files = [p for p in dist.files or () if
                 p.name.lower().startswith(('license', 'copying', 'notice'))]
        if not files:
            raise RuntimeError(f'{name}: full license files missing')
        for entry in files:
            path = Path(dist.locate_file(entry))
            dest = name + '/' + str(entry).replace('\\', '/')
            if not path.is_file() or dest in result:
                raise RuntimeError(f'{name}: invalid license input')
            result[dest] = path
    return result


def build_command(source, out, *, acceptance=False):
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed',
           '--name', ACCEPTANCE_NAME if acceptance else NAME,
           '--distpath', str(out / 'app'), '--workpath', str(out / 'work'),
           '--specpath', str(out / 'work'), '--additional-hooks-dir', str(source / 'hooks'),
           '--exclude-module', 'Crypto', '--exclude-module', 'tkinter',
           '--hidden-import', 'usb.backend.libusb0',
           '--hidden-import', 'usb.backend.libusb1', '--hidden-import', 'usb.backend.openusb',
           '--hidden-import', 'Cryptodome.Hash.SHA256',
           '--hidden-import', 'transport_vendor.pmca.usb.driver.generic.libusb']
    for name in resource_names():
        cmd += ['--add-data', str(source / name) + os.pathsep + str(Path(name).parent)]
    return cmd + [str(source / ('installer_acceptance_app.py' if acceptance else 'inspect_app.py'))]


def build_environment():
    env = os.environ.copy()
    env['PYINSTALLER_USB_HOOK_SKIP_PYUSB_DISCOVERY'] = '1'
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    return env


def create_destination(path):
    path = path.resolve()
    if path.exists():
        raise RuntimeError('Output exists; use a fresh directory (nothing was removed)')
    path.mkdir(parents=True)
    return path


def receipt(archive, count, *, acceptance=False, prerelease=None):
    if prerelease is not None and (not acceptance or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-preview\.[0-9]+', prerelease)):
        raise ValueError('Early preview requires the acceptance entry and a preview version')
    return dict(kind='early-preview' if prerelease else 'development-installer-acceptance' if acceptance else 'development-device-check',
                mode='installer-acceptance' if acceptance else 'inspect',
                camera_accessed_by_build=False, real_installation_enabled=acceptance,
                device_acceptance_complete=False, public_release=bool(prerelease),
                release_channel='prerelease' if prerelease else 'development', version=prerelease,
                executable=(ACCEPTANCE_NAME if acceptance else NAME) + '.exe',
                zip_sha256=sha(archive), files=count)


def run_frozen_smoke(executable, report, *, acceptance=False):
    """Execute the real frozen entry point, without any camera read action."""
    subprocess.run([str(executable), '--startup-smoke', str(report)], check=True,
                   timeout=30, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    result = json.loads(report.read_text('utf-8'))
    if not result.get('ok') or not result.get('frozen') or result.get('usb_calls') != 0:
        raise RuntimeError('Frozen startup smoke failed; package not finalized')
    if result.get('real_installation_enabled') is not acceptance:
        raise RuntimeError('Frozen executable mode differs from requested build')
    return result


def write_archive(app, archive, app_name):
    if app_name not in (NAME, ACCEPTANCE_NAME) or not (app / (app_name + '.exe')).is_file():
        raise RuntimeError('Archive application name or executable differs')
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(app.rglob('*')):
            if path.is_file():
                z.write(path, app_name + '/' + path.relative_to(app).as_posix())
    with zipfile.ZipFile(archive, 'r') as z:
        names = z.namelist()
        if (not names or {name.split('/', 1)[0] for name in names} != {app_name}
                or app_name + '/' + app_name + '.exe' not in names
                or app_name + '/SHA256SUMS.json' not in names):
            raise RuntimeError('Archive root or required files differ')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--acceptance', action='store_true',
                        help='Explicit development installer acceptance build; never changes the default read-only build')
    parser.add_argument('--prerelease', help='Explicit preview version; requires --acceptance, does not mark device acceptance complete')
    args = parser.parse_args()
    if args.prerelease and (not args.acceptance or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-preview\.[0-9]+', args.prerelease)):
        parser.error('--prerelease requires --acceptance and a version like 0.1.0-preview.1')
    app_name = ACCEPTANCE_NAME if args.acceptance else NAME
    if sys.platform != 'win32' or platform.machine().lower() not in ('amd64', 'x86_64'):
        raise RuntimeError('Build requires Windows x64 Python')
    inputs = checked_inputs()
    licenses = dependency_licenses()
    out = create_destination(args.output)
    source = out / 'source'
    for name, path in inputs.items():
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    provenance = dict(schema='native-looks-device-check-build/1',
        mode='installer-acceptance' if args.acceptance else 'inspect',
        real_installation_enabled=args.acceptance, public_release=bool(args.prerelease),
        release_channel='prerelease' if args.prerelease else 'development', version=args.prerelease,
        python=sys.version, dependencies=DEPENDENCIES,
        source_sha256={name: sha(source / name) for name in sorted(inputs)},
        transport_provenance=json.loads((source / 'transport_vendor/SOURCE_FILES.json').read_text('utf-8')),
        note='Exact local source snapshot; unknown upstream commit is not inferred. No Sony firmware or device backups bundled.')
    (source / 'BUILD_PROVENANCE.json').write_text(json.dumps(provenance, indent=2) + '\n', encoding='utf-8')
    subprocess.run(build_command(source, out, acceptance=args.acceptance), cwd=source, env=build_environment(), check=True)
    app = out / 'app' / app_name
    if not (app / (app_name + '.exe')).is_file():
        raise RuntimeError('Expected executable missing')
    smoke = run_frozen_smoke(app / (app_name + '.exe'), out / 'frozen-startup-smoke.json', acceptance=args.acceptance)
    # USB backend must come from the user's existing driver installation.
    if any(p.name.lower() in ('libusb0.dll', 'libusb-1.0.dll') for p in app.rglob('*')):
        raise RuntimeError('Unexpected bundled USB driver DLL; package not finalized')
    # Copy exactly the reviewed snapshot, not any incidental build artifacts.
    for name in tuple(inputs) + ('BUILD_PROVENANCE.json',):
        target = app / 'source' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
    for name, path in licenses.items():
        target = app / 'licenses' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'ACKNOWLEDGEMENTS.md'):
        shutil.copyfile(source / name, app / name)
    guide = 'docs/EARLY_PREVIEW.md' if args.prerelease else 'docs/WINDOWS_INSTALLER_ACCEPTANCE.md' if args.acceptance else 'docs/WINDOWS_DEVICE_CHECK.md'
    shutil.copyfile(source / guide, app / 'START-HERE.md')
    shutil.copyfile(source / 'BUILD_PROVENANCE.json', app / 'BUILD_PROVENANCE.json')
    sums = {p.relative_to(app).as_posix(): sha(p) for p in sorted(app.rglob('*')) if p.is_file()}
    (app / 'SHA256SUMS.json').write_text(json.dumps(sums, indent=2) + '\n', encoding='utf-8')
    archive = out / (f'A7R3-Native-Looks-{args.prerelease}-Windows-x64.zip' if args.prerelease else 'NativeLooks-Installer-Acceptance-Windows-x64.zip' if args.acceptance
                     else 'NativeLooks-Device-Check-Windows-x64.zip')
    write_archive(app, archive, app_name)
    result = receipt(archive, len(sums), acceptance=args.acceptance, prerelease=args.prerelease)
    result['frozen_startup_smoke'] = smoke
    (out / 'build-result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
