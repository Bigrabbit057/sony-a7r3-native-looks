"""Assemble the fixed reviewed cold-rebuild runtime OFFLINE from verified inputs.

No USB, writes, installation or automatic collection of original camera bytes.
Returns private bytes: the assembled result MUST NOT be committed or published.
This runtime assumes recipes and slot settings were previously initialized.
"""
import hashlib
import json
from pathlib import Path

import native_templates
import ui_templates

ROOT = Path(__file__).resolve().parent / 'runtime'
MANIFEST_SHA256 = 'fa9b1ea8b7f90f23c9f5257c7026700de21b0ac3be1f4f4999e6304a97651d70'
STATIC = ('worker.sh', 'runner.sh', 'bridge.sh', 'settings.expected', 'enabled.template', 'launch.elf')
NATIVE = ('apply', 'restore')
UI = tuple(f'{kind}-{i}' for kind in ('apply', 'read') for i in range(31, 36))


def manifest():
    raw = (ROOT / 'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError('Runtime manifest changed')
    return json.loads(raw)


def _verify(name, raw, meta):
    expected = meta['files'][name]
    if type(raw) is not bytes or len(raw) != expected['size'] or hashlib.sha256(raw).hexdigest() != expected['sha256']:
        raise ValueError('Runtime resource differs: ' + name)


def static_resources():
    meta = manifest()
    output = {}
    for name in STATIC:
        path = ROOT / ('launcher/launch.elf' if name == 'launch.elf' else name)
        raw = path.read_bytes()
        _verify(name, raw, meta)
        output[name] = raw
    return output


def assemble(native_inputs, ui_inputs):
    """Fill fixed templates and verify the complete package, returning a dict.

    native_inputs = {apply: {guard: bytes, words: bytes}, restore: {...}}
    ui_inputs = {apply-31: {before: bytes, after: bytes}, ... read-35: {...}}

    These are exact-version local reconstruction inputs, not a generic patch API.
    runtime_inputs.derive constructs these from verified local factory regions.
    Live collection and device readiness are separate installer steps. A valid package alone is not permission or readiness to run.
    """
    if type(native_inputs) is not dict or set(native_inputs) != set(NATIVE):
        raise ValueError('Native input set differs')
    if type(ui_inputs) is not dict or set(ui_inputs) != set(UI):
        raise ValueError('UI input set differs')
    result = static_resources()
    for kind in NATIVE:
        item = native_inputs[kind]
        if type(item) is not dict or set(item) != {'guard', 'words'}:
            raise ValueError('Native fields differ')
        result[f'native-{kind}.elf'] = native_templates.fill(kind, item['guard'], item['words'])
    for name in UI:
        item = ui_inputs[name]
        if type(item) is not dict or set(item) != {'before', 'after'}:
            raise ValueError('UI fields differ')
        result[name + '.elf'] = ui_templates.fill(name, item['before'], item['after'])
    meta = manifest()
    if set(result) != set(meta['files']):
        raise ValueError('Runtime file set differs')
    for name, raw in result.items():
        _verify(name, raw, meta)
    return result
