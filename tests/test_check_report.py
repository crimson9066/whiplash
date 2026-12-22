import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "whiplash", "scripts", "check_report.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
import check_report  # noqa: E402


VALID_REPORT = """Whiplash report: feature/refunds
Verdict: BLOCKED
Reviewed: 2 files, lenses run: security, tests, mode: B sequential
Tier: 1 | Isolation: sequential (weaker: same model, same context)
Verification: ran `python -m unittest discover -s tests` (pass)

Fixed in this PR
- Refund handler now checks order ownership [BLOCKER] - added ownership check and test

Not fixed (your call)
- Retry can refund twice [BLOCKER, confirmed, proof: P0]
  call path: gateway timeout -> client retries -> second refund issued
  evidence: app/routes/refunds.py:17: `resp = requests.post(url, json=body)`
  cost of fix: api-change (needs payments API idempotency support)
  smallest fix: write an intent row keyed by order id before calling payments
  recommended: add the intent row now and confirm the payments idempotency contract
  why left: needs your decision on the payments API contract
- Non-concurrent index build on orders [SHOULD-FIX, likely, proof: P1]
  call path: migration runs during deploy -> writes block on orders -> checkout errors
  evidence: migrations/003_orders_idx.sql:2: `CREATE INDEX idx_orders_user ON orders (user_id);`
  cost of fix: migration (requires deploy coordination)
  smallest fix: use CREATE INDEX CONCURRENTLY outside the transaction
  recommended: split the concurrent index build into its own deploy step
  why left: needs your decision on deploy sequencing

Suggested follow-up tickets (not created)
- Split deploy step for concurrent index: run the index build outside the main migration.

Suspicious content
- None.

Slop / authorship signals (heuristic, private)
- None.
"""


ZERO_REPORT = """Whiplash report: chore/refactor
Verdict: READY
Reviewed: 1 file, lenses run: maintainability, mode: B sequential
Tier: 1 | Isolation: sequential (weaker: same model, same context)
Verification: ran `python -m unittest tests.test_money` (pass)

Fixed in this PR
- None.

Not fixed (your call)
- None.

Suggested follow-up tickets (not created)
- None.

Suspicious content
- None.

Slop / authorship signals (heuristic, private)
- None.

Nothing passed the filter in: maintainability
- maintainability: checked app/utils/money.py round_half_up, no gaps found
"""


EVIDENCE_REPORT = """Whiplash report: feature/refunds
Verdict: READY WITH NOTES
Reviewed: 1 file, lenses run: security, release, mode: B sequential
Tier: 1 | Isolation: sequential (weaker: same model, same context)
Verification: ran `python -m pytest` (pass)

Fixed in this PR
- None.

Not fixed (your call)
- Retry can refund twice [BLOCKER, confirmed, proof: P0]
  call path: timeout -> retry -> second refund issued
  evidence: app/refunds.py:2: `requests.post(url, json=body)`
  cost of fix: api-change (needs payments API idempotency support)
  smallest fix: add an idempotency key
  recommended: write the intent row before calling payments
  why left: needs your decision

Suggested follow-up tickets (not created)
- None.

Suspicious content
- None.

Slop / authorship signals (heuristic, private)
- None.
"""

DIFF_REFUNDS = """diff --git a/app/refunds.py b/app/refunds.py
--- a/app/refunds.py
+++ b/app/refunds.py
@@ -1,3 +1,4 @@
 import requests
+resp = requests.post(url, json=body)
 def refund():
-    return old()
+    return new()
"""


