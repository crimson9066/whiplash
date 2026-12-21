#!/usr/bin/env python3
"""Heuristic slop and authorship signal scanner for added diff lines and prose.

Read-only, deterministic, standard library only. Signals are heuristics, not proof
of AI authorship. Report them only in the private review report, never in public
PR text, commit messages, or comments.

Usage:
    python3 slop_scan.py --diff change.diff
    python3 slop_scan.py --diff change.diff --text pr_description.md
    git diff origin/main...HEAD | python3 slop_scan.py

On Windows, use `python` instead of `python3`.
"""
import argparse
import json
import os
import re
import sys

MAX_EVIDENCE = 50
HUNK_RX = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
DOC_EXTS = {".md", ".mdx", ".rst", ".txt", ".adoc"}
EMOJI_RX = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
INLINE_CODE_RX = re.compile(r"`[^`]*`")
STRING_RX = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`')

TRIVIAL_COMMENT_RX = re.compile(
    r"^(?:sets?|set) [A-Za-z_][\w.]* (?:to|=)|"
    r"^(?:increments?|decrements?) [A-Za-z_]\w*|"
    r"^(?:loops?|iterates?) (?:through|over) |"
    r"^(?:imports?|defines?|initiali[sz]es?|creates?|declares?) (?:the )?[A-Za-z_][\w.]*|"
    r"^(?:this (?:line|function|method|class)|here we) "
    r"(?:sets?|gets?|returns?|initiali[sz]es?|creates?|defines?|declares?|loops?|iterates?|"
    r"imports?|calls?|prints?|checks?|handles?|does)\b|"
    r"^(?:returns?|gets?) (?:the )?(?:result|value|data|response|output)\.?$",
    re.I,
)
GENERIC_DOC_RX = re.compile(
    r"^(?:this (?:function|method|class|module) "
    r"(?:is responsible for|handles|performs|provides|allows|helps|ensures|is used to|is designed to)|"
    r"(?:a )?(?:helper|utility) (?:function|method) (?:for|to|that))\b",
    re.I,
)
DECORATIVE_RX = re.compile(r"^(?:[=\-*_~#./\\<>:+]\s*){3,}$")
CHANGELOG_RX = re.compile(r"^(?:added|new|updated|changed|removed|created|modified)\s*[:\-]", re.I)
UNFINISHED_RX = re.compile(r"\b(?:TODO|FIXME|XXX)\b")
STUB_RX = re.compile(
    r"\braise\s+NotImplementedError\b|\bNotImplementedError\b|\btodo!\(|\bunimplemented!\(|"
    r"\bYOUR CODE HERE\b|\blorem ipsum\b|\bplaceholder text\b|\binsert\s+.{0,30}\s+here\b",
    re.I,
)
TEST_THEATER_RX = re.compile(
    r"(?<![\w.])assert\s+(?:True|1\s*==\s*1|0\s*==\s*0|None\s+is\s+None)\b|"
    r"\.assertTrue\(\s*True\s*\)|\.assertEqual\(\s*1\s*,\s*1\s*\)|"
    r"expect\(\s*(?:true|1|0)\s*\)\.(?:toBe|toEqual|toStrictEqual|toBeTruthy)\(\s*(?:true|1|0)?\s*\)|"
    r"assert\.ok\(\s*true\s*\)|assert\.equal\(\s*true\s*,\s*true\s*\)",
    re.I,
)
EMPTY_TEST_RX = re.compile(
    r"^def\s+test_\w*\s*\([^)]*\)\s*:\s*(?:pass|\.\.\.)\s*$|"
    r"^(?:it|test)\s*\(\s*['\"][^'\"]*['\"]\s*,\s*(?:async\s*)?\(\s*\)\s*=>\s*\{\s*\}\s*\)\s*;?$",
    re.I,
)
STRONG_FILLER_RX = re.compile(
    r"\b(?:in today's fast-paced|in the ever-evolving|it'?s worth noting|it is worth noting|"
    r"needless to say|at the end of the day|when it comes to|plays? a (?:vital|crucial|key) role|"
    r"a testament to|look no further|in conclusion|to summarize|delve into|"
    r"navigate the complexities|game[- ]changer|cutting[- ]edge|state[- ]of[- ]the[- ]art|"
    r"unlock the|revolutioni[sz]e|meticulous(?:ly)?|holistic|synerg(?:y|ies|istic)|"
    r"paradigm|best[- ]in[- ]class|world[- ]class|effortless(?:ly)?)\b",
    re.I,
)
WEAK_FILLER_RX = re.compile(
    r"\b(?:seamless(?:ly)?|robust(?:ly)?|comprehensive(?:ly)?|leverage|streamline|empower|"
    r"elevate|intricate|pivotal|crucial|powerful|furthermore|moreover|utilize|"
    r"facilitate)\b",
    re.I,
)
EXPLICIT_AI_RX = re.compile(
    r"\bas an ai\b|\bi am an ai\b|\bas a (?:large )?language model\b|"
    r"\b(?:generated|written|produced|authored|created) (?:by|with) (?:an? )?"
    r"(?:ai|chatgpt|openai|copilot|claude|llm)\b|"
    r"\b(?:ai|llm|chatgpt|claude|copilot)-generated\b",
    re.I,
)
ASSISTANT_RX = re.compile(
    r"^(?:certainly|sure|of course)[!,:]|"
    r"\bi hope (?:this|that) helps\b|\bfeel free to (?:ask|reach out|let me know)\b|"
    r"\blet me know if (?:you|there)\b|\bhappy coding\b",
    re.I,
)
NOTE = (
    "Heuristic signals only; neither score proves AI authorship. "
    "Keep results in the private report and out of public PR text, commits, and comments."
)


def _comment_text(stripped):
    if stripped.startswith("<!--"):
        return re.sub(r"\s*-->\s*$", "", stripped[4:]).strip()
    for prefix in ("//", "/*", "#"):
        if stripped.startswith(prefix):
            rest = stripped[len(prefix):].strip()
            return re.sub(r"\s*(?:\*/|-->)\s*$", "", rest).strip()
    if re.match(r"^--(?:\s|$)", stripped):
        return stripped[2:].strip()
    if re.match(r"^\*(?:\s|/|$)", stripped):
        rest = stripped[1:].strip()
        return re.sub(r"\s*(?:\*/|-->)\s*$", "", rest).strip()
    return None


def _mask_strings(text):
    return STRING_RX.sub('""', text)


def _is_doc_prefix(prefix):
    return prefix == "" or re.match(r"^[rRuUbBfF]{1,2}$", prefix) is not None


def _classify_code_line(stripped, state):
    """Return (kind, text, new_state) for one added code line."""
    if state is not None:
        delim, kind = state
        pos = stripped.find(delim)
        if pos >= 0:
            return kind, stripped[:pos].strip(), None
        return kind, stripped, state
    c_text = _comment_text(stripped)
    if c_text is not None:
        return "comment", c_text, None
    i = 0
    n = len(stripped)
    while i < n:
        if stripped[i] == "#" or stripped.startswith("//", i) or stripped.startswith("/*", i):
            break
        ch = stripped[i]
        if ch in ("'", '"'):
            delim = ch * 3
            if stripped.startswith(delim, i):
                prefix = stripped[:i].strip()
                rest = stripped[i + 3:]
                close = rest.find(delim)
                if close >= 0:
                    if _is_doc_prefix(prefix):
                        return "doc", rest[:close].strip(), None
                    return "string", "", None
                if _is_doc_prefix(prefix):
                    if not rest.strip():
                        return "other", "", None
                    return "doc", rest.strip(), (delim, "doc")
                return "string", "", (delim, "string")
            j = i + 1
            while j < n:
                if stripped[j] == "\\":
                    j += 2
                    continue
                if stripped[j] == ch:
                    break
                j += 1
            i = j + 1
            continue
        i += 1
    return "code", _mask_strings(stripped), None


def parse_diff(text):
    files = []
    entries = []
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
                    entries.append((current, new_line, raw[1:]))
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
                old_rem -= 1
                new_rem -= 1
                new_line += 1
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
                if current not in files:
                    files.append(current)
            continue
        m = HUNK_RX.match(raw)
        if m and current and not skip:
            old_rem = int(m.group(1)) if m.group(1) is not None else 1
            new_line = int(m.group(2))
            new_rem = int(m.group(3)) if m.group(3) is not None else 1
            in_hunk = True
    return files, entries


class Scanner(object):
    def __init__(self):
        self.slop = []
        self.author = []
        self._seen = set()

    def add(self, bucket, file_path, line, rule, weight, excerpt):
        key = (bucket, file_path, line, rule)
        if key in self._seen:
            return
        self._seen.add(key)
        text = excerpt.strip()
        if len(text) > 120:
            text = text[:117] + "..."
        target = self.slop if bucket == "slop" else self.author
        target.append({
            "file": file_path,
            "line": line,
            "rule": rule,
            "weight": weight,
            "excerpt": text,
        })

    def add_both(self, file_path, line, slop_rule, author_rule, weight, excerpt):
        self.add("slop", file_path, line, slop_rule, weight, excerpt)
        self.add("author", file_path, line, author_rule, weight, excerpt)

    def scan_prose(self, file_path, line, text):
        clean = INLINE_CODE_RX.sub(" ", text)
        explicit = EXPLICIT_AI_RX.search(clean)
        if explicit:
            self.add("author", file_path, line, "explicit_ai_reference", 3, text)
        if ASSISTANT_RX.search(clean):
            self.add("author", file_path, line, "assistant_phrasing", 1, text)
        if STRONG_FILLER_RX.search(clean) or len(WEAK_FILLER_RX.findall(clean)) >= 2:
            self.add_both(file_path, line, "filler_prose", "llm_prose_tics", 1, text)
        if EMOJI_RX.search(clean):
            self.add_both(file_path, line, "emoji_decoration", "emoji_in_prose", 1, text)
        if STUB_RX.search(clean) and re.search(r"(?:YOUR CODE HERE|lorem ipsum|placeholder text|insert\s+.{0,30}\s+here)", clean, re.I):
            self.add("slop", file_path, line, "placeholder_stub", 2, text)
            self.add("author", file_path, line, "boilerplate_placeholder", 1, text)

    def scan_comment(self, file_path, line, text):
        if not text:
            return
        self.scan_prose(file_path, line, text)
        if TRIVIAL_COMMENT_RX.search(text):
            self.add("slop", file_path, line, "redundant_comment", 1, text)
        if GENERIC_DOC_RX.search(text):
            self.add("slop", file_path, line, "generic_docstring", 1, text)
            self.add("author", file_path, line, "generic_comment_style", 1, text)
        if DECORATIVE_RX.match(text):
            self.add("slop", file_path, line, "decorative_comment", 1, text)
        if CHANGELOG_RX.search(text):
            self.add("slop", file_path, line, "changelog_comment", 1, text)
        if UNFINISHED_RX.search(text):
            self.add("slop", file_path, line, "unfinished_marker", 1, text)


def _is_doc_path(path):
    return os.path.splitext(path.lower())[1] in DOC_EXTS


def scan_diff(diff_text, text_blocks=None):
    files, entries = parse_diff(diff_text)
    scanner = Scanner()
    counts = {}

    # Group added entries by file while preserving order for string-state tracking.
    by_file = {}
    file_order = []
    for path, line, text in entries:
        if path not in by_file:
            by_file[path] = []
            file_order.append(path)
        by_file[path].append((line, text))

    for path in file_order:
        is_doc = _is_doc_path(path)
        counts[path] = {"comments": 0, "code": 0, "first_comment": None}
        state = None
        file_entries = by_file[path]
        for idx, (line, raw) in enumerate(file_entries):
            stripped = raw.strip()
            if not stripped:
                continue
            if is_doc:
                scanner.scan_prose(path, line, stripped)
                continue
            kind, c_text, state = _classify_code_line(stripped, state)
            if kind in ("comment", "doc"):
                counts[path]["comments"] += 1
                if counts[path]["first_comment"] is None:
                    counts[path]["first_comment"] = line
                scanner.scan_comment(path, line, c_text)
                continue
            counts[path]["code"] += 1
            if kind in ("string", "other"):
                continue
            if UNFINISHED_RX.search(c_text):
                scanner.add("slop", path, line, "unfinished_marker", 1, stripped)
            if STUB_RX.search(c_text):
                scanner.add("slop", path, line, "placeholder_stub", 2, stripped)
            if TEST_THEATER_RX.search(c_text):
                scanner.add("slop", path, line, "test_theater", 2, stripped)
            if EMPTY_TEST_RX.search(c_text):
                scanner.add("slop", path, line, "empty_test", 2, stripped)
            if re.match(r"^def\s+test_\w*\s*\([^)]*\)\s*(?:->[^:]+)?:\s*$", stripped):
                if idx + 1 < len(file_entries):
                    next_line, next_raw = file_entries[idx + 1]
                    if next_line == line + 1 and next_raw.strip() in ("pass", "..."):
                        scanner.add("slop", path, line, "empty_test", 2,
                                    stripped + " " + next_raw.strip())

    for path in file_order:
        c = counts[path]
        if c["code"] >= 4 and c["comments"] >= 5 and c["comments"] >= c["code"]:
            excerpt = "%d comment lines vs %d added code lines" % (c["comments"], c["code"])
            line = c["first_comment"] or 1
            scanner.add_both(path, line, "comment_heavy", "over_commented", 1, excerpt)

    if text_blocks:
        for label, content in text_blocks:
            for idx, raw in enumerate(content.splitlines(), 1):
                stripped = raw.strip()
                if stripped:
                    scanner.scan_prose(label, idx, stripped)

    return {
        "files_scanned": len(files),
        "added_lines_scanned": len(entries),
        "slop_signal": _block(scanner.slop),
        "authorship_signal": _block(scanner.author),
        "note": NOTE,
    }


def _block(signals):
    ordered = sorted(signals, key=lambda s: (s["file"], s["line"], s["rule"]))
    score = sum(s["weight"] for s in ordered)
    if score == 0:
        level = "none"
    elif score <= 2:
        level = "low"
    elif score <= 5:
        level = "medium"
    else:
        level = "high"
    return {
        "level": level,
        "score": score,
        "total_signals": len(ordered),
        "truncated": len(ordered) > MAX_EVIDENCE,
        "signals": ordered[:MAX_EVIDENCE],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Heuristic slop and authorship signal scanner")
    ap.add_argument("--diff", default="-", help="Unified diff file, or '-' for stdin (default)")
    ap.add_argument("--text", action="append", default=[], help="Prose file to scan (PR description, commit message); repeatable")
    args = ap.parse_args(argv)

    try:
        if args.diff == "-":
            diff_text = sys.stdin.read()
        else:
            with open(args.diff, encoding="utf-8", errors="replace") as f:
                diff_text = f.read()
    except OSError as exc:
        sys.stderr.write("slop_scan: cannot read diff: %s\n" % exc)
        return 2

    text_blocks = []
    for path in args.text:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text_blocks.append((path.replace("\\", "/"), f.read()))
        except OSError as exc:
            sys.stderr.write("slop_scan: cannot read text file: %s\n" % exc)
            return 2

    result = scan_diff(diff_text, text_blocks)
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
