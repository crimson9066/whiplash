#!/usr/bin/env python3
"""Whiplash triage v2: decide whether a change deserves review and which lenses to run.

Reads a unified diff (from git, a file, or stdin) and prints JSON including a
compact hunk-level `risk_map` and a `review_budget` hint. Standard library only,
deterministic, and cheap.

Usage:
    python3 triage.py                      # diff against the repo's default branch
    python3 triage.py --base origin/dev    # explicit base
    python3 triage.py --diff change.diff   # read a diff file ("-" for stdin)
    python3 triage.py --max-lenses 6
    python3 triage.py --no-ticket          # omit conditional requirements lens

On Windows, use `python` instead of `python3`.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skill_defs  # noqa: E402

LENS_DEFS = skill_defs.load_lenses()
LENS_ORDER = [lens["name"] for lens in LENS_DEFS]
LENS_FILES = {lens["name"]: lens["file"] for lens in LENS_DEFS}
DEFAULT_MAX_LENSES = 6
MIN_SCORE = 2  # a lens needs this much evidence to be picked on signals alone
MAX_RISK_MAP = 60
MAX_RISK_PER_LENS = 10  # keep early lenses from starving later ones
LIGHT_RISK_LENSES = {"tests", "maintainability", "architecture"}
HIGH_RISK_REMOVED_LENSES = {"security", "data", "release", "reliability", "concurrency"}

DOC_EXT = {".md", ".rst", ".txt", ".adoc", ".png", ".jpg", ".jpeg", ".gif", ".ico"}
DOC_NAMES = {"license", "licence", "changelog", "notice", "authors", "codeowners"}
CODE_EXT = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".kts",
    ".scala", ".rb", ".php", ".cs", ".c", ".h", ".cc", ".cpp", ".hpp", ".swift", ".m", ".mm",
    ".sql", ".sh", ".bash", ".ex", ".exs", ".erl", ".clj", ".dart", ".lua", ".vue", ".svelte",
}
CONFIG_EXT = {".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".conf", ".env", ".nix"}
DEP_FILES = {
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "pipfile", "pipfile.lock",
    "poetry.lock", "pyproject.toml", "go.mod", "go.sum", "cargo.toml", "cargo.lock", "gemfile",
    "gemfile.lock", "pom.xml", "composer.json", "composer.lock", "uv.lock",
}
AGENT_NAMES = {
    "agents.md", "claude.md", "skill.md", "gemini.md", "cursor.md",
    ".cursorrules", "copilot-instructions.md",
}

RE_TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|specs?|e2e)(/|$)|(^|/)test_[^/]*$|[._-](test|spec)\.[a-z0-9]+$", re.I)
RE_MIGRATION = re.compile(r"migrat|alembic|flyway|liquibase|db/changelog|(^|/)schema\.sql$|\.sql$|prisma/", re.I)
RE_API_SCHEMA = re.compile(
    r"openapi|swagger|asyncapi|\.proto$|\.graphql$|\.gql$|\.avsc$|\.thrift$|\.capnp$|(^|/)schema\.json$|"
    r"(^|/)(zod|pydantic|joi|trpc)(/|$)",
    re.I,
)
RE_DEPLOY = re.compile(
    r"(^|/)dockerfile|docker-compose|\.tf$|\.tfvars$|(^|/)(helm|charts?|k8s|kubernetes|deploy|infra|terraform|"
    r"pulumi|cdk|bicep|ansible)/|\.github/workflows/|\.gitlab-ci|jenkinsfile|(^|/)\.env|values[^/]*\.ya?ml$|"
    r"(^|/)procfile$|serverless\.ya?ml$|(^|/)nginx\.conf$|(^|/)caddyfile$|(^|/)fly\.toml$|(^|/)railway\.toml$|"
    r"(^|/)vercel\.json$|(^|/)netlify\.toml$|(^|/)render\.yaml$|(^|/)wrangler\.toml$|(^|/)makefile$|"
    r"(^|/)flake\.nix$|\.nix$|\.bicep$",
    re.I,
)
# Match path words, not substrings: `tokens.go` and `author.py` are not auth files.
RE_SEC_PATH = re.compile(
    r"(?:^|[/_.-])(?:auth(?:entication|orization|n|z)?|login|signin|sessions?|token|"
    r"pass(?:word|wd)s?|permissions?|acl|rbac|oauth2?|jwt|crypto(?:graphy)?|secrets?|csrf|cors)"
    r"(?=[/_.-]|$)",
    re.I,
)
RE_PAYLOAD_PATH = re.compile(r"serializ|(^|/)dto|schemas?/|payload|response|events?/|messages?/|exports?/", re.I)
RE_CROSS_PKG = re.compile(r"^(packages|apps)/[^/]+/", re.I)
RE_WORKFLOW = re.compile(r"^\.github/workflows/.*\.ya?ml$", re.I)
RE_DOCKER_OR_SHELL = re.compile(r"(^|/)dockerfile$|\.dockerfile$|(^|/)makefile$|\.(sh|bash)$", re.I)
RE_PROMPT_FILE = re.compile(r"(^|/)prompts?(/|$)|prompt[^/]*\.(md|txt)$", re.I)
RE_ENV_EXAMPLE = re.compile(r"\.env\.(example|sample|template|dist)$", re.I)
RE_HUNK = re.compile(r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@(?:\s*(.*))?$")
RE_DICT_KEY = re.compile(r"""["']([A-Za-z_][A-Za-z0-9_]{1,})["']\s*:""")

I = re.I
P = {
    "creds": re.compile(
        r"\b(password|passwd|secret|api[_-]?key|private[_-]?key|access[_-]?token|bearer|authorization)\b|"
        r"\b(sk_live_|pk_live_|ghp_[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{8,})",
        I,
    ),
    "placeholder_secret": re.compile(
        r"""[:=]\s*["']?(replace[-_]?me|change[-_]?me|your[-_]|example|dummy|placeholder|<[^>]+>|\$\{\{)""",
        I,
    ),
    "crypto": re.compile(r"\b(jwt|oauth|csrf|cors|bcrypt|hmac|sha1|md5)\b", I),
    "sink": re.compile(
        r"\b(eval|exec)\(|os\.system|subprocess\.|child_process|shell\s*=\s*True|pickle\.loads|yaml\.load\(|"
        r"innerHTML|dangerouslySetInnerHTML|verify\s*=\s*False|rejectUnauthorized\s*:\s*false"
    ),
    "sqlcat": re.compile(
        r"\b(SELECT|INSERT INTO|UPDATE|DELETE FROM)\b.*(\+\s*\w|\$\{|%\s*\(|\.format\()|"
        r"f[\"'][^\"']*\b(SELECT|INSERT INTO|UPDATE|DELETE FROM)\b",
        I,
    ),
    "route": re.compile(
        r"@(app|router|bp|blueprint)\.(route|get|post|put|patch|delete)|@(Get|Post|Put|Patch|Delete|RequestMapping)\(|"
        r"\b(app|router)\.(get|post|put|patch|delete)\(|@api_view|\bpath\(\s*[\"']"
    ),
    "auth_guard": re.compile(
        r"@\s*(?:admin_required|login_required|permission_required|requires?_auth|roles?_required|auth_required|authorize)\b|"
        r"\b(?:require_admin|check_permission|verify_token|ensure_auth)\s*\(|"
        r"\bpermission_classes\s*=|\b(?:AllowAny|IsAdminUser|IsAuthenticated)\b",
        I,
    ),
    "rate_limit": re.compile(
        r"@\s*limiter\.limit\b|\b(rate[_-]?limit|ratelimit|throttle)\b",
        I,
    ),
    "ttl": re.compile(
        r"\b[A-Z0-9_]*(?:TOKEN|RESET|SESSION|AUTH|OTP|INVITE)[A-Z0-9_]*(?:TTL|EXPIR[EY]|TIMEOUT|MAX_AGE)\b",
        I,
    ),
    "workflow_inj": re.compile(
        r"\bpull_request_target\b|\$\{\{\s*github\.event\.[^}]*\}\}",
        I,
    ),
    "infra_exposure": re.compile(
        r"\bprivileged\s*:\s*true\b|\b(?:hostNetwork|hostPID|hostIPC)\s*:\s*true\b|"
        r"\bhostPath\s*:|\b0\.0\.0\.0/0\b",
        I,
    ),
    "remote_exec": re.compile(
        r"\b(curl|wget)\b[^|\n]*\|\s*(sh|bash|zsh)\b",
        I,
    ),
    "ddl": re.compile(r"\b(ALTER\s+TABLE|CREATE\s+(UNIQUE\s+)?INDEX|DROP\s+(TABLE|COLUMN|INDEX)|ADD\s+COLUMN|BACKFILL)\b", I),
    "orm": re.compile(r"\.(filter|objects|findMany|findAll|findOne|where|select_related|prefetch_related|query|execute|raw)\("),
    "txn": re.compile(r"\b(transaction|commit|rollback|begin)\b", I),
    "env": re.compile(r"os\.environ|process\.env|getenv|\bENV\[|System\.getenv"),
    "flag": re.compile(r"feature[_-]?flag|flipper|launchdarkly|unleash|is_enabled\(|\bflags?\.", I),
    "http": re.compile(
        r"\b(requests|httpx|aiohttp|urllib3?|axios|got|superagent)\.\w+\(|\bfetch\(|http\.(Get|Post|NewRequest)|"
        r"HttpClient|RestTemplate|WebClient|urlopen\("
    ),
    "queue": re.compile(
        r"\b(kafka|rabbit\w*|amqp|sqs|sns|pubsub|celery|sidekiq|bullmq?|nats)\b|redis\.(publish|lpush|rpush|xadd)|\.delay\(|apply_async",
        I,
    ),
    "retry": re.compile(r"\b(retry|retries|retry_with_backoff|backoff|timeout|circuit)\b", I),
    "cron": re.compile(r"\b(cron|schedule[dr]?|setInterval|periodic)\b|@Scheduled", I),
    "swallow": re.compile(r"except\s*:|except\s+Exception\b|catch\s*(\(\s*\w*\s*\))?\s*\{\s*\}|rescue\s*=>\s*\w*\s*$|_\s*=\s*err\b"),
    "unbounded": re.compile(r"\.all\(\)|findAll\(|readFile\(|\.read\(\)|SELECT\s+\*", I),
    "concur": re.compile(
        r"\b(goroutine|threading|Thread|ThreadPool|concurrent|Lock|Mutex|synchronized|Atomic)\b|"
        r"go\s+func|\bsync\.|Promise\.all|self\._?lock\b",
    ),
    "async": re.compile(r"\b(async|await|asyncio)\b"),
    "events": re.compile(r"idempot|webhook|consumer|on_message|subscribe|handle_event", I),
    "effects": re.compile(r"\b(charge|refund|payment|transfer|send_?mail|send_email|notify|publish)", I),
    "cache": re.compile(r"\b(cache|memoize|lru_cache|redis)\b", I),
    "check_exists": re.compile(r"\bif\s+not\b.*\.exists\(|\bfind_or_create\b|\bget_or_create\b", I),
    "create_call": re.compile(r"\.(create|insert|save)\(", I),
    "assert": re.compile(r"\bassert\b|expect\(|\.should\b|assertEqual|assertThat", I),
    "skip": re.compile(r"\bskip\b|xfail|@Ignore|\.skip\(|\bxit\(|t\.Skip|pytest\.mark\.skip", I),
    "todo": re.compile(r"\b(TODO|FIXME|HACK|XXX)\b|workaround", I),
    "suppress": re.compile(r"#\s*noqa|eslint-disable|@ts-ignore|type:\s*ignore|nolint"),
    "defn": re.compile(
        r"^\s*(?:async\s+)?(?:def|class|function|func)\s+([A-Za-z_]\w*)|"
        r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const)\s+([A-Za-z_]\w*)"
    ),
}

