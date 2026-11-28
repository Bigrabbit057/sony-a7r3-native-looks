"""Fixed persistent runtime files; no implicit USB or startup entry changes.

The enclosing installer owns same-device backups, RAM/settings transactions and
/setting/cs plus /usr startup edits. This layer only handles one fixed directory.
Interrupted staging is resumed by matching actual bytes, not a persistent flag.
"""
import hashlib
import re
import time

import runtime_package

DIRECTORY = '/setting/r3-simple-boot-20261128'
ENABLED = DIRECTORY + '/enabled'
MAX_IDLE_ATTEMPTS = 20
IDLE_INTERVAL = 0.5


def _require(condition, message):
    if not condition:
        raise RuntimeError(message)


def _validate(package):
    meta = runtime_package.manifest()
    _require(type(package) is dict and set(package) == set(meta['files']), 'Runtime package inventory differs')
    for name, raw in package.items():
        _require(bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name)), 'Invalid fixed runtime filename')
        runtime_package._verify(name, raw, meta)
        _require(len(raw) % 512 != 0, 'Runtime USB transfer size boundary')
    _require(package['enabled.template'] == b'R3_SIMPLE_BOOT_REBUILD_20261128\n',
             'Unexpected enable marker')
    return meta


def deployment_manifest(package):
    """Private install journal description; does not embed local original bytes."""
    meta = _validate(package)
    return {'directory': DIRECTORY, 'files': {DIRECTORY + '/' + name: dict(info)
            for name, info in meta['files'].items()}, 'enabled_path': ENABLED,
            'enabled_sha256': hashlib.sha256(package['enabled.template']).hexdigest(),
            'startup_entry_changed': False, 'automatic_launch': False}


def _inventory(t):
    if not t.exists(DIRECTORY):
        return None
    t.command('runtime-directory', f'[ -d {DIRECTORY} ] && [ ! -L {DIRECTORY} ] && echo R3_DEPLOY_DIRECTORY',
              'R3_DEPLOY_DIRECTORY')
    command = (f'for f in {DIRECTORY}/* {DIRECTORY}/.[!.]* {DIRECTORY}/..?*; do '
               '[ ! -e "$f" ] && [ ! -L "$f" ] && continue; '
               'if [ -f "$f" ] && [ ! -L "$f" ]; then echo R3_DEPLOY_FILE=${f##*/}; '
               'else echo R3_DEPLOY_UNKNOWN; fi; done')
    raw = t.command('runtime-inventory', command).replace(b'\r', b'')
    lines = raw.splitlines()
    _require(b'R3_DEPLOY_UNKNOWN' not in lines, 'Runtime directory contains unknown objects; preserve it')
    names = [line.split(b'=', 1)[1].decode('ascii') for line in lines if line.startswith(b'R3_DEPLOY_FILE=')]
    _require(len(names) == len(set(names)), 'Repeated runtime directory entries')
    _require(all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) for name in names), 'Unknown runtime filename')
    return set(names)


def _inspect(t, package, *, complete=False):
    """Read every existing object before any deletion or upload is attempted."""
    names = _inventory(t)
    if names is None:
        _require(not complete, 'Runtime is not staged')
        return None
    _require(names <= set(package) | {'enabled'}, 'Unknown runtime files; research/other versions are not migrated')
    if complete:
        _require(set(package) <= names, 'Runtime staging is incomplete')
    for name in sorted(names):
        expected = package['enabled.template'] if name == 'enabled' else package[name]
        _require(t.read(DIRECTORY + '/' + name) == expected,
                 'Runtime file differs; refuse overwrite: ' + name)
    return names


def _sync(t):
    t.command('runtime-sync', '/bin/busybox sync && echo R3_DEPLOY_SYNC', 'R3_DEPLOY_SYNC')


def _disable_marker(t, package, names, record):
    if names is not None and 'enabled' in names:
        record('runtime_disable_intent', {'path': ENABLED})
        t.delete(ENABLED, package['enabled.template'])
        _sync(t)
        record('runtime_disabled', {})
    _require(not t.exists(ENABLED), 'Enable marker still present; cannot probe idle')


def _bootstrap(t, package, names, record):
    # The disabled worker checks the inherited lock then exits before recipes,
    # RAM, settings or /tmp runtime outputs. Only these two known files are
    # needed to use the exact reviewed launcher as an idle probe.
    for name in ('worker.sh', 'launch.elf'):
        path = DIRECTORY + '/' + name
        if name not in names:
            record('runtime_stage_file_intent', {'name': name})
            t.put(path, package[name])
        _require(t.read(path) == package[name], 'Idle probe file differs')
    t.command('runtime-launcher-mode', f'/bin/busybox chmod 700 {DIRECTORY}/launch.elf && echo R3_DEPLOY_MODE',
              'R3_DEPLOY_MODE')


