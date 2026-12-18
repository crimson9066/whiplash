import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "whiplash", "scripts", "triage.py")
CASES = os.path.join(ROOT, "evals", "cases")

sys.path.insert(0, os.path.dirname(SCRIPT))
import triage  # noqa: E402


def run(case):
    out = subprocess.run(
        [sys.executable, SCRIPT, "--diff", os.path.join(CASES, case)],
        stdout=subprocess.PIPE, universal_newlines=True, check=True,
    ).stdout
    return json.loads(out)


def names(result):
    return [l["name"] for l in result["lenses"]]


class TriageCases(unittest.TestCase):
    def test_planted_bugs_select_the_right_lenses(self):
        r = run("01-refund-endpoint.diff")
        self.assertEqual(r["verdict"], "review")
        for lens in ("security", "data", "reliability", "concurrency"):
            self.assertIn(lens, names(r))

    def test_lens_cap_respected(self):
        r = run("01-refund-endpoint.diff")
        self.assertLessEqual(len(r["lenses"]), triage.DEFAULT_MAX_LENSES)

    def test_requirements_always_present_on_review(self):
        for case in ("01-refund-endpoint.diff", "02-clean-change.diff", "03-style-noise-only.diff"):
            self.assertIn("requirements", names(run(case)))

    def test_clean_change_is_cheap(self):
        r = run("02-clean-change.diff")
        self.assertLessEqual(len(r["lenses"]), 2)

    def test_docs_only_skips(self):
        r = run("04-docs-only.diff")
        self.assertEqual(r["verdict"], "skip")
        self.assertEqual(r["lenses"], [])

    def test_empty_diff_skips(self):
        self.assertEqual(triage.analyze("")["verdict"], "skip")


class TriageRules(unittest.TestCase):
    def diff(self, path, added, removed=()):
        body = "".join("-%s\n" % l for l in removed) + "".join("+%s\n" % l for l in added)
        return "diff --git a/%s b/%s\n--- a/%s\n+++ b/%s\n@@ -1 +1 @@\n%s" % (path, path, path, path, body)

    def lens_names(self, text):
        return [l["name"] for l in triage.analyze(text)["lenses"]]

    def test_removed_assertions_flag_tests(self):
        d = self.diff("tests/test_x.py", ["x = 1"], removed=["assert foo() == 1", "assert bar() == 2"])
        d += self.diff("app/x.py", ["y = 2"])
        self.assertIn("tests", self.lens_names(d))

    def test_skipped_test_flags_tests(self):
        d = self.diff("tests/test_x.py", ["@pytest.mark.skip", "def test_a(): pass"])
        d += self.diff("app/x.py", ["y = 2"])
        self.assertIn("tests", self.lens_names(d))

    def test_removed_public_function_flags_contracts(self):
        d = self.diff("app/api.py", ["# gone"], removed=["def get_user(id):"])
        self.assertIn("contracts", self.lens_names(d))

    def test_dockerfile_flags_release(self):
        d = self.diff("Dockerfile", ["FROM python:3.12"])
        self.assertIn("release", self.lens_names(d))

    def test_env_read_flags_release(self):
        d = self.diff("app/config.py", ["KEY = os.environ['NEW_KEY']"])
        self.assertIn("release", self.lens_names(d))

    def test_dangerous_sink_flags_security(self):
        d = self.diff("app/run.py", ["subprocess.run(cmd, shell=True)"])
        self.assertIn("security", self.lens_names(d))

    def test_one_line_code_change_is_still_reviewed(self):
        d = self.diff("app/logic.py", ["if x > 0:"], removed=["if x >= 0:"])
        self.assertEqual(triage.analyze(d)["verdict"], "review")


if __name__ == "__main__":
    unittest.main()
