"""Offline fixed CC/RVP DATA planner; no USB, camera writes, routing or installer.

build_plan(regions, recipes) takes eight current-camera byte regions named by
FACTORY_REGIONS and a dict with CC/RVP JSON objects. Recipe schema:
  {schema: 'sony-a7r3-fitted-look/1', name: 'CC'|'RVP', matrix_s16: [9 ints],
   grid_s7: [1215 ints], gamma_choice: [0,10],
   chroma_source: {region:'config', offset:2304, size:48, sha256:CHROMA_SHA256}}
Only fitted matrix/grid values are distributed. Original chroma is copied from
this body's validated Standard record; reconstructed recipes must match frozen
record hashes. No original firmware arrays are embedded here.

A Plan retains immutable full before/after bytes privately for exact rollback.
apply(current) and rollback(current) are pure simulations returning fresh byte
dicts, not callbacks to hardware. Each checks ALL regions exactly, including
unchanged regions. Never publish serialized plans: they contain device data.
This implements only data placement, NOT independent native/UI routes, settings,
startup, the complete 9054-byte transaction, or first-install safety.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import struct


class PlanError(ValueError):
    """Unsupported input, changed preimage, or tampered plan."""


FACTORY_REGIONS = {
    'config': (4608, '4fe967bef8ecbc2b3471866ecc80b4906faeca3f67ca9f56b5e641c5c453da24'),
    'table0': (1215, '0c4fe4b018e3c406b9647adbb4f4d5e53f76cde1de55876382f94095a8211127'),
    'table1': (1215, '17bb87c2c35e7605d7fa5ec20c49e37cd09fead71542701f6da020be3b45d832'),
    'table2': (1215, 'e27e5eb93a24a2d866e30bf027e4f0c3da9fae8968cf5eb69446e7f668356164'),
    'gamma-normal-map-pointer': (4, 'fa6d6802b5ed07ee9430ab293be39c4a507c9c495dce96bbcfaee600511ddb1a'),
    'gamma-normal-map': (6, '9c72cf23f21f5e78952ce21c73af24b88202c52334e3cf92e28dae090675609f'),
    'gamma-creative-map-pointer': (4, 'f0f59b69d72d8b27e55fbe6ddecfc6ed25188fd605ff987c3471b5531364996e'),
    'gamma-creative-map': (30, '16bc4c3812c6b4833f83b38fb53bf5a12a4d92e710d1928b7daaea9371aee85b'),
}
CHROMA_SHA256 = 'aecaac85bb4fb1959167055da3078db2e505a0b588385cbd21127ba80312d891'
RECORD_SHA256 = {
    'CC': '1201a946445365c7fc716dfb97c538a815000f77a125a0c6c9453e8140b4aad0',
    'RVP': '39dc5f4f2c65767dbf628f3c28163ede3fce8c4ec1ad4b6b704166928b3534b3',
}
# name, matrix destination, chroma destination, table, preserved gamma pair
PLACEMENTS = (('CC', 0x2d8, 0xb70, 'table2', 24),
              ('RVP', 0x2ea, 0xba0, 'table1', 28))


def _require(ok, message):
    if not ok:
        raise PlanError(message)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _keys(obj, keys, label):
    _require(type(obj) is dict and set(obj) == set(keys), label + ': invalid fields')


def _integers(values, count, low, high, label):
    _require(type(values) is list and len(values) == count, label + ': invalid length')
    _require(all(type(v) is int and low <= v <= high for v in values),
             label + ': invalid integer/range')


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _validate_regions(regions, factory=False):
    _keys(regions, FACTORY_REGIONS, 'regions')
    for name, (size, digest) in FACTORY_REGIONS.items():
        raw = regions[name]
        _require(type(raw) is bytes and len(raw) == size, name + ': invalid bytes/size')
        if factory:
            _require(_sha(raw) == digest, name + ': not the known factory preimage')


def _record(recipe, name, config):
    _keys(recipe, ('schema', 'name', 'matrix_s16', 'grid_s7', 'gamma_choice', 'chroma_source'), 'recipe')
    _require(recipe['schema'] == 'sony-a7r3-fitted-look/1' and recipe['name'] == name,
             'recipe identity mismatch')
    _integers(recipe['matrix_s16'], 9, -32768, 32767, 'matrix')
    _integers(recipe['grid_s7'], 1215, -64, 63, 'grid')
    _integers(recipe['gamma_choice'], 2, 0, 255, 'gamma')
    _require(recipe['gamma_choice'] == [0, 10], 'unsupported gamma')
    source = recipe['chroma_source']
    expected = dict(region='config', offset=0x900, size=48, sha256=CHROMA_SHA256)
    _keys(source, expected, 'chroma source')
    _require(type(source['offset']) is int and type(source['size']) is int
             and source == expected, 'chroma source must be the fixed Standard record')
    chroma = config[0x900:0x930]
    _require(len(chroma) == 48 and _sha(chroma) == CHROMA_SHA256, 'Standard chroma mismatch')
    record = bytearray(1296)
    record[:18] = struct.pack('<9h', *recipe['matrix_s16'])
    record[20:68] = chroma
    record[68:1283] = struct.pack('<1215b', *recipe['grid_s7'])
    record[1284:1286] = bytes(recipe['gamma_choice'])
    _require(_sha(record) == RECORD_SHA256[name], 'recipe differs from frozen ' + name)
    return bytes(record)


@dataclass(frozen=True)
class Patch:
    region: str
    offset: int
    before: bytes
    after: bytes


def _construct(regions, recipes):
    _validate_regions(regions, factory=True)
    _keys(recipes, ('CC', 'RVP'), 'recipes')
    after = dict(regions)
    patches = []
    for name, matrix, chroma, table, gamma in PLACEMENTS:
        body = _record(recipes[name], name, regions['config'])
        _require(regions['gamma-creative-map'][gamma:gamma + 2] == body[1284:1286],
                 'factory hidden-style gamma does not match recipe')
        for region, offset, data in (('config', matrix, body[:18]),
                                     ('config', chroma, body[20:68]),
                                     (table, 0, body[68:1283])):
            _require(type(offset) is int and 0 <= offset <= len(after[region]) - len(data),
                     'patch outside region')
            old = after[region][offset:offset + len(data)]
            patches.append(Patch(region, offset, old, data))
            after[region] = after[region][:offset] + data + after[region][offset + len(data):]
    return after, tuple(patches)


@dataclass(frozen=True)
class Plan:
    before: tuple[tuple[str, bytes], ...]
    after: tuple[tuple[str, bytes], ...]
    recipes_json: str
    patches: tuple[Patch, ...]

    def _validate(self):
        _require(type(self.before) is tuple and type(self.after) is tuple,
                 'invalid plan region container')
        try:
            before, after = dict(self.before), dict(self.after)
            recipes = json.loads(self.recipes_json)
        except (TypeError, ValueError) as exc:
            raise PlanError('malformed plan') from exc
        _require(len(self.before) == len(before) and len(self.after) == len(after), 'duplicate region')
        rebuilt, patches = _construct(before, recipes)
        _require(after == rebuilt and type(self.patches) is tuple and self.patches == patches,
                 'plan payload or patch list was modified')
        return before, after

    def apply(self, current):
        """Simulate forward data placement; requires exact full original state."""
        before, after = self._validate()
        _validate_regions(current)
        _require(current == before, 'apply refused: current state is not exact preimage')
        return dict(after)

    def rollback(self, current):
        """Simulate full rollback only from exact target, never unknown/partial state."""
        before, after = self._validate()
        _validate_regions(current)
        _require(current == after, 'rollback refused: current state is not exact target')
        return dict(before)


def build_plan(regions, recipes):
    """Validate known factory data and fixed JSON recipes; return private data plan."""
    after, patches = _construct(regions, recipes)
    return Plan(tuple(sorted(regions.items())), tuple(sorted(after.items())),
                _canonical(recipes), patches)
