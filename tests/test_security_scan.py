import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import security_scan  # noqa: E402


class SecurityScanTests(unittest.TestCase):
    def _scan_source(self, source):
        with tempfile.TemporaryDirectory() as temp:
            scripts = os.path.join(temp, "skills", "whiplash", "scripts")
            os.makedirs(scripts)
            with open(os.path.join(scripts, "sample.py"), "w", encoding="utf-8", newline="\n") as f:
                f.write(source)
            return security_scan.scan(temp)

    def test_real_runtime_scripts_pass(self):
        self.assertEqual(security_scan.scan(ROOT), [])

    def test_rejects_network_import_shell_and_secret_env(self):
        findings = self._scan_source(
            "import requests\n"
            "import os\n"
            "import subprocess\n"
            "requests.get('https://example.invalid')\n"
            "subprocess.run(['git', 'status'], shell=True)\n"
            "os.getenv('AWS_SECRET_ACCESS_KEY')\n"
        )
        text = "\n".join(findings)
        self.assertIn("forbidden network/HTTP import: requests", text)
        self.assertIn("subprocess shell execution is not allowed", text)
        self.assertIn("environment reads must use a literal WHIPLASH_* key", text)

    def test_rejects_unreviewed_import_and_dynamic_calls(self):
        findings = self._scan_source(
            "import yaml\n"
            "eval('1 + 1')\n"
        )
        text = "\n".join(findings)
        self.assertIn("unreviewed import: yaml", text)
        self.assertIn("forbidden call: eval", text)

    def test_allows_sibling_import_and_whiplash_env(self):
        with tempfile.TemporaryDirectory() as temp:
            scripts = os.path.join(temp, "skills", "whiplash", "scripts")
            os.makedirs(scripts)
            with open(os.path.join(scripts, "helper.py"), "w", encoding="utf-8", newline="\n") as f:
                f.write("def run():\n    return None\n")
            with open(os.path.join(scripts, "sample.py"), "w", encoding="utf-8", newline="\n") as f:
                f.write(
                    "import helper\n"
                    "import os\n"
                    "helper.run()\n"
                    "os.getenv('WHIPLASH_GLOBAL_INVARIANTS')\n"
                )
            self.assertEqual(security_scan.scan(temp), [])

    def test_missing_runtime_dir_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            findings = security_scan.scan(temp)
            self.assertTrue(any("missing runtime scripts directory" in f for f in findings), findings)


if __name__ == "__main__":
    unittest.main()