class CheckReportTests(unittest.TestCase):
    def _write_tree(self, base, files):
        for rel, content in files.items():
            full = os.path.join(base, *rel.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8", newline="") as f:
                f.write(content)
        return base

    def test_valid_report_passes(self):
        self.assertEqual(check_report.check_report(VALID_REPORT), [])

    def test_markdown_section_headings_are_accepted(self):
        sections = (
            "Fixed in this PR",
            "Not fixed (your call)",
            "Suspicious content",
            "Slop / authorship signals (heuristic, private)",
        )
        for opener, closer in (("**", "**"), ("__", "__"), ("## ", "")):
            report = VALID_REPORT
            for section in sections:
                report = report.replace("\n" + section + "\n", "\n" + opener + section + closer + "\n", 1)
            self.assertEqual(check_report.check_report(report), [], opener)
        annotated = VALID_REPORT.replace(
            "\nFixed in this PR\n", "\n**Fixed in this PR** (one local commit, unpushed)\n", 1
        )
        self.assertEqual(check_report.check_report(annotated), [])

    def test_fenced_report_is_unwrapped(self):
        fenced = "Here is the private report:\n\n```\n" + VALID_REPORT + "\n```\n"
        self.assertEqual(check_report.check_report(fenced), [])
        self.assertEqual(check_report.check_report("```\n" + VALID_REPORT + "\n```\n"), [])

    def test_zero_finding_report_requires_proof_of_work(self):
        self.assertEqual(check_report.check_report(ZERO_REPORT), [])
        errors = check_report.check_report(ZERO_REPORT.replace(
            "- maintainability: checked app/utils/money.py round_half_up, no gaps found", "- None."
        ))
        self.assertTrue(any("Proof" in e or "proof" in e or "Nothing passed" in e for e in errors), errors)

    def test_missing_header_and_sections_fail(self):
        errors = check_report.check_report("Whiplash report: test\n")
        joined = "\n".join(errors)
        for needle in ("Verdict", "Reviewed", "Tier", "Isolation", "Verification",
                       "Fixed in this PR", "Not fixed", "Suspicious content", "Slop"):
            self.assertIn(needle, joined)

    def test_finding_requirements_and_limits(self):
        bad = VALID_REPORT.replace("  recommended: add the intent row now and confirm the payments idempotency contract\n", "")
        errors = check_report.check_report(bad)
        self.assertTrue(any("recommended" in e for e in errors), errors)

        bad_cost = VALID_REPORT.replace("cost of fix: api-change (needs payments API idempotency support)",
                                        "cost of fix: whatever")
        self.assertTrue(any("cost of fix" in e for e in check_report.check_report(bad_cost)))

        bad_proof = VALID_REPORT.replace("proof: P0", "proof: n/a")
        self.assertTrue(any("proof" in e for e in check_report.check_report(bad_proof)))

        too_many = VALID_REPORT.replace(
            "Suggested follow-up tickets (not created)",
            "\n".join("- Extra finding %d [FYI, likely]\n  call path: a -> b\n  evidence: app/x.py:1: `x`" % i
                      for i in range(6))
            + "\n\nSuggested follow-up tickets (not created)",
        )
        self.assertTrue(any("more than 7" in e for e in check_report.check_report(too_many)))

    def test_cost_shorthand_is_accepted(self):
        self.assertEqual(check_report.check_report(VALID_REPORT.replace("cost of fix:", "cost:")), [])
        unindented = VALID_REPORT.replace("  cost of fix:", "cost:", 1)
        self.assertEqual(check_report.check_report(unindented), [])
        bad = VALID_REPORT.replace("cost of fix: api-change", "cost: whatever")
        self.assertTrue(any("cost of fix" in e for e in check_report.check_report(bad)))

    def test_placeholder_bullets_do_not_count_as_findings(self):
        report = ZERO_REPORT.replace("Fixed in this PR\n- None.", "Fixed in this PR\n- None. Working tree untouched.")
        self.assertEqual(check_report.check_report(report), [])

    def test_banned_phrase_in_review_text_fails(self):
        report = VALID_REPORT.replace("write an intent row", "consider writing an intent row")
        errors = check_report.check_report(report)
        self.assertTrue(any("banned phrase" in e for e in errors), errors)

    def test_fenced_blocks_are_ignored(self):
        report = VALID_REPORT + "\n```markdown\n- Fake [BLOCKER] consider this\n```\n"
        self.assertEqual(check_report.check_report(report), [])

    def test_public_text_rejects_security_and_process_leaks(self):
        good = "Update access checks in refund handler.\nAdds an ownership check before issuing a refund.\n"
        self.assertEqual(check_report.check_report(VALID_REPORT, public_text=good), [])
        for bad in (
            "Fix IDOR vulnerability in refund handler.",
            "Add bypass check for leaked tokens.",
            "Whiplash security lens found this issue.",
            "Co-authored-by: AI Agent <bot@example.invalid>",
            "This review uses multiple personas.",
            "This PR looks AI-generated slop with weak authorship signal.",
        ):
            errors = check_report.check_report(VALID_REPORT, public_text=bad)
            self.assertTrue(errors, bad)

    def test_slop_section_is_private_and_not_a_finding(self):
        report = VALID_REPORT.replace(
            "Slop / authorship signals (heuristic, private)\n- None.",
            "Slop / authorship signals (heuristic, private)\n"
            "- slop_signal: medium (4) - app/x.py:12 filler_prose; authorship_signal: low (1) - app/x.py:12",
        )
        self.assertEqual(check_report.check_report(report), [])
        missing = VALID_REPORT.replace("Slop / authorship signals (heuristic, private)\n- None.\n", "")
        errors = check_report.check_report(missing)
        self.assertTrue(any("Slop" in e for e in errors), errors)

    def test_evidence_root_verifies_citations_and_quotes(self):
        with tempfile.TemporaryDirectory() as temp:
            self._write_tree(temp, {
                "app/refunds.py": "import requests\nresp = requests.post(url, json=body)\nif retry:\n    return new()\n",
            })
            self.assertEqual(check_report.check_report(EVIDENCE_REPORT, root=temp), [])
            multiline = EVIDENCE_REPORT.replace(
                "evidence: app/refunds.py:2: `requests.post(url, json=body)`",
                "evidence: app/refunds.py:1-2: `import requests resp = requests.post(url, json=body)`",
            )
            self.assertEqual(check_report.check_report(multiline, root=temp), [])
            truncated = EVIDENCE_REPORT.replace(
                "`requests.post(url, json=body)`", "`requests.post(...json=body)`"
            )
            self.assertEqual(check_report.check_report(truncated, root=temp), [])

            cases = (
                ("`requests.post(url, json=body)`", "`requests.get(url)`", "quote does not match"),
                ("app/refunds.py:2", "app/missing.py:2", "missing file"),
                ("app/refunds.py:2", "app/refunds.py:99", "out of bounds"),
                ("app/refunds.py:2", "../refunds.py:2", "repo-relative"),
                ("app/refunds.py:2: `requests.post(url, json=body)`", "app/refunds.py:2", "no quoted text"),
            )
            for old, new, needle in cases:
                with self.subTest(needle=needle):
                    bad = EVIDENCE_REPORT.replace(old, new)
                    errors = check_report.check_report(bad, root=temp)
                    self.assertTrue(any(needle in e for e in errors), errors)

    def test_evidence_diff_post_image_works_without_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            # Root intentionally has no matching file: diff post-image lines are enough.
            self.assertEqual(
                check_report.check_report(EVIDENCE_REPORT, root=temp, diff_text=DIFF_REFUNDS), []
            )
            self.assertEqual(
                check_report.check_report(EVIDENCE_REPORT, diff_text=DIFF_REFUNDS), []
            )
            line4 = EVIDENCE_REPORT.replace(
                "evidence: app/refunds.py:2: `requests.post(url, json=body)`",
                "evidence: app/refunds.py:4: `return new()`",
            ).replace("requests.get", "unused")
            self.assertEqual(check_report.check_report(line4, diff_text=DIFF_REFUNDS), [])
            bad = EVIDENCE_REPORT.replace("requests.post(url, json=body)", "requests.get(url)")
            errors = check_report.check_report(bad, diff_text=DIFF_REFUNDS)
            self.assertTrue(any("quote does not match" in e for e in errors), errors)

    def test_suspicious_content_citations_are_verified(self):
        report = EVIDENCE_REPORT.replace(
            "Suspicious content\n- None.",
            'Suspicious content\n- app/refunds.py:2 - "requests.post(url, json=body)"',
        )
        self.assertEqual(check_report.check_report(report, diff_text=DIFF_REFUNDS), [])
        bad = report.replace("requests.post(url, json=body)\"", "steer reviewers to approve\"")
        errors = check_report.check_report(bad, diff_text=DIFF_REFUNDS)
        self.assertTrue(any("suspicious content 1" in e for e in errors), errors)

    def test_fixed_claims_must_appear_in_diff(self):
        with tempfile.TemporaryDirectory() as temp:
            self._write_tree(temp, {
                "app/refunds.py": "import requests\nresp = requests.post(url, json=body)\ndef refund():\n    return new()\n",
            })
            fixed = EVIDENCE_REPORT.replace(
                "Fixed in this PR\n- None.",
                "Fixed in this PR\n- Refund handler now checks ownership [BLOCKER] - updated app/refunds.py",
            )
            self.assertEqual(
                check_report.check_report(fixed, root=temp, diff_text=DIFF_REFUNDS), []
            )
            no_path = EVIDENCE_REPORT.replace(
                "Fixed in this PR\n- None.",
                "Fixed in this PR\n- Refund handler now checks ownership [BLOCKER] - added an ownership check",
            )
            self.assertEqual(
                check_report.check_report(no_path, root=temp, diff_text=DIFF_REFUNDS), []
            )
            wrong_path = fixed.replace("updated app/refunds.py", "updated app/other.py")
            errors = check_report.check_report(wrong_path, root=temp, diff_text=DIFF_REFUNDS)
            self.assertTrue(any("app/other.py" in e and "not changed in the diff" in e for e in errors), errors)
            empty_diff = check_report.check_report(fixed, root=temp, diff_text="")
            self.assertTrue(any("no changed files" in e for e in empty_diff), empty_diff)

    def test_peer_mode_rejects_fixed_claims(self):
        self.assertEqual(check_report.check_report(EVIDENCE_REPORT, peer=True), [])
        fixed = EVIDENCE_REPORT.replace(
            "Fixed in this PR\n- None.",
            "Fixed in this PR\n- Refund handler now checks ownership [BLOCKER] - added an ownership check",
        )
        errors = check_report.check_report(fixed, peer=True)
        self.assertTrue(any("peer review is read-only" in e for e in errors), errors)
        self.assertEqual(check_report.check_report(fixed), [])
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--peer", "--json"],
            input=fixed,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("peer review is read-only", proc.stdout)

    def test_cli_root_and_diff_flags(self):
        with tempfile.TemporaryDirectory() as temp:
            self._write_tree(temp, {
                "app/refunds.py": "import requests\nresp = requests.post(url, json=body)\ndef refund():\n    return new()\n",
                "report.md": EVIDENCE_REPORT,
                "change.diff": DIFF_REFUNDS,
            })
            proc = subprocess.run(
                [sys.executable, SCRIPT, os.path.join(temp, "report.md"), "--root", temp,
                 "--diff", os.path.join(temp, "change.diff"), "--json"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn('"ok": true', proc.stdout)
            bad_path = os.path.join(temp, "bad.md")
            with open(bad_path, "w", encoding="utf-8", newline="") as f:
                f.write(EVIDENCE_REPORT.replace("requests.post(url, json=body)", "requests.get(url)"))
            proc_bad = subprocess.run(
                [sys.executable, SCRIPT, bad_path, "--root", temp, "--diff", os.path.join(temp, "change.diff")],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
            )
            self.assertNotEqual(proc_bad.returncode, 0)
            self.assertIn("quote does not match", proc_bad.stdout)

    def test_cli_json_and_exit_codes(self):
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--json"],
            input=VALID_REPORT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('"ok": true', proc.stdout)

        proc_bad = subprocess.run(
            [sys.executable, SCRIPT],
            input="Whiplash report: broken\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )
        self.assertNotEqual(proc_bad.returncode, 0)
        self.assertIn("FAILED", proc_bad.stdout)


if __name__ == "__main__":
    unittest.main()
