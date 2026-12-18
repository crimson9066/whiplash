#!/usr/bin/env python3
"""Validate every skill in skills/: frontmatter, naming, size, references and lens structure."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LENS_HEADINGS = ["## Perspective", "## Core question", "## Look for", "## Evidence to gather",
                 "## Do not report", "## Severity calibration"]
errors = []


def err(msg):
    errors.append(msg)


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    fm = {}
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if km:
            fm[km.group(1)] = km.group(2).strip()
    return fm


def check_skill(skill_dir):
    name = os.path.basename(skill_dir)
    path = os.path.join(skill_dir, "SKILL.md")
    if not os.path.isfile(path):
        return err("%s: missing SKILL.md" % name)
    text = open(path, encoding="utf-8").read()
    fm = frontmatter(text)
    if fm is None:
        return err("%s: SKILL.md has no frontmatter" % name)
    if fm.get("name") != name:
        err("%s: frontmatter name %r must equal the folder name" % (name, fm.get("name")))
    if not NAME_RE.match(fm.get("name", "")) or not 1 <= len(fm.get("name", "")) <= 64:
        err("%s: invalid name" % name)
    desc = fm.get("description", "")
    if not 1 <= len(desc) <= 1024:
        err("%s: description must be 1-1024 chars (is %d)" % (name, len(desc)))
    if len(text.splitlines()) > 500:
        err("%s: SKILL.md over 500 lines" % name)
    # every file path mentioned in backticks must exist
    for ref in set(re.findall(r"`((?:lenses|references|scripts|assets)/[^`<>\s]+)`", text)):
        if "<" in ref or "*" in ref:
            continue
        if not os.path.exists(os.path.join(skill_dir, ref)):
            err("%s: SKILL.md references missing file %s" % (name, ref))
    # lens table rows must point at real files, and every lens file must be in the table
    lens_dir = os.path.join(skill_dir, "lenses")
    if os.path.isdir(lens_dir):
        listed = set(re.findall(r"`lenses/([a-z0-9-]+)\.md`", text))
        for f in sorted(os.listdir(lens_dir)):
            if not f.endswith(".md"):
                continue
            stem = f[:-3]
            content = open(os.path.join(lens_dir, f), encoding="utf-8").read()
            for h in LENS_HEADINGS:
                if h not in content:
                    err("lens %s missing heading %r" % (f, h))
            if stem != "_TEMPLATE" and stem not in listed:
                err("lens %s is not listed in the SKILL.md table" % f)
    return None


def main():
    skills = os.path.join(ROOT, "skills")
    dirs = [os.path.join(skills, d) for d in sorted(os.listdir(skills)) if os.path.isdir(os.path.join(skills, d))]
    if not dirs:
        err("no skills found under skills/")
    for d in dirs:
        check_skill(d)
    if errors:
        print("FAILED")
        for e in errors:
            print(" -", e)
        return 1
    print("OK: %d skill(s) valid" % len(dirs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