# Patterns checked on comment-stripped lines to avoid prose false positives.
COMMENT_SENSITIVE_KEYS = {
    "route", "auth_guard", "rate_limit", "ttl", "ddl", "orm", "txn", "env", "flag",
    "http", "queue", "retry", "cron", "swallow", "unbounded", "concur", "async", "events",
    "effects", "cache", "check_exists", "create_call", "assert", "skip", "defn",
}


class DiffLine(object):
    def __init__(self, text, lineno, context):
        self.text = text
        self.lineno = lineno
        self.context = context


class Change(object):
    def __init__(self, path):
        self.path = path
        self.old_path = None
        self.added = []
        self.removed = []
        self.added_lines = []
        self.removed_lines = []
        self.is_new = False
        self.is_deleted = False
        self.is_rename = False


def unquote_git_path(raw):
    """Decode git's C-quoted paths (e.g. octal UTF-8 escapes) when present."""
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        inner = raw[1:-1]
        out = bytearray()
        idx = 0
        escapes = {"n": 10, "r": 13, "t": 9, "\\": 92, '"': 34, "a": 7, "b": 8, "f": 12, "v": 11}
        while idx < len(inner):
            ch = inner[idx]
            if ch == "\\" and idx + 1 < len(inner):
                nxt = inner[idx + 1]
                if nxt in "01234567" and idx + 3 < len(inner):
                    oct_digits = inner[idx + 1:idx + 4]
                    if all(d in "01234567" for d in oct_digits):
                        out.append(int(oct_digits, 8))
                        idx += 4
                        continue
                if nxt in escapes:
                    out.append(escapes[nxt])
                    idx += 2
                    continue
                out.extend(nxt.encode("utf-8"))
                idx += 2
                continue
            out.extend(ch.encode("utf-8"))
            idx += 1
        return out.decode("utf-8", errors="replace")
    return raw


