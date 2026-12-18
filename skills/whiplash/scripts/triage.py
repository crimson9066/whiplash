#!/usr/bin/env python3
"""Whiplash triage: decide whether a change deserves review and which lenses to run.

Reads a unified diff (from git, a file, or stdin) and prints JSON. Standard library
only, deterministic, and cheap: its job is to keep the expensive part (the lens
passes) pointed at the places most likely to matter.

Usage:
    python3 triage.py                      # diff against the repo's default branch
    python3 triage.py --base origin/dev    # explicit base
    python3 triage.py --diff change.diff   # read a diff file ("-" for stdin)
    python3 triage.py --max-lenses 4
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

LENS_ORDER = [
    "security", "data", "release", "reliability", "concurrency",
    "contracts", "tests", "architecture", "maintainability", "requirements",
]
DEFAULT_MAX_LENSES = 6
MIN_SCORE = 2  # a lens needs this much evidence to be picked on signals alone

DOC_EXT = {".md", ".rst", ".txt", ".adoc", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico"}
DOC_NAMES = {"license", "licence", "changelog", "notice", "authors", "codeowners"}
CODE_EXT = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".kts",
    ".scala", ".rb", ".php", ".cs", ".c", ".h", ".cc", ".cpp", ".hpp", ".swift", ".m", ".mm",
    ".sql", ".sh", ".bash", ".ex", ".exs", ".erl", ".clj", ".dart", ".lua", ".vue", ".svelte",
}
DEP_FILES = {
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "pipfile", "pipfile.lock",
    "poetry.lock", "pyproject.toml", "go.mod", "go.sum", "cargo.toml", "cargo.lock", "gemfile",
    "gemfile.lock", "pom.xml", "composer.json", "composer.lock", "uv.lock",
}

RE_TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|specs?|e2e)(/|$)|(^|/)test_[^/]*$|[._-](test|spec)\.[a-z0-9]+$", re.I)
RE_MIGRATION = re.compile(r"migrat|alembic|flyway|liquibase|db/changelog|(^|/)schema\.sql$|\.sql$|prisma/", re.I)
RE_API_SCHEMA = re.compile(r"openapi|swagger|\.proto$|\.graphql$|\.gql$|\.avsc$|(^|/)schema\.json$", re.I)
RE_DEPLOY = re.compile(
    r"(^|/)dockerfile|docker-compose|\.tf$|\.tfvars$|(^|/)(helm|charts?|k8s|kubernetes|deploy|infra|terraform)/"
    r"|\.github/workflows/|\.gitlab-ci|jenkinsfile|(^|/)\.env|values[^/]*\.ya?ml$|(^|/)procfile$|serverless\.ya?ml$",
    re.I,
)
RE_SEC_PATH = re.compile(r"auth|login|session|token|passw|permission|acl|rbac|oauth|jwt|crypto|secret|csrf|cors", re.I)
RE_PAYLOAD_PATH = re.compile(r"serializ|(^|/)dto|schemas?/|payload|response|events?/|messages?/", re.I)

I = re.I
P = {
    "creds": re.compile(r"\b(password|passwd|secret|api[_-]?key|private[_-]?key|bearer|authorization)\b", I),
    "crypto": re.compile(r"\b(jwt|oauth|csrf|cors|bcrypt|hmac|sha1|md5)\b", I),
    "sink": re.compile(
        r"\b(eval|exec)\(|os\.system|subprocess\.|child_process|shell\s*=\s*True|pickle\.loads|yaml\.load\(|"
        r"innerHTML|dangerouslySetInnerHTML|verify\s*=\s*False|rejectUnauthorized\s*:\s*false"
    ),
    "sqlcat": re.compile(
        r"\b(SELECT|INSERT INTO|UPDATE|DELETE FROM)\b.*(\+\s*\w|\$\{|%\s*\(|\.format\()|f[\"'][^\"']*\b(SELECT|INSERT INTO|UPDATE|DELETE FROM)\b", I
    ),
    "route": re.compile(
        r"@(app|router|bp|blueprint)\.(route|get|post|put|patch|delete)|@(Get|Post|Put|Patch|Delete|RequestMapping)\(|"
        r"\b(app|router)\.(get|post|put|patch|delete)\(|@api_view|\bpath\(\s*[\"']"
    ),
    "ddl": re.compile(r"\b(ALTER\s+TABLE|CREATE\s+(UNIQUE\s+)?INDEX|DROP\s+(TABLE|COLUMN|INDEX)|ADD\s+COLUMN|BACKFILL)\b", I),
    "orm": re.compile(r"\.(filter|objects|findMany|findAll|findOne|where|select_related|prefetch_related|query|execute|raw)\("),
    "txn": re.compile(r"\b(transaction|commit|rollback|begin)\b", I),
    "env": re.compile(r"os\.environ|process\.env|getenv|\bENV\[|System\.getenv"),
    "flag": re.compile(r"feature[_-]?flag|flipper|launchdarkly|unleash|is_enabled\(|\bflags?\.", I),
    "http": re.compile(
        r"\b(requests|httpx|aiohttp|urllib3?|axios|got|superagent)\.\w+\(|\bfetch\(|http\.(Get|Post|NewRequest)|HttpClient|RestTemplate|WebClient|urlopen\("
    ),
    "queue": re.compile(
        r"\b(kafka|rabbit\w*|amqp|sqs|sns|pubsub|celery|sidekiq|bullmq?|nats)\b|redis\.(publish|lpush|rpush|xadd)|\.delay\(|apply_async", I
    ),
    "retry": re.compile(r"\b(retry|retries|backoff|timeout|circuit)\b", I),
    "cron": re.compile(r"\b(cron|schedule[dr]?|setInterval|periodic)\b|@Scheduled", I),
    "swallow": re.compile(r"except\s*:|except\s+Exception\b|catch\s*(\(\s*\w*\s*\))?\s*\{\s*\}|rescue\s*=>\s*\w*\s*$|_\s*=\s*err\b"),
    "unbounded": re.compile(r"\.all\(\)|findAll\(|readFile\(|\.read\(\)|SELECT\s+\*", I),
    "concur": re.compile(
        r"\b(async|await|asyncio|Promise\.all|goroutine|threading|Thread|ThreadPool|concurrent|Lock|Mutex|synchronized|Atomic)\b|go\s+func|sync\.", 
    ),
    "events": re.compile(r"idempot|webhook|consumer|on_message|subscribe|handle_event", I),
    "effects": re.compile(r"\b(charge|refund|payment|transfer|send_?mail|send_email|notify|publish)", I),
    "cache": re.compile(r"\b(cache|memoize|lru_cache|redis)\b", I),
    "assert": re.compile(r"\bassert\b|expect\(|\.should\b|assertEqual|assertThat", I),
    "skip": re.compile(r"\bskip\b|xfail|@Ignore|\.skip\(|\bxit\(|t\.Skip|pytest\.mark\.skip", I),
    "todo": re.compile(r"\b(TODO|FIXME|HACK|XXX)\b|workaround", I),
    "suppress": re.compile(r"#\s*noqa|eslint-disable|@ts-ignore|type:\s*ignore|nolint"),
    "defn": re.compile(r"^\s*(?:async\s+)?(?:def|class|function|func)\s+([A-Za-z_]\w*)|^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const)\s+([A-Za-z_]\w*)"),
}


class Change(object):
    def __init__(self, path):
        self.path = path
        self.added = []
        self.removed = []
        self.is_new = False
        self.is_deleted = False


def parse_diff(text):
    changes = {}
    cur = None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            m = re.match(r"diff --git a/(.*?) b/(.*)$", line)
            path = m.group(2) if m else line.split()[-1]
            cur = changes.setdefault(path, Change(path))
        elif cur is None:
            continue
        elif line.startswith("new file mode"):
            cur.is_new = True
        elif line.startswith("deleted file mode"):
            cur.is_deleted = True
        elif line.startswith("+++ ") or line.startswith("--- "):
            continue
        elif line.startswith("+"):
            cur.added.append(line[1:])
        elif line.startswith("-"):
            cur.removed.append(line[1:])
    return list(changes.values())


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def is_doc(path):
    base = os.path.basename(path).lower()
    return ext_of(path) in DOC_EXT or base in DOC_NAMES or base.split(".")[0] in DOC_NAMES or path.lower().startswith("docs/")


def is_test(path):
    return bool(RE_TEST_PATH.search(path))


def is_code(path):
    return ext_of(path) in CODE_EXT and not is_doc(path)


class Scores(object):
    def __init__(self):
        self.reasons = defaultdict(dict)  # lens -> {reason: weight}

    def add(self, lens, reason, weight=1):
        self.reasons[lens].setdefault(reason, weight)

    def score(self, lens):
        return sum(self.reasons[lens].values())

    def why(self, lens):
        return [r for r, _ in sorted(self.reasons[lens].items(), key=lambda kv: -kv[1])]


def first_hits(changes, key, only_code=True, limit=3):
    hits = []
    for c in changes:
        if is_test(c.path) or (only_code and not is_code(c.path)):
            continue
        if any(P[key].search(l) for l in c.added):
            hits.append(c.path)
    return hits[:limit]


def analyze(diff_text, max_lenses=DEFAULT_MAX_LENSES):
    changes = parse_diff(diff_text)
    added = sum(len(c.added) for c in changes)
    removed = sum(len(c.removed) for c in changes)
    stats = {
        "files": len(changes),
        "lines_added": added,
        "lines_removed": removed,
        "new_files": sum(1 for c in changes if c.is_new),
        "code_files": sum(1 for c in changes if is_code(c.path) and not is_test(c.path)),
        "test_files": sum(1 for c in changes if is_test(c.path)),
    }
    if not changes:
        return {"verdict": "skip", "reason": "empty diff", "stats": stats, "lenses": []}
    if all(is_doc(c.path) for c in changes):
        return {"verdict": "skip", "reason": "documentation or assets only", "stats": stats, "lenses": []}

    s = Scores()
    code = [c for c in changes if is_code(c.path) and not is_test(c.path)]
    tests = [c for c in changes if is_test(c.path)]
    total = added + removed

    # always-on: does it match the ticket's intent
    s.add("requirements", "always asks whether the ticket's intent was met (skip if no ticket is reachable)", MIN_SCORE)

    # security
    for c in changes:
        if not is_test(c.path) and RE_SEC_PATH.search(c.path) and ext_of(c.path) in CODE_EXT | {".yaml", ".yml", ".json", ".toml"}:
            s.add("security", "touches security-named file: " + c.path, 2)
    for key, why, w in [
        ("creds", "handles credentials or secrets", 1),
        ("crypto", "touches auth or crypto primitives", 1),
        ("sink", "dangerous sink or disabled verification", 2),
        ("sqlcat", "string-built SQL", 2),
    ]:
        h = first_hits(changes, key)
        if h:
            s.add("security", why + " (" + ", ".join(h) + ")", w)
    h = first_hits(changes, "route")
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
    h = first_hits(changes, "ddl", only_code=False)
    if h:
        s.add("data", "DDL statements (" + ", ".join(h) + ")", 2)
    h = first_hits(changes, "orm")
    if h:
        s.add("data", "new or changed queries (" + ", ".join(h) + ")", 1)
    h = first_hits(changes, "txn")
    if h:
        s.add("data", "transaction boundaries (" + ", ".join(h) + ")", 1)

    # release
    dep_files = [c.path for c in changes if RE_DEPLOY.search(c.path)]
    if dep_files:
        s.add("release", "deploy or infra files changed: " + ", ".join(dep_files[:3]), 2)
    h = first_hits(changes, "env")
    if h:
        s.add("release", "reads configuration or env vars, check every environment (" + ", ".join(h) + ")", 2)
    h = first_hits(changes, "flag")
    if h:
        s.add("release", "feature flag involved (" + ", ".join(h) + ")", 1)

    # reliability
    for key, why, w in [
        ("http", "new outbound HTTP call", 2),
        ("queue", "queue or background work", 2),
        ("retry", "retry or timeout logic", 1),
        ("cron", "scheduled work", 1),
        ("swallow", "broad or empty error handling", 1),
        ("unbounded", "possibly unbounded read", 1),
    ]:
        h = first_hits(changes, key)
        if h:
            s.add("reliability", why + " (" + ", ".join(h) + ")", w)
    h = first_hits(changes, "swallow")
    if h:
        s.add("maintainability", "error handling that may hide failure (" + ", ".join(h) + ")", 1)

    # concurrency
    for key, why, w in [
        ("concur", "async, threading or locking", 2),
        ("events", "idempotency, webhooks or event handlers", 2),
        ("effects", "irreversible side effect (payment, email, publish)", 2),
        ("cache", "cache involved", 1),
    ]:
        h = first_hits(changes, key)
        if h:
            s.add("concurrency", why + " (" + ", ".join(h) + ")", w)

    # tests
    if code and not tests:
        s.add("tests", "code changed with no test changes", 2)
    elif code and tests:
        s.add("tests", "tests changed alongside logic, check they can fail", 1)
    t_removed = sum(1 for c in tests for l in c.removed if P["assert"].search(l))
    t_added = sum(1 for c in tests for l in c.added if P["assert"].search(l))
    if t_removed > t_added:
        s.add("tests", "assertions removed or weakened", 3)
    if any(P["skip"].search(l) for c in tests for l in c.added):
        s.add("tests", "tests skipped or marked expected-failure", 3)

    # contracts
    sch = [c.path for c in changes if RE_API_SCHEMA.search(c.path)]
    if sch:
        s.add("contracts", "API schema files changed: " + ", ".join(sch[:3]), 3)
    removed_defs, added_defs = set(), set()
    for c in code:
        for l in c.removed:
            m = P["defn"].match(l)
            if m:
                removed_defs.add(m.group(1) or m.group(2))
        for l in c.added:
            m = P["defn"].match(l)
            if m:
                added_defs.add(m.group(1) or m.group(2))
    gone = sorted(n for n in removed_defs - added_defs if not n.startswith("_"))
    if gone:
        s.add("contracts", "definitions removed or renamed: " + ", ".join(gone[:4]), 2)
    pl = [c.path for c in code if RE_PAYLOAD_PATH.search(c.path)]
    if pl:
        s.add("contracts", "payload, schema or event files changed: " + ", ".join(pl[:3]), 1)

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
    h = first_hits(changes, "todo")
    if h:
        s.add("maintainability", "TODO, HACK or workaround added (" + ", ".join(h) + ")", 2)
    h = first_hits(changes, "suppress")
    if h:
        s.add("maintainability", "lint or type suppression added (" + ", ".join(h) + ")", 1)

    # selection
    ranked = sorted(LENS_ORDER, key=lambda l: (-s.score(l), LENS_ORDER.index(l)))
    chosen = [l for l in ranked if l == "requirements" or s.score(l) >= MIN_SCORE]
    note = None
    signal_lenses = [l for l in chosen if l != "requirements"]
    if not signal_lenses:
        weak = [l for l in ranked if l != "requirements" and s.score(l) >= 1][:2]
        chosen = chosen + (weak if weak else ["tests"])
        note = "no strong signals; running the closest weak matches"
        if "tests" in chosen and not s.reasons["tests"]:
            s.add("tests", "fallback: default lens when nothing else matched", 1)
    # requirements goes last, others by rank, then cap total
    body = [l for l in ranked if l in chosen and l != "requirements"]
    body = body[: max(0, max_lenses - 1)]
    selected = body + ["requirements"]
    result = {
        "verdict": "review",
        "reason": "code or config changed",
        "stats": stats,
        "lenses": [
            {"name": l, "file": "lenses/%s.md" % l, "score": s.score(l), "why": s.why(l)} for l in selected
        ],
        "not_selected": {l: s.score(l) for l in LENS_ORDER if l not in selected and s.score(l) > 0},
    }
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
    ap = argparse.ArgumentParser(description="Whiplash triage")
    ap.add_argument("--base", help="base ref to diff against (default: auto-detect)")
    ap.add_argument("--diff", help="read a unified diff from this file, or '-' for stdin")
    ap.add_argument("--max-lenses", type=int, default=DEFAULT_MAX_LENSES)
    args = ap.parse_args(argv)

    if args.diff:
        text = sys.stdin.read() if args.diff == "-" else open(args.diff, encoding="utf-8", errors="replace").read()
        base = None
    else:
        base = args.base or detect_base()
        if not base:
            print(json.dumps({"verdict": "error", "reason": "could not detect a base branch; pass --base <ref>"}))
            return 2
        r = git("diff", "--no-color", "--no-ext-diff", base + "...HEAD")
        if r.returncode != 0:
            print(json.dumps({"verdict": "error", "reason": "git diff failed: " + r.stderr.strip()}))
            return 2
        text = r.stdout

    result = analyze(text, args.max_lenses)
    if base:
        result["base"] = base
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
