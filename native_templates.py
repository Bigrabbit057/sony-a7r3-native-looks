"""Fill two fixed native rebuild templates using locally verified inputs.

No camera connection, installation, firmware parsing or arbitrary code input.
The manifest and every input/output are pinned to the reviewed helper version.
These two helpers alone do not implement a first installation or UI recovery.
"""
from pathlib import Path
import copy
import hashlib
import json
import struct

DIRECTORY = Path(__file__).resolve().parent / "native_templates"
MANIFEST_SHA256 = "fb6db4e0dc4f262d8f32c4527bf4725e48073b457f10de3ac72dec260cf5b8fc"


class TemplateError(ValueError):
    pass


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _require(ok, message):
    if not ok:
        raise TemplateError(message)


def _load(kind):
    _require(type(kind) is str and kind in ("apply", "restore"), "Unknown helper kind")
    raw = (DIRECTORY / "manifest.json").read_bytes()
    _require(_sha(raw) == MANIFEST_SHA256, "Template manifest differs")
    manifest = json.loads(raw)
    entry = manifest["templates"][kind]
    template = (DIRECTORY / entry["template_file"]).read_bytes()
    source = (DIRECTORY / entry["source_file"]).read_bytes()
    _require(len(template) == entry["size"] and _sha(template) == entry["template_sha256"],
             "Template binary differs")
    _require(_sha(source) == entry["source_sha256"], "Template source differs")
    # All replaced data must still be zero. This is also checked by the hash.
    ranges = [entry["expected"], *entry["patch_words"]["slots"]]
    occupied = set()
    for field in ranges:
        at, size = field["offset"], field["size"]
        indexes = set(range(at, at + size))
        _require(at >= 0 and at + size <= len(template) and not occupied.intersection(indexes),
                 "Invalid or overlapping placeholder")
        _require(template[at:at + size] == bytes(size), "Placeholder is not empty")
        occupied.update(indexes)
    return template, entry


def template_info(kind):
    """Return the validated fixed input layout, including expected SHA-256 pins."""
    _, entry = _load(kind)
    return copy.deepcopy(entry)


def build_template(kind):
    """Developer-only reproducible build of the empty template; needs Keystone.

    Returns an unfilled template, never a deployable helper. No files are saved.
    """
    _, entry = _load(kind)
    from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
    source = (DIRECTORY / entry["source_file"]).read_text(encoding="ascii")
    code = bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(source, addr=entry["assembly_entry"])[0])
    result = bytearray(256 + len(code))
    result[:52] = struct.pack("<16sHHIIIIIHHHHHH", b"\x7fELF\x01\x01\x01" + bytes(9),
                             2, 40, 1, entry["assembly_entry"], 52, 0, 0x05000000,
                             52, 32, 2, 0, 0, 0)
    headers = ((1, 0, 0x10000, 0x10000, len(result), len(result), 5, 4096),
               (0x6474e551, 0, 0, 0, 0, 0, 6, 16))
    for index, header in enumerate(headers):
        struct.pack_into("<8I", result, 52 + 32 * index, *header)
    result[256:] = code
    if len(result) % 512 == 0:
        result += b"\0\0"
    result = bytes(result)
    _require(len(result) == entry["size"] and _sha(result) == entry["template_sha256"],
             "Rebuilt template differs")
    return result


def fill(kind, expected_guard, patch_words):
    """Return the byte-identical reviewed ELF, or fail before returning any ELF.

    expected_guard: exactly 10516 verified bytes in the manifest's region order.
    patch_words: exactly 248 bytes, 31 before/after uint32 pairs in execution
    order. Apply and restore have different pins and order. Neither argument
    is trusted merely because it came from a camera; exact hashes must match.

    The caller is responsible for device identity/readiness and obtaining the
    inputs through its bounded verification path. No output is saved here.
    """
    template, entry = _load(kind)
    for label, data, field in (("Expected guard", expected_guard, entry["expected"]),
                               ("Patch words", patch_words, entry["patch_words"])):
        _require(type(data) is bytes, label + " must be immutable bytes")
        _require(len(data) == field["size"], label + " length differs")
        _require(_sha(data) == field["sha256"], label + " hash differs")
    result = bytearray(template)
    field = entry["expected"]
    result[field["offset"]:field["offset"] + field["size"]] = expected_guard
    cursor = 0
    for field in entry["patch_words"]["slots"]:
        size = field["size"]
        result[field["offset"]:field["offset"] + size] = patch_words[cursor:cursor + size]
        cursor += size
    _require(cursor == len(patch_words), "Patch input not fully consumed")
    result = bytes(result)
    _require(len(result) == entry["size"] and _sha(result) == entry["output_sha256"],
             "Filled helper differs from reviewed executable")
    return result
