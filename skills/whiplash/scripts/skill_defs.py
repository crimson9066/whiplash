#!/usr/bin/env python3
"""Parse declarative lens and stack-pack frontmatter shared by runtime and generators.

Standard library only. Definitions live in the Markdown files themselves:
`lenses/<name>.md` (name, order, plus the Core question section) and
`stacks/<name>.md` (name, load_when, requires_stacks).
"""
import json
import os
import re

DEFAULT_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LENS_KEYS = {"name", "order"}
STACK_KEYS = {"name", "load_when", "requires_stacks"}


class DefinitionError(ValueError):
    pass


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def _unquote(raw):
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return json.loads(value)
        except ValueError as exc:
            raise DefinitionError("invalid quoted value %r: %s" % (value, exc))
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1]
    return value


def _parse_list(raw):
    value = raw.strip()
    if not value:
        return []
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1].strip()
        if not value:
            return []
        return [_unquote(part.strip()) for part in value.split(",") if part.strip()]
    return [_unquote(value)]


def split_frontmatter(text):
    normalized = text.replace("\r\n", "\n")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", normalized, re.S)
    if not match:
        raise DefinitionError("missing frontmatter")
    meta = {}
    for lineno, line in enumerate(match.group(1).splitlines(), start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key_match = re.match(r"^([A-Za-z_][\w-]*):(?:\s*(.*))?$", line)
        if not key_match:
            raise DefinitionError("invalid frontmatter line %d: %r" % (lineno, line))
        key = key_match.group(1)
        if key in meta:
            raise DefinitionError("duplicate frontmatter key %r" % key)
        meta[key] = (key_match.group(2) or "").strip()
    return meta, match.group(2)


def _check_keys(meta, allowed, label):
    unknown = sorted(set(meta) - allowed)
    if unknown:
        raise DefinitionError("%s: unknown frontmatter key(s): %s" % (label, ", ".join(unknown)))


def extract_section(text, heading):
    match = re.search(
        r"(?ms)^" + re.escape(heading) + r"\s*\n(.*?)(?=^#{1,2}\s|\Z)",
        text.replace("\r\n", "\n"),
    )
    if not match:
        return ""
    return " ".join(line.strip() for line in match.group(1).strip().splitlines() if line.strip())


def parse_lens_file(path):
    stem = os.path.basename(path)[:-3]
    meta, body = split_frontmatter(read_text(path))
    _check_keys(meta, LENS_KEYS, "lens %s" % stem)
    for key in ("name", "order"):
        if key not in meta:
            raise DefinitionError("lens %s: missing frontmatter %r" % (stem, key))
    name = _unquote(meta["name"])
    if name != stem:
        raise DefinitionError("lens %s: frontmatter name %r must equal filename" % (stem, name))
    try:
        order = int(_unquote(meta["order"]))
    except ValueError:
        raise DefinitionError("lens %s: order must be an integer" % stem)
    if order < 1:
        raise DefinitionError("lens %s: order must be positive" % stem)
    question = extract_section(body, "## Core question")
    if not question:
        raise DefinitionError("lens %s: missing Core question text" % stem)
    return {
        "name": name,
        "order": order,
        "question": question,
        "file": "lenses/%s.md" % name,
    }


def parse_stack_file(path):
    stem = os.path.basename(path)[:-3]
    meta, _ = split_frontmatter(read_text(path))
    _check_keys(meta, STACK_KEYS, "stack pack %s" % stem)
    for key in ("name", "load_when"):
        if key not in meta:
            raise DefinitionError("stack pack %s: missing frontmatter %r" % (stem, key))
    name = _unquote(meta["name"])
    if name != stem:
        raise DefinitionError("stack pack %s: frontmatter name %r must equal filename" % (stem, name))
    load_when = _unquote(meta["load_when"])
    if not load_when:
        raise DefinitionError("stack pack %s: load_when must not be empty" % stem)
    requires = _parse_list(meta.get("requires_stacks", ""))
    return {
        "name": name,
        "load_when": load_when,
        "requires_stacks": requires,
        "file": "stacks/%s.md" % name,
    }


def load_lenses(skill_dir=DEFAULT_SKILL_DIR):
    lens_dir = os.path.join(skill_dir, "lenses")
    if not os.path.isdir(lens_dir):
        raise DefinitionError("missing lenses directory: %s" % lens_dir)
    lenses = []
    for filename in sorted(os.listdir(lens_dir)):
        if not filename.endswith(".md") or filename == "_TEMPLATE.md":
            continue
        lenses.append(parse_lens_file(os.path.join(lens_dir, filename)))
    if not lenses:
        raise DefinitionError("no lens definitions found in %s" % lens_dir)
    seen = {}
    for lens in lenses:
        if lens["order"] in seen:
            raise DefinitionError(
                "lenses %s and %s share order %d" % (seen[lens["order"]], lens["name"], lens["order"])
            )
        seen[lens["order"]] = lens["name"]
    return sorted(lenses, key=lambda lens: lens["order"])


def load_stacks(skill_dir=DEFAULT_SKILL_DIR):
    stacks_dir = os.path.join(skill_dir, "stacks")
    if not os.path.isdir(stacks_dir):
        raise DefinitionError("missing stacks directory: %s" % stacks_dir)
    stacks = []
    for filename in sorted(os.listdir(stacks_dir)):
        if not filename.endswith(".md"):
            continue
        stacks.append(parse_stack_file(os.path.join(stacks_dir, filename)))
    return sorted(stacks, key=lambda stack: stack["name"])
