"""Host-only checks for preservation comparisons and fail-closed input gates."""

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


BUILDER = Path(__file__).resolve().parents[1] / "patch_services.py"
SPEC = importlib.util.spec_from_file_location("patch_services", BUILDER)
policy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(policy)


def method(body):
    return ".method public test()V\n" + body + "\n.end method\n"


class PreservationChecks(unittest.TestCase):
    def test_equivalent_address_labels_compare_equal(self):
        old = method("    if-eqz v0, :cond_a\n    :cond_a\n    return-void")
        new = method("    # shifted address\n    if-eqz v0, :cond_20\n    :cond_20\n    return-void")
        self.assertEqual(policy.normalized_methods(old), policy.normalized_methods(new))

    def test_string_label_text_is_not_normalized(self):
        old = method('    :cond_a\n    const-string v0, ":cond_a"\n    return-void')
        new = method('    :cond_b\n    const-string v0, ":cond_b"\n    return-void')
        self.assertNotEqual(policy.normalized_methods(old), policy.normalized_methods(new))

    def test_field_types_remain_semantic(self):
        old = method("    iget-object v0, p0, Lexample/Task;->top:Lexample/A;\n    return-void")
        new = method("    iget-object v0, p0, Lexample/Task;->top:Lexample/B;\n    return-void")
        self.assertNotEqual(policy.normalized_methods(old), policy.normalized_methods(new))

    def test_changed_instruction_is_detected(self):
        self.assertNotEqual(
            policy.normalized_methods(method("    const/4 v0, 0x0\n    return v0")),
            policy.normalized_methods(method("    const/4 v0, 0x1\n    return v0")),
        )

    def test_escaped_quotes_preserve_literal_content(self):
        old = method(r'    const-string v0, "quote: \" :cond_a"' + "\n    return-void")
        new = method(r'    const-string v0, "quote: \" :cond_b"' + "\n    return-void")
        self.assertNotEqual(policy.normalized_methods(old), policy.normalized_methods(new))

    def test_ambiguous_or_missing_patch_anchor_is_refused(self):
        for text in ("missing", "anchor anchor"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                policy.replace_once(text, "anchor", "replacement")


class InputGates(unittest.TestCase):
    def test_unknown_baseline_is_refused_before_any_output(self):
        self.check_refusal(same_path=False, expected="audited live ROM baseline")

    def test_in_place_output_is_refused_and_input_is_preserved(self):
        self.check_refusal(same_path=True, expected="Input and output must differ")

    def check_refusal(self, same_path, expected):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "original.jar"
            contents = b"deliberately not an audited framework"
            source.write_bytes(contents)
            output = source if same_path else root / "output.jar"
            work = root / "work"
            result = subprocess.run(
                [sys.executable, str(BUILDER), "--input", str(source),
                 "--output", str(output), "--classpath-file", str(root / "absent-classpath"),
                 "--work-dir", str(work)],
                capture_output=True, text=True, timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(expected, result.stderr)
            self.assertEqual(source.read_bytes(), contents)
            self.assertFalse(work.exists())
            if not same_path:
                self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
