"""Fixed-range installer I/O. Never discovers a camera or connects at import.

The enclosing transaction supplies exact ranges and owns the journal and live
context checks. UI executable bytes are always produced by pinned templates.
No user-provided address or code is accepted through the desktop interface.
"""
import hashlib
import os
import struct
import uuid

import ui_templates


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class NativeIO:
    def __init__(self, camera, ranges, record):
        self.camera = camera
        self.ranges = tuple(ranges)
        self.record = record
        self.uncertain = False
        require(all(type(a) is int and type(n) is int and 0 < n <= 16384
                    and 0x00108000 <= a < a + n <= 0x048c6000 for a, n in self.ranges),
                'Invalid fixed native range')

    def allowed(self, address, size):
        return type(address) is int and type(size) is int and size > 0 and any(
            a <= address < address + size <= a + n for a, n in self.ranges)

    def read(self, address, size):
        require(self.allowed(address, size), 'Native read outside captured plan')
        result = []
        for off in range(0, size, 511):
            n = min(511, size - off)
            raw = self.camera.readMemory(address + off, n)
            require(type(raw) is bytes and len(raw) == n, 'Short native read')
            result.append(raw)
        return b''.join(result)

    def write(self, address, before, after):
        require(not self.uncertain, 'Earlier native write uncertain; only read-only inspection is allowed')
        require(type(before) is bytes and type(after) is bytes and len(before) == len(after) == 4,
                'Native writes must be exact words')
        require(type(address) is int and address % 4 == 0 and address >= 0x02e68000,
                'Invalid native write address')
        require(self.read(address, 4) == before, 'Native write preimage changed')
        self.record('native_write_intent', dict(address=address, before=before.hex(), after=after.hex()))
        try:
            self.camera.writeMemory(address, after)
            require(self.read(address, 4) == after, 'Native write readback differs')
        except BaseException:
            self.uncertain = True
            self.record('native_write_uncertain', dict(address=address))
            raise
        self.record('native_write_verified', dict(address=address))


