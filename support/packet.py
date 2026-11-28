"""Bounded /usr-backup staging reader, adapted from Creative Studio.

Only the exact owned backup chunk path is accepted. No arbitrary file reads,
speculative padding reads, USB discovery or writes to camera storage.
"""
import re
import struct

HEADER = struct.Struct('<IHHBBBB')


def exact(driver, count):
    if type(count) is not int or not 0 < count <= 262146:
        raise ValueError('Invalid bounded packet length')
    data = bytearray()
    empty_packets = 0
    while len(data) < count:
        request = min(32768, count - len(data))
        part = driver.read(request)
        if not isinstance(part, (bytes, bytearray)):
            raise ValueError('Invalid USB packet representation')
        if not part:
            empty_packets += 1
            if empty_packets > 16:
                raise ValueError('Too many empty USB packets before declared payload completed')
            continue
        if len(part) > request:
            raise ValueError('Oversized USB response')
        data.extend(part)
    return bytes(data)


def read_staged_file(camera, path, expected_size):
    if type(path) is not str or not re.fullmatch(r'/tmp_bt/csboot-full-[0-9a-f]{32}/chunk.bin', path):
        raise ValueError('Only the owned backup chunk may be read')
    if type(expected_size) is not int or not 514 <= expected_size <= 262146 or expected_size % 512 != 2:
        raise ValueError('Unexpected staged-file size')
    dev = camera.dev
    if tuple(dev.driver.getId()) != (0x054c, 0x0336):
        raise ValueError('Unexpected service USB identity')
    sequence = dev._sequence
    if type(sequence) is not int or not 0 <= sequence <= 0xffff:
        raise ValueError('Invalid service sequence')
    name = path.encode('ascii')
    name += b'\0' * (4 - len(name) % 4)
    request = struct.pack('<HH', 2, len(name)) + name
    dev.driver.write(HEADER.pack(len(request), 0xff01, sequence, 0, 0, 0, 0) + request)
    raw = exact(dev.driver, HEADER.size)
    fields = HEADER.unpack(raw)
    if fields != (expected_size, 0xff01, sequence, 3, 0, 0, 1):
        raise ValueError('Unexpected staged-file response ' + raw.hex())
    body = exact(dev.driver, expected_size)
    dev._sequence = (sequence + 1) & 0xffff
    return body, dict(header_hex=raw.hex(), payload_bytes=len(body), extra_padding_read=False)
