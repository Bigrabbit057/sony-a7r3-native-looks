"""Offline checks for fixed UI templates. No USB or firmware inputs."""
from pathlib import Path
import importlib.util
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ui_templates_test_module", ROOT / "ui_templates.py")
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)


class UiTemplateTests(unittest.TestCase):
    def test_all_expected_and_desired_fields_removed(self):
        self.assertEqual(len(ui.NAMES), 15)
        for name in ui.NAMES:
            info = ui.template_info(name)
            data = (ROOT / "ui_templates" / info["template_file"]).read_bytes()
            for field in info["inputs"].values():
                self.assertEqual(data[field["offset"]:field["offset"] + field["size"]],
                                 bytes(field["size"]))
            source = (ROOT / "ui_templates" / info["source_file"]).read_text()
            self.assertIn("expected: .zero ", source)
            self.assertIn("desired: .zero ", source)
            self.assertNotIn("expected: .byte", source)
            self.assertNotIn("desired: .byte", source)

    @unittest.skipUnless(importlib.util.find_spec("keystone"), "Developer Keystone package unavailable")
    def test_all_sanitized_sources_reproduce_templates(self):
        for name in ui.NAMES:
            info = ui.template_info(name)
            self.assertEqual(ui.build_template(name),
                             (ROOT / "ui_templates" / info["template_file"]).read_bytes())

    def test_only_zero_input_readers_can_fill_without_original_data(self):
        for name in ui.NAMES:
            info = ui.template_info(name)
            zeros = bytes(info["target_bytes"])
            if name in ("read-34", "read-35"):
                self.assertEqual(len(ui.fill(name, zeros, zeros)), info["size"])
            else:
                with self.assertRaises(ui.TemplateError):
                    ui.fill(name, zeros, zeros)

    def test_invalid_inputs_and_names_are_rejected(self):
        for name in ("../apply-31", "apply-30", "read-36", None):
            with self.assertRaises(ui.TemplateError):
                ui.template_info(name)
        for bad in (b"", bytes(3), bytearray(4), b"\x01\x00\x00\x00"):
            with self.assertRaises(ui.TemplateError):
                ui.fill("read-35", bad, bytes(4))
            with self.assertRaises(ui.TemplateError):
                ui.fill("read-35", bytes(4), bad)


if __name__ == "__main__":
    unittest.main()