def _parse_diff_git_header(line):
    """Extract (old_path, new_path) from a `diff --git` line, handling quotes."""
    rest = line[len("diff --git "):]
    if rest.startswith('"'):
        m = re.match(r'^("(?:[^"\\]|\\.)*")\s+("(?:[^"\\]|\\.)*"|\S+)$', rest)
        if m:
            left = unquote_git_path(m.group(1))
            right = unquote_git_path(m.group(2))
            return (left[2:] if left.startswith("a/") else left, right[2:] if right.startswith("b/") else right)
    m = re.match(r"^a/(.*?)\s+b/(.*)$", rest)
    if m:
        return m.group(1), m.group(2)
    parts = rest.split()
    return (parts[0], parts[-1]) if len(parts) >= 2 else (rest, rest)


def strip_comment(line, path):
    """Strip single-line comments while preserving URLs and quoted literals."""
    ext = ext_of(path)
    if ext in {".sql"}:
        marker = "--"
    elif ext in {".py", ".rb", ".sh", ".bash", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".nix"} or os.path.basename(path).lower() in {"dockerfile", "makefile"}:
        marker = "#"
    elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".kts", ".scala", ".php", ".cs", ".c", ".h", ".cc", ".cpp", ".hpp", ".swift", ".dart"}:
        marker = "//"
    else:
        return line

    if line.startswith("#!"):
        return line
    in_quote = None
    escaped = False
    mlen = len(marker)
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if in_quote:
            if ch == "\\":
                escaped = True
            elif ch == in_quote:
                in_quote = None
            continue
        if ch in ('"', "'"):
            in_quote = ch
            continue
        if line[i:i + mlen] == marker:
            if marker == "//" and i > 0 and line[i - 1] == ":":
                continue
            return line[:i]
    return line


