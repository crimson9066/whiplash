#!/usr/bin/env python3
"""Check a Whiplash private report against the output contract.

Usage:
    python3 check_report.py report.md
    python3 check_report.py --file report.md --public public-note.txt
    python3 check_report.py report.md --root . --diff change.diff
    cat report.md | python3 check_report.py --json

On Windows, use `python` instead of `python3`.

With --root and/or --diff, evidence citations (file:line and quote) are checked
against the working tree and the diff post-image, and Fixed-in-this-PR paths
must appear in the diff.
"""
import argparse
import json
import os
import re
import sys

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
BULLET_RE = re.compile(r"^(?:[-*]|\d+[.)])\s+(.*)$")
SEVERITY_RE = re.compile(r"\[[^\]]*\b(BLOCKER|SHOULD[- ]FIX|FYI)\b", re.I)
PROOF_RE = re.compile(r"\bproof:\s*P[012]\b", re.I)
EVIDENCE_LINE_RE = re.compile(r"\b[A-Za-z0-9_.\-/\\]+:\d+\b")
COST_RE = re.compile(r"\bcost(?: of fix)?:\s*(inline|api-change|migration|out-of-scope)\b", re.I)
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
    r"^(?:call path|scenario|evidence|cost(?: of fix)?|smallest fix|recommended|why left|severity|confidence|proof)\s*:",
    re.I,
)
PUBLIC_SECURITY_RE = re.compile(r"\b(vulnerability|exploit|attacker|bypass|leak|injection|idor|cve)\b", re.I)
PUBLIC_PROCESS_RE = re.compile(
    r"\b(whiplash|lenses?|personas?|review\s+process|multi-perspective|self-review|ai|llm|agent|"
    r"slop|authorship|ai-generated|ai-written|machine-generated)\b|co-authored-by\s*:",
    re.I,
)
CITATION_RE = re.compile(
    r"(?P<path>[A-Za-z0-9_.][A-Za-z0-9_./\\-]*):(?P<start>\d+)(?:-(?P<end>\d+))?"
)
DIFF_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
FIXED_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+"
    r"|(?<![A-Za-z0-9_])[A-Za-z0-9_-]+\.(?:py|pyi|js|jsx|ts|tsx|mjs|cjs|go|rs|java|kt|kts|rb|php|"
    r"cs|fs|vb|c|h|cc|cpp|hpp|swift|dart|scala|sql|sh|bash|ps1|md|mdx|rst|txt|json|jsonc|"
    r"yaml|yml|toml|ini|cfg|env|tf|tfvars|hcl|xml|html|css|scss|vue|svelte|lock)\b",
    re.I,
)


def extract_report(text):
    """Return the contents of a fenced block that holds the whole report, else text."""
    lines = text.splitlines()
    block = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for raw in lines:
        m = FENCE_RE.match(raw)
        if m:
            marker = m.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                block = []
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and raw.strip() == marker:
                candidate = "\n".join(block)
                if re.search(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*|__)?whiplash report\s*:", candidate):
                    return candidate
                in_fence = False
                block = []
                continue
        if in_fence:
            block.append(raw)
    return text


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


def _heading_text(raw):
    text = raw.strip()
    text = re.sub(r"^#{1,6}\s*", "", text)
    bold = re.match(r"^(\*\*|__)(.+?)\1", text)
    if bold:
        text = bold.group(2) + text[bold.end():]
    return text.rstrip(":").strip().lower()


def _sections(lines):
    sections = {"header": [], "fixed": [], "not_fixed": [], "suspicious": [], "slop": [], "other": []}
    current = "header"
    for raw in lines:
        if raw and not raw[0].isspace() and not BULLET_RE.match(raw):
            heading = _heading_text(raw)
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


