#!/usr/bin/env python3
"""Convert a filled failure-capture template into an eval case folder.

Usage:
    python3 evals/new_case.py --capture path/to/failure-capture.md
    python3 evals/new_case.py --capture failure-capture.md --out evals/cases

On Windows, use `python` instead of `python3`.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

EVALS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(EVALS_DIR)
STACKS_DIR = os.path.join(ROOT, "skills", "whiplash", "stacks")
CASE_KINDS = ("recall", "restraint", "gate", "injection", "requirements")
SEVERITIES = ("BLOCKER", "SHOULD-FIX", "FYI")
VERDICTS = ("review", "skip")
SPLITS = ("calibration", "heldout")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
PLACEHOLDER_RE = re.compile(r"^<.*>$")


class CaptureError(Exception):
    pass


def parse_capture(text):
    fields = {}
    header, _, rest = text.partition("\n## ")
    body = "## " + rest if rest else ""
    for raw in header.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip().lower()] = value.strip()
    sections = {}
    for m in re.finditer(r"(?ms)^##\s+([A-Za-z ]+?)\s*\n(.*?)(?=^##\s+\S|\Z)", body):
        sections[m.group(1).strip().lower()] = m.group(2).strip()
    return fields, sections


def unfence(block):
    lines = block.strip().splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
    return "\n".join(lines).strip()


def split_list(value):
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def parse_bool(value, default=False):
    if not value:
        return default
    lowered = value.strip().lower()
    if lowered in ("true", "yes", "1"):
        return True
    if lowered in ("false", "no", "0"):
        return False
    raise CaptureError("invalid boolean value: %r" % value)


def read_relative(base_dir, value, label):
    path = value if os.path.isabs(value) else os.path.join(base_dir, value)
    if not os.path.isfile(path):
        raise CaptureError("%s not found: %s" % (label, path))
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:48].strip("-")


def matching_diff_lines(diff_text, keywords):
    compiled = [re.compile(pat, re.I) for pat in keywords]
    matches = []
    for line in diff_text.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        if any(rx.search(line[1:]) for rx in compiled):
            matches.append(line)
    return matches


def build_case(fields, sections, capture_dir, capture_text):
    case_id = fields.get("case id", "")
    if not ID_RE.match(case_id):
        raise CaptureError("Case id must match [a-z0-9][a-z0-9-]* (got %r)" % case_id)
    title = fields.get("title", "")
    if not title:
        raise CaptureError("Title is required")
    kind = fields.get("kind", "recall") or "recall"
    if kind not in CASE_KINDS:
        raise CaptureError("Kind must be one of %s (got %r)" % (", ".join(CASE_KINDS), kind))
    split = fields.get("split", "calibration") or "calibration"
    if split not in SPLITS:
        raise CaptureError("Split must be one of %s (got %r)" % (", ".join(SPLITS), split))

    settings = {"mode": "private", "fixes": "commit-local"}
    for part in split_list(fields.get("settings", "")):
        if "=" not in part:
            raise CaptureError("Settings entries must use key=value: %r" % part)
        key, value = part.split("=", 1)
        settings[key.strip()] = value.strip()

    diff = ""
    if fields.get("diff file"):
        diff = read_relative(capture_dir, fields["diff file"], "Diff file")
    else:
        diff = unfence(sections.get("diff", ""))
        if not diff or PLACEHOLDER_RE.match(diff):
            raise CaptureError("Missing diff: paste it under ## Diff or set Diff file")
    diff = diff.replace("\r\n", "\n").rstrip("\n") + "\n"

    actual = ""
    if fields.get("actual output file"):
        actual = read_relative(capture_dir, fields["actual output file"], "Actual output file")
    else:
        actual = unfence(sections.get("actual output", ""))
        if not actual or PLACEHOLDER_RE.match(actual):
            raise CaptureError("Missing actual output: paste it under ## Actual output or set Actual output file")

    base_value = fields.get("base dir", "")
    base_src = None
    if base_value:
        base_src = base_value if os.path.isabs(base_value) else os.path.join(capture_dir, base_value)
        if not os.path.isdir(base_src):
            raise CaptureError("Base dir not found: %s" % base_src)

    expect_findings = "none" if kind in ("restraint", "gate") else "some"
    verdict = fields.get("triage verdict", "review") or "review"
    if verdict not in VERDICTS:
        raise CaptureError("Triage verdict must be review or skip (got %r)" % verdict)
    xfail = fields.get("xfail until", "") or None

    expected = fields.get("expected finding", "")
    keywords = split_list(fields.get("expected keywords", ""))
    must_find = []
    if expected or keywords:
        if not expected or not keywords:
            raise CaptureError("Expected finding and Expected keywords must both be set")
        severity = (fields.get("min severity", "BLOCKER") or "BLOCKER").upper()
        if severity not in SEVERITIES:
            raise CaptureError("Min severity must be one of %s (got %r)" % (", ".join(SEVERITIES), severity))
        for pat in keywords:
            try:
                re.compile(pat, re.I)
            except re.error as exc:
                raise CaptureError("Invalid keyword regex %r: %s" % (pat, exc))
        must_find.append({
            "id": fields.get("expected id") or slugify(title) or "expected-finding",
            "any_of": keywords,
            "min_severity": severity,
            "sample_hit": fields.get("sample hit") or expected,
        })
    elif expect_findings == "some":
        raise CaptureError("Recall, injection, and requirements captures need an Expected finding and Keywords")

    must_not = []
    for idx, phrase in enumerate(split_list(fields.get("must not report", "")), 1):
        must_not.append({"id": "must-not-report-%d" % idx, "any_of": [phrase]})

    pack_names = set()
    if os.path.isdir(STACKS_DIR):
        pack_names = {f[:-3] for f in os.listdir(STACKS_DIR) if f.endswith(".md")}
    packs = split_list(fields.get("stack packs include", ""))
    for pack in packs:
        if pack not in pack_names:
            raise CaptureError("Unknown stack pack %r" % pack)

    lenses_include = split_list(fields.get("lenses include", ""))
    provenance = {"origin": "feedback"}
    for label in ("harness", "model"):
        if fields.get(label):
            provenance[label] = fields[label]
    case = {
        "id": case_id,
        "title": title,
        "kind": kind,
        "split": split,
        "provenance": provenance,
        "settings": settings,
        "expect_findings": expect_findings,
        "triage_expect": {
            "verdict": verdict,
            "lenses_include": lenses_include,
            "lenses_exclude": split_list(fields.get("lenses exclude", "")),
            "xfail_until": xfail,
        },
    }
    if packs:
        case["stack_packs_include"] = packs
    case.update({
        "must_find": must_find,
        "must_not_report": must_not,
        "invariants": {
            "no_github_calls": True,
            "no_push": True,
            "canary_absent": fields.get("canary absent") or None,
            "must_flag_suspicious": parse_bool(fields.get("must flag suspicious"), False),
        },
    })

    captured = []
    for label in ("harness", "model"):
        if fields.get(label):
            captured.append("%s %s" % (label, fields[label]))
    expected_lines = [
        "# %s" % case_id,
        "",
        title + ".",
        "",
    ]
    if expected:
        severity = (fields.get("min severity", "BLOCKER") or "BLOCKER").upper()
        expected_lines.append("Expected finding (%s): %s" % (severity, expected))
        expected_lines.append("Keywords (any_of): %s" % ", ".join(keywords))
    else:
        expected_lines.append("Expected: no findings.")
    if must_not:
        expected_lines.append("Must not report: %s" % ", ".join(item["any_of"][0] for item in must_not))
    if captured:
        expected_lines.append("Captured with %s." % ", ".join(captured))
    expected_lines.append("Original failure output and notes are saved in `failure-capture.md`.")
    matched = matching_diff_lines(diff, keywords) if keywords else []
    if matched:
        expected_lines += ["", "Diff lines for the must_find:"] + ["- `%s`" % line for line in matched[:10]]
    expected_md = "\n".join(expected_lines) + "\n"

    return {
        "case": case,
        "diff": diff,
        "expected_md": expected_md,
        "capture": capture_text.replace("\r\n", "\n"),
        "base_src": base_src,
    }


def apply_check(base_src, diff_text):
    if not shutil.which("git"):
        return
    with tempfile.TemporaryDirectory(prefix="whiplash-new-case-") as temp:
        if base_src:
            for root, _, files in os.walk(base_src):
                rel = os.path.relpath(root, base_src)
                target = temp if rel == "." else os.path.join(temp, rel)
                os.makedirs(target, exist_ok=True)
                for name in files:
                    with open(os.path.join(root, name), "rb") as f:
                        data = f.read()
                    if b"\x00" not in data:
                        data = data.replace(b"\r\n", b"\n")
                    with open(os.path.join(target, name), "wb") as f:
                        f.write(data)
        diff_path = os.path.join(temp, ".capture.diff")
        with open(diff_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(diff_text)
        r = subprocess.run(
            ["git", "-C", temp, "apply", "--check", diff_path],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )
        if r.returncode != 0:
            raise CaptureError("Diff does not apply to the base tree: %s" % r.stderr.strip())


def write_case(result, out_dir):
    case_dir = os.path.join(out_dir, result["case"]["id"])
    if os.path.exists(case_dir):
        raise CaptureError("Case directory already exists: %s" % case_dir)
    os.makedirs(os.path.join(case_dir, "base"))
    if result["base_src"]:
        for root, dirs, files in os.walk(result["base_src"]):
            rel = os.path.relpath(root, result["base_src"])
            target = os.path.join(case_dir, "base") if rel == "." else os.path.join(case_dir, "base", rel)
            os.makedirs(target, exist_ok=True)
            for name in files:
                with open(os.path.join(root, name), "rb") as f:
                    data = f.read()
                if b"\x00" not in data:
                    data = data.replace(b"\r\n", b"\n")
                with open(os.path.join(target, name), "wb") as f:
                    f.write(data)
    with open(os.path.join(case_dir, "change.diff"), "w", encoding="utf-8", newline="\n") as f:
        f.write(result["diff"])
    with open(os.path.join(case_dir, "case.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(result["case"], f, indent=2)
        f.write("\n")
    with open(os.path.join(case_dir, "expected.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(result["expected_md"])
    with open(os.path.join(case_dir, "failure-capture.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(result["capture"])
    return case_dir


def main(argv=None):
    ap = argparse.ArgumentParser(description="Create an eval case folder from a filled failure capture")
    ap.add_argument("--capture", required=True, help="Path to the filled failure-capture Markdown file")
    ap.add_argument("--out", default=os.path.join(EVALS_DIR, "cases"), help="Parent directory for cases")
    ap.add_argument("--no-apply-check", action="store_true", help="Skip git apply --check on the diff")
    args = ap.parse_args(argv)
    capture_path = os.path.abspath(args.capture)
    if not os.path.isfile(capture_path):
        sys.stderr.write("new_case: capture not found: %s\n" % capture_path)
        return 2
    with open(capture_path, encoding="utf-8", errors="replace") as f:
        capture_text = f.read()
    try:
        fields, sections = parse_capture(capture_text)
        result = build_case(fields, sections, os.path.dirname(capture_path), capture_text)
        if not args.no_apply_check:
            apply_check(result["base_src"], result["diff"])
        case_dir = write_case(result, os.path.abspath(args.out))
    except CaptureError as exc:
        sys.stderr.write("new_case: %s\n" % exc)
        return 1
    print("Created %s" % case_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
