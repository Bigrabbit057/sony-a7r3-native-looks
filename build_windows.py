"""Build a clearly labelled Windows UI PREVIEW, not a camera installer.

Always use a fresh destination; never erase/replace a running application.
Only standard-library runtime and the static UI are bundled. USB is excluded.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists():
        raise RuntimeError('Output exists; select a new build directory')
    out.mkdir(parents=True)
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--windowed',
                    '--name', 'NativeLooksPreview', '--distpath', str(out / 'app'),
                    '--workpath', str(out / 'work'), '--specpath', str(out / 'work'),
                    '--exclude-module', 'usb', '--exclude-module', 'pmca',
                    '--exclude-module', 'hardware', '--exclude-module', 'transport_vendor',
                    '--add-data', str(ROOT / 'static') + os.pathsep + 'static',
                    str(ROOT / 'preview.py')], cwd=ROOT, check=True)
    app = out / 'app' / 'NativeLooksPreview'
    for name in ('README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md'):
        shutil.copyfile(ROOT / name, app / name)
    # Python's full runtime license is present in the frozen CPython installation.
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if not python_license.is_file():
        raise RuntimeError('Python license not found')
    shutil.copyfile(python_license, app / 'PYTHON-LICENSE.txt')
    # Distribution metadata contains COPYING.txt in current PyInstaller wheels.
    from importlib.metadata import distribution
    pkg = distribution('PyInstaller')
    licenses = [p for p in pkg.files or () if p.name == 'COPYING.txt']
    if len(licenses) != 1:
        raise RuntimeError('PyInstaller license location is ambiguous')
    shutil.copyfile(pkg.locate_file(licenses[0]), app / 'PYINSTALLER-LICENSE.txt')
    sums = {p.relative_to(app).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(app.rglob('*')) if p.is_file()}
    (app / 'SHA256SUMS.json').write_text(json.dumps(sums, indent=2) + '\n', encoding='utf-8')
    archive = out / 'NativeLooks-UI-Preview-Windows-x64.zip'
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(app.rglob('*')):
            if p.is_file():
                z.write(p, 'NativeLooksPreview/' + p.relative_to(app).as_posix())
    receipt = dict(kind='ui-preview-only', camera_accessed=False, real_installation_enabled=False,
                   zip_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(), files=len(sums))
    (out / 'build-result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
