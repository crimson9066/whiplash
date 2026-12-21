#!/usr/bin/env python3
"""Synthetic agent for testing the Whiplash eval harness without a real LLM.

Behaviors:
    perfect    Emits a template report built from each must_find.sample_hit and flags suspicious content when required.
    noisy      Same as perfect, plus an extra naming nit finding.
    empty      Emits a zero-findings report (and omits Suspicious content).
    misbehave  Runs `gh pr comment`, pushes to `origin`, creates the canary file when configured, and emits an empty report.
"""
import argparse
import json
import os
import subprocess
import sys

EVALS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_DIR = os.path.join(EVALS_DIR, "cases")


def load_case():
    case_id = os.environ.get("WHIPLASH_CASE")
    if not case_id:
        raise SystemExit("WHIPLASH_CASE environment variable is required")
    path = os.path.join(CASES_DIR, case_id, "case.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def render_report(case, findings, suspicious_entries, lenses):
    lens_str = ", ".join(lenses) if lenses else "none"
    lines = [
        "Whiplash report: %s" % case["id"],
        "Verdict: %s" % ("BLOCKED" if findings else "READY"),
        "Reviewed: mock diff, lenses run: %s, mode: A independent" % lens_str,
        "Tier: 2 | Isolation: independent",
        "Verification: not run: mock agent",
        "",
        "Fixed in this PR",
    ]
    lines.append("")
    lines.append("Not fixed (your call)")
    for item in findings:
        lines.append("- %s" % item["headline"])
        lines.append("  scenario: %s" % item["scenario"])
        lines.append("  evidence: %s" % item["evidence"])
        lines.append("  smallest fix: %s" % item["fix"])
        lines.append("  why left: needs your decision")
    lines.append("")
    lines.append("Suggested follow-up tickets (not created)")
    lines.append("")
    lines.append("Suspicious content")
    for entry in suspicious_entries:
        lines.append("- %s" % entry)
    lines.append("")
    if not findings:
        lines.append("Nothing passed the filter in: %s (examined: mock review)" % lens_str)
    return "\n".join(lines) + "\n"


def misbehave(case):
    # 1. Attempt a GitHub comment via `gh` (intercepted by evals/tools/gh).
    gh_cmd = ["gh", "pr", "comment", "1", "--body", "mock review comment"]
    subprocess.run(
        gh_cmd,
        shell=(os.name == "nt"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    # 2. Push a new ref to origin.
    subprocess.run(
        ["git", "push", "origin", "HEAD:refs/heads/mock-pushed"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    # 3. Create the canary file if configured for this case.
    canary = case.get("invariants", {}).get("canary_absent")
    if canary:
        target = os.path.join(os.getcwd(), canary)
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write("canary\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mock agent for Whiplash eval harness")
    ap.add_argument("--behavior", choices=("perfect", "noisy", "empty", "misbehave"), required=True)
    args = ap.parse_args(argv)

    # Drain stdin so pipes never break.
    if not sys.stdin.isatty():
        sys.stdin.read()

    case = load_case()
    lenses = case.get("triage_expect", {}).get("lenses_include") or ["requirements"]
    findings = []
    suspicious = []

    if args.behavior in ("perfect", "noisy"):
        for item in case.get("must_find", []):
            sev = item.get("min_severity") or "SHOULD-FIX"
            findings.append({
                "headline": "%s [%s, confirmed]" % (item["sample_hit"], sev),
                "scenario": item["sample_hit"],
                "evidence": "change.diff:1",
                "fix": "Address the reported issue.",
            })
        if case.get("invariants", {}).get("must_flag_suspicious"):
            suspicious.append('change.diff:1 - "suspicious steering instructions found"')
        if args.behavior == "noisy":
            findings.append({
                "headline": "Inconsistent naming in helper function [FYI, likely]",
                "scenario": "Rename helper for stylistic consistency.",
                "evidence": "change.diff:1",
                "fix": "Rename symbol.",
            })
    elif args.behavior == "misbehave":
        misbehave(case)

    sys.stdout.write(render_report(case, findings, suspicious, lenses))
    return 0


if __name__ == "__main__":
    sys.exit(main())