def parse_diff(text):
    changes = {}
    cur = None
    old_ln = 0
    new_ln = 0
    ctx = ""
    for line in text.splitlines():
        if line.startswith("diff --git "):
            old_p, new_p = _parse_diff_git_header(line)
            cur = changes.setdefault(new_p, Change(new_p))
            if old_p != new_p:
                cur.old_path = old_p
            old_ln = 0
            new_ln = 0
            ctx = ""
        elif cur is None:
            continue
        elif line.startswith("new file mode"):
            cur.is_new = True
        elif line.startswith("deleted file mode"):
            cur.is_deleted = True
        elif line.startswith("rename from "):
            cur.old_path = unquote_git_path(line[len("rename from "):].strip())
            cur.is_rename = True
        elif line.startswith("rename to "):
            new_name = unquote_git_path(line[len("rename to "):].strip())
            if new_name != cur.path:
                changes.pop(cur.path, None)
                cur.path = new_name
                changes[new_name] = cur
            cur.is_rename = True
        elif line.startswith("@@ "):
            hm = RE_HUNK.match(line)
            if hm:
                old_ln = int(hm.group(1))
                new_ln = int(hm.group(3))
                ctx = (hm.group(5) or "").strip()
        elif line.startswith("+++ ") or line.startswith("--- "):
            continue
        elif line.startswith("+"):
            body = line[1:]
            cur.added.append(body)
            cur.added_lines.append(DiffLine(body, new_ln, ctx))
            new_ln += 1
        elif line.startswith("-"):
            body = line[1:]
            cur.removed.append(body)
            cur.removed_lines.append(DiffLine(body, old_ln, ctx))
            old_ln += 1
        elif line.startswith(" "):
            old_ln += 1
            new_ln += 1
    return list(changes.values())


def parse_name_status_z(raw):
    """Parse `git diff --name-status -z -M` output into metadata dicts."""
    tokens = [t for t in raw.split("\0") if t]
    records = []
    idx = 0
    while idx < len(tokens):
        status = tokens[idx]
        idx += 1
        if status.startswith(("R", "C")) and idx + 1 < len(tokens):
            old_p = tokens[idx]
            new_p = tokens[idx + 1]
            idx += 2
            records.append({"status": status[0], "old_path": old_p, "path": new_p})
        elif idx < len(tokens):
            p = tokens[idx]
            idx += 1
            records.append({"status": status[0], "old_path": None, "path": p})
    return records


def apply_name_status(changes, records):
    by_path = {c.path: c for c in changes}
    for rec in records:
        p = rec["path"]
        c = by_path.get(p)
        if c is None:
            c = Change(p)
            changes.append(c)
            by_path[p] = c
        st = rec["status"]
        if st == "A":
            c.is_new = True
        elif st == "D":
            c.is_deleted = True
        elif st == "R":
            c.is_rename = True
            c.old_path = rec["old_path"]
    return changes


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def is_agent_instruction(path):
    base = os.path.basename(path).lower()
    return base in AGENT_NAMES or bool(RE_PROMPT_FILE.search(path))


def is_doc(path):
    base = os.path.basename(path).lower()
    ext = ext_of(path)
    if is_agent_instruction(path):
        return False
    if ext == ".svg":
        return False
    if RE_API_SCHEMA.search(path):
        return False
    if RE_DEPLOY.search(path):
        return False
    return ext in DOC_EXT or base in DOC_NAMES or base.split(".")[0] in DOC_NAMES or path.lower().startswith("docs/")


def is_test(path):
    return bool(RE_TEST_PATH.search(path))


def is_code(path):
    return ext_of(path) in CODE_EXT and not is_doc(path)


def is_config_or_infra(path):
    base = os.path.basename(path).lower()
    return ext_of(path) in CONFIG_EXT or base in {"dockerfile", "makefile", "caddyfile", "procfile"} or bool(RE_DEPLOY.search(path))


def _match_line(key, line, path):
    target = strip_comment(line, path) if key in COMMENT_SENSITIVE_KEYS else line
    return bool(P[key].search(target))


def _record_risk(risk_map, seen, path, context, lineno, trigger_kind, lens):
    key = (path, context, trigger_kind, lens)
    if key in seen:
        entry = seen[key]
        if lineno > 0:
            lo = entry["_lo"]
            hi = entry["_hi"]
            if lo == 0 or lineno < lo:
                entry["_lo"] = lineno
            if lineno > hi:
                entry["_hi"] = lineno
            entry["line_range"] = "%d-%d" % (entry["_lo"], entry["_hi"]) if entry["_lo"] != entry["_hi"] else str(entry["_lo"])
        return
    if len(risk_map) >= MAX_RISK_MAP:
        return
    if sum(1 for item in risk_map if item["lens"] == lens) >= MAX_RISK_PER_LENS:
        return
    lr = str(lineno) if lineno > 0 else "0"
    entry = {
        "file": path,
        "function_context": context,
        "line_range": lr,
        "trigger_kind": trigger_kind,
        "lens": lens,
        "_lo": lineno,
        "_hi": lineno,
    }
    seen[key] = entry
    risk_map.append(entry)


def _finalize_risk_map(risk_map):
    out = []
    for entry in risk_map:
        out.append({
            "file": entry["file"],
            "function_context": entry["function_context"],
            "line_range": entry["line_range"],
            "trigger_kind": entry["trigger_kind"],
            "lens": entry["lens"],
        })
    return out


