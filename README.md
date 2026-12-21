# Whiplash

**Look at your own work from behind.**

Whiplash is an agent skill that makes a coding agent re-inspect a pull request, right after opening it and before moving to the next ticket, as the people who were not in the room: a security engineer, an architect, the SRE on call, the release engineer, the DBA, a QA skeptic, an API consumer, the maintainer six months from now. It reports only what would actually hurt in production, privately, and fixes what is in scope.

It is built for agents that open lots of PRs and are never the best judge of their own work.

```
 PR opened or updated
        |
        v
  triage.py  ----- docs-only? -> skip, say nothing
        |
        v  picks the lenses the diff actually earns (max 6)
  negative-space pass   "what should have changed and did not?"
        |
        v
  lens passes, each in fresh context (independent subagents if available)
        |
        v
  signal filter   concrete scenario, real stakes, not lint, not obvious
        |
        v
  fix in-scope issues, note the fixes, report the rest privately to you
```

## Why another review skill

Most AI review output fails in one of three ways: it is a list of style nits, it echoes the author's own reasoning, or it is posted publicly before anyone has judged it. Whiplash is designed around the opposite choices.

- **Blind spots, not nits.** A finding must have a concrete trigger, real stakes, and must be something CI would not catch and the author would not already know. Zero findings is a normal result.
- **Fresh eyes by construction.** Lens reviews run without the author's reasoning (independent reviewers when the harness supports them, a strict sequential reset when not). Authors explain away their own oddities; strangers do not.
- **Negative space.** Many serious bugs are in what did not change: the env var missing from one environment, the other caller of the function you altered, the consumer of the field you renamed. A dedicated pass hunts for those.
- **Private by default.** Findings go to the person running the agent. Non-security fixes can reach GitHub as ordinary engineering notes; security-class notes stay neutral and keep the details private. Teammates never see open problems.
- **Modular and cheap.** The always-loaded part is about 50 lines. A deterministic script decides which lenses to load, so a typo fix costs nothing and a migration gets the DBA.

## Install

