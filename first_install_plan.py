"""Pure offline factory -> independent CC/RVP transaction planner.

build_plan(snapshot, repeat_snapshot, recipes) requires two identical captures:
 {identity:{model,firmware,region}, fingerprint:<64 lowercase hex>, boot_id:<str>,
  regions:{manifest region name: aligned bytes}, settings:{int property ID:bytes},
  scene:<12 bytes at native 0x045f8124>, style:<44 bytes at 0x045f86cc>}.
Settings must contain the exact known 6987-property ID/size layout. Raw snapshots
and plans are private body-bound backup data, never public release resources.

The caller must separately prove mounts, firmware images, process identity/maps,
service ownership, no old RecipeLab worker, native reader/write mechanism and
instruction visibility. This module DOES NOT supply USB, execute writes, install
startup files, synchronize settings to storage, or establish live safety.

Plan.steps are fixed native aligned four-byte words, full reviewed UI ranges,
and eight-or-fewer single-byte stored-slot properties. Data -> native helper /
selector / dispatch -> name cave -> slot properties -> display/request UI ->
name entry. Undo reverses that order. Settings apply needs caller syncBackup
after the property phase and again after undo; readback alone is not persistence.

plan.advance(current, index) / undo(current, index) simulate exactly ONE step,
requiring the complete expected preimage including scene/style/settings. Return
a fresh snapshot for transport replay; use step.before/after for an actual
bounded writer only after its separate live guard. classify accepts only exact
known prefixes. Partial/unknown states are rejected; no speculative rollback.
This factory-only revision deliberately rejects old RecipeLab names/code until
a separate recognized migration restores their original preimages.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import struct

import planning

MANIFEST = Path(__file__).with_name('first_install_patches.json')
MANIFEST_SHA256 = '7994e5baf76b5cbae5377e4caa48f1e53f8dbba4bac006ac5ada01c79ca5036f'
SCOPE = dict(model='ILCE-7RM3', firmware='3.10', region='CX62001_CN2')
SETTINGS_COUNT = 6987
SETTINGS_LAYOUT_SHA256 = 'cec30bbde7e4db6494db633d1438ac990c1c0a899e12bc0552439fbb16181046'
SOURCE_READS = (('native', 0x045f8124, 12), ('native', 0x045f86cc, 44))
REQUIRED_SETTINGS = {0x01070762: b'\xff', 0x01070175: b'\x01',
                     0x01070178: b'\0', 0x01070187: b'\0',
                     0x0107018a: b'\0', 0x0107031c: b'\0'}
SLOT_TARGET = {0x0107075c: b'\x05', 0x0107075d: b'\x02',
               0x01070a0f: b'\0', 0x01070a10: b'\0',
               0x01070a15: b'\0', 0x01070a16: b'\0',
               0x01070a1b: b'\0', 0x01070a1c: b'\0'}


class InstallPlanError(ValueError):
    pass


def _require(ok, message):
    if not ok:
        raise InstallPlanError(message)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode('ascii')


def load_manifest():
    raw = MANIFEST.read_bytes()
    _require(_sha(raw) == MANIFEST_SHA256, 'fixed patch manifest changed')
    manifest = json.loads(raw)
    _require(manifest['schema'] == 'sony-a7r3-first-install-patches/1'
             and manifest['target'] == SCOPE, 'unsupported fixed manifest')
    return manifest


def required_regions():
    """Fixed read specification only; does not read a device."""
    return tuple({k: row[k] for k in ('name', 'domain', 'address', 'size')}
                 for row in load_manifest()['regions'])


@dataclass(frozen=True)
class FrozenSnapshot:
    identity: tuple
    fingerprint: str
    boot_id: str
    regions: tuple
    settings: tuple
    scene: bytes
    style: bytes

    def as_dict(self):
        return dict(identity=dict(self.identity), fingerprint=self.fingerprint,
                    boot_id=self.boot_id, regions=dict(self.regions),
                    settings=dict(self.settings), scene=self.scene, style=self.style)


def _freeze(snapshot, rows):
    keys = {'identity', 'fingerprint', 'boot_id', 'regions', 'settings', 'scene', 'style'}
    _require(type(snapshot) is dict and set(snapshot) == keys, 'invalid snapshot fields')
    _require(snapshot['identity'] == SCOPE and type(snapshot['identity']) is dict, 'unsupported body identity')
    fp, boot = snapshot['fingerprint'], snapshot['boot_id']
    _require(type(fp) is str and re.fullmatch('[0-9a-f]{64}', fp), 'missing private body fingerprint')
    _require(type(boot) is str and 1 <= len(boot) <= 128 and all(32 <= ord(c) < 127 for c in boot), 'invalid boot identity')
    regions, settings = snapshot['regions'], snapshot['settings']
    _require(type(regions) is dict and set(regions) == {r['name'] for r in rows}, 'incomplete fixed regions')
    for row in rows:
        raw = regions[row['name']]
        _require(type(raw) is bytes and len(raw) == row['size'], 'region size differs: ' + row['name'])
    _require(type(settings) is dict and len(settings) == SETTINGS_COUNT, 'incomplete settings capture')
    _require(all(type(k) is int and 0 <= k <= 0xffffffff and type(v) is bytes and 0 < len(v) <= 1048576
                 for k, v in settings.items()), 'invalid settings IDs or bytes')
    layout = {str(k): len(v) for k, v in settings.items()}
    _require(_sha(_canonical(layout)) == SETTINGS_LAYOUT_SHA256, 'unsupported settings layout')
    _require(all(settings.get(k) == v for k, v in REQUIRED_SETTINGS.items()), 'requires direct Standard zero, sRGB and PP off')
    _require(all(k in settings and len(settings[k]) == 1 for k in SLOT_TARGET), 'stored-slot property missing or wrong size')
    scene, style = snapshot['scene'], snapshot['style']
    _require(type(scene) is bytes and len(scene) == 12 and type(style) is bytes and len(style) == 44,
             'source capture size differs')
    mode, movie, _ = struct.unpack('<3I', scene)
    _require(mode == 3 and movie == 0, 'first install requires photo M')
    _require(struct.unpack_from('<I', style)[0] == 0 and style[4:9] == bytes(5)
             and struct.unpack_from('<I', style, 16)[0] == 0, 'source is not native Standard/sRGB/zero')
    return FrozenSnapshot(tuple(sorted(snapshot['identity'].items())), fp, boot,
                          tuple((r['name'], regions[r['name']]) for r in rows),
                          tuple(sorted(settings.items())), scene, style)


@dataclass(frozen=True)
class Step:
    phase: str
    domain: str
    address: int
    region: str | None
    offset: int
    before: bytes
    after: bytes


def _mutate(state, step, forward=True):
    before, after = (step.before, step.after) if forward else (step.after, step.before)
    regions, settings = state.regions, state.settings
    if step.domain == 'property':
        values = dict(settings)
        _require(values[step.address] == before, 'property preimage differs')
        values[step.address] = after
        settings = tuple(sorted(values.items()))
    else:
        values = dict(regions)
        raw = values[step.region]
        _require(0 <= step.offset <= len(raw) - len(before), 'step exceeds region')
        _require(raw[step.offset:step.offset + len(before)] == before, 'word/range preimage differs')
        values[step.region] = raw[:step.offset] + after + raw[step.offset + len(before):]
        regions = tuple(values.items())
    return FrozenSnapshot(state.identity, state.fingerprint, state.boot_id,
                          regions, settings, state.scene, state.style)


def _construct(initial, rows, manifest, recipes):
    regions = dict(initial.regions)
    payloads = {}
    for row in rows:
        offset = row['captured_address'] - row['address']
        _require(0 <= offset <= row['size'] - row['captured_size'], 'invalid manifest range')
        payload = regions[row['name']][offset:offset + row['captured_size']]
        known = _sha(payload) == row['factory_sha256']
        if row.get('accepted_zero_preimage'):
            known = known or payload == bytes(row['captured_size'])
        _require(known, 'unknown factory preimage: ' + row['name'])
        payloads[row['name']] = payload
    data_input = {name: payloads[name] for name in planning.FACTORY_REGIONS}
    data_plan = planning.build_plan(data_input, recipes)
    data_target = data_plan.apply(data_input)
    targets = dict(regions)
    for row in rows:
        name = row['name']
        original = regions[name]
        offset = row['captured_address'] - row['address']
        desired = data_target.get(name, payloads[name])
        if 'word_patches' in row:
            body = bytearray(desired)
            for patch in row['word_patches']:
                at = patch['payload_offset']
                old, new = bytes.fromhex(patch['before_hex']), bytes.fromhex(patch['after_hex'])
                _require(len(old) == len(new) and 0 <= at <= len(body) - len(old), 'invalid fixed code patch')
                _require(body[at:at + len(old)] == old, 'code patch preimage differs')
                body[at:at + len(old)] = new
            desired = bytes(body)
        elif 'after_hex' in row:
            desired = bytes.fromhex(row['after_hex'])
        _require(len(desired) == row['captured_size'] and _sha(desired) == row['target_sha256'], 'final payload differs: ' + name)
        targets[name] = original[:offset] + desired + original[offset + len(desired):]

    indexed = {r['name']: r for r in rows}
    steps, states = [], [initial]

    def append(phase, row, offset, count):
        name = row['name']
        before = dict(states[-1].regions)[name][offset:offset + count]
        after = targets[name][offset:offset + count]
        if before == after:
            return
        address = row['address'] + offset
        if row['domain'] == 'native':
            _require(address % 4 == 0 and count == 4, 'native writes must be whole aligned words')
        step = Step(phase, row['domain'], address, name, offset, before, after)
        states.append(_mutate(states[-1], step))
        steps.append(step)

    # Private coefficients/grids first; Standard's sources remain unchanged.
    for name in ('config', 'table1', 'table2'):
        row = indexed[name]
        for offset in range(0, row['size'], 4):
            append('recipe-data', row, offset, 4)
    # Preserve the previously reviewed word order, including helper last-word publication.
    for name in manifest['native_order']:
        row = indexed[name]
        for patch in row['word_patches']:
            append('native-routing', row, patch['address'] - row['address'], 4)
    append('name-cave', indexed['names'], 0, indexed['names']['size'])
    # Initialize only slot 1/2 bases and their three adjustment properties.
    for key, value in SLOT_TARGET.items():
        before = dict(states[-1].settings)[key]
        if before != value:
            step = Step('slot-settings', 'property', key, None, 0, before, value)
            steps.append(step)
            states.append(_mutate(states[-1], step))
    for name in ('current-style-display', 'multi-request', 'single-request', 'names-entry'):
        append('ui-publication', indexed[name], 0, indexed[name]['size'])
    _require(dict(states[-1].regions) == targets, 'step sequence does not reach complete target')
    _require(dict(states[-1].settings) == {**dict(initial.settings), **SLOT_TARGET}, 'settings target differs')
    return tuple(steps), tuple(states)


@dataclass(frozen=True)
class Plan:
    manifest_sha256: str
    recipes_json: str
    steps: tuple[Step, ...]
    states: tuple[FrozenSnapshot, ...]

    def validate(self):
        manifest = load_manifest()
        _require(self.manifest_sha256 == MANIFEST_SHA256 and type(self.states) is tuple and self.states,
                 'invalid plan container')
        initial = _freeze(self.states[0].as_dict(), manifest['regions'])
        steps, states = _construct(initial, manifest['regions'], manifest, json.loads(self.recipes_json))
        _require(self.steps == steps and self.states == states, 'plan was modified')
        return manifest

    def classify(self, snapshot):
        manifest = self.validate()
        now = _freeze(snapshot, manifest['regions'])
        try:
            return self.states.index(now)
        except ValueError as exc:
            raise InstallPlanError('unknown or mixed state; no speculative writes or undo') from exc

    def advance(self, snapshot, index):
        _require(type(index) is int and 0 <= index < len(self.steps), 'invalid forward index')
        _require(self.classify(snapshot) == index, 'complete forward preimage changed')
        return self.states[index + 1].as_dict()

    def undo(self, snapshot, index):
        _require(type(index) is int and 1 <= index <= len(self.steps), 'invalid undo index')
        _require(self.classify(snapshot) == index, 'complete undo preimage changed')
        return self.states[index - 1].as_dict()

    def summary(self):
        self.validate()
        memory = b''.join(raw for _, raw in self.states[-1].regions)
        return dict(steps=len(self.steps), memory_bytes=len(memory), target_memory_sha256=_sha(memory),
                    changed_slot_properties=[s.address for s in self.steps if s.domain == 'property'],
                    installable=False, camera_accessed=False, startup_installed=False,
                    instruction_visibility_verified=False, names_revision='first-two-only',
                    rollback='Exact known prefixes only; preserve this body private baseline.')


def build_plan(snapshot, repeat_snapshot, recipes):
    manifest = load_manifest()
    first, second = (_freeze(s, manifest['regions']) for s in (snapshot, repeat_snapshot))
    _require(first == second, 'two complete captures differ')
    steps, states = _construct(first, manifest['regions'], manifest, recipes)
    return Plan(MANIFEST_SHA256, _canonical(recipes).decode('ascii'), steps, states)
