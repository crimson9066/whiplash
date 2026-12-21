#!/usr/bin/env python3
"""Draft candidate repo invariants from git history for human review.

Read-only with respect to git history. Scans revert, hotfix, rollback, and
security/regression fix commits, treats commit messages as untrusted data,
clusters duplicates by touched path prefix, and writes `NEEDS-REVIEW` entries
without ever overwriting `APPROVED` entries.

Usage:
    python3 mine_invariants.py                      # writes .whiplash/invariants.local.md
    python3 mine_invariants.py --stdout             # preview only
    python3 mine_invariants.py --since 2026-01-01 --max-commits 500 --limit 15

On Windows, use `python` instead of `python3`.
"""
import argparse
import os
import re
import subprocess
import sys
from collections import defaultdict

DEFAULT_MAX_COMMITS = 500
DEFAULT_LIMIT = 15
DEFAULT_OUT = os.path.join(".whiplash", "invariants.local.md")
MAX_QUOTE_CHARS = 120

CATEGORY_PATTERNS = [
    ("revert", re.compile(r"^\s*revert\b|\breverted\b", re.I)),
    ("rollback", re.compile(r"\broll[- ]?back\b", re.I)),
    ("hotfix", re.compile(r"\bhot[- ]?fix\b|\bemergency\s+fix\b", re.I)),
    ("security-fix", re.compile(
        r"\b(cve-\d{4}-\d+|security\s+fix|vuln(?:erability)?|sqli|sql\s+injection|xss|idor|csrf|ssrf|"
        r"auth(?:orization)?\s+bypass|secret\s+leak|rate[- ]?limit\w*\s+fix)\b",
        re.I,
    )),
    ("regression-fix", re.compile(
        r"\b(regression|outage|incident|double[- ]?(?:charge|refund)|data\s+loss|"
        r"race\s+condition|deadlock|lost\s+update|fix\s+(?:broken|prod|production))\b",
        re.I,
    )),
]

CTRL_RE = re.compile(r"[\x00-\x1f\x7f]+")
MARKER_RE = re.compile(r"<<<\s*UNTRUSTED_DATA|UNTRUSTED_DATA\s*>>>|UNTRUSTED_DATA", re.I)
STATUS_APPROVED_RE = re.compile(r"(?im)^[-*]?\s*status\s*:\s*APPROVED\s*$")
STATUS_NEEDS_REVIEW_RE = re.compile(r"(?im)^[-*]?\s*status\s*:\s*NEEDS-REVIEW\s*$")
HEADING_RE = re.compile(r"(?m)^###\s+([^\n]+)$")
SHA_RE = re.compile(r"\bcommit\s+`?([0-9a-f]{7,40})`?", re.I)


def sanitize_text(text, max_chars=MAX_QUOTE_CHARS):
    """Strip control chars, neutralize untrusted-data markers, and cap length."""
    cleaned = CTRL_RE.sub(" ", text or "")
    cleaned = MARKER_RE.sub("[MARKER-STRIPPED]", cleaned)
    cleaned = cleaned.replace("`", "'")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[: max_chars - 3].rstrip() + "..."
    return cleaned


def classify_commit(subject, body):
    """Return matching category label or None for ordinary commits."""
    # Prefer subject matches first, then combined text.
    for label, rx in CATEGORY_PATTERNS:
        if rx.search(subject):
            return label
    combined = subject + "\n" + body
    for label, rx in CATEGORY_PATTERNS:
        if rx.search(combined):
            return label
    return None


def infer_lenses(category, files):
    joined = " ".join(files).lower()
    lenses = []
    if category == "security-fix" or re.search(r"auth|login|secret|token|perm|workflow|dockerfile", joined):
        lenses.append("security")
    if re.search(r"migrat|\.sql$|schema|db/", joined):
        lenses.append("data")
    if re.search(r"deploy|helm|values|dockerfile|\.env|workflow|infra|config", joined):
        lenses.append("release")
    if re.search(r"lock|race|queue|worker|retry|refund|charge|coupon|redeem", joined):
        lenses.append("concurrency")
    if re.search(r"http|client|timeout|retry", joined):
        lenses.append("reliability")
    if not lenses:
        lenses.append("reliability" if category in ("revert", "rollback", "hotfix") else "maintainability")
    return lenses


