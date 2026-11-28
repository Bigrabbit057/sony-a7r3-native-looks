"""Local, body-bound installation receipts. Never ship generated backup files.

JSON only (no pickle/code), explicit bytes encoding, atomic durable writes.
Loading a receipt reconstructs and validates the fixed plan; the stored digest
detects accidental damage, not malicious tampering or device compatibility.
"""
import hashlib
import json
import os
from pathlib import Path

import first_install_plan
import color_sources

LEGACY_SCHEMA = 'sony-a7r3-private-install-backup/1'
SCHEMA = 'sony-a7r3-private-install-backup/2'


def recipes():
    root = Path(__file__).with_name('recipes')
    return {name: json.loads((root / (name + '.json')).read_bytes()) for name in ('CC', 'RVP')}


def encode_snapshot(snapshot):
    return dict(identity=snapshot['identity'], fingerprint=snapshot['fingerprint'],
                boot_id=snapshot['boot_id'],
                regions={k: v.hex() for k, v in snapshot['regions'].items()},
                settings={str(k): v.hex() for k, v in snapshot['settings'].items()},
                scene=snapshot['scene'].hex(), style=snapshot['style'].hex())


def decode_snapshot(value):
    if type(value) is not dict or set(value) != {'identity', 'fingerprint', 'boot_id', 'regions', 'settings', 'scene', 'style'}:
        raise ValueError('Incomplete private snapshot')
    def raw(text):
        if type(text) is not str or len(text) % 2 or len(text) > 2097152:
            raise ValueError('Invalid saved bytes')
        result = bytes.fromhex(text)
        if result.hex() != text:
            raise ValueError('Non-canonical saved bytes')
        return result
    return dict(identity=value['identity'], fingerprint=value['fingerprint'], boot_id=value['boot_id'],
                regions={k: raw(v) for k, v in value['regions'].items()},
                settings={int(k): raw(v) for k, v in value['settings'].items()},
                scene=raw(value['scene']), style=raw(value['style']))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf8')


def save(path, snapshot, startup, bridge, sources):
    """Must run and fsync before modifying the camera. Refuse overwrite."""
    plan = first_install_plan.build_plan(snapshot, snapshot, recipes())
    color_sources.validate_original(sources, snapshot['regions'])
    payload = dict(schema=SCHEMA, initial=encode_snapshot(snapshot),
                   startup_hex=startup.hex(), bridge_hex=None if bridge is None else bridge.hex(),
                   color_sources={k: v.hex() for k, v in sources.items()})
    envelope = dict(payload=payload, sha256=hashlib.sha256(canonical(payload)).hexdigest())
    target = Path(path)
    with target.open('xb') as f:
        f.write(canonical(envelope) + b'\n')
        f.flush()
        os.fsync(f.fileno())
    return plan


def _load_payload(path, fingerprint):
    path = Path(path)
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('Oversized private backup')
    envelope = json.loads(path.read_bytes())
    if set(envelope) != {'payload', 'sha256'}:
        raise ValueError('Invalid private backup')
    payload = envelope['payload']
    if hashlib.sha256(canonical(payload)).hexdigest() != envelope['sha256']:
        raise ValueError('Private backup checksum differs')
    fields = {'schema', 'initial', 'startup_hex', 'bridge_hex'}
    version = payload.get('schema')
    if version == SCHEMA:
        fields.add('color_sources')
    if set(payload) != fields or version not in (SCHEMA, LEGACY_SCHEMA):
        raise ValueError('Unknown private backup version')
    snapshot = decode_snapshot(payload['initial'])
    if snapshot['fingerprint'] != fingerprint:
        raise ValueError('Backup belongs to a different camera')
    if version == SCHEMA:
        sources = payload['color_sources']
        if type(sources) is not dict or any(type(v) is not str for v in sources.values()):
            raise ValueError('Invalid color source receipt')
        decoded = {k: bytes.fromhex(v) for k, v in sources.items()}
        if {k: v.hex() for k, v in decoded.items()} != sources:
            raise ValueError('Non-canonical color source receipt')
        color_sources.validate_original(decoded, snapshot['regions'])
    return payload, snapshot


def load(path, fingerprint):
    payload, snapshot = _load_payload(path, fingerprint)
    plan = first_install_plan.build_plan(snapshot, snapshot, recipes())
    startup = bytes.fromhex(payload['startup_hex'])
    bridge = None if payload['bridge_hex'] is None else bytes.fromhex(payload['bridge_hex'])
    return plan, startup, bridge


def load_color_sources(path, fingerprint):
    payload, _ = _load_payload(path, fingerprint)
    if payload['schema'] != SCHEMA:
        raise ValueError('旧版备份缺少完整颜色配置源，不能自动卸载。请保留备份并联系维护者处理；不要重复覆盖安装。')
    return {k: bytes.fromhex(v) for k, v in payload['color_sources'].items()}