class Scores(object):
    def __init__(self):
        self.reasons = defaultdict(dict)  # lens -> {reason: weight}

    def add(self, lens, reason, weight=1):
        self.reasons[lens].setdefault(reason, weight)

    def score(self, lens):
        return sum(self.reasons[lens].values())

    def why(self, lens):
        return [r for r, _ in sorted(self.reasons[lens].items(), key=lambda kv: -kv[1])]


def find_hits(changes, key, lens, risk_map, seen, only_code=True, include_removed=False, limit=3):
    hits = []
    for c in changes:
        if is_test(c.path) or (only_code and not is_code(c.path)):
            continue
        matched = False
        for dl in c.added_lines:
            if _match_line(key, dl.text, c.path):
                matched = True
                if lens:
                    _record_risk(risk_map, seen, c.path, dl.context, dl.lineno, "added", lens)
        if include_removed:
            for dl in c.removed_lines:
                if _match_line(key, dl.text, c.path):
                    matched = True
                    if lens:
                        _record_risk(risk_map, seen, c.path, dl.context, dl.lineno, "removed", lens)
        if matched:
            hits.append(c.path)
    return hits[:limit]


def _has_hardcoded_secret(line, path):
    if RE_ENV_EXAMPLE.search(path):
        return False
    if not P["creds"].search(line):
        return False
    if P["placeholder_secret"].search(line):
        return False
    if re.search(r"\b(sk_live_|pk_live_|ghp_|AKIA)", line):
        return True
    if re.search(r"""[:=]\s*["'][^"'\s]{8,}["']""", line):
        return True
    return False


def _detect_check_then_create(change):
    """Detect non-payment check-then-create races (e.g. `if not X.exists(): X.create(...)`)."""
    lines = [strip_comment(dl.text, change.path) for dl in change.added_lines]
    for idx, text in enumerate(lines):
        if P["check_exists"].search(text):
            window = " ".join(lines[idx:idx + 4])
            if P["create_call"].search(window) or re.search(r"\b(find_or_create|get_or_create)\b", text, I):
                return change.added_lines[idx]
    return None


def _detect_dict_key_rename(change):
    """Detect renamed serialized dict/JSON keys inside cross-package or payload files."""
    if not (RE_CROSS_PKG.search(change.path) or RE_PAYLOAD_PATH.search(change.path)):
        return None
    removed_keys = set()
    added_keys = set()
    for dl in change.removed_lines:
        clean = strip_comment(dl.text, change.path)
        for m in RE_DICT_KEY.finditer(clean):
            removed_keys.add(m.group(1))
    for dl in change.added_lines:
        clean = strip_comment(dl.text, change.path)
        for m in RE_DICT_KEY.finditer(clean):
            added_keys.add(m.group(1))
    changed = sorted(removed_keys - added_keys)
    return changed if changed else None


def _review_budget(changes, selected_risk, scores, risk_map, total):
    """Suggest review depth from existing triage signals without hiding risky changes."""
    selected = set(selected_risk)
    deep_reasons = []
    strong = [l for l in selected_risk if scores[l] >= 4]
    if strong:
        deep_reasons.append("strong lens signal: " + ", ".join("%s %d" % (l, scores[l]) for l in strong))
    if len(selected_risk) >= 4:
        deep_reasons.append("%d risk lenses" % len(selected_risk))
    if total > 300:
        deep_reasons.append("large diff (%d lines)" % total)
    removed = sorted({
        e["lens"] for e in risk_map
        if e["trigger_kind"] == "removed" and e["lens"] in selected and e["lens"] in HIGH_RISK_REMOVED_LENSES
    })
    if removed:
        deep_reasons.append("removed " + ", ".join(removed) + " logic")
    infra = sorted({
        c.path for c in changes
        if RE_MIGRATION.search(c.path) or RE_DEPLOY.search(c.path)
    })
    if infra:
        deep_reasons.append("migration or deploy file: " + ", ".join(infra[:3]))
    if deep_reasons:
        return {"effort": "deep", "isolation": "independent", "reason": "; ".join(deep_reasons)}
    if (
        selected_risk
        and total <= 40
        and len(changes) <= 3
        and len(selected_risk) <= 2
        and all(l in LIGHT_RISK_LENSES for l in selected_risk)
    ):
        return {
            "effort": "light",
            "isolation": "sequential",
            "reason": "small change with no high-risk lens signals",
        }
    return {"effort": "standard", "isolation": "independent", "reason": "normal change"}


