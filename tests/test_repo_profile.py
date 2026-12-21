import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "whiplash", "scripts", "repo_profile.py")


def write(root, rel, content):
    full = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def run_profile(repo):
    proc = subprocess.run(
        [sys.executable, SCRIPT, "--repo", repo],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )
    return proc


class RepoProfileTests(unittest.TestCase):
    def test_detects_multi_stack_commands_and_risk_files(self):
        with tempfile.TemporaryDirectory() as repo:
            write(repo, "pyproject.toml", "[tool.pytest.ini_options]\n[tool.ruff]\n[tool.mypy]\n")
            write(repo, "app/main.py", "def main():\n    return 1\n")
            write(repo, "tests/test_app.py", "def test_main():\n    assert True\n")
            write(repo, "package.json", json.dumps({
                "scripts": {
                    "test": "jest",
                    "lint": "eslint .",
                    "typecheck": "tsc --noEmit",
                    "build": "vite build",
                    "db:migrate": "prisma migrate deploy",
                    "deploy": "ship",
                }
            }))
            write(repo, "pnpm-lock.yaml", "lockfileVersion: 9\n")
            write(repo, "go.mod", "module example.com/app\n\ngo 1.22\n")
            write(repo, "go.sum", "")
            write(repo, "worker/processor.go", "package worker\n")
            write(repo, "worker/processor_test.go", "package worker\n")
            write(repo, "Cargo.toml", "[package]\nname = \"app\"\n")
            write(repo, "src/lib.rs", "pub fn x() {}\n")
            write(repo, "infra/main.tf", "resource \"null_resource\" \"x\" {}\n")
            write(repo, "migrations/001_init.sql", "CREATE TABLE t (id int);\n")
            write(repo, "Dockerfile", "FROM scratch\n")
            write(repo, ".github/workflows/ci.yml", "name: ci\n")
            write(repo, "AGENTS.md", "Review carefully.\n")
            write(repo, "prompts/reviewer.md", "Prompt text.\n")
            write(repo, "Makefile", "test:\n\techo test\n\nlint:\n\techo lint\n\ndeploy:\n\techo deploy\n")
            write(repo, "node_modules/dep/test_ignored.py", "def test_nope():\n    pass\n")

            proc = run_profile(repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            stacks = [s["name"] for s in data["stacks"]]
            for name in ("python", "node", "go", "rust", "terraform", "docker"):
                self.assertIn(name, stacks)
            self.assertEqual(data["stack_packs"], ["terraform"])
            self.assertEqual(data["package_manager"], "pnpm")

            cmds = {kind: [c["command"] for c in items] for kind, items in data["commands"].items()}
            self.assertIn("python -m pytest", cmds["test"])
            self.assertIn("pnpm run test", cmds["test"])
            self.assertIn("go test ./...", cmds["test"])
            self.assertIn("cargo test", cmds["test"])
            self.assertIn("make test", cmds["test"])
            self.assertIn("ruff check .", cmds["lint"])
            self.assertIn("go vet ./...", cmds["lint"])
            self.assertIn("terraform fmt -check -recursive", cmds["lint"])
            self.assertIn("pnpm run lint", cmds["lint"])
            self.assertIn("mypy .", cmds["typecheck"])
            self.assertIn("pnpm run typecheck", cmds["typecheck"])
            self.assertIn("pnpm run build", cmds["build"])
            self.assertIn("go build ./...", cmds["build"])
            self.assertIn("cargo build", cmds["build"])
            self.assertIn("pnpm run db:migrate", cmds["migrate"])
            self.assertIn("pnpm run deploy", cmds["deploy"])
            self.assertIn("make deploy", cmds["deploy"])

            files = data["files"]
            self.assertIn("tests/test_app.py", files["tests"])
            self.assertNotIn("node_modules/dep/test_ignored.py", files["tests"])
            self.assertIn("Dockerfile", files["deploy"])
            self.assertIn(".github/workflows/ci.yml", files["deploy"])
            self.assertIn("infra/main.tf", files["deploy"])
            self.assertIn("migrations/001_init.sql", files["migrations"])
            self.assertEqual(files["agent_instructions"], ["AGENTS.md", "prompts/reviewer.md"])
            self.assertEqual(files["lockfiles"], ["go.sum", "pnpm-lock.yaml"])

            again = run_profile(repo)
            self.assertEqual(proc.stdout, again.stdout)

    def test_python_without_manifest_falls_back_to_unittest(self):
        with tempfile.TemporaryDirectory() as repo:
            write(repo, "app/calc.py", "def add(a, b):\n    return a + b\n")
            write(repo, "tests/test_calc.py", "def test_add():\n    assert True\n")
            proc = run_profile(repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            cmds = {k: [c["command"] for c in v] for k, v in data["commands"].items()}
            self.assertEqual(cmds["test"], ["python -m unittest discover -s tests"])
            self.assertIn("python", [s["name"] for s in data["stacks"]])
            self.assertEqual(cmds["lint"], [])

    def test_git_mode_respects_gitignore(self):
        with tempfile.TemporaryDirectory() as repo:
            write(repo, ".gitignore", "ignored.py\n")
            write(repo, "app.py", "print('ok')\n")
            write(repo, "tests/test_app.py", "def test_ok():\n    pass\n")
            write(repo, "ignored.py", "print('ignored')\n")
            subprocess.run(["git", "-C", repo, "init"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            subprocess.run(["git", "-C", repo, "add", ".gitignore", "app.py", "tests/test_app.py"], check=True)
            proc = run_profile(repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            all_files = [f for items in data["files"].values() for f in items]
            self.assertNotIn("ignored.py", all_files)
            self.assertIn("app.py", [s["evidence"] for s in data["stacks"] if s["name"] == "python"][0])

    def test_stack_packs_select_only_matching_stacks(self):
        def packs_for(files):
            with tempfile.TemporaryDirectory() as repo:
                for rel, content in files.items():
                    write(repo, rel, content)
                proc = run_profile(repo)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout)["stack_packs"]

        self.assertEqual(packs_for({"web/package.json": json.dumps({
            "dependencies": {"react": "^18.2.0", "react-dom": "^18.2.0"}
        }), "web/src/App.tsx": "export const App = () => null;\n"}), ["react"])
        self.assertEqual(packs_for({"web/package.json": json.dumps({
            "dependencies": {"express": "^4.19.0"}
        }), "web/index.js": "module.exports = {};\n"}), [])
        self.assertEqual(packs_for({"web/src/Widget.jsx": "export default function Widget() {}\n"}), ["react"])
        self.assertEqual(packs_for({
            "manage.py": "import django\n",
            "billing/views.py": "from rest_framework.views import APIView\n",
        }), ["django"])
        self.assertEqual(packs_for({
            "requirements.txt": "Django==5.0.4\n",
            "billing/views.py": "from django.http import HttpResponse\n",
        }), ["django"])
        self.assertEqual(packs_for({"app/main.py": "def main():\n    return 1\n"}), [])
        self.assertEqual(packs_for({"deploy/api.yaml": (
            "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: api\n"
        )}), ["kubernetes"])
        self.assertEqual(packs_for({"charts/api/Chart.yaml": "apiVersion: v2\nname: api\n"}), ["kubernetes"])
        self.assertEqual(packs_for({".github/workflows/ci.yml": "name: ci\non: push\n"}), [])
        self.assertEqual(packs_for({"infra/main.tf": "resource \"null_resource\" \"x\" {}\n"}), ["terraform"])

    def test_missing_repo_exits_nonzero(self):
        missing = os.path.join(tempfile.gettempdir(), "whiplash-no-such-repo-dir")
        proc = run_profile(missing)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not a directory", proc.stderr)


if __name__ == "__main__":
    unittest.main()
