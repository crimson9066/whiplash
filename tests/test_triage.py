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


def list_case_dirs():
    return sorted(
        name
        for name in os.listdir(CASES)
        if os.path.isfile(os.path.join(CASES, name, "case.json"))
    )


def load_case(case_id):
    with open(os.path.join(CASES, case_id, "case.json"), encoding="utf-8") as f:
        return json.load(f)


def run_case(case_id):
    diff_path = os.path.join(CASES, case_id, "change.diff")
    out = subprocess.run(
        [sys.executable, SCRIPT, "--diff", diff_path],
        stdout=subprocess.PIPE,
        universal_newlines=True,
        check=True,
    ).stdout
    return json.loads(out)


def names(result):
    return [l["name"] for l in result["lenses"]]


class TriageCases(unittest.TestCase):
    def test_lens_cap_respected(self):
        r = run_case("01-refund-endpoint")
        self.assertLessEqual(len(r["lenses"]), triage.DEFAULT_MAX_LENSES)

    def test_requirements_always_present_on_review(self):
        for case in ("01-refund-endpoint", "02-clean-change", "03-style-noise-only"):
            self.assertIn("requirements", names(run_case(case)))

    def test_clean_change_is_cheap(self):
        r = run_case("02-clean-change")
        self.assertLessEqual(len(r["lenses"]), 2)

    def test_empty_diff_skips(self):
        self.assertEqual(triage.analyze("")["verdict"], "skip")


def _make_case_test(case_id, case_data):
    expect = case_data["triage_expect"]

    def test_fn(self):
        result = run_case(case_id)
        lenses = names(result)
        self.assertEqual(result["verdict"], expect["verdict"], "%s verdict mismatch: %r" % (case_id, result))
        for inc in expect.get("lenses_include", []):
            self.assertIn(inc, lenses, "%s missing lens %r (got %r)" % (case_id, inc, lenses))
        for exc in expect.get("lenses_exclude", []):
            self.assertNotIn(exc, lenses, "%s unexpectedly included lens %r (got %r)" % (case_id, exc, lenses))

    test_fn.__name__ = "test_case_" + case_id.replace("-", "_")
    if expect.get("xfail_until"):
        test_fn = unittest.expectedFailure(test_fn)
    return test_fn


for _cid in list_case_dirs():
    _data = load_case(_cid)
    _fn = _make_case_test(_cid, _data)
    setattr(TriageCases, _fn.__name__, _fn)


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
