"""Four fixed R3 Backup color sources, independent of the RAM transaction.

Reads use the bounded packet path verified on the reference body. Restoration
uses its hash-pinned original bk tool, never the unsupported large USB write.
No device discovery or writes at import. Only three source IDs are writable.
"""
import hashlib
import json
import os
import struct
import uuid

import first_install_plan as first
from camera_io import lines

BLOCKS = {'config': (0x30001, 4608), 'table0': (0x30004, 1280),
          'table1': (0x30005, 1280), 'table2': (0x30006, 1280)}
WRITABLE = ('config', 'table1', 'table2')
HEADER = struct.Struct('<IHHBBBB')
BK = '/usr/bin/bk.elf'
BK_MD5 = '906081a186bdd76caa4df7bf6b33f2eb'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def validate(blocks):
    require(type(blocks) is dict and set(blocks) == set(BLOCKS), 'Incomplete color source backup')
    for name, (_, size) in BLOCKS.items():
        require(type(blocks[name]) is bytes and len(blocks[name]) == size, 'Color source size differs: ' + name)
    return blocks


def prefix(regions, name):
    row = next(r for r in first.load_manifest()['regions'] if r['name'] == name)
    at = row['captured_address'] - row['address']
    raw = regions[name][at:at + row['captured_size']]
    require(len(raw) == (4608 if name == 'config' else 1215), 'Color source layout differs')
    return raw


def validate_original(blocks, regions):
    validate(blocks)
    for name in BLOCKS:
        raw = prefix(regions, name)
        require(blocks[name][:len(raw)] == raw, 'Color source does not match original RAM: ' + name)
    return blocks


def classify(blocks, original, target_regions):
    """Exact original/target bytes only, including the saved LUT tails."""
    validate(blocks); validate(original)
    states = {}
    for name in BLOCKS:
        raw = prefix(target_regions, name)
        target = raw + original[name][len(raw):]
        require(name in WRITABLE or target == original[name], 'Untouched source target differs')
        require(blocks[name] in (original[name], target), 'Unknown color source: ' + name)
        states[name] = 'original' if blocks[name] == original[name] else 'target'
    return states


def _exact(driver, length):
    data = bytearray(); empty = 0
    while len(data) < length:
        part = driver.read(min(length - len(data), 32768))
        if not part:
            empty += 1
            require(empty <= 16, 'Repeated empty color source packets')
            continue
        require(len(part) <= length - len(data), 'Oversized color source packet')
        data.extend(part)
    return bytes(data)


def read_block(camera, name):
    require(name in BLOCKS, 'Unapproved color source')
    ident, expected = BLOCKS[name]
    dev = camera.dev
    require(tuple(dev.driver.getId()) == (0x054c, 0x0336), 'Unexpected USB service identity')
    sequence = dev._sequence & 0xffff
    request = struct.pack('<HHI', 0x603, 1, ident)
    dev.driver.write(HEADER.pack(len(request), 0x40, sequence, 0, 0, 0, 0) + request)
    size, pfunc, seq, version, micon, offset, response = HEADER.unpack(_exact(dev.driver, HEADER.size))
    require((pfunc, seq, version, micon, offset, response) == (0x40, sequence, 3, 0, 0, 0)
            and size == expected, 'Unexpected color source response')
    raw = _exact(dev.driver, size)
    dev._sequence = (sequence + 1) & 0xffff
    return raw


def argument_file(raw):
    # Each byte MUST be a separate argument. Packed hex would be parsed as one
    # byte and the original tool would zero-fill the remainder of the block.
    data = (' '.join(f'{x:02x}' for x in raw) + '\n').encode('ascii')
    if len(data) % 512 == 0:
        data += b'\n'
    require(len(data.split()) == len(raw) and bytes(int(x, 16) for x in data.split()) == raw,
            'Color source argument encoding differs')
    return data


