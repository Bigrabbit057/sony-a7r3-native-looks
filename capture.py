"""Fixed session capture/transaction adapter; importing/constructing is passive.

Only explicit methods touch the callback's existing camera session. This module
does not discover USB or expose addresses to HTTP. Snapshot bytes/fingerprints
are private and must not be returned to the browser or published.
"""
import hashlib
import json
from pathlib import Path
import re
import uuid

import first_install_plan as plan
import memory_io
import runtime_inputs
import settings_transaction
import ui_templates
from color_sources import ColorSources

SO = '/usr/lib/viewUnified2.so'
SO_MD5 = '642ec1fe93e49f02fe19f4455bd429b8'
BASE = 0x151d6000


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def settings_spec():
    raw = json.loads((Path(__file__).parent / 'support/property-sizes.json').read_bytes())
    require(type(raw) is dict, 'Invalid setting layout')
    sizes = {}
    for key, size in raw.items():
        require(type(key) is str and re.fullmatch(r'0x[0-9a-f]{8}', key)
                and type(size) is int and 0 < size <= 1048576, 'Invalid setting field')
        sizes[int(key, 16)] = size
    layout = json.dumps({str(k): v for k, v in sizes.items()}, sort_keys=True, separators=(',', ':')).encode()
    require(len(sizes) == plan.SETTINGS_COUNT
            and hashlib.sha256(layout).hexdigest() == plan.SETTINGS_LAYOUT_SHA256, 'Setting layout differs')
    return {f'0x{k:08x}': '00' * v for k, v in sizes.items()}


