#!/usr/bin/env python3
"""Read-only repo profile: detect stack, stack packs, verification commands, and risk files.

Standard library only, deterministic, never executes project commands.

Usage:
    python3 repo_profile.py
    python3 repo_profile.py --repo /path/to/repo

On Windows, use `python` instead of `python3`.
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skill_defs  # noqa: E402
import triage  # noqa: E402

COMMAND_KINDS = ("test", "lint", "typecheck", "build", "migrate", "deploy")
SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", "__pycache__",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build", "target",
    ".next", ".turbo", ".terraform", "vendor",
}
LOCKFILES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
    "bun.lockb", "bun.lock", "poetry.lock", "pipfile.lock", "uv.lock", "cargo.lock",
    "go.sum", "gemfile.lock", "composer.lock", "packages.lock.json", "flake.lock",
}
STACK_RULES = (
    ("python", re.compile(r"(^|/)(pyproject\.toml|setup\.py|setup\.cfg|pipfile|poetry\.lock|uv\.lock|requirements[^/]*\.txt)$", re.I), (".py",)),
    ("node", re.compile(r"(^|/)(package\.json|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?)$", re.I), (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")),
    ("go", re.compile(r"(^|/)(go\.mod|go\.sum)$", re.I), (".go",)),
    ("rust", re.compile(r"(^|/)(cargo\.toml|cargo\.lock)$", re.I), (".rs",)),
    ("ruby", re.compile(r"(^|/)(gemfile|gemfile\.lock)$", re.I), (".rb",)),
    ("php", re.compile(r"(^|/)(composer\.json|composer\.lock)$", re.I), (".php",)),
    ("java", re.compile(r"(^|/)(pom\.xml|build\.gradle|build\.gradle\.kts)$", re.I), (".java", ".kt")),
    ("dotnet", re.compile(r"\.(csproj|fsproj|vbproj|sln)$", re.I), (".cs", ".fs", ".vb")),
    ("terraform", re.compile(r"\.(tf|tfvars)$", re.I), ()),
    ("docker", re.compile(r"(^|/)dockerfile|(^|/)(docker-)?compose[^/]*\.ya?ml$", re.I), ()),
)
NODE_SCRIPTS = {
    "test": ("test",),
    "lint": ("lint", "eslint"),
    "typecheck": ("typecheck", "type-check", "tsc"),
    "build": ("build",),
    "migrate": ("migrate", "db:migrate", "db:deploy"),
    "deploy": ("deploy", "release"),
}
MAKE_TARGETS = {
    "test": ("test", "tests"),
    "lint": ("lint",),
    "typecheck": ("typecheck", "type-check"),
    "build": ("build",),
    "migrate": ("migrate", "db-migrate", "migrate-db"),
    "deploy": ("deploy",),
}
REACT_DEPS = {"react", "react-dom", "next", "@remix-run/react"}
K8S_MARKER_FILES = {"Chart.yaml", "kustomization.yaml", "kustomization.yml"}
K8S_API_RE = re.compile(r"(?m)^\s*apiVersion\s*:")
K8S_KIND_RE = re.compile(r"(?m)^\s*kind\s*:")


def list_files(repo):
    try:
        r = subprocess.run(
            ["git", "-C", repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15,
        )
        if r.returncode == 0:
            names = sorted(set(
                x.replace("\\", "/") for x in r.stdout.decode("utf-8", "replace").split("\0")
                if x and os.path.isfile(os.path.join(repo, *x.replace("\\", "/").split("/")))
            ))
            return names
    except (OSError, subprocess.SubprocessError):
        pass
    found = []
    for root, dirs, files in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(root, name), repo).replace("\\", "/")
            found.append(rel)
    return find_sorted(found)


def find_sorted(items):
    return sorted(set(items))


def read_text(repo, rel, max_bytes=262144):
    full = os.path.join(repo, *rel.split("/"))
    try:
        if os.path.getsize(full) > max_bytes:
            return ""
        with open(full, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def add_command(commands, kind, command, source):
    entry = {"command": command, "source": source}
    if entry not in commands[kind]:
        commands[kind].append(entry)


def detect_stack(files):
    stacks = []
    for name, rx, exts in STACK_RULES:
        matches = [f for f in files if rx.search(f)]
        if not matches and exts:
            matches = [f for f in files if f.lower().endswith(exts)]
        if matches:
            stacks.append({"name": name, "evidence": matches[:5]})
    return stacks


def _package_has_react(repo, files):
    manifests = [
        f for f in files
        if f == "package.json" or f.endswith("/package.json")
    ]
    manifests.sort(key=lambda p: (p.count("/"), p))
    for rel in manifests[:20]:
        try:
            pkg = json.loads(read_text(repo, rel) or "{}")
        except ValueError:
            continue
        if not isinstance(pkg, dict):
            continue
        deps = set()
        for key in ("dependencies", "devDependencies", "peerDependencies"):
            value = pkg.get(key)
            if isinstance(value, dict):
                deps.update(value.keys())
        if deps & REACT_DEPS:
            return True
    return any(f.lower().endswith(".jsx") for f in files)


def _uses_django(repo, files):
    if any(os.path.basename(f) == "manage.py" for f in files):
        return True
    manifests = [
        f for f in files
        if f in ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile")
        or re.search(r"(^|/)requirements[^/]*\.txt$", f, re.I)
    ]
    for rel in manifests[:40]:
        if "django" in read_text(repo, rel).lower():
            return True
    checked = 0
    for rel in files:
        if not rel.endswith(".py"):
            continue
        checked += 1
        if checked > 200:
            break
        body = read_text(repo, rel, max_bytes=65536)
        if re.search(r"(?m)^\s*(?:from\s+django(?:\.|\s)|import\s+django(?:\s|$|\.))", body):
            return True
    return False


def _has_k8s_manifests(repo, files):
    if any(os.path.basename(f) in K8S_MARKER_FILES for f in files):
        return True
    checked = 0
    for rel in files:
        if not rel.lower().endswith((".yaml", ".yml")):
            continue
        checked += 1
        if checked > 300:
            break
        body = read_text(repo, rel, max_bytes=65536)
        if K8S_API_RE.search(body) and K8S_KIND_RE.search(body):
            return True
    return False


def _has_terraform(repo, files):
    return True


PACK_DETECTORS = {
    "terraform": _has_terraform,
    "react": _package_has_react,
    "django": _uses_django,
    "kubernetes": _has_k8s_manifests,
}


def detect_stack_packs(repo, files, stacks):
    names = {s["name"] for s in stacks}
    packs = []
    for pack in skill_defs.load_stacks():
        detector = PACK_DETECTORS.get(pack["name"])
        if detector is None or not set(pack["requires_stacks"]).issubset(names):
            continue
        if detector(repo, files):
            packs.append(pack["name"])
    return sorted(packs)


def detect_package_manager(file_set):
    def has(name):
        return any(f == name or f.endswith("/" + name) for f in file_set)
    if has("pnpm-lock.yaml"):
        return "pnpm"
    if has("yarn.lock"):
        return "yarn"
    if has("bun.lockb") or has("bun.lock"):
        return "bun"
    if has("package-lock.json") or has("npm-shrinkwrap.json"):
        return "npm"
    return None


def python_commands(repo, files, commands):
    py_tests = [f for f in files if f.endswith(".py") and triage.is_test(f)]
    py_sources = [f for f in files if f.endswith(".py") and not triage.is_test(f)]
    if not py_tests and not py_sources:
        return
    manifests = [
        f for f in files
        if f in ("pyproject.toml", "setup.cfg", "tox.ini", "pytest.ini", "mypy.ini", ".mypy.ini",
                 "ruff.toml", ".ruff.toml", ".flake8", "pyrightconfig.json")
        or re.search(r"(^|/)requirements[^/]*\.txt$", f, re.I)
    ]
    text = {f: read_text(repo, f) for f in manifests}

    def mentions(needle):
        return [f for f, body in text.items() if needle in body.lower()]

    pytest_evidence = [
        f for f in files if f in ("pytest.ini", "tests/conftest.py") or os.path.basename(f) == "conftest.py"
    ] + mentions("pytest") + [f for f in files if f == "pyproject.toml" and "[tool.pytest" in read_text(repo, f)]
    if py_tests:
        if pytest_evidence:
            add_command(commands, "test", "python -m pytest", "%s (python test files present)" % pytest_evidence[0])
        elif any(f.startswith("tests/") for f in py_tests):
            add_command(commands, "test", "python -m unittest discover -s tests", "python test files under tests/")
        else:
            add_command(commands, "test", "python -m unittest discover", "python test files")

    ruff_evidence = [f for f in files if f in ("ruff.toml", ".ruff.toml")]
    if "pyproject.toml" in text and "[tool.ruff" in text["pyproject.toml"]:
        ruff_evidence.append("pyproject.toml")
    ruff_evidence += mentions("ruff")
    if ruff_evidence and py_sources:
        add_command(commands, "lint", "ruff check .", sorted(ruff_evidence)[0])

    flake8_evidence = [f for f in files if f == ".flake8"]
    for f in ("setup.cfg", "tox.ini"):
        if f in text and "[flake8]" in text[f]:
            flake8_evidence.append(f)
    if flake8_evidence and py_sources:
        add_command(commands, "lint", "flake8 .", sorted(flake8_evidence)[0])

    mypy_evidence = [f for f in files if f in ("mypy.ini", ".mypy.ini")]
    if "pyproject.toml" in text and "[tool.mypy" in text["pyproject.toml"]:
        mypy_evidence.append("pyproject.toml")
    if "setup.cfg" in text and "[mypy]" in text["setup.cfg"]:
        mypy_evidence.append("setup.cfg")
    mypy_evidence += mentions("mypy")
    if mypy_evidence and py_sources:
        add_command(commands, "typecheck", "mypy .", sorted(mypy_evidence)[0])

    pyright_evidence = [f for f in files if f == "pyrightconfig.json"]
    if "pyproject.toml" in text and "[tool.pyright" in text["pyproject.toml"]:
        pyright_evidence.append("pyproject.toml")
    if pyright_evidence and py_sources:
        add_command(commands, "typecheck", "pyright", sorted(pyright_evidence)[0])


def node_commands(repo, files, commands, package_manager):
    pkg_paths = [f for f in files if os.path.basename(f) == "package.json"]
    if not pkg_paths:
        return
    # Prefer the root package.json; fall back to the first sorted one.
    pkg_paths.sort(key=lambda p: (p.count("/"), p))
    rel = pkg_paths[0]
    try:
        pkg = json.loads(read_text(repo, rel) or "{}")
    except ValueError:
        return
    scripts = pkg.get("scripts") if isinstance(pkg, dict) else None
    if not isinstance(scripts, dict):
        return
    pm = package_manager or "npm"
    for kind in ("test", "lint", "typecheck", "build", "migrate", "deploy"):
        for name in NODE_SCRIPTS[kind]:
            if isinstance(scripts.get(name), str) and scripts[name].strip():
                add_command(commands, kind, "%s run %s" % (pm, name), "%s scripts.%s" % (rel, name))
                break


def go_commands(repo, files, commands):
    if "go.mod" not in files and not any(f.endswith("/go.mod") for f in files):
        return
    go_files = [f for f in files if f.endswith(".go")]
    if not go_files:
        return
    add_command(commands, "build", "go build ./...", "go.mod and .go files")
    add_command(commands, "lint", "go vet ./...", "go.mod and .go files")
    if any(f.endswith("_test.go") for f in go_files):
        add_command(commands, "test", "go test ./...", "go.mod and *_test.go files")


def rust_commands(repo, files, commands):
    if "Cargo.toml" not in files and not any(f.endswith("/Cargo.toml") for f in files):
        return
    rs = [f for f in files if f.endswith(".rs")]
    if not rs:
        return
    add_command(commands, "test", "cargo test", "Cargo.toml and .rs files")
    add_command(commands, "build", "cargo build", "Cargo.toml and .rs files")


def terraform_commands(repo, files, commands):
    tf = [f for f in files if f.endswith(".tf")]
    if tf:
        add_command(commands, "lint", "terraform fmt -check -recursive", "%d .tf files" % len(tf))


def make_commands(repo, files, commands):
    makefiles = [f for f in files if os.path.basename(f).lower() in ("makefile", "gnumakefile")]
    makefiles.sort(key=lambda p: (p.count("/"), p))
    for rel in makefiles[:1]:
        text = read_text(repo, rel)
        targets = set(m.group(1).lower() for m in re.finditer(r"(?m)^([A-Za-z0-9_.-]+)\s*:(?!=)", text))
        for kind in ("test", "lint", "typecheck", "build", "migrate", "deploy"):
            for name in MAKE_TARGETS[kind]:
                if name in targets:
                    add_command(commands, kind, "make %s" % name, "%s target %s" % (rel, name))
                    break


def profile_repo(repo):
    files = list_files(repo)
    file_set = set(files)
    commands = {kind: [] for kind in COMMAND_KINDS}
    package_manager = detect_package_manager(file_set)
    python_commands(repo, files, commands)
    node_commands(repo, files, commands, package_manager)
    go_commands(repo, files, commands)
    rust_commands(repo, files, commands)
    terraform_commands(repo, files, commands)
    make_commands(repo, files, commands)
    stacks = detect_stack(files)
    return {
        "repo": os.path.basename(os.path.abspath(repo)),
        "stacks": stacks,
        "stack_packs": detect_stack_packs(repo, files, stacks),
        "package_manager": package_manager,
        "commands": commands,
        "files": {
            "tests": [f for f in files if triage.is_test(f)],
            "deploy": [f for f in files if triage.RE_DEPLOY.search(f)],
            "migrations": [f for f in files if triage.RE_MIGRATION.search(f)],
            "agent_instructions": [f for f in files if triage.is_agent_instruction(f)],
            "lockfiles": [f for f in files if os.path.basename(f).lower() in LOCKFILES],
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only Whiplash repo profile")
    ap.add_argument("--repo", default=".", help="Repository root (default: current directory)")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.repo)
    if not os.path.isdir(root):
        sys.stderr.write("repo_profile: not a directory: %s\n" % root)
        return 2
    sys.stdout.write(json.dumps(profile_repo(root), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