class UIIO:
    def __init__(self, terminal, path, inputs, record):
        self.t = terminal
        self.path = path
        self.inputs = inputs
        self.record = record
        self.instance_id = uuid.uuid4().hex
        self.directory = '/tmp_bt/r3-native-installer-' + self.instance_id
        self.created = False
        self.staged = {}
        self.outputs = {}
        self.uncertain = False
        self.seq = 0
        self.pending_output = None
        self.regions = {}
        for step in range(31, 36):
            spec = ui_templates.template_info('read-' + str(step))
            self.regions[(spec['address'], spec['target_bytes'])] = step

    def _body(self, name):
        item = self.inputs[name]
        return ui_templates.fill(name, item['before'], item['after'])

    def _mark_uncertain(self, exc, helper):
        self.uncertain = True
        try:
            self.record('ui_uncertain', dict(helper=helper, directory=self.directory,
                                            output=self.pending_output))
        except BaseException as journal_error:
            if hasattr(exc, 'add_note'):
                exc.add_note('UI uncertainty journal also failed: ' + repr(journal_error))

    def _save_frame(self, raw):
        require(type(raw) is bytes, 'UI frame is not bytes')
        path = self.path / f'ui-frame-{self.instance_id}-{self.seq}.bin'
        # Independent UIIO instances share the session folder. Never overwrite
        # another instance/earlier frame, and keep the remote receipt until this
        # exact local copy has been flushed, fsynced and read back.
        with path.open('xb') as file:
            require(file.write(raw) == len(raw), 'Short local UI frame write')
            file.flush()
            os.fsync(file.fileno())
        require(path.read_bytes() == raw, 'Local UI frame readback differs')
        self.record('ui_frame_saved', dict(output=self.pending_output, local_file=path.name,
                                          bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))

    def _release_frame(self, raw):
        output = self.pending_output
        require(output is not None and self.outputs.get(output) == raw, 'UI receipt ownership differs')
        self.record('ui_frame_cleanup_intent', dict(output=output))
        # Terminal.delete verifies exact contents and confirms absence. Release
        # only after _decode succeeded; failed/malformed receipts stay in place.
        self.t.delete(output, raw)
        del self.outputs[output]
        self.pending_output = None
        self.record('ui_frame_released', dict(output=output))

    def _run(self, name):
        require(not self.uncertain, 'Earlier UI result uncertain; preserve the session')
        require(self.pending_output is None, 'Previous UI receipt has not been decoded and released')
        body = self._body(name)
        filename = self.directory + '/' + name + '.elf'
        try:
            if not self.created:
                self.record('ui_stage_intent', dict(directory=self.directory))
                self.t.mkdir(self.directory)
                self.created = True
            if filename not in self.staged:
                self.t.put(filename, body)
                self.staged[filename] = body
                self.t.command('ui-mode', f'/bin/busybox chmod 700 {filename} && echo R3_UI_MODE', 'R3_UI_MODE')
            require(self.staged[filename] == body, 'Staged helper changed')
            self.seq += 1
            output = self.directory + '/result-' + str(self.seq) + '.bin'
            self.pending_output = output
            self.record('ui_run_intent', dict(helper=name, output=output))
            self.t.command('ui-run', f'{filename} >{output} && echo R3_UI_RETURNED', 'R3_UI_RETURNED')
            raw = self.t.read(output)
            self.outputs[output] = raw
            self._save_frame(raw)
            return raw
        except BaseException as exc:
            self._mark_uncertain(exc, name)
            raise

    @staticmethod
    def _decode(raw, address, size, before=None, after=None):
        require(type(raw) is bytes and len(raw) == 32 + 2 * size, 'UI frame length differs')
        fd, seek, count, match, written, again, closed, rollback = struct.unpack('<8i', raw[:32])
        require(fd >= 0 and seek == address and count == size and closed == 0, 'UI operation failed')
        first, last = raw[32:32 + size], raw[32 + size:]
        if after is None:
            require(before is None and (match, written, again, rollback) == (0, 0, 0, 0)
                    and last == bytes(size), 'Unexpected write in UI reader')
            return first
        require(first == before and last == after and (match, written, again, rollback) == (1, size, size, 0),
                'UI write/readback incomplete')
        return last

    def read(self, address, size):
        require((address, size) in self.regions, 'UI range outside reviewed template set')
        raw = self._run('read-' + str(self.regions[(address, size)]))
        try:
            result = self._decode(raw, address, size)
            self._release_frame(raw)
            return result
        except BaseException as exc:
            self._mark_uncertain(exc, 'read-' + str(self.regions[(address, size)]))
            raise

    def write(self, address, before, after):
        require(type(before) is bytes and type(after) is bytes and len(before) == len(after), 'UI data size differs')
        require((address, len(before)) in self.regions, 'UI write outside reviewed template set')
        step = self.regions[(address, len(before))]
        candidates = [f'{kind}-{step}' for kind in ('apply', 'restore')]
        matches = [n for n in candidates if self.inputs.get(n) == dict(before=before, after=after)]
        require(len(matches) == 1, 'Unknown UI preimage or target')
        require(self.read(address, len(before)) == before, 'UI current preimage differs')
        self.record('ui_write_intent', dict(helper=matches[0], address=address, before=before.hex(), after=after.hex()))
        raw = self._run(matches[0])
        try:
            self._decode(raw, address, len(before), before, after)
            self._release_frame(raw)
        except BaseException as exc:
            self._mark_uncertain(exc, matches[0])
            raise
        self.record('ui_write_verified', dict(helper=matches[0]))

    def cleanup(self):
        require(not self.uncertain, 'Uncertain helper state; keep owned temporary files for inspection')
        if not self.created:
            return
        try:
            require(not self.outputs and self.pending_output is None,
                    'Uncollected UI receipts must be preserved')
            for path, body in list(self.staged.items()):
                self.t.delete(path, body)
                del self.staged[path]
            self.t.command('ui-clean', f'/bin/busybox rmdir {self.directory} && echo R3_UI_CLEAN', 'R3_UI_CLEAN')
            self.created = False
            self.record('ui_cleaned', dict(directory=self.directory))
        except BaseException as exc:
            self._mark_uncertain(exc, 'cleanup')
            raise