class CaptureIO:
    def __init__(self, camera, backend, identity, fingerprint, t, path, record):
        self.camera, self.backend, self.t = camera, backend, t
        self.identity, self.fingerprint = dict(identity), fingerprint
        self.path, self.record = Path(path), record
        self.native = self.ui = None
        self.boot_id = None
        self.original_ui = {}
        self._uncertain = False
        self._settings = self._original_slots = None
        self._source = None
        self._closed = False
        self.color_sources = ColorSources(self)

    @property
    def uncertain(self):
        return (self._uncertain or self.color_sources.uncertain
                or bool(self.native and self.native.uncertain) or bool(self.ui and self.ui.uncertain))

    def initialize(self):
        require(self.native is None and not self._closed, 'Capture adapter already initialized/closed')
        require(self.identity == plan.SCOPE and type(self.fingerprint) is str
                and re.fullmatch('[0-9a-f]{64}', self.fingerprint), 'Unsupported body identity')
        self.expected = settings_spec()
        self.t.mounts()
        self.t.hardware()
        self.boot_id = self.t.boot_id()
        require(type(self.boot_id) is str and re.fullmatch('[0-9a-f-]{36}', self.boot_id), 'Invalid boot identity')
        require(self.t.md5(SO) == SO_MD5, 'Original UI file differs')
        self.rows = plan.required_regions()
        self.kernel_rows = runtime_inputs.manifest()['kernel_regions']
        factory = {r['name']: r for r in plan.load_manifest()['regions']}
        inputs = {}
        # Never transfer the multi-megabyte shared object through this USB file
        # API. Only five fixed slices (322 bytes total) cross the connection.
        directory = '/tmp_bt/r3-ui-source-' + uuid.uuid4().hex
        self.record('ui_source_stage_intent', dict(directory=directory))
        self.t.mkdir(directory)
        files = {}
        for index, row in enumerate(self.rows[12:], 31):
            start = row['address'] - BASE
            require(type(start) is int and start >= 0 and row['size'] in (4, 8, 102, 200), 'Invalid fixed UI source slice')
            filename = directory + '/' + str(index) + '.bin'
            self.t.command('ui-source-read', f'/bin/busybox dd if={SO} of={filename} bs=1 skip={start} count={row["size"]} 2>/dev/null && echo R3_SOURCE_READ', 'R3_SOURCE_READ')
            body = self.t.read(filename)
            require(type(body) is bytes and len(body) == row['size'] and hashlib.sha256(body).hexdigest() == factory[row['name']]['factory_sha256'], 'Original UI slice differs')
            files[filename] = body
            self.original_ui[row['name']] = body
            data = body if index < 34 else bytes(row['size'])
            name = f'read-{index}'
            ui_templates.fill(name, data, data)
            inputs[name] = dict(before=data, after=data)
        require(self.t.md5(SO) == SO_MD5, 'Original UI file changed during slice reads')
        require(self.t.boot_id() == self.boot_id, 'Boot changed during source slice reads')
        for filename, body in files.items():
            self.t.delete(filename, body)
        self.t.command('ui-source-clean', f'/bin/busybox rmdir {directory} && echo R3_SOURCE_CLEAN', 'R3_SOURCE_CLEAN')
        self.record('ui_source_cleaned', dict(directory=directory, slices=5, bytes=322))
        ranges = [(r['address'], r['size']) for r in self.rows if r['domain'] == 'native']
        ranges += [(a, n) for _, a, n in plan.SOURCE_READS]
        ranges += [(r['address'], r['size']) for r in self.kernel_rows]
        self.native = memory_io.NativeIO(self.camera, ranges, self.record)
        self.ui = memory_io.UIIO(self.t, self.path, inputs, self.record)
        require(self.t.boot_id() == self.boot_id, 'Boot changed during initialization')
        self.record('capture_initialized', dict(region_count=len(self.rows), settings_count=len(self.expected)))
        return self

    prepare = initialize

    def guard(self):
        require(self.native is not None and not self._closed, 'Capture adapter not initialized')
        require(self.t.boot_id() == self.boot_id, 'Boot changed during session')
        require(self.t.ticks(158) == 125, 'UI process identity changed during session')
        if self._source is not None:
            scene, style = self._source
            require(self.native.read(plan.SOURCE_READS[0][1], 12) == scene
                    and self.native.read(plan.SOURCE_READS[1][1], 44) == style,
                    'Source mode/style changed since capture')

    def full_guard(self):
        require(self.native is not None and not self._closed, 'Capture adapter not initialized')
        self.t.mounts()
        self.t.hardware()
        require(self.t.boot_id() == self.boot_id, 'Boot changed during session')

    def _read_settings(self):
        values = settings_transaction.read_values(self.backend, self.expected)
        require(type(values) is dict and set(values) == set(self.expected), 'Incomplete settings result')
        return {int(k, 16): bytes.fromhex(v) for k, v in values.items()}

    def read(self, domain, address, size):
        require(self.native is not None and not self._closed, 'Capture adapter not initialized')
        if domain == 'native':
            return self.native.read(address, size)
        if domain == 'ui':
            return self.ui.read(address, size)
        require(domain == 'property' and type(address) is int and address in plan.SLOT_TARGET
                and type(size) is int and size == 1, 'Property read outside eight slot keys')
        value = self.backend.readBackup(address)
        require(type(value) is bytes and len(value) == 1, 'Slot property size differs')
        return value

    def capture(self):
        self.full_guard()
        settings = self._read_settings()
        scene = self.native.read(plan.SOURCE_READS[0][1], 12)
        style = self.native.read(plan.SOURCE_READS[1][1], 44)
        regions = {r['name']: self.read(r['domain'], r['address'], r['size']) for r in self.rows}
        require(self.native.read(plan.SOURCE_READS[0][1], 12) == scene
                and self.native.read(plan.SOURCE_READS[1][1], 44) == style, 'Source mode/style changed during capture')
        require(self._read_settings() == settings, 'Settings changed during capture')
        self.full_guard()
        self._settings = dict(settings)
        self._source = (scene, style)
        if self._original_slots is None:
            self._original_slots = {k: settings[k] for k in plan.SLOT_TARGET}
        snapshot = dict(identity=dict(self.identity), fingerprint=self.fingerprint, boot_id=self.boot_id,
                        regions=regions, settings=settings, scene=scene, style=style)
        self.record('capture_complete', dict(region_count=len(regions), settings_count=len(settings)))
        return snapshot

    snapshot = capture

    def kernel_capture(self):
        self.full_guard()
        before = self._read_settings()
        result = {}
        for r in self.kernel_rows:
            raw = self.native.read(r['address'], r['size'])
            require(self.native.read(r['address'], r['size']) == raw
                    and hashlib.sha256(raw).hexdigest() == r['sha256'], 'Kernel guard differs: ' + r['name'])
            result[r['name']] = raw
        require(self._read_settings() == before, 'Settings changed during kernel capture')
        self.full_guard()
        return result

    def set_restore_plan(self, saved):
        """Authorize only original slot values from this body's validated plan.

        Does not replace the latest current-settings baseline. The enclosing
        transaction must still classify the entire current snapshot before undo.
        """
        require(self.native is not None and not self._closed and not self.uncertain,
                'Restore adapter unavailable/uncertain')
        require(type(saved) is plan.Plan, 'Restore requires a validated fixed plan')
        saved.validate()
        initial = saved.states[0]
        require(initial.fingerprint == self.fingerprint and dict(initial.identity) == self.identity,
                'Restore plan belongs to another body')
        values = dict(initial.settings)
        originals = {key: values[key] for key in plan.SLOT_TARGET}
        require(all(type(value) is bytes and len(value) == 1 for value in originals.values()),
                'Restore plan slot sizes differ')
        self._original_slots = originals
        self.record('slot_restore_plan_checked', dict(slot_properties=len(originals)))

    def set_ui_inputs(self, inputs):
        require(self.ui is not None and not self.uncertain, 'UI adapter unavailable/uncertain')
        require(type(inputs) is dict, 'Invalid UI inputs')
        merged = dict(self.ui.inputs)
        for name, pair in inputs.items():
            require(name in ui_templates.NAMES and type(pair) is dict and set(pair) == {'before', 'after'}, 'Invalid UI helper input')
            ui_templates.fill(name, **pair)
            require(name not in merged or merged[name] == pair, 'Cannot replace existing UI helper')
            merged[name] = dict(pair)
            if name.startswith('apply-'):
                reverse = 'restore-' + name.split('-')[1]
                swapped = dict(before=pair['after'], after=pair['before'])
                ui_templates.fill(reverse, **swapped)
                require(reverse not in merged or merged[reverse] == swapped, 'Conflicting UI restore input')
                merged[reverse] = swapped
        self.ui.inputs = merged

    def write(self, domain, address, before, after):
        require(not self.uncertain, 'Earlier operation uncertain; writes stopped')
        require(type(before) is bytes and type(after) is bytes, 'Immutable write data required')
        if domain == 'property':
            require(type(address) is int and address in plan.SLOT_TARGET
                    and len(before) == len(after) == 1 and self._settings is not None,
                    'Only initialized eight slot properties may be written')
            require(after in (plan.SLOT_TARGET[address], self._original_slots[address]), 'Unsupported slot property target')
        else:
            require(domain in ('native', 'ui'), 'Unknown write domain')
            if domain == 'native':
                require(type(address) is int and len(before) == len(after) == 4
                        and address % 4 == 0 and any(r['domain'] == 'native'
                            and r['address'] <= address < address + 4 <= r['address'] + r['size']
                            for r in self.rows), 'Native write outside fixed installation regions')
        self.guard()
        if domain != 'property':
            try:
                (self.native if domain == 'native' else self.ui).write(address, before, after)
                self.guard()
            except BaseException:
                self._uncertain = True
                raise
            return
        require(self._read_settings() == self._settings and self._settings[address] == before,
                'Settings preimage changed; no write')
        expected = {**self._settings, address: after}
        self.record('slot_write_intent', dict(property_id=address, before=before.hex(), after=after.hex()))
        try:
            self.backend.writeBackup(address, after)
            require(self._read_settings() == expected, 'Slot write/full settings readback differs')
            self.guard()
            self.record('slot_write_verified', dict(property_id=address))
            self._settings = expected
        except BaseException:
            self._uncertain = True
            raise

    def sync_settings(self):
        require(not self.uncertain and self._settings is not None, 'Settings sync unavailable/uncertain')
        self.guard()
        require(self._read_settings() == self._settings, 'Pre-sync settings differ')
        self.record('slot_sync_intent', {})
        try:
            self.backend.syncBackup()
            require(self._read_settings() == self._settings and self._read_settings() == self._settings,
                    'Post-sync full settings differ')
            self.guard()
            self.record('slot_sync_verified', {})
        except BaseException:
            self._uncertain = True
            raise

    sync = sync_settings

    def cleanup(self):
        if self.ui is not None:
            require(not self.uncertain, 'Uncertain session; preserve private helper evidence')
            self.ui.cleanup()
        self._closed = True

    close = cleanup


