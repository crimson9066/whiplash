import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import validate  # noqa: E402


def run_validate(root):
    return subprocess.run(
        [sys.executable, os.path.join(root, "scripts", "validate.py")],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
    )


class ValidateTests(unittest.TestCase):
    def test_real_repo_passes(self):
        result = run_validate(ROOT)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_description_with_colon_must_be_quoted(self):
        with tempfile.TemporaryDirectory() as temp:
            skill_dir = os.path.join(temp, "whiplash")
            os.makedirs(skill_dir)
            path = os.path.join(skill_dir, "SKILL.md")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("---\nname: whiplash\ndescription: Private by default: findings stay local.\n---\n\n# W\n")
            validate.errors[:] = []
            validate.check_skill(skill_dir)
            self.assertTrue(any("description must be quoted" in e for e in validate.errors), validate.errors)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write('---\nname: whiplash\ndescription: "Private by default: findings stay local."\n---\n\n# W\n')
            validate.errors[:] = []
            validate.check_skill(skill_dir)
            self.assertFalse(any("description" in e for e in validate.errors), validate.errors)

    def test_lens_and_stack_definitions_are_validated(self):
        with tempfile.TemporaryDirectory() as temp:
            skill_dir = os.path.join(temp, "whiplash")
            shutil.copytree(os.path.join(ROOT, "skills", "whiplash"), skill_dir)
            lens_path = os.path.join(skill_dir, "lenses", "security.md")
            with open(lens_path, encoding="utf-8") as f:
                original = f.read()
            with open(lens_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(original.replace("order: 1", "order: 2", 1))
            validate.errors[:] = []
            validate.check_skill(skill_dir)
            self.assertTrue(any("share order" in e for e in validate.errors), validate.errors)
            with open(lens_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(original)

            stack_path = os.path.join(skill_dir, "stacks", "extra.md")
            with open(stack_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(
                    '---\nname: extra\nload_when: "extra files"\nrequires_stacks: []\n---\n\n# Extra\n\n'
                    "## Look for\nx\n\n## Evidence to gather\nx\n\n## Do not report\nx\n\n## Severity calibration\nx\n"
                )
            validate.errors[:] = []
            validate.check_skill(skill_dir)
            self.assertTrue(any("no detector" in e for e in validate.errors), validate.errors)
            validate.errors[:] = []

    def test_eval_case_metadata_is_validated(self):
        with tempfile.TemporaryDirectory() as temp:
            copied_root = os.path.join(temp, "repo")
            shutil.copytree(ROOT, copied_root, ignore=shutil.ignore_patterns(".git", "__pycache__"))
            case_path = os.path.join(copied_root, "evals", "cases", "02-clean-change", "case.json")
            with open(case_path, encoding="utf-8") as f:
                original = json.load(f)
            invalid = (
                ("split", dict(original, split="training"), "split must be"),
                ("origin", dict(original, provenance={"origin": "guess"}), "provenance.origin"),
                ("harness", dict(original, provenance={"origin": "feedback", "harness": ""}), "provenance.harness"),
                ("extra", dict(original, provenance={"origin": "feedback", "note": "x"}), "unknown provenance"),
                ("budget", dict(original, triage_expect=dict(original["triage_expect"], review_budget="heavy")), "review_budget"),
            )
            for label, data, needle in invalid:
                with self.subTest(label=label):
                    with open(case_path, "w", encoding="utf-8", newline="\n") as f:
                        json.dump(data, f, indent=2)
                    result = run_validate(copied_root)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertIn(needle, result.stdout)
            with open(case_path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(dict(original, split="heldout", provenance={"origin": "feedback", "model": "m"}), f, indent=2)
            result = run_validate(copied_root)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_each_required_rule_is_enforced(self):
        with tempfile.TemporaryDirectory() as temp:
            copied_root = os.path.join(temp, "repo")
            shutil.copytree(
                ROOT,
                copied_root,
                ignore=shutil.ignore_patterns(".git", "__pycache__"),
            )
            for relative_path, pattern, message in validate.REQUIRED_RULES:
                with self.subTest(rule=message):
                    target = os.path.join(copied_root, relative_path)
                    with open(target, encoding="utf-8") as f:
                        original = f.read()
                    match = re.search(pattern, original, re.M | re.S)
                    self.assertIsNotNone(match, "required rule not found: " + message)
                    stripped = re.sub(pattern, "", original, flags=re.M | re.S)
                    with open(target, "w", encoding="utf-8", newline="") as f:
                        f.write(stripped)
                    result = run_validate(copied_root)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    with open(target, "w", encoding="utf-8", newline="") as f:
                        f.write(original)


if __name__ == "__main__":
    unittest.main()
