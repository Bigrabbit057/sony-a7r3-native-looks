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

SCHEMA = 'sony-a7r3-private-install-backup/1'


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


def save(path, snapshot, startup, bridge):
    """Must run and fsync before modifying the camera. Refuse overwrite."""
    plan = first_install_plan.build_plan(snapshot, snapshot, recipes())
    payload = dict(schema=SCHEMA, initial=encode_snapshot(snapshot),
                   startup_hex=startup.hex(), bridge_hex=None if bridge is None else bridge.hex())
    envelope = dict(payload=payload, sha256=hashlib.sha256(canonical(payload)).hexdigest())
    target = Path(path)
    with target.open('xb') as f:
        f.write(canonical(envelope) + b'\n')
        f.flush()
        os.fsync(f.fileno())
    return plan


def load(path, fingerprint):
    path = Path(path)
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('Oversized private backup')
    envelope = json.loads(path.read_bytes())
    if set(envelope) != {'payload', 'sha256'}:
        raise ValueError('Invalid private backup')
    payload = envelope['payload']
    if hashlib.sha256(canonical(payload)).hexdigest() != envelope['sha256']:
        raise ValueError('Private backup checksum differs')
    if set(payload) != {'schema', 'initial', 'startup_hex', 'bridge_hex'} or payload['schema'] != SCHEMA:
        raise ValueError('Unknown private backup version')
    snapshot = decode_snapshot(payload['initial'])
    if snapshot['fingerprint'] != fingerprint:
        raise ValueError('Backup belongs to a different camera')
    plan = first_install_plan.build_plan(snapshot, snapshot, recipes())
    startup = bytes.fromhex(payload['startup_hex'])
    bridge = None if payload['bridge_hex'] is None else bytes.fromhex(payload['bridge_hex'])
    return plan, startup, bridge