def summary(snapshot):
    """Public read-only classification: no identifiers, addresses or raw bytes."""
    matches = []
    for r in plan.load_manifest()['regions']:
        at = r['captured_address'] - r['address']
        raw = snapshot['regions'][r['name']][at:at + r['captured_size']]
        digest = hashlib.sha256(raw).hexdigest()
        matches.append((digest == r['factory_sha256'], digest == r['target_sha256']))
    installed = all(target for _, target in matches) and all(snapshot['settings'].get(k) == v for k, v in plan.SLOT_TARGET.items())
    stock = all(factory for factory, _ in matches)
    old_digest = hashlib.sha256(b''.join(snapshot['regions'][r['name']] for r in plan.load_manifest()['regions'])).hexdigest()
    research = old_digest == 'e8e750c167c354e7f22097f778af7dea2e1a4ccba9fe800ecc448fed079e9680' and all(
        snapshot['settings'].get(k) == v for k, v in plan.SLOT_TARGET.items())
    state = 'installed' if installed else 'factory' if stock else 'research-existing' if research else 'unsupported'
    return dict(**plan.SCOPE, installation=state, compatible=stock or installed,
                state_label={'installed': '双槽配方数据已核对', 'factory': '原厂数据已核对',
                             'research-existing': '现有研究版 CC/RVP 完整，需专用升级流程',
                             'unsupported': '当前数据不属于已核对状态'}[state],
                slots=['CC', 'RVP'] if installed or research else [],
                boot_state='仅核对当前数据，未证明本次断电自动重建')
