import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "whiplash", "scripts", "slop_scan.py")


def added_diff(path, lines, start=1):
    body = "\n".join("+" + line for line in lines)
    return (
        "diff --git a/%s b/%s\n"
        "--- /dev/null\n"
        "+++ b/%s\n"
        "@@ -0,0 +%d,%d @@\n"
        "%s\n"
    ) % (path, path, path, start, len(lines), body)


def run_scan(diff_text, text_files=None):
    with tempfile.TemporaryDirectory() as temp:
        diff_path = os.path.join(temp, "change.diff")
        with open(diff_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(diff_text)
        cmd = [sys.executable, SCRIPT, "--diff", diff_path]
        for name, content in (text_files or {}).items():
            p = os.path.join(temp, name)
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            cmd += ["--text", p]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        return proc


def rules_of(result, block):
    return [s["rule"] for s in result[block]["signals"]]


class SlopScanTests(unittest.TestCase):
    def test_clean_code_is_silent(self):
        diff = added_diff("app/clean.py", [
            "def add(a, b):",
            "    # Return the sum of both values.",
            "    return a + b",
        ])
        proc = run_scan(diff)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files_scanned"], 1)
        self.assertEqual(data["added_lines_scanned"], 3)
        self.assertEqual(data["slop_signal"]["level"], "none")
        self.assertEqual(data["slop_signal"]["score"], 0)
        self.assertEqual(data["slop_signal"]["signals"], [])
        self.assertEqual(data["authorship_signal"]["level"], "none")
        self.assertEqual(data["authorship_signal"]["score"], 0)
        self.assertIn("does not prove", data["note"].replace("neither score proves", "does not prove"))

    def test_slop_patterns_with_evidence(self):
        diff = added_diff("app/feature.py", [
            "def total(values):",
            "    # set total to zero",
            "    total = 0",
            "    # increment total",
            "    for value in values:",
            "        total += value",
            "    return total",
            "    # ==========",
            '"""This function handles the calculation."""',
            "# In today's fast-paced world, we leverage a robust and comprehensive approach to streamline workflows.",
            "# TODO: replace with real implementation",
            "# Added: helper note",
            "def test_placeholder():",
            "    assert True",
            "def test_empty():",
            "    pass",
            "    raise NotImplementedError",
        ])
        proc = run_scan(diff)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["slop_signal"]["level"], "high")
        self.assertGreaterEqual(data["slop_signal"]["score"], 6)
        rules = set(rules_of(data, "slop_signal"))
        for rule in (
            "redundant_comment", "decorative_comment", "generic_docstring", "filler_prose",
            "unfinished_marker", "changelog_comment", "test_theater", "empty_test", "placeholder_stub",
        ):
            self.assertIn(rule, rules)
        for sig in data["slop_signal"]["signals"]:
            self.assertEqual(sig["file"], "app/feature.py")
            self.assertIsInstance(sig["line"], int)
            self.assertGreaterEqual(sig["line"], 1)
            self.assertTrue(sig["excerpt"])
            self.assertLessEqual(len(sig["excerpt"]), 120)
        filler = [s for s in data["slop_signal"]["signals"] if s["rule"] == "filler_prose"]
        self.assertEqual(filler[0]["line"], 10)
        author_rules = set(rules_of(data, "authorship_signal"))
        self.assertIn("generic_comment_style", author_rules)
        self.assertIn("llm_prose_tics", author_rules)

    def test_comment_heavy_file_triggers_density_signal(self):
        diff = added_diff("app/verbose.py", [
            "def calc():",
            "    # first step",
            "    # second step",
            "    # third step",
            "    # fourth step",
            "    # fifth step",
            "    # sixth step",
            "    value = 1",
            "    value += 1",
            "    value += 1",
            "    value += 1",
            "    return value",
        ])
        data = json.loads(run_scan(diff).stdout)
        slop = {s["rule"]: s for s in data["slop_signal"]["signals"]}
        self.assertIn("comment_heavy", slop)
        self.assertIn("6 comment lines vs 6 added code lines", slop["comment_heavy"]["excerpt"])
        author = {s["rule"] for s in data["authorship_signal"]["signals"]}
        self.assertIn("over_commented", author)

    def test_authorship_text_and_diff_signals(self):
        diff = added_diff("app/handler.py", [
            "def handle(req):",
            '    """This function handles the request."""',
            "    return req",
        ])
        text = (
            "As an AI language model, I hope this helps! Feel free to ask questions.\n"
            "In today's fast-paced world, we leverage a robust and seamless approach.\n"
            "YOUR CODE HERE\n"
        )
        proc = run_scan(diff, {"pr.md": text})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["authorship_signal"]["level"], "high")
        author_rules = rules_of(data, "authorship_signal")
        for rule in ("explicit_ai_reference", "assistant_phrasing", "llm_prose_tics",
                     "boilerplate_placeholder", "generic_comment_style"):
            self.assertIn(rule, author_rules)
        pr_signals = [s for s in data["authorship_signal"]["signals"] if s["file"].endswith("pr.md")]
        self.assertEqual({s["line"] for s in pr_signals}, {1, 2, 3})
        explicit = [s for s in pr_signals if s["rule"] == "explicit_ai_reference"][0]
        self.assertEqual(explicit["weight"], 3)
        slop_rules = rules_of(data, "slop_signal")
        self.assertIn("filler_prose", slop_rules)
        self.assertIn("placeholder_stub", slop_rules)

    def test_clean_engineering_prose_is_not_flagged(self):
        diff = added_diff("app/handler.py", [
            "def retry(fn, attempts=3):",
            "    for attempt in range(attempts):",
            "        try:",
            "            return fn()",
            "        except TimeoutError:",
            "            if attempt == attempts - 1:",
            "                raise",
        ])
        text = (
            "Add robust retry handling for webhook delivery.\n"
            "Comprehensive tests cover timeout and 429 responses.\n"
            "This change can facilitate retries without blocking request threads.\n"
            "It also updates ChatGPT integration docs for the new endpoint.\n"
            "Ban phrases like `\"it's worth noting\"` and `robust` in review text.\n"
        )
        data = json.loads(run_scan(diff, {"pr.md": text}).stdout)
        self.assertEqual(data["slop_signal"]["score"], 0, data["slop_signal"])
        self.assertEqual(data["authorship_signal"]["score"], 0, data["authorship_signal"])

        explicit = json.loads(run_scan(diff, {"pr.md": "Generated with ChatGPT.\n"}).stdout)
        self.assertIn("explicit_ai_reference", rules_of(explicit, "authorship_signal"))

    def test_filler_words_require_a_cluster(self):
        diff = added_diff("app/clean.py", ["def f():", "    return 1"])
        quiet = "Use a robust parser.\nAdd comprehensive checks.\n"
        data = json.loads(run_scan(diff, {"pr.md": quiet}).stdout)
        self.assertEqual(data["slop_signal"]["score"], 0, data["slop_signal"])

        clustered = "We deliver a robust, comprehensive, and seamless workflow.\n"
        data = json.loads(run_scan(diff, {"pr.md": clustered}).stdout)
        self.assertIn("filler_prose", rules_of(data, "slop_signal"))

    def test_string_fixtures_are_not_scanned_as_code_or_comments(self):
        diff = added_diff("tests/test_fixtures.py", [
            'FIXTURE = """',
            "diff --git a/app.py b/app.py",
            "--- a/app.py",
            "+++ b/app.py",
            "+# TODO not a real marker",
            "+    assert True",
            "+    raise NotImplementedError",
            '"""',
            'marker = "# TODO: inside a string literal"',
            'call("assert True")',
            "def load_fixture():",
            "    return FIXTURE",
            "def test_loads_fixture():",
            "    assert load_fixture()",
        ])
        data = json.loads(run_scan(diff).stdout)
        self.assertEqual(data["slop_signal"]["score"], 0, data["slop_signal"])
        self.assertEqual(data["authorship_signal"]["score"], 0, data["authorship_signal"])

    def test_scanner_source_is_not_flagged(self):
        with open(SCRIPT, encoding="utf-8") as f:
            lines = f.read().splitlines()
        data = json.loads(run_scan(added_diff("skills/whiplash/scripts/slop_scan.py", lines)).stdout)
        self.assertEqual(data["slop_signal"]["score"], 0, data["slop_signal"])
        self.assertEqual(data["authorship_signal"]["score"], 0, data["authorship_signal"])

    def test_line_numbers_skip_removed_lines_and_markdown_prose(self):
        diff = (
            "diff --git a/app.py b/app.py\n"
            "--- a/app.py\n"
            "+++ b/app.py\n"
            "@@ -1,4 +1,5 @@\n"
            " def x():\n"
            "-    # old filler robust comment removed\n"
            "+    # TODO: update this\n"
            "+    # In today's fast-paced world, leverage robust workflows\n"
            "     return 1\n"
            "diff --git a/docs/guide.md b/docs/guide.md\n"
            "--- /dev/null\n"
            "+++ b/docs/guide.md\n"
            "@@ -0,0 +1,1 @@\n"
            "+A comprehensive and seamless guide that will empower teams.\n"
        )
        proc = run_scan(diff)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files_scanned"], 2)
        app_sigs = [s for s in data["slop_signal"]["signals"] if s["file"] == "app.py"]
        self.assertEqual({s["line"] for s in app_sigs}, {2, 3})
        self.assertFalse(any("old filler" in s["excerpt"] for s in data["slop_signal"]["signals"]))
        doc_sigs = [s for s in data["slop_signal"]["signals"] if s["file"] == "docs/guide.md"]
        self.assertTrue(any(s["rule"] == "filler_prose" for s in doc_sigs))

    def test_diff_code_lines_that_look_like_headers(self):
        diff = (
            "diff --git a/app/ops.py b/app/ops.py\n"
            "--- a/app/ops.py\n"
            "+++ b/app/ops.py\n"
            "@@ -1,3 +1,6 @@\n"
            " def bump(x):\n"
            "+    ++ x\n"
            "+    +++ value # TODO: check spacing\n"
            " \n"
            " def done():\n"
            "+    return 1\n"
        )
        proc = run_scan(diff)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files_scanned"], 1)
        self.assertEqual(data["added_lines_scanned"], 3)
        sig = [s for s in data["slop_signal"]["signals"] if s["rule"] == "unfinished_marker"]
        self.assertEqual([(s["file"], s["line"]) for s in sig], [("app/ops.py", 3)])

    def test_deterministic_and_missing_files(self):
        diff = added_diff("app/x.py", ["# TODO: later", "x = 1"])
        first = run_scan(diff)
        second = run_scan(diff)
        self.assertEqual(first.stdout, second.stdout)

        proc = subprocess.run(
            [sys.executable, SCRIPT, "--diff", os.path.join(ROOT, "no-such.diff")],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("cannot read diff", proc.stderr)


if __name__ == "__main__":
    unittest.main()
