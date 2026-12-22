import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_PATHS = (
    "README.md", "CHANGELOG.md", "LICENSE", "SECURITY.md", ".gitignore",
    "skills", "adapters",
    ".github/workflows/release-smoke.yml",
    ".github/scripts/check_release.py",
)


def build_main_tree(dest):
    for rel in MAIN_PATHS:
        src = os.path.join(ROOT, *rel.split("/"))
        dst = os.path.join(dest, *rel.split("/"))
        if os.path.isdir(src):
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)


def run_check(root):
    return subprocess.run(
        [sys.executable, os.path.join(root, ".github", "scripts", "check_release.py")],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
    )


class ReleaseSmokeTests(unittest.TestCase):
    def test_installable_tree_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            build_main_tree(temp)
            result = run_check(temp)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("OK: release tree valid", result.stdout)

    def test_flags_missing_adapter_bad_frontmatter_and_dev_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            build_main_tree(temp)
            os.remove(os.path.join(temp, "SECURITY.md"))
            os.remove(os.path.join(temp, "adapters", "opencode", "commands", "whiplash-security.md"))
            os.makedirs(os.path.join(temp, "tests"))
            with open(os.path.join(temp, "tests", "test_old.py"), "w", encoding="utf-8") as f:
                f.write("pass\n")
            os.makedirs(os.path.join(temp, "scripts", "__pycache__"))
            with open(os.path.join(temp, "scripts", "__pycache__", "old.pyc"), "wb") as f:
                f.write(b"")
            skill_path = os.path.join(temp, "skills", "whiplash", "SKILL.md")
            with open(skill_path, "r", encoding="utf-8") as f:
                text = f.read()
            with open(skill_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace('name: whiplash', 'name: other', 1))
            result = run_check(temp)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("dev-only path must not exist on main: tests", result.stdout)
            self.assertIn("missing required file: SECURITY.md", result.stdout)
            self.assertIn("missing adapter: adapters/opencode/commands/whiplash-security.md", result.stdout)
            self.assertIn("SKILL.md name must be whiplash", result.stdout)

    def test_flags_missing_runtime_script(self):
        with tempfile.TemporaryDirectory() as temp:
            build_main_tree(temp)
            os.remove(os.path.join(temp, "skills", "whiplash", "scripts", "triage.py"))
            result = run_check(temp)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing runtime script: skills/whiplash/scripts/triage.py", result.stdout)
            self.assertIn("cannot import skills/whiplash/scripts/repo_profile.py", result.stdout)


if __name__ == "__main__":
    unittest.main()