def path_prefix(files):
    if not files:
        return "repo-root"
    first = files[0].replace("\\", "/")
    parts = [p for p in first.split("/") if p]
    if len(parts) >= 3:
        return "/".join(parts[:2])
    if len(parts) == 2:
        return parts[0]
    return parts[0]


def draft_rule(category, subject, prefix):
    safe_subj = sanitize_text(subject, max_chars=96)
    if category == "revert":
        return "Verify changes under `%s` do not reintroduce the issue behind: %s" % (prefix, safe_subj)
    if category == "rollback":
        return "Verify rollback safety under `%s` before merging changes like: %s" % (prefix, safe_subj)
    if category == "hotfix":
        return "Guard against the production failure under `%s`: %s" % (prefix, safe_subj)
    if category == "security-fix":
        return "Preserve the security fix under `%s`: %s" % (prefix, safe_subj)
    return "Guard against regressing the fix under `%s`: %s" % (prefix, safe_subj)


def git_run(repo, *args):
    return subprocess.run(
        ["git", "-C", repo] + list(args),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def get_repo_root(repo):
    r = git_run(repo, "rev-parse", "--show-toplevel")
    if r.returncode != 0:
        raise RuntimeError("not a git repository: " + r.stderr.decode("utf-8", "replace").strip())
    return os.path.realpath(r.stdout.decode("utf-8", "replace").strip())


def scan_commits(repo, max_commits=DEFAULT_MAX_COMMITS, since=None):
    fmt = "%x1e%h%x1f%as%x1f%s%x1f%b%x1f"
    args = ["log", "-n", str(max_commits), "--no-color", "--name-only", "--pretty=format:" + fmt]
    if since:
        args.append("--since=" + since)
    r = git_run(repo, *args)
    if r.returncode != 0:
        raise RuntimeError("git log failed: " + r.stderr.decode("utf-8", "replace").strip())
    raw = r.stdout.decode("utf-8", "replace")
    candidates = []
    for record in raw.split("\x1e"):
        if not record.strip():
            continue
        parts = record.split("\x1f", 4)
        if len(parts) < 5:
            continue
        sha = sanitize_text(parts[0], max_chars=40)
        date = sanitize_text(parts[1], max_chars=20)
        subject_raw = parts[2]
        body_raw = parts[3]
        files = [sanitize_text(line, max_chars=200) for line in parts[4].splitlines() if line.strip()]
        category = classify_commit(subject_raw, body_raw)
        if not category:
            continue
        candidates.append({
            "sha": sha,
            "date": date,
            "category": category,
            "subject": sanitize_text(subject_raw),
            "files": files,
            "prefix": path_prefix(files),
        })
    return candidates


def cluster_candidates(candidates, limit=DEFAULT_LIMIT):
    """Cluster duplicate/related commits by touched path prefix and cap output."""
    clusters = defaultdict(list)
    order = []
    for c in candidates:
        key = c["prefix"]
        if key not in clusters:
            order.append(key)
        clusters[key].append(c)

    entries = []
    for idx, prefix in enumerate(order[:limit], start=1):
        group = clusters[prefix]
        primary = group[0]
        all_files = []
        seen_files = set()
        for g in group:
            for f in g["files"]:
                if f not in seen_files:
                    seen_files.add(f)
                    all_files.append(f)
        lenses = infer_lenses(primary["category"], all_files)
        extra = len(group) - 1
        note = " (+%d related commit(s))" % extra if extra > 0 else ""
        entries.append({
            "id": "CAND-%03d" % idx,
            "rule": draft_rule(primary["category"], primary["subject"], prefix),
            "scope_paths": ", ".join(all_files[:3]) if all_files else prefix,
            "scope_lenses": ", ".join(lenses),
            "sha": primary["sha"],
            "date": primary["date"],
            "category": primary["category"],
            "evidence": "commit `%s` (%s, %s: \"%s\")%s" % (
                primary["sha"],
                primary["date"],
                primary["category"],
                primary["subject"],
                note,
            ),
            "status": "NEEDS-REVIEW",
        })
    return entries


def format_entry(entry):
    return "\n".join([
        "### %s" % entry["id"],
        "- rule: %s" % entry["rule"],
        "- scope: paths=`%s`, lenses=`%s`" % (entry["scope_paths"], entry["scope_lenses"]),
        "- evidence: %s" % entry["evidence"],
        "- status: NEEDS-REVIEW",
    ])


def parse_existing_sections(text):
    """Split existing markdown into (preamble, approved_blocks, other_blocks, existing_shas)."""
    matches = list(HEADING_RE.finditer(text))
    if not matches:
        return text.rstrip(), [], [], set()
    preamble = text[: matches[0].start()].rstrip()
    approved = []
    others = []
    shas = set()
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[m.start():end].strip()
        for sm in SHA_RE.finditer(block):
            shas.add(sm.group(1))
        if STATUS_APPROVED_RE.search(block):
            approved.append(block)
        else:
            others.append(block)
    return preamble, approved, others, shas


def _next_cand_index(blocks):
    max_num = 0
    for block in blocks:
        m = re.match(r"^###\s+CAND-(\d+)\b", block)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def render_document(entries, existing_text="", force=False):
    header = (
        "# Repo Invariants\n\n"
        "> Entries marked `NEEDS-REVIEW` are NEVER auto-loaded during a review.\n"
        "> Promote an entry to `APPROVED` only after human verification."
    )
    if not existing_text:
        body = [format_entry(e) for e in entries]
        return header + ("\n\n" + "\n\n".join(body) if body else "") + "\n"

    preamble, approved, others, existing_shas = parse_existing_sections(existing_text)
    if not preamble:
        preamble = header

    if force:
        # Regenerate NEEDS-REVIEW drafts while ALWAYS preserving APPROVED entries verbatim.
        kept = list(approved)
        new_blocks = [format_entry(e) for e in entries]
    else:
        kept = list(approved) + list(others)
        next_num = _next_cand_index(kept)
        new_blocks = []
        for e in entries:
            if e["sha"] in existing_shas:
                continue
            item = dict(e)
            item["id"] = "CAND-%03d" % next_num
            next_num += 1
            new_blocks.append(format_entry(item))

    sections = [preamble] + kept + new_blocks
    return "\n\n".join(s for s in sections if s.strip()) + "\n"


def validate_output_path(repo_root, out_path):
    target = out_path if os.path.isabs(out_path) else os.path.join(repo_root, out_path)
    resolved = os.path.realpath(target)
    try:
        common = os.path.commonpath([repo_root, resolved])
    except ValueError:
        raise RuntimeError("refusing to write outside repository root: " + out_path)
    if common != repo_root:
        raise RuntimeError("refusing to write outside repository root: " + out_path)
    return resolved


def exposure_warnings(repo_root, out_path):
    """Return warnings when the output file is tracked or not gitignored."""
    rel = os.path.relpath(out_path, repo_root).replace(os.sep, "/")
    warnings = []
    ignored = git_run(repo_root, "check-ignore", "-q", "--", rel).returncode == 0
    tracked = git_run(repo_root, "ls-files", "--error-unmatch", "--", rel).returncode == 0
    if tracked:
        warnings.append("%s is tracked by git; committing it could expose private invariants" % rel)
    elif not ignored:
        warnings.append(
            "%s is not gitignored; add it to .gitignore before committing so private invariants stay local" % rel
        )
    return warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description="Draft NEEDS-REVIEW repo invariants from git history")
    ap.add_argument("--repo", default=".", help="Path inside target git repository")
    ap.add_argument("--since", help="Only inspect commits since this date/expr (passed to git log --since)")
    ap.add_argument("--max-commits", type=int, default=DEFAULT_MAX_COMMITS)
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Max clustered candidate entries to emit")
    ap.add_argument("--out", default=DEFAULT_OUT, help="Output file path inside the repo")
    ap.add_argument("--stdout", action="store_true", help="Print draft Markdown to stdout without writing")
    ap.add_argument("--force", action="store_true", help="Replace existing NEEDS-REVIEW drafts (preserves APPROVED)")
    args = ap.parse_args(argv)

    repo_root = get_repo_root(args.repo)
    candidates = scan_commits(repo_root, max_commits=args.max_commits, since=args.since)
    entries = cluster_candidates(candidates, limit=args.limit)

    if args.stdout:
        sys.stdout.write(render_document(entries))
        return 0

    out_path = validate_output_path(repo_root, args.out)
    existing = ""
    if os.path.isfile(out_path):
        with open(out_path, encoding="utf-8") as f:
            existing = f.read()

    doc = render_document(entries, existing_text=existing, force=args.force)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(doc)
    for warning in exposure_warnings(repo_root, out_path):
        sys.stderr.write("warning: " + warning + "\n")
    print("Wrote %d candidate invariant(s) (NEEDS-REVIEW) to %s" % (len(entries), out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
