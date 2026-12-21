#!/usr/bin/env python3
"""Check a Whiplash private report against the output contract.

Usage:
    python3 check_report.py report.md
    python3 check_report.py --file report.md --public public-note.txt
    cat report.md | python3 check_report.py --json
"""
import argparse
import json
import re
import sys

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
BULLET_RE = re.compile(r"^(?:[-*]|\d+[.)])\s+(.*)$")
HEADING_RE = re.compile(r"^#+\s*(.*)$")
SEVERITY_RE = re.compile(r"\[[^\]]*\b(BLOCKER|SHOULD[- ]FIX|FYI)\b", re.I)
PROOF_RE = re.compile(r"\bproof:\s*P[012]\b", re.I)
EVIDENCE_LINE_RE = re.compile(r"\b[A-Za-z0-9_.\-/\\]+:\d+\b")
COST_RE = re.compile(r"\bcost of fix:\s*(inline|api-change|migration|out-of-scope)\b", re.I)
PLACEHOLDER_RE = re.compile(
    r"^(?:-\s*)?(?:none|\(none\)|n/a|nothing)(?:\s*[.\-:;]\s*(?:working tree\b|no (?:changes?|commits?|edits?|issues?|findings?|fixes?)\b|nothing\b|untouched\b).*)?[.\s;]*$",
    re.I,
)
BANNED_REVIEW = (
    re.compile(r"\bconsider\b", re.I),
    re.compile(r"\bmight want to\b", re.I),
    re.compile(r"\bit's worth noting\b", re.I),
    re.compile(r"\bensure that\b", re.I),
    re.compile(r"\bfor better readability\b", re.I),
)
METADATA_RE = re.compile(
    r"^(?:call path|scenario|evidence|cost of fix|smallest fix|recommended|why left|severity|confidence|proof)\s*:",
    re.I,
)
PUBLIC_SECURITY_RE = re.compile(r"\b(vulnerability|exploit|attacker|bypass|leak|injection|idor|cve)\b", re.I)
PUBLIC_PROCESS_RE = re.compile(
    r"\b(whiplash|lenses?|personas?|review\s+process|multi-perspective|self-review|ai|llm|agent|"
    r"slop|authorship|ai-generated|ai-written|machine-generated)\b|co-authored-by\s*:",
    re.I,
)


def _plain_lines(text):
    lines = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for raw in text.splitlines():
        m = FENCE_RE.match(raw)
        if m:
            marker = m.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and raw.strip() == marker:
                in_fence = False
            continue
        if not in_fence:
            lines.append(raw)
    return lines


def _sections(lines):
    sections = {"header": [], "fixed": [], "not_fixed": [], "suspicious": [], "slop": [], "other": []}
    current = "header"
    for raw in lines:
        if raw and not raw[0].isspace() and not BULLET_RE.match(raw):
            heading = HEADING_RE.sub(r"\1", raw.strip()).strip().rstrip(":").lower()
            if heading.startswith("whiplash report"):
                current = "header"
                sections[current].append(raw)
                continue
            if heading.startswith("fixed in this pr"):
                current = "fixed"
                continue
            if heading.startswith("not fixed"):
                current = "not_fixed"
                continue
            if heading.startswith("suspicious content"):
                current = "suspicious"
                continue
            if heading.startswith("slop"):
                current = "slop"
                continue
            if heading.startswith(("suggested follow-up", "nothing passed the filter")):
                current = "other"
                continue
        sections[current].append(raw)
    return sections


def _bullets(lines):
    bullets = []
    current = None
    for raw in lines:
        m = BULLET_RE.match(raw)
        if m:
            if current is not None:
                bullets.append("\n".join(current))
            current = [m.group(1)]
            continue
        if raw.strip() == "":
            continue
        if current is not None and (raw.startswith((" ", "\t")) or METADATA_RE.match(raw)):
            current.append(raw.strip())
            continue
        if current is not None:
            bullets.append("\n".join(current))
            current = None
    if current is not None:
        bullets.append("\n".join(current))
    return [b for b in bullets if not PLACEHOLDER_RE.match(b.strip())]


