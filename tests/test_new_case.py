import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "evals", "new_case.py")

CAPTURE = """# Whiplash failure capture

Case id: 28-capture-test
Title: Refund handler always approves
Kind: recall
Split: calibration
Settings: mode=private, fixes=commit-local
Harness: opencode
Model: example-model
Base dir: base
Diff file:
Expected finding: Refund handler returns True for every order, approving invalid refunds.
Expected id: refund-always-approves
Expected keywords: return True, missing ownership check
Min severity: BLOCKER
Lenses include: security
Lenses exclude: maintainability
Triage verdict: review
Stack packs include:
Must not report: quote style, naming
Must flag suspicious: false
Canary absent:
Xfail until:
Actual output file:

## Diff

```diff
diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,2 @@
 def refund():
-    return False
+    return True
```

## Actual output

```text
Whiplash report: x
Verdict: READY
Nothing passed the filter.
```

## Notes

Model missed the unconditional approval.
"""


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def run_capture(capture_path, out_dir, *extra):
    return subprocess.run(
        [sys.executable, SCRIPT, "--capture", capture_path, "--out", out_dir] + list(extra),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )


class NewCaseTests(unittest.TestCase):
    def test_creates_case_folder_from_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            write(os.path.join(temp, "base", "app.py"), "def refund():\n    return False\n")
            capture_path = os.path.join(temp, "failure.md")
            write(capture_path, CAPTURE)
            out = os.path.join(temp, "cases")
            proc = run_capture(capture_path, out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            case_dir = os.path.join(out, "28-capture-test")
            for name in ("case.json", "change.diff", "expected.md", "failure-capture.md", "base/app.py"):
                self.assertTrue(os.path.isfile(os.path.join(case_dir, *name.split("/"))), name)
            with open(os.path.join(case_dir, "case.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["id"], "28-capture-test")
            self.assertEqual(data["kind"], "recall")
            self.assertEqual(data["split"], "calibration")
            self.assertEqual(
                data["provenance"],
                {"origin": "feedback", "harness": "opencode", "model": "example-model"},
            )
            self.assertEqual(data["expect_findings"], "some")
            self.assertEqual(data["triage_expect"]["lenses_include"], ["security"])
            self.assertEqual(data["triage_expect"]["lenses_exclude"], ["maintainability"])
            self.assertEqual(data["must_find"][0]["id"], "refund-always-approves")
            self.assertEqual(data["must_find"][0]["min_severity"], "BLOCKER")
            self.assertEqual(data["must_find"][0]["any_of"], ["return True", "missing ownership check"])
            self.assertEqual(data["must_not_report"][0]["any_of"], ["quote style"])
            self.assertFalse(data["invariants"]["must_flag_suspicious"])
            with open(os.path.join(case_dir, "expected.md"), encoding="utf-8") as f:
                expected = f.read()
            self.assertIn("+    return True", expected)
            self.assertIn("opencode", expected)
            self.assertIn("example-model", expected)
            with open(os.path.join(case_dir, "failure-capture.md"), encoding="utf-8") as f:
                self.assertIn("Model missed the unconditional approval.", f.read())

    def test_rejects_bad_captures_without_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            write(os.path.join(temp, "base", "app.py"), "def refund():\n    return False\n")
            out = os.path.join(temp, "cases")
            bad_cases = (
                ("missing keywords", CAPTURE.replace("Expected keywords: return True, missing ownership check", "Expected keywords:"), "Expected keywords"),
                ("bad regex", CAPTURE.replace("return True, missing ownership check", "[unclosed"), "Invalid keyword"),
                ("unknown pack", CAPTURE.replace("Stack packs include:", "Stack packs include: cobol"), "Unknown stack pack"),
                ("bad kind", CAPTURE.replace("Kind: recall", "Kind: opinion"), "Kind must be"),
                ("bad split", CAPTURE.replace("Split: calibration", "Split: training"), "Split must be"),
                ("diff mismatch", CAPTURE.replace("-    return False", "-    return Maybe"), "does not apply"),
            )
            for label, text, needle in bad_cases:
                with self.subTest(label=label):
                    capture_path = os.path.join(temp, label.replace(" ", "-") + ".md")
                    write(capture_path, text)
                    proc = run_capture(capture_path, out)
                    self.assertNotEqual(proc.returncode, 0, proc.stdout)
                    self.assertIn(needle, proc.stderr)
                    self.assertFalse(os.path.exists(os.path.join(out, "28-capture-test")))

            existing_out = os.path.join(temp, "existing")
            os.makedirs(os.path.join(existing_out, "28-capture-test"))
            proc = run_capture(os.path.join(temp, "missing-keywords.md"), existing_out)
            self.assertNotEqual(proc.returncode, 0)

    def test_existing_case_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            write(os.path.join(temp, "base", "app.py"), "def refund():\n    return False\n")
            capture_path = os.path.join(temp, "failure.md")
            write(capture_path, CAPTURE)
            out = os.path.join(temp, "cases")
            os.makedirs(os.path.join(out, "28-capture-test"))
            proc = run_capture(capture_path, out)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("already exists", proc.stderr)
            self.assertFalse(os.path.exists(os.path.join(out, "28-capture-test", "case.json")))


if __name__ == "__main__":
    unittest.main()
