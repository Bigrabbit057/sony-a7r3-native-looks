"""Derive private fixed runtime inputs from verified local factory/retained data.

Pure offline bytes transformation. No camera access, discovery or writes. Read
all 17 aligned regions and seven kernel regions from the same verified body (or
its validated local factory backup). Code/UI inputs must be factory originals;
the eight data regions may already retain the exact installed CC/RVP data.
No prebuilt target snapshot is required. Returned bytes contain original data:
never distribute them or the assembled runtime.
"""
from pathlib import Path
import hashlib
import json

import planning
import native_templates
import ui_templates

ROOT = Path(__file__).resolve().parent
MANIFEST_SHA256 = 'c88be22ccf5bdc652967b3dd94d2076edfee8b71a8c62810a4227688900ed423'


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def manifest():
    raw = (ROOT / 'runtime_inputs_manifest.json').read_bytes()
    _check(_sha(raw) == MANIFEST_SHA256, 'Runtime input manifest differs')
    return json.loads(raw)


def _verified(raw, size, digest, label):
    _check(type(raw) is bytes and len(raw) == size and _sha(raw) == digest,
           'Unsupported local region: ' + label)
    return raw


def _replacement(row, original):
    # The first-install patch file owns our routing/name instructions. Its
    # untrusted metadata is not used: bounds and hash come from our pinned row.
    rows = json.loads((ROOT / 'first_install_patches.json').read_bytes())['regions']
    candidates = [r for r in rows if r['name'] == row['name']]
    _check(len(candidates) == 1, 'Missing/duplicate fixed patch')
    entry = candidates[0]
    if 'after_hex' in entry:
        raw = bytes.fromhex(entry['after_hex'])
    else:
        patched = bytearray(original)
        for patch in entry['word_patches']:
            at = patch['payload_offset']
            data = bytes.fromhex(patch['after_hex'])
            _check(type(at) is int and 0 <= at <= len(patched) - len(data), 'Patch range differs')
            patched[at:at + len(data)] = data
        raw = bytes(patched)
    return _verified(raw, row['captured_size'], row['target_sha256'], row['name'] + ' patch')


def derive(regions, kernel_regions, recipes):
    """Return (native_inputs, ui_inputs) accepted by runtime_package.assemble.

    regions: exact 17-name mapping, using manifest aligned sizes (including
    untouched neighbours); kernel_regions: exact seven-name mapping. This is
    not permission to run any generated helper. Unknown, partial, modified or
    already-patched code is rejected; collect a verified local factory backup.
    """
    meta = manifest()
    rows = meta['regions']
    _check(type(regions) is dict and set(regions) == {r['name'] for r in rows},
           'Need all 17 local aligned regions')
    _check(type(kernel_regions) is dict and set(kernel_regions) == {r['name'] for r in meta['kernel_regions']},
           'Need all seven local kernel guard regions')
    _check(type(recipes) is dict and set(recipes) == {'CC', 'RVP'}, 'Need fixed CC/RVP recipes')
    local = {}
    for i, row in enumerate(rows):
        raw = regions[row['name']]
        _check(type(raw) is bytes and len(raw) == row['size'], 'Local aligned size differs: ' + row['name'])
        at = row['captured_address'] - row['address']
        data = raw[at:at + row['captured_size']]
        accepted = {row['factory_sha256'], row['target_sha256']} if i < 8 else {row['factory_sha256']}
        _check(_sha(data) in accepted, 'Unsupported local preimage: ' + row['name'])
        local[row['name']] = data

    # Reapply the two fixed recipes to either exact stock or exact retained
    # data. _record validates every field, Standard chroma and full record SHA.
    fitted = dict(local)
    for name, matrix, chroma, table, gamma in planning.PLACEMENTS:
        body = planning._record(recipes[name], name, local['config'])
        _check(local['gamma-creative-map'][gamma:gamma + 2] == body[1284:1286], 'Gamma pair differs')
        config = bytearray(fitted['config'])
        config[matrix:matrix + 18] = body[:18]
        config[chroma:chroma + 48] = body[20:68]
        fitted['config'] = bytes(config)
        fitted[table] = body[68:1283]

    cold_parts, target_parts = [], []
    for i, row in enumerate(rows):
        raw = bytearray(regions[row['name']])
        at = row['captured_address'] - row['address']
        if i < 8:
            raw[at:at + row['captured_size']] = fitted[row['name']]
        cold = _verified(bytes(raw), row['size'], row['cold_sha256'], row['name'] + ' aligned cold')
        target = bytearray(cold)
        if i >= 8 and row['target_sha256'] != row['factory_sha256']:
            target[at:at + row['captured_size']] = _replacement(row, cold[at:at + row['captured_size']])
        _verified(bytes(target[at:at + row['captured_size']]), row['captured_size'], row['target_sha256'], row['name'] + ' target')
        cold_parts.append(cold)
        target_parts.append(bytes(target))

    cold = b''.join(cold_parts[:12])
    target = b''.join(target_parts[:12])
    tail = b''.join(_verified(kernel_regions[r['name']], r['size'], r['sha256'], r['name']) for r in meta['kernel_regions'])
    _check(len(cold) == len(target) == 8732 and len(tail) == 1784, 'Guard shape differs')
    words = []
    simulated = bytearray(cold)
    for step in meta['native_steps']:
        at, size = step['flat'], step['size']
        _check(size == 4 and step['address'] % 4 == 0 and 0 <= at <= len(cold) - size, 'Native step bounds differ')
        words.append(cold[at:at + size] + target[at:at + size])
        simulated[at:at + size] = target[at:at + size]
    _check(bytes(simulated) == target and len(words) == 31, 'Fixed native steps do not cover target exactly')
    native = {'apply': {'guard': cold + tail, 'words': b''.join(words)},
              'restore': {'guard': target + tail, 'words': b''.join(w[4:] + w[:4] for w in reversed(words))}}
    ui = {}
    for index in range(31, 36):
        before, after = cold_parts[index - 19], target_parts[index - 19]
        ui[f'apply-{index}'] = {'before': before, 'after': after}
        read = before if index < 34 else bytes(len(before))
        ui[f'read-{index}'] = {'before': read, 'after': read}
    # Verify every complete output, not just generated array sizes.
    for kind, data in native.items():
        native_templates.fill(kind, data['guard'], data['words'])
    for name, data in ui.items():
        ui_templates.fill(name, data['before'], data['after'])
    return native, ui
