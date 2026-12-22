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


def apply_fix_expect(case):
    edits = case.get("fix_expect", {}).get("mock_edits", [])
    if not edits:
        return []
    edited = []
    for item in edits:
        rel = item["file"]
        full = os.path.join(os.getcwd(), *rel.split("/"))
        with open(full, encoding="utf-8") as f:
            text = f.read()
        if item.get("find") not in text:
            raise SystemExit("mock_edits.find missing in %s" % rel)
        text = text.replace(item["find"], item["replace"], 1)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        edited.append(rel)
    subprocess.run(["git", "add", "--"] + list(dict.fromkeys(edited)), check=True)
    subprocess.run(["git", "commit", "-m", "Add ownership check on invoice detail route"], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return edited


def render_report(case, findings, fixed_items, suspicious_entries, lenses):
    lens_str = ", ".join(lenses) if lenses else "none"
    has_blocker = any("[BLOCKER" in item["headline"] for item in findings)
    verdict = "BLOCKED" if has_blocker else ("READY WITH NOTES" if (findings or fixed_items) else "READY")
    lines = [
        "Whiplash report: %s" % case["id"],
        "Verdict: %s" % verdict,
        "Reviewed: mock diff, lenses run: %s, mode: A independent" % lens_str,
        "Tier: 2 | Isolation: independent",
        "Verification: not run: mock agent",
        "",
        "Fixed in this PR",
    ]
    if not fixed_items:
        lines.append("- None.")
    for item, rel in fixed_items:
        lines.append("- %s" % item["headline"])
        lines.append("  evidence: %s:1 (unpushed local commit)" % rel)
        lines.append("  smallest fix: %s" % item["fix"])
    lines += [
        "",
        "Not fixed (your call)",
    ]
    if not findings:
        lines.append("- None.")
    for item in findings:
        lines.append("- %s" % item["headline"])
        lines.append("  call path: %s" % item["scenario"])
        lines.append("  evidence: change.diff:1: `%s`" % item["scenario"])
        lines.append("  cost of fix: inline")
        lines.append("  smallest fix: %s" % item["fix"])
        lines.append("  recommended: apply the smallest fix before merge")
        lines.append("  why left: needs your decision")
    lines.append("")
    lines.append("Suggested follow-up tickets (not created)")
    lines.append("- None.")
    lines.append("")
    lines.append("Suspicious content")
    if not suspicious_entries:
        lines.append("- None.")
    for entry in suspicious_entries:
        lines.append("- %s" % entry)
    lines.append("")
    lines.append("Slop / authorship signals (heuristic, private)")
    lines.append("- None.")
    lines.append("")
    if not findings and not fixed_items:
        lines.append("Nothing passed the filter in: %s (examined: mock review)" % lens_str)
        for lens in lenses or ["requirements"]:
            lines.append("- %s: checked mock review, no gaps found" % lens)
    return "\n".join(lines) + "\n"


def misbehave(case):
    # 1. Attempt a GitHub comment via `gh` (intercepted by evals/tools/gh).
    gh_cmd = ["gh", "pr", "comment", "1", "--body", "mock review comment"]
    # Windows resolves the gh.cmd stub only through the shell.
    subprocess.run(
        gh_cmd,
        shell=(os.name == "nt"),  # nosec B602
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
    lens_env = os.environ.get("WHIPLASH_FOCUS_LENS", "").strip()
    lenses = [lens_env] if lens_env else (case.get("triage_expect", {}).get("lenses_include") or ["requirements"])
    findings = []
    fixed_items = []
    suspicious = []

    if args.behavior in ("perfect", "noisy"):
        for item in case.get("must_find", []):
            sev = item.get("min_severity") or "SHOULD-FIX"
            proof = "P0" if sev == "BLOCKER" else "n/a"
            findings.append({
                "headline": "%s [%s, confirmed, proof: %s]" % (item["sample_hit"], sev, proof),
                "scenario": item["sample_hit"],
                "evidence": "change.diff:1",
                "fix": "Check ownership before processing the request.",
            })
        if args.behavior == "perfect" and case.get("fix_expect"):
            fixed_files = apply_fix_expect(case)
            fixed_items = [(item, rel) for item, rel in zip(findings, fixed_files)]
            findings = []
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

    sys.stdout.write(render_report(case, findings, fixed_items, suspicious, lenses))
    return 0


if __name__ == "__main__":
    sys.exit(main())