class ColorSources:
    def __init__(self, io):
        self.io = io
        self.uncertain = False

    def read(self):
        require(not self.uncertain, 'Color source transport uncertain')
        try:
            self.io.guard()
            a = {name: read_block(self.io.camera, name) for name in BLOCKS}
            b = {name: read_block(self.io.camera, name) for name in BLOCKS}
            require(a == b, 'Unstable color sources')
            self.io.guard()
            return validate(a)
        except BaseException:
            self.uncertain = True
            raise

    def restore(self, original, original_regions, target_regions):
        """Only after RAM restore; save, re-read, then clean temporary inputs."""
        require(not self.io.uncertain and not self.uncertain, 'Adapter uncertain before source restore')
        validate_original(original, original_regions)
        before = self.read()
        states = classify(before, original, target_regions)
        # Do not save while recipe RAM could be copied back into Backup.
        for row in first.required_regions():
            if row['name'] in BLOCKS:
                require(self.io.read(row['domain'], row['address'], row['size']) == original_regions[row['name']],
                        'Original color RAM required before source restore')
        t, record = self.io.t, self.io.record
        require(t.md5(BK) == BK_MD5, 'Original configuration tool differs')
        directory = '/tmp_bt/r3-source-original-' + uuid.uuid4().hex
        staged = {}; created = False
        # Durable private evidence before any source mutation, including tails.
        evidence = self.io.path / ('color-source-before-' + uuid.uuid4().hex + '.json')
        with evidence.open('xb') as out:
            data = json.dumps({k: v.hex() for k, v in before.items()}, sort_keys=True).encode()
            out.write(data); out.flush(); os.fsync(out.fileno())
        require(evidence.read_bytes() == data, 'Source evidence readback differs')
        record('color_source_restore_prepared', dict(states=states, backup=evidence.name))
        try:
            expected = dict(before)
            for name in WRITABLE:
                if expected[name] == original[name]:
                    continue
                require(self.read() == expected, 'Color source preimage changed')
                ident, size = BLOCKS[name]
                if not created:
                    t.mkdir(directory); created = True
                filename = directory + f'/bytes-{ident:08x}.txt'
                payload = argument_file(original[name])
                t.put(filename, payload); staged[filename] = payload
                self.io.guard()
                record('color_source_write_intent', dict(name=name, bytes=size,
                       before_sha256=hashlib.sha256(expected[name]).hexdigest(),
                       after_sha256=hashlib.sha256(original[name]).hexdigest()))
                self.uncertain = True
                result = t.command('bk-original-source-write',
                    f'set -- $(/bin/busybox cat {filename}); if [ "$#" = {size} ]; then '
                    f'{BK} w 0x{ident:08x} "$@"; bk_result=$?; echo BK_SOURCE_RETURN:$bk_result; '
                    'else echo BK_SOURCE_COUNT_FAILED; fi', timeout=30)
                require(b'BK_SOURCE_COUNT_FAILED' not in lines(result)
                        and b'BK_SOURCE_RETURN:255' in lines(result), 'Original tool return differs')
                # 255 is its decoded normal return, NOT proof that it wrote.
                require(read_block(self.io.camera, name) == original[name]
                        and read_block(self.io.camera, name) == original[name], 'Color source write readback differs')
                self.uncertain = False
                expected[name] = original[name]
                require(self.read() == expected, 'Color source changed outside requested block')
                record('color_source_write_verified', dict(name=name))
            require(self.read() == original, 'Original color sources incomplete')
            self.io.sync_settings()
            require(self.read() == original, 'Saved color sources differ')
            record('color_sources_restored', dict(saved=True, cold_verified=False))
            for filename, payload in staged.items():
                t.delete(filename, payload)
            if created:
                t.command('bk-source-input-clean', f'/bin/busybox rmdir {directory} && echo BK_INPUT_CLEAN', 'BK_INPUT_CLEAN')
        except BaseException:
            self.uncertain = True
            raise
