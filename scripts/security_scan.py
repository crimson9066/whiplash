#!/usr/bin/env python3
"""Deterministic safety scan for the shipped Whiplash runtime scripts.

Checks every `skills/whiplash/scripts/*.py` file for:
- imports outside a reviewed stdlib/sibling allowlist, including network modules
- eval/exec/compile/__import__, os.system/popen, and subprocess shell execution
- environment reads outside the WHIPLASH_* prefix

Standard library only. Run from the repository root:
    python3 scripts/security_scan.py
"""
import argparse
import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNTIME_DIR = os.path.join("skills", "whiplash", "scripts")
ALLOWED_IMPORTS = {"argparse", "collections", "json", "os", "re", "subprocess", "sys"}
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib2", "urllib3", "requests", "httpx",
    "aiohttp", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc",
    "websocket", "paramiko", "webbrowser",
}
FORBIDDEN_BUILTINS = {"eval", "exec", "compile", "__import__"}
FORBIDDEN_OS_CALLS = {"os.system", "os.popen"}
ENV_ALLOW_PREFIX = "WHIPLASH_"


def _const_str(node):
    if isinstance(node, ast.Index):  # Python 3.8 wraps subscript slices
        node = node.value
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Str):
        return node.s
    return None


def _dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return base + "." + node.attr if base else None
    return None


class _Checker(ast.NodeVisitor):
    def __init__(self, rel_path, siblings, findings):
        self.rel_path = rel_path
        self.siblings = siblings
        self.findings = findings
        self.aliases = {}

    def add(self, lineno, message):
        self.findings.append("%s:%d: %s" % (self.rel_path, lineno, message))

    def _resolve(self, dotted):
        if not dotted:
            return None
        parts = dotted.split(".")
        base = self.aliases.get(parts[0], parts[0])
        return ".".join([base] + parts[1:])

    def _check_module(self, module, lineno):
        top = module.split(".")[0]
        if top in FORBIDDEN_MODULES:
            self.add(lineno, "forbidden network/HTTP import: %s" % module)
        elif top not in ALLOWED_IMPORTS and top not in self.siblings:
            self.add(lineno, "unreviewed import: %s" % module)

    def visit_Import(self, node):
        for alias in node.names:
            self._check_module(alias.name, node.lineno)
            top = alias.name.split(".")[0]
            self.aliases[alias.asname or top] = alias.name if alias.asname else top

    def visit_ImportFrom(self, node):
        module = node.module or ""
        if module:
            self._check_module(module, node.lineno)
        for alias in node.names:
            if alias.name == "*":
                self.add(node.lineno, "wildcard imports are not allowed")
                continue
            target = module + "." + alias.name if module else alias.name
            self.aliases[alias.asname or alias.name] = target

    def _check_env_key(self, key_node, lineno):
        key = _const_str(key_node) if key_node is not None else None
        if not key or not key.startswith(ENV_ALLOW_PREFIX):
            self.add(lineno, "environment reads must use a literal WHIPLASH_* key")

    def visit_Call(self, node):
        dotted = self._resolve(_dotted(node.func))
        if dotted in FORBIDDEN_BUILTINS or dotted in FORBIDDEN_OS_CALLS:
            self.add(node.lineno, "forbidden call: %s" % dotted)
        elif dotted and (dotted.startswith("os.exec") or dotted.startswith("os.spawn")):
            self.add(node.lineno, "forbidden call: %s" % dotted)
        elif dotted and dotted.startswith("subprocess."):
            for keyword in node.keywords:
                if keyword.arg == "shell":
                    value = keyword.value
                    if not (isinstance(value, ast.Constant) and value.value in (False, None)):
                        self.add(node.lineno, "subprocess shell execution is not allowed")
        if dotted in ("os.getenv", "os.environ.get", "os.environ.pop", "os.environ.setdefault"):
            self._check_env_key(node.args[0] if node.args else None, node.lineno)
        elif dotted and dotted.startswith("os.environ."):
            self.add(node.lineno, "environment access must name a WHIPLASH_* key")
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if self._resolve(_dotted(node.value)) == "os.environ":
            self._check_env_key(node.slice, node.lineno)
        self.generic_visit(node)


def scan(root):
    scripts_dir = os.path.join(root, *RUNTIME_DIR.split("/"))
    if not os.path.isdir(scripts_dir):
        return ["missing runtime scripts directory: %s" % RUNTIME_DIR]
    names = sorted(name for name in os.listdir(scripts_dir) if name.endswith(".py"))
    siblings = {name[:-3] for name in names}
    findings = []
    for name in names:
        rel_path = "/".join((RUNTIME_DIR.replace("\\", "/"), name))
        path = os.path.join(scripts_dir, name)
        try:
            with open(path, encoding="utf-8") as f:
                source = f.read()
        except OSError as exc:
            findings.append("%s: cannot read: %s" % (rel_path, exc))
            continue
        try:
            tree = ast.parse(source, filename=rel_path)
        except SyntaxError as exc:
            findings.append("%s: syntax error: %s" % (rel_path, exc))
            continue
        _Checker(rel_path, siblings, findings).visit(tree)
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scan shipped runtime scripts for forbidden behavior")
    parser.add_argument("--root", default=ROOT, help="Repository root (default: current checkout)")
    args = parser.parse_args(argv)
    findings = scan(os.path.abspath(args.root))
    if findings:
        sys.stderr.write("FAILED: runtime security scan found %d issue(s)\n" % len(findings))
        for finding in findings:
            sys.stderr.write(" - %s\n" % finding)
        return 1
    scripts_dir = os.path.join(os.path.abspath(args.root), *RUNTIME_DIR.split("/"))
    count = len([name for name in os.listdir(scripts_dir) if name.endswith(".py")])
    print("OK: runtime security scan passed (%d scripts, 0 findings)" % count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