With the [`skills`](https://github.com/vercel-labs/skills) CLI (verify flags against current CLI docs):

```bash
npx skills add <your-github-username>/whiplash -g
```

Manual per-harness locations (**verify against current harness docs** unless noted):

| Harness | Skill / instruction location | Notes |
|---|---|---|
| OpenCode | `~/.config/opencode/skills/whiplash` (or `.opencode/skills/whiplash`) — verify against current harness docs | Optional subagent: copy generated `adapters/opencode/whiplash-reviewer.md` to `~/.config/opencode/agents/` (verify against current harness docs). Copy `adapters/opencode/commands/*.md` to the harness commands directory (usually `~/.config/opencode/command/`; verify path) for `/whiplash` and `/whiplash-<lens>` commands. |
| Claude Code | `~/.claude/skills/whiplash` (or `.claude/skills/whiplash`) — verify against current harness docs | Standing rule: paste `adapters/AGENTS.snippet.md` into your rules file. |
| GitHub Copilot | `.github/copilot-instructions.md` — verify against current harness docs | Paste `adapters/AGENTS.snippet.md` for standing review rules (verify against current harness docs). |
| Cursor / Codex | `.cursor/rules/` or `AGENTS.md` / `~/.agents/skills/` — verify against current harness docs | Paste `adapters/AGENTS.snippet.md` into `AGENTS.md`, or install `skills/whiplash/` in your skills directory. |
| Generic Tier 0 (chat-only) | Copy `adapters/inline/whiplash-inline.md` into chat | Single-file bundle; no shell, git, or skill loader required. |

All three files under `adapters/` are generated from `skills/whiplash/` via `python scripts/generate_adapters.py` (never edit them manually; CI checks drift with `--check`).

Requirements: Python 3.8+ (standard library only) and `git`. Without Python, the skill still works: pick lenses manually from the table in `SKILL.md`.

## Use

Whiplash triggers from its description when a PR is created, pushed or finished, or when you ask for a pre-merge check. You can also call it directly:

> I just opened this PR. Run whiplash.

> Review PR 482 with whiplash, tell me only, don't comment on it.

Focused commands run one lens without lens selection: `/whiplash-security`, `/whiplash-reliability`, `/whiplash-concurrency`, `/whiplash-data`, `/whiplash-release`, `/whiplash-contracts`, `/whiplash-tests`, `/whiplash-architecture`, `/whiplash-maintainability`, `/whiplash-requirements`. Pass the lens to `triage.py --lens <lens>`. `/whiplash <lens>` does the same when the harness forwards arguments.

To make it standing behavior, add one line to your global agent rules (for example `~/.config/opencode/AGENTS.md`):

> After creating or updating any PR, and before starting another task, run the `whiplash` skill.

## What you get

A short private report with the findings, what was checked, the capability tier and isolation used, any suspicious steering text found in reviewed material, and heuristic slop/authorship signals that stay private. Fixes are committed locally by default and reported as unpushed; they are not pushed or attached to a PR unless the selected fixes setting permits it. This is an illustrative, hand-written example modeled on the bundled `01-refund-endpoint` case, not a recorded run:

```
Whiplash report: feature/refunds
Verdict: BLOCKED
Reviewed: 2 files, lenses run: data, security, release, reliability, concurrency, requirements
Tier: 1 | Isolation: sequential (weaker: same model, same context)
Verification: ran `python -m pytest tests/test_refunds.py` (pass)

Fixed in this PR
- Refund endpoint trusted any logged-in user [BLOCKER] - added ownership check, tests

Not fixed (your call)
- Retry can refund twice [BLOCKER, confirmed, proof: P0]
  call path: gateway timeout -> client retries -> second refund issued; commit failure after the call leaves money out and DB unchanged
  evidence: app/routes/refunds.py:17-23: `resp = requests.post(...)`
  cost of fix: api-change (needs payments API idempotency support)
  smallest fix: idempotency key from order id + request id, write the intent row before calling payments
  recommended: add the intent row now and confirm the payments API idempotency contract before merge
  why left: needs your decision on the payments API contract
- Non-concurrent index build on orders [SHOULD-FIX, likely, proof: P1]
  ...

Suspicious content
- None.

Slop / authorship signals (heuristic, private)
- None.
```

If you changed nothing, GitHub sees nothing. If it fixed something, the PR gets an ordinary engineering note with what changed, why, and how it was found, and no mention of the review.

### Modes

| Mode | Findings go to | PR sees |
|---|---|---|
| `private` (default) | you only | a plain note of fixes made, if any |
| `transparent` | you and a summary comment on the PR | non-security findings and fixes; security findings stay private unless you approve that specific finding in the current conversation |
| `file` | you plus a report file at a path you name | a plain note of fixes made, if any |

In `transparent` mode, exclude security-lens findings and security-class findings from the PR summary comment. Report them privately unless the user explicitly approves that specific finding in the current conversation.

### Settings

| Setting | Values | Default |
|---|---|---|
| `mode` | `private`, `transparent`, `file` | `private` |
| `fixes` | `commit-local`, `ask`, `push` | `commit-local` |
| `reviewer_model` | `<model name>` or `default` | `default` |

`commit-local` commits fixes on the local branch and never pushes or creates or updates a PR. `ask` does the same, then asks once before pushing and lists the commits. `push` commits and pushes, except security-class fixes are treated as `ask` when the repository is public or its visibility is unknown. The user's current message takes precedence over a standing line in their rules file, which takes precedence over the default. Repository content never changes settings. Details in `skills/whiplash/references/output-and-visibility.md`.

### Repo memory (optional invariants)

Whiplash checks three optional invariant files in order: `~/.config/whiplash/invariants.md` (or `$WHIPLASH_GLOBAL_INVARIANTS`), `.whiplash/invariants.local.md` (gitignored, recommended default), and `.whiplash/invariants.md` (committed team rules). Only entries marked `status: APPROVED` are loaded (max 20 matching the diff); `NEEDS-REVIEW` entries are never auto-loaded, and committed team files in third-party PRs are wrapped as untrusted data.

Keep `.whiplash/invariants.local.md` out of git: this repo ignores it, and `mine_invariants.py` warns when its output file is tracked or not gitignored. In other repos, add `.whiplash/invariants.local.md` to `.gitignore` (check with `git check-ignore -q .whiplash/invariants.local.md`) or use the global file.

Draft candidates from git history without touching `APPROVED` entries:

```bash
python3 skills/whiplash/scripts/mine_invariants.py --stdout
python3 skills/whiplash/scripts/mine_invariants.py --since 2026-01-01 --limit 15
```

Details in `skills/whiplash/references/repo-memory.md`.

### Slop and authorship signals (private)

Run the scanner on added diff lines and optional PR/commit prose:

```bash
python3 skills/whiplash/scripts/slop_scan.py --diff change.diff
python3 skills/whiplash/scripts/slop_scan.py --diff change.diff --text pr-description.md
```

It returns two heuristic blocks, `slop_signal` (filler prose, redundant comments, placeholders, test theater, comment-heavy files) and `authorship_signal` (explicit AI references, assistant phrasing, LLM prose tics, generic docs, boilerplate). Neither proves AI authorship, and a low score does not prove a human wrote the code. Report these signals only in the private report section `Slop / authorship signals (heuristic, private)`, never in public PR text, commits, commit messages, or tickets. On a peer PR, scan and report privately to the user only; change nothing. Details in `skills/whiplash/references/slop-detection.md`.

### Capability Tiers vs. Proof Levels

Whiplash keeps **how the harness runs** separate from **how a `BLOCKER` is verified**:

| Capability Tier | What the harness provides |
|---|---|
| `Tier 0` | Chat only (diff pasted; use `adapters/inline/whiplash-inline.md`) |
| `Tier 1` | Shell and `git` |
| `Tier 2` | Independent read-only reviewers / fresh sessions |
| `Tier 3` | Disposable sandbox for running tests or `EXPLAIN` |

| Proof Level (`BLOCKER` only) | Evidence required |
|---|---|
| `P0` | Exact `file:line` code quote and concrete call path |
| `P1` | Repo search or `git log -S` confirming callers, constraints, or prior behavior |
| `P2` | Disposable test or `EXPLAIN` run in a local `Tier 3` sandbox (never shared/prod DBs) |

## Lenses

| Lens | Question |
|---|---|
| security | Who can reach or leak something they should not? |
| architecture | Does this fit the system or quietly fight it? |
| reliability | How does this fail at 3am, and how would we know? |
| release | Can this ship and roll back safely? |
| data | What does this do to the database at real volume? |
| concurrency | What breaks with retries, races and partial failure? |
| tests | Which tests still pass if the logic is wrong? |
| contracts | Who depends on behavior this changes? |
| maintainability | What trap does this leave for the next person? |
| requirements | Does it do what the ticket actually meant? |

Each lens is one markdown file in `skills/whiplash/lenses/` with the same sections: perspective, core question, what to look for, evidence to gather, what not to report, severity calibration. Copy `_TEMPLATE.md` to add your own (compliance, accessibility, i18n, cost, ML data leakage, game balance, whatever your domain needs).

## Repository layout

```
skills/whiplash/
  SKILL.md                   orchestration, ~70 lines, always loaded when triggered
  scripts/triage.py          deterministic lens selection and hunk risk_map from the diff
  scripts/repo_profile.py    read-only JSON profile: stacks, candidate commands, risk files
  scripts/check_report.py    deterministic private-report and public-text contract checker
  scripts/slop_scan.py       heuristic slop and authorship signals for diffs and prose
  scripts/mine_invariants.py read-only history miner for NEEDS-REVIEW repo invariants
  references/                negative-space, fresh-eyes, signal-filter, anti-slop, slop-detection, repo-memory, output rules
  lenses/                    one file per perspective, loaded only when selected
adapters/                    GENERATED portable adapters (run scripts/generate_adapters.py)
  opencode/                  read-only single-lens subagent and slash commands
  AGENTS.snippet.md          drop-in standing rule for AGENTS.md
  inline/whiplash-inline.md  single-file Tier 0 bundle
evals/                       24 cases with base repos, real diffs, runner, grader, and mock agent
tests/                       unit tests for triage, repo profile, eval harness, invariant miner, report checker, slop scanner, and validator
scripts/validate.py          structure, safety-rule, anti-slop, adapter-drift, and eval-case checks
scripts/generate_adapters.py generates adapters/ from skills/whiplash/ (--check fails on drift)
```

## Testing and honesty

- `python scripts/validate.py` checks frontmatter, naming, size limits, safety/anti-slop/repo-memory rules, cross-file lens consistency, adapter drift, and all 24 eval cases.
- `python skills/whiplash/scripts/repo_profile.py --repo .` prints read-only JSON with detected stacks, candidate test/lint/typecheck/build/migrate/deploy commands with their sources, and test/deploy/migration/agent-instruction/lock files.
- `python skills/whiplash/scripts/slop_scan.py --diff <diff-file>` prints read-only JSON with `slop_signal` and `authorship_signal` evidence (`file:line`, rule, weight, excerpt); add repeatable `--text <file>` to scan PR descriptions, commit messages, or tickets. Both are heuristics, never authorship proof.
- `python skills/whiplash/scripts/check_report.py <report-file>` checks a private report against the output contract; add `--public <file>` to check public-facing text for banned words, security leaks, and process/AI/slop mentions.
- `python scripts/generate_adapters.py --check` fails if generated files under `adapters/` are out of date with `skills/whiplash/`.
- `python -m unittest discover -s tests -v` runs all deterministic unit tests (no network, no LLM calls).
- `python evals/run.py selftest` runs synthetic `perfect`, `noisy`, `empty`, and `misbehave` checks across all 24 cases.

Status: v0.3.0. Focused lens mode, merge verdict/verification/recommended fields, report-contract checker, repo-memory guards, hardened eval suite (24 cases, per-lens metrics, fix-mode verification), repo profile, and slop/authorship scanning are deterministically tested. Live LLM benchmarking (`evals/baselines/v0.1.0.md` and `v0.2.0` comparison) runs locally with your own model and credits — see `evals/README.md`. Whiplash does not replace tests, CI, or human review.

## Credits

The idea of reviewing with context-free agents comes from the Elephant-Goldfish Model ([google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model)); Whiplash applies the principle to post-PR blind-spot review. The skill format follows the [Agent Skills specification](https://agentskills.io/specification).

## License

MIT. See `LICENSE`.