def _parse_diff(text):
    """Return (changed_paths, post_lines) for a unified diff.

    post_lines maps a post-image path to {line_number: text} for added and
    context lines, so evidence can be checked against a peer PR diff without
    checking out that PR.
    """
    paths = []
    post = {}
    current = None
    new_line = 0
    old_rem = 0
    new_rem = 0
    in_hunk = False
    skip = False
    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            current = None
            in_hunk = False
            skip = False
            continue
        if in_hunk:
            if not raw or raw.startswith("\\"):
                continue
            if raw.startswith("+"):
                if new_rem > 0:
                    post.setdefault(current, {})[new_line] = raw[1:]
                    new_line += 1
                    new_rem -= 1
                if old_rem <= 0 and new_rem <= 0:
                    in_hunk = False
                continue
            if raw.startswith("-"):
                old_rem -= 1
                if old_rem <= 0 and new_rem <= 0:
                    in_hunk = False
                continue
            if raw.startswith(" "):
                if new_rem > 0:
                    post.setdefault(current, {})[new_line] = raw[1:]
                    new_line += 1
                    new_rem -= 1
                old_rem -= 1
                if old_rem <= 0 and new_rem <= 0:
                    in_hunk = False
                continue
            in_hunk = False
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            if path.startswith('"') and path.endswith('"'):
                path = path[1:-1]
            if path == "/dev/null":
                current = None
                skip = True
            else:
                if path.startswith("b/"):
                    path = path[2:]
                current = path.replace("\\", "/")
                skip = False
                if current not in paths:
                    paths.append(current)
            continue
        m = DIFF_HUNK_RE.match(raw)
        if m and current and not skip:
            old_rem = int(m.group(2)) if m.group(2) is not None else 1
            new_line = int(m.group(3))
            new_rem = int(m.group(4)) if m.group(4) is not None else 1
            in_hunk = True
    return paths, post


def _normalize(text):
    return re.sub(r"\s+", " ", text).strip()


def _strip_quote_wrappers(text):
    q = text.strip()
    for wrapper in ("`", '"', "'"):
        if q.startswith(wrapper):
            end = q.rfind(wrapper)
            if end > 0:
                return q[1:end].strip()
    return q


def _contains_segments(text, segments):
    pos = 0
    for seg in segments:
        idx = text.find(seg, pos)
        if idx < 0:
            return False
        pos = idx + len(seg)
    return True


def _check_citation(label, raw, root, post_lines):
    errors = []
    m = CITATION_RE.search(raw)
    if not m:
        return ["%s evidence has no file:line citation: %s" % (label, raw.strip()[:100])]
    path = m.group("path").replace("\\", "/")
    if path.startswith("./"):
        path = path[2:]
    if path.startswith("/") or re.match(r"^[A-Za-z]:", path) or ".." in path.split("/"):
        return ["%s evidence path must be repo-relative: %s" % (label, path)]
    start = int(m.group("start"))
    end = int(m.group("end") or start)
    if end < start:
        return ["%s evidence line range is reversed: %s:%d-%d" % (label, path, start, end)]
    rest = re.sub(r"^[\s:\-]+", "", raw[m.end():])
    quote = _strip_quote_wrappers(rest)
    if not quote:
        return ["%s evidence %s:%d has no quoted text" % (label, path, start)]
    segments = [_normalize(seg) for seg in re.split(r"\.\.\.|…", quote)]
    segments = [seg for seg in segments if seg]
    sources = []
    if root:
        full = os.path.join(root, *path.split("/"))
        if os.path.isfile(full):
            try:
                with open(full, encoding="utf-8", errors="replace") as f:
                    sources.append(("working tree", f.read().splitlines()))
            except OSError:
                pass
    diff_lines = post_lines.get(path)
    if diff_lines:
        sources.append(("diff", diff_lines))
    if not sources:
        return ["%s evidence cites missing file: %s" % (label, path)]
    located = False
    out_of_range = False
    for kind, src in sources:
        if isinstance(src, list):
            if end > len(src) or start < 1:
                out_of_range = True
                continue
            range_text = " ".join(src[start - 1:end])
        else:
            if start not in src or start < 1:
                out_of_range = True
                continue
            picked = [src[n] for n in range(start, end + 1) if n in src]
            range_text = " ".join(picked)
        if _contains_segments(_normalize(range_text), segments):
            located = True
            break
    if not located:
        if out_of_range:
            errors.append("%s evidence line range out of bounds: %s:%d-%d" % (label, path, start, end))
        else:
            errors.append(
                "%s evidence %s:%d-%d quote does not match cited lines: %s"
                % (label, path, start, end, quote[:80])
            )
    return errors


