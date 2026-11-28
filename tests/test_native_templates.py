"""Offline template integrity and refusal checks. No USB or firmware files."""
from pathlib import Path
import hashlib
import importlib.util
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("native_templates_test_module", ROOT / "native_templates.py")
nt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nt)


class NativeTemplateTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("keystone"), "Developer Keystone package unavailable")
    def test_rebuild_from_sanitized_source_is_byte_identical(self):
        for kind in ("apply", "restore"):
            info = nt.template_info(kind)
            self.assertEqual(nt.build_template(kind),
                             (ROOT / "native_templates" / info["template_file"]).read_bytes())

    def test_both_fixed_templates_have_only_empty_patch_inputs(self):
        for kind in ("apply", "restore"):
            info = nt.template_info(kind)
            self.assertEqual((info["size"], info["expected"]["offset"], info["expected"]["size"]),
                             (12916, 2400, 10516))
            self.assertEqual(info["patch_words"]["size"], 248)
            self.assertEqual(len(info["patch_words"]["slots"]), 62)
            data = (ROOT / "native_templates" / info["template_file"]).read_bytes()
            self.assertEqual(data[2400:], bytes(10516))
            for slot in info["patch_words"]["slots"]:
                self.assertEqual(data[slot["offset"]:slot["offset"] + 4], bytes(4))
            self.assertNotEqual(hashlib.sha256(data).hexdigest(), info["output_sha256"])

    def test_unknown_kind_cannot_choose_another_file(self):
        for value in ("../apply", "native-apply", "", None):
            with self.assertRaises(nt.TemplateError):
                nt.template_info(value)

    def test_zero_or_truncated_guard_is_not_accepted_as_verified(self):
        for kind in ("apply", "restore"):
            for data in (b"", bytes(10515), bytes(10516), bytearray(10516)):
                with self.assertRaises(nt.TemplateError):
                    nt.fill(kind, data, bytes(248))

    def test_source_explicitly_has_no_embedded_guard_or_step_words(self):
        for kind in ("apply", "restore"):
            source = (ROOT / "native_templates" / (kind + ".s")).read_text(encoding="ascii")
            self.assertIn("expected: .zero 10516", source)
            self.assertNotIn("expected: .byte", source)
            step_line = next(line for line in source.splitlines() if line.startswith("steps: .word "))
            words = list(map(int, step_line.split(".word ", 1)[1].split(",")))
            self.assertEqual(len(words), 155)
            for at in range(0, len(words), 5):
                self.assertEqual(words[at + 2:at + 4], [0, 0])


if __name__ == "__main__":
    unittest.main()
