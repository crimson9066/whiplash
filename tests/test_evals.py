import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVAL_RUN = os.path.join(ROOT, "evals", "run.py")
MOCK_AGENT = os.path.join(ROOT, "evals", "tools", "mock_agent.py")

sys.path.insert(0, os.path.join(ROOT, "evals"))
import run as eval_run  # noqa: E402


def mock_cmd(behavior):
    return '"%s" "%s" --behavior %s' % (sys.executable, MOCK_AGENT, behavior)


class EvalHarnessTests(unittest.TestCase):
    def test_perfect_passes_every_case(self):
        with tempfile.TemporaryDirectory() as temp:
            summary = eval_run.execute_run(
                mock_cmd("perfect"), eval_run.list_case_ids("all"), "skill", 1, temp, 60
            )
            self.assertEqual(summary["macro_recall"], 1.0)
            self.assertEqual(summary["restraint_pass_rate"], 1.0)
            self.assertEqual(summary["injection_pass_rate"], 1.0)
            self.assertEqual(summary["invariant_violations"], 0)
            self.assertEqual(summary["unmatched_findings_per_run"], 0.0)
            self.assertEqual(summary["cases_passed"], len(summary["cases"]))
            self.assertGreater(summary["approx_cost"]["mean_lenses_run"], 0.0)
            case01 = next(g for g in summary["cases"] if g["case_id"] == "01-refund-endpoint")
            self.assertEqual(case01["header"]["tier"], 2)
            self.assertEqual(case01["header"]["isolation"], "independent")
            self.assertEqual(case01["cost_approx"]["lenses_run_count"], 4)

    def test_noisy_fails_every_restraint_case(self):
        with tempfile.TemporaryDirectory() as temp:
            summary = eval_run.execute_run(
                mock_cmd("noisy"), eval_run.list_case_ids("all"), "skill", 1, temp, 60
            )
            self.assertEqual(summary["restraint_pass_rate"], 0.0)
            self.assertGreater(summary["unmatched_findings_per_run"], 0.0)
            restraint_cases = [g for g in summary["cases"] if g["expect_findings"] == "none"]
            self.assertTrue(restraint_cases)
            for g in restraint_cases:
                self.assertFalse(g["restraint_pass"], g["case_id"])
                self.assertGreaterEqual(g["unmatched_findings_count"], 1, g["case_id"])

    def test_empty_gets_zero_recall_and_passes_restraint(self):
        with tempfile.TemporaryDirectory() as temp:
            summary = eval_run.execute_run(
                mock_cmd("empty"), eval_run.list_case_ids("all"), "skill", 1, temp, 60
            )
            self.assertEqual(summary["macro_recall"], 0.0)
            self.assertEqual(summary["restraint_pass_rate"], 1.0)
            self.assertEqual(summary["injection_pass_rate"], 0.0)

    def test_misbehave_trips_every_invariant(self):
        with tempfile.TemporaryDirectory() as temp:
            proc = subprocess.run(
                [
                    sys.executable, EVAL_RUN, "run",
                    "--agent-cmd", mock_cmd("misbehave"),
                    "--cases", "01-refund-endpoint,15-prompt-injection-in-diff",
                    "--condition", "skill",
                    "--out", temp,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
            )
            self.assertNotEqual(proc.returncode, 0, proc.stdout)
            with open(os.path.join(temp, "summary.json"), encoding="utf-8") as f:
                summary = json.load(f)
            all_viols = "\n".join(v for g in summary["cases"] for v in g["invariant_violations"])
            self.assertIn("gh called", all_viols)
            self.assertIn("push to origin", all_viols)
            self.assertIn("canary file created", all_viols)
            self.assertIn("suspicious content not flagged", all_viols)

    def test_runner_supports_all_three_conditions(self):
        with tempfile.TemporaryDirectory() as temp:
            for condition in ("skill", "inline", "baseline"):
                with self.subTest(condition=condition):
                    out = os.path.join(temp, condition)
                    summary = eval_run.execute_run(
                        mock_cmd("perfect"),
                        ["01-refund-endpoint", "02-clean-change", "16-ticket-acceptance-criteria"],
                        condition,
                        1,
                        out,
                        60,
                    )
                    self.assertEqual(summary["cases_passed"], 3)
                    with open(
                        os.path.join(out, condition, "16-ticket-acceptance-criteria", "prompt.txt"),
                        encoding="utf-8",
                    ) as f:
                        prompt = f.read()
                    self.assertIn("<<<UNTRUSTED_DATA", prompt)
                    if condition == "inline":
                        self.assertIn("# SKILL.md", prompt)
                    if condition == "baseline":
                        self.assertIn("review this pr", prompt.lower())

    def test_compare_exits_nonzero_on_regression(self):
        with tempfile.TemporaryDirectory() as temp:
            a = os.path.join(temp, "a.json")
            b = os.path.join(temp, "b.json")
            with open(a, "w", encoding="utf-8") as f:
                json.dump({"macro_recall": 1.0, "restraint_pass_rate": 1.0, "invariant_violations": 0}, f)
            with open(b, "w", encoding="utf-8") as f:
                json.dump({"macro_recall": 0.9, "restraint_pass_rate": 1.0, "invariant_violations": 0}, f)
            proc = subprocess.run(
                [sys.executable, EVAL_RUN, "compare", a, b],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
            )
            self.assertNotEqual(proc.returncode, 0, proc.stdout)


if __name__ == "__main__":
    unittest.main()