def _verify_evidence(text, root=None, diff_text=None):
    lines = _plain_lines(text)
    sections = _sections(lines)
    errors = []
    post_lines = {}
    changed = []
    if diff_text is not None:
        changed, post_lines = _parse_diff(diff_text)
    for idx, finding in enumerate(_bullets(sections["not_fixed"]), 1):
        for raw in re.findall(r"(?im)^\s*evidence\s*:\s*(.+)$", finding):
            errors.extend(_check_citation("not-fixed finding %d" % idx, raw, root, post_lines))
    for idx, item in enumerate(_bullets(sections["suspicious"]), 1):
        errors.extend(_check_citation("suspicious content %d" % idx, item, root, post_lines))
    fixed = _bullets(sections["fixed"])
    if diff_text is not None and fixed:
        changed_set = set(changed)
        if not changed_set:
            errors.append("report lists fixes in Fixed in this PR but the diff has no changed files")
        for idx, finding in enumerate(fixed, 1):
            tokens = sorted(set(m.group(0) for m in FIXED_PATH_RE.finditer(finding)))
            for token in tokens:
                norm = token.replace("\\", "/")
                if norm.startswith("./"):
                    norm = norm[2:]
                if norm in changed_set:
                    continue
                errors.append(
                    "Fixed in this PR item %d mentions %s which is not changed in the diff"
                    % (idx, norm)
                )
    return errors


def check_report(text, public_text=None, root=None, diff_text=None, peer=False):
    text = extract_report(text)
    lines = _plain_lines(text)
    sections = _sections(lines)
    header_text = "\n".join(sections["header"])
    fixed_items = _bullets(sections["fixed"])
    findings = fixed_items + _bullets(sections["not_fixed"])
    not_fixed = _bullets(sections["not_fixed"])
    errors = []

    if peer and fixed_items:
        errors.append("peer review is read-only: Fixed in this PR must stay empty (None)")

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

    headings = {
        _heading_text(line) for line in lines
        if line and not line[0].isspace() and not BULLET_RE.match(line)
    }
    if not any(h.startswith("fixed in this pr") for h in headings):
        errors.append("missing `Fixed in this PR` section")
    if not any(h.startswith("not fixed") for h in headings):
        errors.append("missing `Not fixed (your call)` section")
    if not any(h.startswith("suspicious content") for h in headings):
        errors.append("missing `Suspicious content` section")
    if not any(h.startswith("slop") for h in headings):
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

    if root is not None or diff_text is not None:
        errors.extend(_verify_evidence(text, root=root, diff_text=diff_text))

    return errors


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a Whiplash report against the output contract")
    ap.add_argument("report", nargs="?", help="report file, or '-' for stdin (default)")
    ap.add_argument("--file", dest="file_path", help="report file")
    ap.add_argument("--public", help="optional public-facing text to check for leaks")
    ap.add_argument("--root", help="repository root used to verify evidence citations")
    ap.add_argument("--diff", dest="diff_path", help="unified diff of the reviewed change")
    ap.add_argument("--peer", action="store_true", help="peer review mode: reject fixed claims")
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
    root = os.path.abspath(args.root) if args.root else None
    diff_text = None
    if args.diff_path:
        with open(args.diff_path, encoding="utf-8", errors="replace") as f:
            diff_text = f.read()
    errors = check_report(text, public_text=public_text, root=root, diff_text=diff_text, peer=args.peer)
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
