"""Fixed UI helper templates with exact local before/after inputs.

No USB, process discovery, deployment or arbitrary-address helper generation.
The output assumes the independently checked original UI process is PID 158.
This module cannot establish process identity or execution quiescence itself.
"""
from pathlib import Path
import copy
import hashlib
import json
import struct

DIRECTORY = Path(__file__).resolve().parent / "ui_templates"
MANIFEST_SHA256 = "85d8c6fc7045be3af7f3db678d3a70448868fa39a3b5ca0dc0939c9b02df4174"
NAMES = frozenset(f"{mode}-{step}" for mode in ("apply", "restore", "read") for step in range(31, 36))


class TemplateError(ValueError):
    pass


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _require(condition, message):
    if not condition:
        raise TemplateError(message)


def _load(name):
    _require(type(name) is str and name in NAMES, "Unknown UI helper")
    raw = (DIRECTORY / "manifest.json").read_bytes()
    _require(_sha(raw) == MANIFEST_SHA256, "UI template manifest differs")
    entry = json.loads(raw)["templates"][name]
    blob = (DIRECTORY / entry["template_file"]).read_bytes()
    source = (DIRECTORY / entry["source_file"]).read_bytes()
    _require(len(blob) == entry["size"] and _sha(blob) == entry["template_sha256"],
             "UI template binary differs")
    _require(_sha(source) == entry["source_sha256"], "UI template source differs")
    used = set()
    for field in entry["inputs"].values():
        at, size = field["offset"], field["size"]
        indexes = set(range(at, at + size))
        _require(at >= 0 and at + size <= len(blob) and not used.intersection(indexes),
                 "UI template input ranges invalid")
        _require(blob[at:at + size] == bytes(size), "UI input placeholder is not empty")
        used.update(indexes)
    return blob, entry


def template_info(name):
    """Return fixed bounds and hashes, without any original parameter bytes."""
    _, entry = _load(name)
    return copy.deepcopy(entry)


def fill(name, before, after):
    """Return the pinned helper after both local byte arrays are verified.

    For read-31/32/33 both inputs are the stock preimage; read-34/35 take two
    zero arrays. Restore inputs reverse the apply inputs. No array is accepted
    on size alone. A zero exit status from the resulting ELF is NOT proof of
    successful reading/writing: the caller must verify the full report.
    """
    blob, entry = _load(name)
    result = bytearray(blob)
    for label, data in (("before", before), ("after", after)):
        field = entry["inputs"][label]
        _require(type(data) is bytes, label + " must be immutable bytes")
        _require(len(data) == field["size"], label + " size differs")
        _require(_sha(data) == field["sha256"], label + " hash differs")
        result[field["offset"]:field["offset"] + field["size"]] = data
    result = bytes(result)
    _require(len(result) == entry["size"] and _sha(result) == entry["output_sha256"],
             "Filled UI helper differs from reviewed output")
    return result


def build_template(name):
    """Developer-only assembly of the empty template; requires Keystone."""
    _, entry = _load(name)
    from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
    source = (DIRECTORY / entry["source_file"]).read_text(encoding="ascii")
    code = bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(source, addr=0x10100)[0])
    result = bytearray(256 + len(code))
    result[:52] = struct.pack("<16sHHIIIIIHHHHHH", b"\x7fELF\x01\x01\x01" + bytes(9),
                             2, 40, 1, 0x10100, 52, 0, 0x05000000, 52, 32, 2, 0, 0, 0)
    for index, header in enumerate(((1, 0, 0x10000, 0x10000, len(result), len(result), 5, 4096),
                                     (0x6474e551, 0, 0, 0, 0, 0, 6, 16))):
        struct.pack_into("<8I", result, 52 + 32 * index, *header)
    result[256:] = code
    if len(result) % 512 == 0:
        result += b"\0\0"
    result = bytes(result)
    _require(len(result) == entry["size"] and _sha(result) == entry["template_sha256"],
             "Reassembled UI template differs")
    return result