def analyze(diff_text, max_lenses=DEFAULT_MAX_LENSES, has_ticket=None, name_status_records=None, focused_lens=None):
    if focused_lens is not None and focused_lens not in LENS_ORDER:
        raise ValueError("unknown lens: %s" % focused_lens)
    changes = parse_diff(diff_text)
    if name_status_records:
        apply_name_status(changes, name_status_records)
    added = sum(len(c.added) for c in changes)
    removed = sum(len(c.removed) for c in changes)
    stats = {
        "files": len(changes),
        "lines_added": added,
        "lines_removed": removed,
        "new_files": sum(1 for c in changes if c.is_new),
        "deleted_files": sum(1 for c in changes if c.is_deleted),
        "renamed_files": sum(1 for c in changes if c.is_rename),
        "code_files": sum(1 for c in changes if is_code(c.path) and not is_test(c.path)),
        "test_files": sum(1 for c in changes if is_test(c.path)),
    }
    if not changes:
        return {"verdict": "skip", "reason": "empty diff", "stats": stats, "lenses": [], "risk_map": []}
    if all(is_doc(c.path) for c in changes):
        return {"verdict": "skip", "reason": "documentation or assets only", "stats": stats, "lenses": [], "risk_map": []}

    s = Scores()
    risk_map = []
    seen = {}
    code = [c for c in changes if is_code(c.path) and not is_test(c.path)]
    tests = [c for c in changes if is_test(c.path)]
    total = added + removed

    # Record deletions and renames directly in risk_map.
    for c in changes:
        if c.is_deleted:
            target_lens = "tests" if is_test(c.path) else ("release" if RE_DEPLOY.search(c.path) else "contracts")
            _record_risk(risk_map, seen, c.path, "", 0, "deleted", target_lens)
            if is_test(c.path):
                s.add("tests", "test file deleted: " + c.path, 3)
            elif RE_DEPLOY.search(c.path):
                s.add("release", "deploy/infra file deleted: " + c.path, 2)
            elif is_code(c.path):
                s.add("contracts", "code file deleted: " + c.path, 2)
        if c.is_rename:
            _record_risk(risk_map, seen, c.path, c.old_path or "", 0, "rename", "contracts")

    # Conditional requirements lens (outside max_lenses cap).
    include_requirements = (has_ticket is not False)
    if include_requirements:
        why_req = (
            "ticket text is provided; check acceptance criteria"
            if has_ticket is True
            else "checks ticket intent if a ticket is reachable (skip if none)"
        )
        s.add("requirements", why_req, MIN_SCORE)

    # security
    for c in changes:
        if is_agent_instruction(c.path):
            s.add("security", "modifies agent or prompt instruction file: " + c.path, 2)
            _record_risk(risk_map, seen, c.path, "", c.added_lines[0].lineno if c.added_lines else 0, "added", "security")
        if ext_of(c.path) == ".svg":
            s.add("security", "SVG asset may carry inline script/XSS: " + c.path, 2)
            _record_risk(risk_map, seen, c.path, "", c.added_lines[0].lineno if c.added_lines else 0, "added", "security")
        if not is_test(c.path) and RE_SEC_PATH.search(c.path) and ext_of(c.path) in CODE_EXT | CONFIG_EXT:
            s.add("security", "touches security-named file: " + c.path, 2)
        # Non-code CI workflow & Dockerfile/shell & config secret scans
        if RE_WORKFLOW.search(c.path):
            for dl in c.added_lines:
                if P["workflow_inj"].search(dl.text):
                    s.add("security", "workflow trigger or expression injection risk (" + c.path + ")", 2)
                    _record_risk(risk_map, seen, c.path, dl.context, dl.lineno, "added", "security")
        if RE_DOCKER_OR_SHELL.search(c.path) or RE_WORKFLOW.search(c.path):
            for dl in c.added_lines:
                if P["remote_exec"].search(dl.text):
                    s.add("security", "unpinned remote script piped to shell (" + c.path + ")", 2)
                    _record_risk(risk_map, seen, c.path, dl.context, dl.lineno, "added", "security")
        if is_config_or_infra(c.path):
            for dl in c.added_lines:
                if _has_hardcoded_secret(dl.text, c.path):
                    s.add("security", "possible hardcoded secret in config (" + c.path + ")", 2)
                    _record_risk(risk_map, seen, c.path, dl.context, dl.lineno, "added", "security")
                if P["infra_exposure"].search(dl.text):
                    s.add("security", "risky infrastructure exposure setting (" + c.path + ")", 2)
                    _record_risk(risk_map, seen, c.path, dl.context, dl.lineno, "added", "security")

    for key, why, w, incl_rm in [
        ("creds", "handles credentials or secrets", 1, True),
        ("crypto", "touches auth or crypto primitives", 1, True),
        ("sink", "dangerous sink or disabled verification", 2, False),
        ("sqlcat", "string-built SQL", 2, False),
        ("auth_guard", "auth guard or decorator added/removed", 2, True),
        ("rate_limit", "rate limit added/removed", 2, True),
        ("ttl", "security token TTL or expiry changed", 2, True),
    ]:
        h = find_hits(changes, key, "security", risk_map, seen, only_code=True, include_removed=incl_rm)
        if h:
            s.add("security", why + " (" + ", ".join(h) + ")", w)

    h = find_hits(changes, "route", "security", risk_map, seen, only_code=True, include_removed=True)
    if h:
        s.add("security", "adds or changes an endpoint, check authorization (" + ", ".join(h) + ")", 2)
        s.add("contracts", "adds or changes an endpoint (" + ", ".join(h) + ")", 1)

    dep = [c.path for c in changes if os.path.basename(c.path).lower() in DEP_FILES]
    if dep:
        s.add("security", "dependency changes: " + ", ".join(dep[:3]), 1)
        s.add("release", "dependency changes: " + ", ".join(dep[:3]), 1)

    # data
    mig = [c.path for c in changes if RE_MIGRATION.search(c.path) and not is_test(c.path)]
    if mig:
        s.add("data", "migration or schema file: " + ", ".join(mig[:3]), 3)
        s.add("release", "migration ships with the deploy", 2)
        for p in mig[:3]:
            _record_risk(risk_map, seen, p, "", 0, "added", "data")
    h = find_hits(changes, "ddl", "data", risk_map, seen, only_code=False, include_removed=True)
    if h:
        s.add("data", "DDL statements (" + ", ".join(h) + ")", 2)
    h = find_hits(changes, "orm", "data", risk_map, seen, only_code=True, include_removed=False)
    if h:
        s.add("data", "new or changed queries (" + ", ".join(h) + ")", 1)
    h = find_hits(changes, "txn", "data", risk_map, seen, only_code=True, include_removed=True)
    if h:
        s.add("data", "transaction boundaries changed (" + ", ".join(h) + ")", 2)

    # release
    dep_files = [c.path for c in changes if RE_DEPLOY.search(c.path)]
    if dep_files:
        s.add("release", "deploy or infra files changed: " + ", ".join(dep_files[:3]), 2)
        for p in dep_files[:3]:
            _record_risk(risk_map, seen, p, "", 0, "added", "release")
    h = find_hits(changes, "env", "release", risk_map, seen, only_code=True, include_removed=True)
    if h:
        s.add("release", "reads configuration or env vars, check every environment (" + ", ".join(h) + ")", 2)
    h = find_hits(changes, "flag", "release", risk_map, seen, only_code=True, include_removed=True)
    if h:
        s.add("release", "feature flag involved (" + ", ".join(h) + ")", 2)

    # reliability
    for key, why, w, incl_rm in [
        ("http", "outbound HTTP call changed", 2, True),
        ("queue", "queue or background work", 2, True),
        ("retry", "retry or timeout logic changed", 2, True),
        ("cron", "scheduled work", 1, True),
        ("swallow", "broad or empty error handling", 1, False),
        ("unbounded", "possibly unbounded read", 1, False),
    ]:
        h = find_hits(changes, key, "reliability", risk_map, seen, only_code=True, include_removed=incl_rm)
        if h:
            s.add("reliability", why + " (" + ", ".join(h) + ")", w)
    h = find_hits(changes, "swallow", "maintainability", risk_map, seen, only_code=True, include_removed=False)
    if h:
        s.add("maintainability", "error handling that may hide failure (" + ", ".join(h) + ")", 1)

    # concurrency
    for key, why, w, incl_rm in [
        ("concur", "threading, locking or concurrent work changed", 2, True),
        ("events", "idempotency, webhooks or event handlers changed", 2, True),
        ("effects", "irreversible side effect (payment, email, publish)", 2, False),
        ("cache", "cache involved", 1, False),
    ]:
        h = find_hits(changes, key, "concurrency", risk_map, seen, only_code=True, include_removed=incl_rm)
        if h:
            s.add("concurrency", why + " (" + ", ".join(h) + ")", w)
    h = find_hits(changes, "async", None, risk_map, seen, only_code=True, include_removed=True)
    if h:
        s.add("concurrency", "async or await syntax changed, check shared-state ordering (" + ", ".join(h) + ")", 1)
    for c in code:
        race_dl = _detect_check_then_create(c)
        if race_dl is not None:
            s.add("concurrency", "check-then-create pattern without visible lock/constraint (" + c.path + ")", 2)
            _record_risk(risk_map, seen, c.path, race_dl.context, race_dl.lineno, "added", "concurrency")

    # tests
    if code and not tests:
        s.add("tests", "code changed with no test changes", 2)
    elif code and tests:
        s.add("tests", "tests changed alongside logic, check they can fail", 1)
    t_removed = sum(1 for c in tests for l in c.removed if _match_line("assert", l, c.path))
    t_added = sum(1 for c in tests for l in c.added if _match_line("assert", l, c.path))
    if t_removed > t_added:
        s.add("tests", "assertions removed or weakened", 3)
    if any(_match_line("skip", l, c.path) for c in tests for l in c.added):
        s.add("tests", "tests skipped or marked expected-failure", 3)

    # contracts
    sch = [c.path for c in changes if RE_API_SCHEMA.search(c.path)]
    if sch:
        s.add("contracts", "API schema files changed: " + ", ".join(sch[:3]), 3)
        for p in sch[:3]:
            _record_risk(risk_map, seen, p, "", 0, "added", "contracts")
    removed_defs, added_defs = set(), set()
    for c in code:
        for l in c.removed:
            m = P["defn"].match(strip_comment(l, c.path))
            if m:
                removed_defs.add(m.group(1) or m.group(2))
        for l in c.added:
            m = P["defn"].match(strip_comment(l, c.path))
            if m:
                added_defs.add(m.group(1) or m.group(2))
    gone = sorted(n for n in removed_defs - added_defs if not n.startswith("_"))
    if gone:
        s.add("contracts", "definitions removed or renamed: " + ", ".join(gone[:4]), 2)
    pl = [c.path for c in code if RE_PAYLOAD_PATH.search(c.path)]
    if pl:
        s.add("contracts", "payload, schema or event files changed: " + ", ".join(pl[:3]), 1)
    for c in code:
        renamed_keys = _detect_dict_key_rename(c)
        if renamed_keys:
            s.add("contracts", "serialized field renamed in %s: %s" % (c.path, ", ".join(renamed_keys[:3])), 2)
            ln = c.removed_lines[0].lineno if c.removed_lines else 0
            ctx = c.removed_lines[0].context if c.removed_lines else ""
            _record_risk(risk_map, seen, c.path, ctx, ln, "removed", "contracts")

    # architecture
    tops = set(c.path.split("/")[0] for c in code if "/" in c.path)
    if len(tops) >= 3:
        s.add("architecture", "spans %d top-level directories" % len(tops), 1)
    if stats["new_files"] >= 5:
        s.add("architecture", "%d new files" % stats["new_files"], 2)
    if total > 600:
        s.add("architecture", "large change (%d lines)" % total, 2)
    elif total > 300:
        s.add("architecture", "sizeable change (%d lines)" % total, 1)

    # maintainability
    if total > 400:
        s.add("maintainability", "large change (%d lines)" % total, 1)
    h = find_hits(changes, "todo", "maintainability", risk_map, seen, only_code=True, include_removed=False)
    if h:
        s.add("maintainability", "TODO, HACK or workaround added (" + ", ".join(h) + ")", 2)
    h = find_hits(changes, "suppress", "maintainability", risk_map, seen, only_code=True, include_removed=False)
    if h:
        s.add("maintainability", "lint or type suppression added (" + ", ".join(h) + ")", 1)

    # selection: up to max_lenses risk lenses, plus conditional requirements outside the cap
    ranked = sorted(LENS_ORDER, key=lambda l: (-s.score(l), LENS_ORDER.index(l)))
    note = None
    if focused_lens:
        if not s.reasons[focused_lens]:
            s.add(focused_lens, "focused review requested", 1)
        selected = [focused_lens]
        risk_map = [e for e in risk_map if e["lens"] == focused_lens]
        note = "focused lens: %s" % focused_lens
    else:
        chosen = [l for l in ranked if l != "requirements" and s.score(l) >= MIN_SCORE]
        if not chosen:
            weak = [l for l in ranked if l != "requirements" and s.score(l) >= 1][:2]
            chosen = weak if weak else ["tests"]
            note = "no strong signals; running the closest weak matches"
            if "tests" in chosen and not s.reasons["tests"]:
                s.add("tests", "fallback: default lens when nothing else matched", 1)
        body = [l for l in ranked if l in chosen and l != "requirements"][:max(0, max_lenses)]
        selected = body + (["requirements"] if include_requirements else [])
    selected_risk = [l for l in selected if l != "requirements"]
    score_by_lens = {l: s.score(l) for l in selected}
    result = {
        "verdict": "review",
        "reason": "code or config changed",
        "stats": stats,
        "lenses": [
            {"name": l, "file": LENS_FILES[l], "score": s.score(l), "why": s.why(l)} for l in selected
        ],
        "review_budget": _review_budget(changes, selected_risk, score_by_lens, risk_map, total),
        "not_selected": {l: s.score(l) for l in LENS_ORDER if l not in selected and s.score(l) > 0},
        "risk_map": _finalize_risk_map(risk_map),
    }
    if focused_lens:
        result["focused_lens"] = focused_lens
    if note:
        result["note"] = note
    return result


