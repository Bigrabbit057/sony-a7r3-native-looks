"""Exact-preimage startup entry and legacy migration, with injected transport.

No USB import or implicit execution. The caller owns device identity checking,
same-device backup binding, approval, service lifetime and the larger install
transaction. Terminal is the narrow camera_io.Terminal interface. No raw-device
writes are issued. Helpers are filled with the original read from THIS camera.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
import uuid

from support.ext2 import inspect_ext2

SCRIPT = '/usr/bin/startBTCore.sh'
SCRIPT_SHA = '33c82447cdbcdbd27e476ddf15f39f19a96d826d775e241d14ee0691d97beb27'
PARTITION_SIZE = 314572800
BRIDGE = '/setting/cs'
LEGACY_P = '/setting/csboot-v1'
LEGACY_R = '/tmp_bt/csboot-v1'
LEGACY_TOKEN = b'CSBOOT_CREATIVE_V1_20261027\n'
TEMPLATES = Path(__file__).with_name('persistence_templates')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def startup_states(original):
    """Six length-preserving changes: disable lines, stage, activate last."""
    require(len(original) == 1283 and digest(original) == SCRIPT_SHA,
            'Unsupported original startBTCore.sh; no startup write permitted')
    current = original
    states, steps = [current], []
    for phase in ('guard', 'staged', 'active'):
        for offset, width in ((44, 19), (391, 18)):
            replacement = (b'#' if phase == 'guard' else b's' if phase == 'active'
                           else b'#h /setting/cs &'.ljust(width))
            current = current[:offset] + replacement + current[offset + len(replacement):]
            steps.append((offset, len(replacement)))
            states.append(current)
    return states, steps


def original_script(raw):
    """Accept only the exact stock or complete known bridge hook, never partial."""
    require(len(raw) == 1283, 'Unexpected startup file length')
    original = bytearray(raw)
    for offset, width, text in ((44, 19, b'    # echo "normal"'),
                                (391, 18, b'    # echo "debug"')):
        original[offset:offset + width] = text.ljust(width)
    original = bytes(original)
    states, _ = startup_states(original)
    require(raw in (states[0], states[-1]), 'Unknown or incomplete startup modification')
    return original, raw == states[-1]


def _fill(name, values):
    metadata = json.loads((TEMPLATES / 'manifest.json').read_text(encoding='utf8'))[name]
    blob = (TEMPLATES / (name + '.bin')).read_bytes()
    source = (TEMPLATES / (name + '.s')).read_bytes()
    require(digest(blob) == metadata['sha256'] and digest(source) == metadata['source_sha256'],
            'Persistent helper template integrity failed')
    require(set(values) == {field['name'] for field in metadata['fields']}, 'Wrong template fields')
    result = bytearray(blob)
    for field in metadata['fields']:
        at, old, new = field['offset'], bytes.fromhex(field['hex']), values[field['name']]
        require(len(new) == len(old) and blob[at:at + len(old)] == old, 'Template field mismatch')
        result[at:at + len(old)] = new
    return bytes(result)


def startup_bundle(original, run_id=None):
    states, steps = startup_states(original)
    run = run_id or uuid.uuid4().hex
    require(bool(re.fullmatch('[0-9a-f]{32}', run)), 'Invalid run ID')
    helpers = {}
    for i, (offset, size) in enumerate(steps):
        for reverse in (False, True):
            a, b = (i + 1, i) if reverse else (i, i + 1)
            name = ('undo-' if reverse else 'do-') + str(i)
            helpers[name] = _fill(f'persist-{offset}-{size}-0',
                                  {'before': states[a], 'after': states[b], 'run': run.encode()})
    helpers['check'] = _fill('persist-44-1-1', {'before': states[0], 'after': states[1]})
    require(all(len(value) % 512 for value in helpers.values()), 'USB transfer size boundary')
    return {'run': run, 'states': states, 'helpers': helpers,
            'gate': '/tmp_bt/csboot-install-' + run + '/permit',
            'token': ('CSBOOT_PERSISTENT_MARKER_V1:' + run + '\n').encode(),
            'template_integrity_checked': True}


def _remount(t, mode):
    require(mode in ('ro', 'rw'), 'Invalid mount mode')
    t.command('remount-' + mode,
              f'/bin/busybox mount -n -t ext2 -o remount,{mode},relatime /dev/nflasha15 /usr; r=$?; echo CS_MOUNT_RC=$r',
              'CS_MOUNT_RC=0')
    t.mounts(mode)


def edit_startup(t, bundle, *, reverse=False):
    """Run exact checked helpers; forward errors roll back recognized states.

    A failed reverse remains a reported failure with helpers retained for
    diagnosis. Never interpret a missing command response as a failed write.
    """
    require(startup_bundle(bundle['states'][0], bundle['run']) == bundle, 'Altered startup bundle')
    d = '/tmp_bt/csboot-install-' + bundle['run']
    require(t.read(SCRIPT) == bundle['states'][6 if reverse else 0], 'Startup preimage changed')
    t.mounts('ro')
    t.mkdir(d)
    for name, body in bundle['helpers'].items():
        t.put(d + '/' + name + '.elf', body)
        t.command('helper-mode', f'/bin/busybox chmod 700 {d}/{name}.elf && echo CS_EXEC', 'CS_EXEC')
    t.put(bundle['gate'], bundle['token'])
    attempted = False

    def step(i, back):
        a, b = (i + 1, i) if back else (i, i + 1)
        name = ('undo-' if back else 'do-') + str(i)
        require(t.read(SCRIPT) == bundle['states'][a], 'Startup changed between steps')
        t.command('startup-' + name, f'{d}/{name}.elf; r=$?; echo CS_EDIT_RC=$r', 'CS_EDIT_RC=0')
        require(t.read(SCRIPT) == bundle['states'][b], 'Startup readback mismatch')

    try:
        if not reverse:
            t.command('native-precheck', f'{d}/check.elf; r=$?; echo CS_CHECK_RC=$r', 'CS_CHECK_RC=0')
        attempted = True
        _remount(t, 'rw')
        for i in (range(5, -1, -1) if reverse else range(6)):
            step(i, reverse)
        t.command('startup-sync', '/bin/busybox sync && echo CS_SYNC', 'CS_SYNC')
    except Exception:
        if attempted and not reverse:
            actual = t.read(SCRIPT)
            require(actual in bundle['states'], 'Unknown partial startup; rollback not established')
            for i in range(bundle['states'].index(actual) - 1, -1, -1):
                step(i, True)
        raise
    finally:
        # Remount read-only even when a command outcome is uncertain.
        try:
            if attempted:
                _remount(t, 'ro')
        finally:
            if t.exists(bundle['gate']):
                t.delete(bundle['gate'], bundle['token'])
    for name, body in bundle['helpers'].items():
        t.delete(d + '/' + name + '.elf', body)
    t.command('startup-clean', f'/bin/busybox rmdir {d} && echo CS_PATCH_CLEAN', 'CS_PATCH_CLEAN')
    return {'startup_sha256': digest(t.read(SCRIPT)), 'reverse': reverse, 'readback_verified': True}


def full_backup(t, camera, path, progress, read_staged_file):
    """Two independent full /usr reads, byte comparison, ext2 + file check.

    read_staged_file(camera, remote_path, expected_size) -> (bytes, frame).
    The terminal-provided MD5 and appended framing bytes are checked here.
    Caller must bind this directory to the current device fingerprint.
    """
    path = Path(path)
    require(path.is_dir() and shutil.disk_usage(path).free > PARTITION_SIZE * 3,
            'Need existing backup folder and more than 900 MB free space')
    observed = t.read(SCRIPT)
    original, armed = original_script(observed)
    d = '/tmp_bt/csboot-full-' + uuid.uuid4().hex
    t.mkdir(d)
    chunk, image, hashes = d + '/chunk.bin', path / 'usr-original.bin', []
    last_chunk, primary_error = None, None
    try:
        for pass_no in (1, 2):
            h = hashlib.sha256()
            with (image.open('xb') if pass_no == 1 else image.open('rb')) as file:
                for offset in range(0, PARTITION_SIZE, 262144):
                    size = min(262144, PARTITION_SIZE - offset)
                    # A failed replacement must not inherit deletion authority
                    # from the preceding successfully received chunk.
                    last_chunk = None
                    if offset or pass_no == 2:
                        t.command('chunk-delete', f'/bin/busybox rm {chunk} && echo CS_CHUNK_REMOVED', 'CS_CHUNK_REMOVED')
                    raw = t.command('backup-chunk',
                        f'/bin/busybox dd if=/dev/nflasha15 of={chunk} bs=512 skip={offset//512} count={size//512} 2>/dev/null && echo X >>{chunk} && /bin/busybox md5sum {chunk}', timeout=30)
                    matches = re.findall(rb'^([0-9a-f]{32})\s+' + re.escape(chunk.encode()) + rb'\s*$', raw.replace(b'\r', b''), re.M)
                    body, _ = read_staged_file(camera, chunk, size + 2)
                    require(len(body) == size + 2 and len(matches) == 1 and body.endswith(b'X\n')
                            and hashlib.md5(body).hexdigest().encode() == matches[0], 'Partition chunk integrity failed')
                    last_chunk = body
                    block = body[:-2]
                    h.update(block)
                    if pass_no == 1:
                        file.write(block)
                    else:
                        require(file.read(size) == block, 'Two partition reads differ; installation stopped')
                    if offset % (262144 * 20) == 0:
                        progress(f'/usr backup {pass_no}/2: {(offset + size) * 100 // PARTITION_SIZE}%')
                if pass_no == 1:
                    file.flush()
                    os.fsync(file.fileno())
            hashes.append(h.hexdigest())
        require(hashes[0] == hashes[1], 'Partition hashes differ')
        with image.open('rb') as file:
            def read_at(at, count):
                require(0 <= at <= PARTITION_SIZE - count, 'Backup read outside partition')
                file.seek(at)
                raw = file.read(count)
                require(len(raw) == count, 'Truncated backup')
                return raw
            fs, backed_script = inspect_ext2(read_at, PARTITION_SIZE, {digest(observed)})
        target = fs['target']
        require(all(target[key] == value for key, value in
                    {'inode':39074, 'mode':'0o100755', 'uid':57285, 'gid':1000,
                     'links':1, 'blocks':[163689,163690]}.items()), 'Unsupported ext2 target identity')
        require(backed_script == observed == t.read(SCRIPT), 'Startup changed during backup')
        metadata = {'complete':True, 'twice_identical':True, 'sha256':hashes[0],
                    'bytes':PARTITION_SIZE, 'filesystem':fs, 'startup_armed':armed}
        (path / 'partition-backup.json').write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf8')
        return original, fs
    except BaseException as exc:
        primary_error = exc
        raise
    finally:
        try:
            if t.exists(chunk):
                require(last_chunk is not None, 'Unverified partition chunk retained for inspection')
                t.regular(chunk)
                current, _ = read_staged_file(camera, chunk, len(last_chunk))
                require(current == last_chunk, 'Partition chunk changed; retained for inspection')
                # Terminal.delete performs another ordinary whole-file read.
                # The bounded reader above already checked the exact preimage.
                camera.deleteFile(chunk)
                require(not t.exists(chunk), 'Partition chunk deletion not confirmed')
            t.command('backup-clean', f'/bin/busybox rmdir {d} && echo CS_BACKUP_CLEAN', 'CS_BACKUP_CLEAN')
        except BaseException as cleanup_error:
            details = {'cleanup_complete':False, 'remote_directory':d,
                       'remote_chunk':chunk, 'error':repr(cleanup_error),
                       'primary_error':repr(primary_error) if primary_error else None}
            try:
                (path / 'partition-backup-cleanup.json').write_text(
                    json.dumps(details, indent=2) + '\n', encoding='utf8')
            except BaseException as report_error:
                cleanup_error.add_note('Could not save cleanup report: ' + repr(report_error))
            if primary_error is not None:
                primary_error.add_note('Partition backup cleanup failed: ' + repr(cleanup_error))
            else:
                raise


def inspect_legacy(t):
    """Recognize two immutable old bundles by all executable file hashes.

    Custom-name Creative Studio bundles are deliberately not inferred from
    their self-authored manifest. Those need a separately audited hash profile.
    """
    if not t.exists(LEGACY_P):
        require(not t.exists(BRIDGE), 'Unknown /setting/cs exists')
        return None
    require(not t.exists(LEGACY_P + '/studio.json'), 'Custom Creative Studio migration is not yet supported')
    _, armed = original_script(t.read(SCRIPT))
    require(armed, 'Legacy bundle has no complete known startup hook')
    profiles = json.loads((TEMPLATES / 'legacy-hashes.json').read_text(encoding='utf8'))
    names = set(next(iter(profiles.values())))
    require(all(set(profile) == names for profile in profiles.values()), 'Legacy profile keys differ')
    observed = {}
    for name in sorted(names):
        path = BRIDGE if name == 'bridge.sh' else LEGACY_P + '/' + name
        raw = t.read(path)
        observed[name] = {'bytes':len(raw), 'sha256':digest(raw)}
    matches = [revision for revision, profile in profiles.items()
               if all(observed[name] == {k:profile[name][k] for k in ('bytes','sha256')} for name in names)]
    require(len(matches) == 1, 'Unknown or mixed Recipe Lab runtime; migration refused')
    require(t.read(LEGACY_P + '/enabled') == LEGACY_TOKEN, 'Recipe Lab enable marker differs or is absent')
    return {'revision':matches[0], 'files':observed, 'bridge':t.read(BRIDGE), 'enabled':LEGACY_TOKEN}


def pause_legacy(t, expected, *, sleep=time.sleep, attempts=35):
    """Disable only the known enable marker; never kill or delete old runtime."""
    require(expected and inspect_legacy(t) == expected, 'Legacy changed after inspection')
    require(digest(t.read(LEGACY_R + '/run.sh')) == expected['files']['learner.sh']['sha256'], 'Unknown running learner')
    require(t.read(LEGACY_R + '/boot-id').decode().strip() == t.boot_id(), 'Stale legacy runtime')
    pids = [t.pid(LEGACY_R + '/' + name) for name in ('learner.pid','supervisor.pid')]
    ticks = [t.ticks(pid) for pid in pids]
    require(len(set(pids)) == 2 and all(value is not None for value in ticks), 'Legacy process state is abnormal')
    t.delete(LEGACY_P + '/enabled', LEGACY_TOKEN)
    t.command('disable-sync', '/bin/busybox sync && echo CS_DISABLED', 'CS_DISABLED')
    for _ in range(attempts):
        now = [t.ticks(pid) for pid in pids]
        require(all(value is None or value == old for value, old in zip(now,ticks)), 'PID reused; preserve state')
        if all(value is None for value in now):
            break
        sleep(1)
    else:
        raise RuntimeError('Legacy did not exit; disabled marker retained, bridge NOT replaced')
    require(b'CSBOOT_DONE' in t.read(LEGACY_R + '/boot.log') and b'CS_DONE' in t.read(LEGACY_R + '/trace.txt'),
            'Legacy exit acknowledgement incomplete; bridge NOT replaced')
    require(not t.exists(LEGACY_P + '/enabled'), 'Legacy enable marker unexpectedly returned')
    return {'paused':True, 'revision':expected['revision'], 'bridge_sha256':digest(expected['bridge'])}


def replace_bridge(t, expected, replacement):
    """Swap a caller-validated bridge with exact preimage; preserve backup outside."""
    require(isinstance(replacement, bytes) and replacement.startswith(b'#!/bin/ash\n')
            and 0 < len(replacement) < 8192 and len(replacement) % 512, 'Invalid bridge representation')
    if expected is None:
        require(not t.exists(BRIDGE), 'Refusing to overwrite an existing bridge')
        t.put(BRIDGE, replacement)
    else:
        require(isinstance(expected, bytes) and t.read(BRIDGE) == expected, 'Bridge preimage differs')
        t.replace(BRIDGE, expected, replacement)
    t.command('bridge-syntax', '/bin/ash -n /setting/cs && echo CS_SYNTAX', 'CS_SYNTAX')
    require(t.read(BRIDGE) == replacement, 'Bridge readback failed')


def migrate_legacy_bridge(t, expected, replacement, *, sleep=time.sleep):
    """Only migration entry point: graceful exit must precede bridge replacement."""
    result = pause_legacy(t, expected, sleep=sleep)
    replace_bridge(t, expected['bridge'], replacement)
    return {**result, 'new_bridge_sha256':digest(replacement),
            'old_files_deleted':False, 'old_runtime_reenabled':False}