def check_report(text, public_text=None):
    lines = _plain_lines(text)
    sections = _sections(lines)
    header_text = "\n".join(sections["header"])
    findings = _bullets(sections["fixed"]) + _bullets(sections["not_fixed"])
    not_fixed = _bullets(sections["not_fixed"])
    errors = []

    if not re.search(r"^whiplash report:", header_text, re.M | re.I):
        errors.append("missing `Whiplash report:` header")
    verdict = re.search(r"^verdict:\s*(READY WITH NOTES|READY|BLOCKED)\s*$", header_text, re.M | re.I)
    if not verdict:
        errors.append("header missing valid Verdict (READY, READY WITH NOTES, or BLOCKED)")
    if not re.search(r"^reviewed:", header_text, re.M | re.I):
        errors.append("header missing Reviewed line")
    if not re.search(r"^tier:\s*[0-3]\b", header_text, re.M | re.I):
        errors.append("header missing Tier 0-3")
    if not re.search(r"(?:^|\|\s*)isolation:\s*\S+", header_text, re.M | re.I):
        errors.append("header missing Isolation")
    if not re.search(r"^verification:\s*\S+", header_text, re.M | re.I):
        errors.append("header missing Verification line")

    if not any(line.strip().lower().startswith("fixed in this pr") for line in lines):
        errors.append("missing `Fixed in this PR` section")
    if not any(line.strip().lower().startswith("not fixed") for line in lines):
        errors.append("missing `Not fixed (your call)` section")
    if not any(line.strip().lower().startswith("suspicious content") for line in lines):
        errors.append("missing `Suspicious content` section")
    if not any(line.strip().lower().startswith("slop") for line in lines):
        errors.append("missing `Slop / authorship signals (heuristic, private)` section")

    if len(findings) > 7:
        errors.append("more than 7 findings (%d)" % len(findings))

    for idx, finding in enumerate(findings, 1):
        label = "finding %d" % idx
        if not SEVERITY_RE.search(finding):
            errors.append("%s missing severity [BLOCKER|SHOULD-FIX|FYI]" % label)

    for idx, finding in enumerate(not_fixed, 1):
        label = "not-fixed finding %d" % idx
        first = finding.splitlines()[0]
        if not re.search(r"\bcall path:", finding, re.I):
            errors.append("%s missing `call path:`" % label)
        if not re.search(r"\bevidence:", finding, re.I) or not EVIDENCE_LINE_RE.search(finding):
            errors.append("%s missing `evidence: file:line`" % label)
        if not COST_RE.search(finding):
            errors.append("%s missing valid `cost of fix:`" % label)
        if not re.search(r"\bsmallest fix:", finding, re.I):
            errors.append("%s missing `smallest fix:`" % label)
        if not re.search(r"\brecommended:", finding, re.I):
            errors.append("%s missing `recommended:`" % label)
        if not re.search(r"\bwhy left:", finding, re.I):
            errors.append("%s missing `why left:`" % label)
        if re.search(r"\bBLOCKER\b", first, re.I) and not PROOF_RE.search(finding):
            errors.append("%s BLOCKER missing `proof: P0|P1|P2`" % label)

    if not findings:
        if not any(re.search(r"nothing passed the filter in:", line, re.I) for line in lines):
            errors.append("zero findings missing `Nothing passed the filter in:` line")
        if not any(re.search(r"checked .+no gaps found", line, re.I) for line in lines):
            errors.append("zero findings without `<lens>: checked <paths>, no gaps found` proof line")

    for line in lines:
        for rx in BANNED_REVIEW:
            m = rx.search(line)
            if m:
                errors.append("banned phrase %r in: %s" % (m.group(0), line.strip()[:120]))

    if public_text is not None:
        for line in _plain_lines(public_text):
            for rx, kind in ((PUBLIC_SECURITY_RE, "security detail"), (PUBLIC_PROCESS_RE, "review or AI mention")):
                m = rx.search(line)
                if m:
                    errors.append("public text %s %r in: %s" % (kind, m.group(0), line.strip()[:120]))

    return errors


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a Whiplash report against the output contract")
    ap.add_argument("report", nargs="?", help="report file, or '-' for stdin (default)")
    ap.add_argument("--file", dest="file_path", help="report file")
    ap.add_argument("--public", help="optional public-facing text to check for leaks")
    ap.add_argument("--json", action="store_true", help="print JSON result")
    args = ap.parse_args(argv)

    path = args.file_path or args.report
    if not path or path == "-":
        text = sys.stdin.read()
    else:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    public_text = None
    if args.public:
        with open(args.public, encoding="utf-8", errors="replace") as f:
            public_text = f.read()
    errors = check_report(text, public_text=public_text)
    if args.json:
        sys.stdout.write(json.dumps({"ok": not errors, "errors": errors}, indent=2) + "\n")
    elif errors:
        sys.stdout.write("FAILED\n")
        for err in errors:
            sys.stdout.write(" - %s\n" % err)
    else:
        sys.stdout.write("OK: report passes checks\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