def git(*args):
    return subprocess.run(["git"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def detect_base():
    r = git("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip()
    for cand in ("origin/main", "origin/master", "main", "master"):
        if git("rev-parse", "--verify", "--quiet", cand).returncode == 0:
            return cand
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Whiplash triage v2")
    ap.add_argument("--base", help="base ref to diff against (default: auto-detect)")
    ap.add_argument("--diff", help="read a unified diff from this file, or '-' for stdin")
    ap.add_argument("--max-lenses", type=int, default=DEFAULT_MAX_LENSES)
    ap.add_argument("--lens", choices=LENS_ORDER, help="focused mode: select only this lens")
    ap.add_argument("--peer", action="store_true", help="peer PR review: read-only, fixes none")
    ticket_group = ap.add_mutually_exclusive_group()
    ticket_group.add_argument("--has-ticket", action="store_true", help="ticket text is present; include requirements lens")
    ticket_group.add_argument("--no-ticket", action="store_true", help="no ticket text; omit requirements lens")
    args = ap.parse_args(argv)

    has_ticket = True if args.has_ticket else (False if args.no_ticket else None)
    name_status_records = None

    if args.diff:
        if args.diff == "-":
            text = sys.stdin.read()
        else:
            with open(args.diff, encoding="utf-8", errors="replace") as f:
                text = f.read()
        base = None
    else:
        base = args.base or detect_base()
        if not base:
            print(json.dumps({"verdict": "error", "reason": "could not detect a base branch; pass --base <ref>"}))
            return 2
        ns = git("diff", "--name-status", "-z", "-M", base + "...HEAD")
        if ns.returncode == 0:
            name_status_records = parse_name_status_z(ns.stdout)
        r = git("diff", "--no-color", "--no-ext-diff", "-M", base + "...HEAD")
        if r.returncode != 0:
            print(json.dumps({"verdict": "error", "reason": "git diff failed: " + r.stderr.strip()}))
            return 2
        text = r.stdout

    result = analyze(text, args.max_lenses, has_ticket=has_ticket, name_status_records=name_status_records, focused_lens=args.lens)
    if args.peer:
        result["review_mode"] = "peer"
        result["fixes"] = "none"
    if base:
        result["base"] = base
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