def _wait_idle(t, package, record, *, sleep=time.sleep):
    _require(not t.exists(ENABLED), 'Cannot run idle probe while enabled')
    for name in ('worker.sh', 'launch.elf'):
        _require(t.read(DIRECTORY + '/' + name) == package[name], 'Unknown idle probe executable')
    for attempt in range(MAX_IDLE_ATTEMPTS):
        _require(not t.exists(ENABLED), 'Enable marker returned while awaiting idle')
        raw = t.command('runtime-idle',
            f'{DIRECTORY}/launch.elf 3<&- 9<&- </dev/null >/dev/null 2>&1; r=$?; echo R3_DEPLOY_IDLE=$r')
        codes = re.findall(rb'^R3_DEPLOY_IDLE=([0-9]+)$', raw.replace(b'\r', b''), re.M)
        _require(len(codes) == 1, 'No unique idle-probe result; preserve runtime files')
        code = int(codes[0])
        record('runtime_idle_probe', {'attempt': attempt + 1, 'exit_code': code})
        if code == 0:
            _require(not t.exists(ENABLED), 'Enable marker returned after idle probe')
            return
        _require(code == 75, 'Idle launcher rejected state; preserve runtime files')
        if attempt + 1 < MAX_IDLE_ATTEMPTS:
            sleep(IDLE_INTERVAL)
    raise RuntimeError('Runtime worker is still busy; left disabled, files preserved')


def stage(t, package, record):
    """Stage exact known bytes, remain disabled; do not change cs or /usr.

    Already matching and partially matching packages can resume. Unknown bytes
    are rejected before the enable marker is removed. No existing file is
    overwritten: only absent members are uploaded.
    """
    _validate(package)
    names = _inspect(t, package)
    record('runtime_stage_begin', {'directory': DIRECTORY, 'existing': names is not None})
    _disable_marker(t, package, names, record)
    if names is None:
        t.mkdir(DIRECTORY)
        names = set()
    _bootstrap(t, package, names, record)
    _wait_idle(t, package, record)
    names = _inspect(t, package)
    _require(names is not None and 'enabled' not in names, 'Staging directory changed')
    for name in sorted(package):
        if name not in names:
            record('runtime_stage_file_intent', {'name': name})
            t.put(DIRECTORY + '/' + name, package[name])
        _require(t.read(DIRECTORY + '/' + name) == package[name], 'Staged runtime readback differs')
        if name.endswith('.sh'):
            t.command('runtime-syntax', f'/bin/ash -n {DIRECTORY}/{name} && echo R3_DEPLOY_SYNTAX', 'R3_DEPLOY_SYNTAX')
    _sync(t)
    _require('enabled' not in _inspect(t, package, complete=True), 'Runtime unexpectedly enabled')
    record('runtime_staged', {'files': len(package), 'enabled': False})
    return deployment_manifest(package)


def activate(t, package, record):
    """Last installation step; complete exact files required, no auto launch."""
    _validate(package)
    names = _inspect(t, package, complete=True)
    if 'enabled' in names:
        return {'enabled': True, 'already_enabled': True, 'automatic_launch': False}
    _wait_idle(t, package, record)
    _require('enabled' not in _inspect(t, package, complete=True), 'Runtime changed before activation')
    record('runtime_enable_intent', {'path': ENABLED})
    t.put(ENABLED, package['enabled.template'])
    _sync(t)
    _require('enabled' in _inspect(t, package, complete=True), 'Runtime enable readback failed')
    record('runtime_enabled', {'automatic_launch': False})
    return {'enabled': True, 'already_enabled': False, 'automatic_launch': False}


def disable(t, package, record):
    """Graceful fixed-version disable; busy/unknown states never force kill."""
    _validate(package)
    names = _inspect(t, package)
    if names is None:
        return {'present': False, 'enabled': False}
    _disable_marker(t, package, names, record)
    # A partial deployment may lack probe files. Refuse to infer idle; the
    # caller may resume stage to restore the known probe then retry cleanup.
    _require({'worker.sh', 'launch.elf'} <= names, 'Partial runtime lacks idle probe; resume stage before cleanup')
    _wait_idle(t, package, record)
    record('runtime_disabled_idle', {})
    return {'present': True, 'enabled': False}


def cleanup(t, package, record):
    """Delete only this exact version after disable+idle; do not touch bridge.

    Upper layer must first disarm/restore its startup bridge. This function does
    not restore RAM, slot properties or another application's prior startup.
    """
    state = disable(t, package, record)
    if not state['present']:
        return {'removed': False, 'already_absent': True}
    names = _inspect(t, package)
    _require(names is not None and 'enabled' not in names, 'Runtime changed during cleanup')
    # Keep the disabled probe pair until all other exact files are removed.
    ordered = sorted(names - {'worker.sh', 'launch.elf'}) + ['worker.sh', 'launch.elf']
    for name in ordered:
        record('runtime_remove_file_intent', {'name': name})
        t.delete(DIRECTORY + '/' + name, package[name])
    t.command('runtime-rmdir', f'/bin/busybox rmdir {DIRECTORY} && echo R3_DEPLOY_REMOVED', 'R3_DEPLOY_REMOVED')
    _sync(t)
    _require(not t.exists(DIRECTORY), 'Runtime directory removal not confirmed')
    record('runtime_removed', {'bridge_changed': False, 'ram_restored': False})
    return {'removed': True, 'already_absent': False}
