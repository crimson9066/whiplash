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
