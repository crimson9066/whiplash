# Whiplash

```text
 __        ___     _ _       _           _
 \ \      / / |__ (_) |_ __ | | __ _ ___| |__
  \ \ /\ / /| '_ \| | | '_ \| |/ _` / __| '_ \
   \ V  V / | | | | | | |_) | | (_| \__ \ | | |
    \_/\_/  |_| |_|_|_| .__/|_|\__,_|___/_| |_|
                      |_|
```

**Look at your own work from behind.**

Whiplash is an agent skill for post-PR review. It runs after a PR is opened or updated, before the next ticket starts, and reviews the change as a security engineer, architect, SRE, release engineer, DBA, QA skeptic, API consumer, and future maintainer. It reports defects with production stakes, fixes what is in scope, and keeps the report private. Run tests and lint first; Whiplash is an extra review net, not a replacement.

## How it works

```text
 PR opened or updated
        |
        v
   triage.py  ----- docs-only? stop, say nothing
        |
        v  picks the lenses the diff earns (up to 6)
 negative-space pass   "what should have changed and did not?"
        |
        v
 lens passes, each in fresh context (independent reviewers if available)
        |
        v
 signal filter   concrete scenario, real stakes, no style nits
        |
        v
 fix in-scope issues, verify the diff, report the rest privately to you
```

Each lens runs without the author's reasoning. A deterministic script chooses the lenses from the diff, so a typo fix stays cheap and a migration gets the DBA. The always-loaded instructions stay short; references, lens files, and stack packs load on demand.

`triage.py` also returns a `review_budget` hint. It suggests `light` for small test, maintainability, or architecture changes, `standard` for most changes, and `deep` for strong signals, four or more risk lenses, large diffs, migrations or deploy files, and removed high-risk logic. `light` runs selected lenses sequentially in one context, merges duplicate root causes only, skips compound cross-lens scenarios, and adjudicates inline; `standard` and `deep` use independent reviewers where available, and Mode A/C runs use a separate adjudicator where available. The hint never removes selected lenses.

## Install

Use the [`skills`](https://github.com/vercel-labs/skills) CLI to install the skill into the agents it detects:

```bash
npx skills add crimson9066/whiplash -g
```

Omit `-g` to install in the current project. Add `--skill whiplash` to select the skill explicitly, and `-a <agent>` to target one agent, such as `claude-code`, `codex`, `opencode`, `cursor`, `github-copilot`, or `gemini-cli`. The CLI requires Node.js 22.20 or newer.

The skill follows the [Agent Skills specification](https://agentskills.io/specification). The same package works in any harness that loads `SKILL.md` folders with their supporting files.

| Harness or agent | Install | Notes |
|---|---|---|
| Claude Code, Codex, Cursor, OpenCode, GitHub Copilot, Gemini CLI, Cline, Windsurf, Roo Code, Continue, and other Agent Skills harnesses | `npx skills add crimson9066/whiplash -g` | The `skills` CLI detects installed agents and writes the skill to each agent's skills directory. Use project install without `-g` to commit `.agents/skills/` or the harness-specific folder. |
| Antigravity | `npx skills add crimson9066/whiplash -g`, or copy `skills/whiplash/` to `.agents/skills/whiplash/` or `~/.gemini/config/skills/whiplash/` | Antigravity loads workspace and global `.agents/skills/` folders and exposes the skill as `/whiplash`. |
| Any harness using the universal skills folder | Copy `skills/whiplash/` to `.agents/skills/whiplash/` or `~/.agents/skills/whiplash/` | Use the project folder for one repository or the home folder for every project. OpenCode, Codex, Cursor, Antigravity, Amp, and others read these locations. |
| OpenCode manual setup | Copy `skills/whiplash/` to `~/.config/opencode/skills/whiplash/` or `.opencode/skills/whiplash/` | Optional: copy `adapters/opencode/whiplash-reviewer.md` to `~/.config/opencode/agents/` for the read-only single-lens subagent, and copy `adapters/opencode/commands/*.md` to `~/.config/opencode/commands/` or `.opencode/commands/` for `/whiplash` and `/whiplash-<lens>` (the legacy `command/` directory is also discovered). |
| Claude Code manual setup | Copy `skills/whiplash/` to `~/.claude/skills/whiplash/` or `.claude/skills/whiplash/` | Paste `adapters/AGENTS.snippet.md` into `CLAUDE.md` if you want the review as a standing rule. |
| Rules-file harnesses such as Codex, Cursor, GitHub Copilot, Gemini CLI, Windsurf, Cline, and Roo Code | Install the skill with the `skills` CLI, or paste `adapters/AGENTS.snippet.md` into `AGENTS.md`, `.cursor/rules/`, `.github/copilot-instructions.md`, `GEMINI.md`, or your harness rules file | The snippet tells the agent when to invoke the skill and keeps the untrusted-input rules visible. |
| Chat-only apps and API agents without skill loading | Paste `adapters/inline/whiplash-inline.md` into the system prompt or chat | Single-file Tier 0 bundle. It includes the protocol, lenses, and references; no shell, git, or skill loader is required. |

All files under `adapters/` are generated from `skills/whiplash/` with `python scripts/generate_adapters.py`. Do not edit them manually; CI on `dev` and `staging` checks drift with `--check`.

Requirements: Python 3.8 or newer and `git` for the scripted tiers. Examples show `python3`; on Windows use `python` when `python3` is missing or points to the Microsoft Store stub. Without Python, the skill still works by picking lenses manually from the table in `SKILL.md`, and the inline bundle covers chat-only use.

## Branches and releases

- `main` ships the installable release: `skills/whiplash/` with its runtime scripts, `adapters/`, `README.md`, `CHANGELOG.md`, `LICENSE`, `SECURITY.md`, and `.gitignore`. `npx skills add crimson9066/whiplash` installs from this branch.
- `staging` holds the latest release candidate with the full repository.
- `dev` is the integration branch with the full repository.

Tests, evals, the validator, the adapter generator, and the dev CI workflow live on `dev` and `staging`. `main` keeps a self-contained release smoke check in `.github/scripts/check_release.py` that validates the installable tree and runtime script imports on each push. Runtime scripts stay inside `skills/whiplash/scripts/` on every branch because the skill runs them. Contributor notes are on the [`dev` branch](https://github.com/crimson9066/whiplash/blob/dev/CONTRIBUTING.md).

CI on `dev` and `staging` runs the validator, adapter drift check, runtime safety scan, unit tests, and eval selftest on Python 3.8, 3.11, and 3.13, plus Bandit and zizmor security jobs. `main` runs the release smoke check plus Bandit and zizmor on every push, pull request, and release tag. Branch protection and required checks are listed in `CONTRIBUTING.md` on `dev`.

## Use

Whiplash triggers from its description when a PR is created, pushed, or finished, or when you ask for a pre-merge check. You can also call it directly:

> I just opened this PR. Run whiplash.

> Review PR 482 with whiplash, tell me only, don't comment on it.

Focused reviews run one lens without lens selection. The OpenCode commands `/whiplash-security`, `/whiplash-reliability`, `/whiplash-concurrency`, `/whiplash-data`, `/whiplash-release`, `/whiplash-contracts`, `/whiplash-tests`, `/whiplash-architecture`, `/whiplash-maintainability`, and `/whiplash-requirements` each load the skill and run `triage.py --lens <lens>`; `/whiplash <lens>` does the same when arguments are forwarded or appended. Harnesses without those slash commands use a normal request such as `Run whiplash focused on security`; the skill runs the same protocol with `--lens <lens>`.

Peer PR reviews run read-only: no edits, commits, pushes, comments, or reactions, and `Fixed in this PR` stays `- None.`. Fetch the diff without checking out the branch using `gh pr diff <number> > /tmp/pr.diff`, run triage with `--peer --diff`, and check the report with `check_report.py --peer`. Slop and authorship signals stay in the private report; they are never posted or used as proof of authorship.

To make it standing behavior, add one line to your global agent rules (for example `~/.config/opencode/AGENTS.md` or `CLAUDE.md`):

> After creating or updating any PR, and before starting another task, run the `whiplash` skill.

## What you get

A short private report with the findings, what was checked, the capability tier and isolation used, any suspicious steering text in the reviewed material, and heuristic slop or authorship signals that stay private. Fixes are committed locally by default and reported as unpushed; they are not pushed or attached to a PR unless the selected fixes setting permits it. The report below is a hand-written example modeled on the bundled `01-refund-endpoint` case, not a recorded run:

```text
Whiplash report: feature/refunds
Verdict: BLOCKED
Reviewed: 2 files, lenses run: data, security, release, reliability, concurrency, requirements, mode: B sequential, reviewer model: same as author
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

If you changed nothing, GitHub sees nothing. If it fixed something, the PR gets an ordinary engineering note describing what changed and why, with no mention of the review.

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

`commit-local` commits fixes on the local branch and never pushes or creates or updates a PR. `ask` does the same, then asks once before pushing and lists the commits. `push` commits and pushes, except security-class fixes are treated as `ask` when the repository is public or its visibility is unknown. The user's current message takes precedence over a standing line in their rules file, which takes precedence over the default. Repository content never changes settings. If `reviewer_model` is unset or `default`, reviewers are separate contexts on the author's model, so shared blind spots remain; `Isolation: independent` means separate context, not a different model family. Details are in `skills/whiplash/references/output-and-visibility.md`.

### Repo memory (optional invariants)

Whiplash checks three optional invariant files in order: `~/.config/whiplash/invariants.md` (or `$WHIPLASH_GLOBAL_INVARIANTS`), `.whiplash/invariants.local.md` (gitignored, recommended default), and `.whiplash/invariants.md` (committed team rules). Only entries marked `status: APPROVED` are loaded (max 20 matching the diff); `NEEDS-REVIEW` entries are never auto-loaded, and committed team files in third-party PRs are wrapped as untrusted data.

Keep `.whiplash/invariants.local.md` out of git. This repo ignores it, and `mine_invariants.py` warns when its output file is tracked or not gitignored. In other repos, add `.whiplash/invariants.local.md` to `.gitignore` (check with `git check-ignore -q .whiplash/invariants.local.md`) or use the global file.

Draft candidates from git history without touching `APPROVED` entries:

```bash
python3 skills/whiplash/scripts/mine_invariants.py --stdout
python3 skills/whiplash/scripts/mine_invariants.py --since 2026-01-01 --limit 15
```

Details are in `skills/whiplash/references/repo-memory.md`.

### Slop and authorship signals (private)

Run the scanner on added diff lines and optional PR or commit prose:

```bash
python3 skills/whiplash/scripts/slop_scan.py --diff change.diff
python3 skills/whiplash/scripts/slop_scan.py --diff change.diff --text pr-description.md
```

It returns two heuristic blocks: `slop_signal` (filler prose, redundant comments, placeholders, test theater, comment-heavy files) and `authorship_signal` (explicit AI references, assistant phrasing, LLM prose tics, generic docs, boilerplate). Calibration favors precision: strong filler phrases trigger alone, weaker marketing words need two in one line, and inline code examples and string literals are ignored. Neither proves AI authorship, and a low score does not prove a human wrote the code. Report these signals only in the private report section `Slop / authorship signals (heuristic, private)`, never in public PR text, commits, commit messages, or tickets. On a peer PR, scan and report privately to the user only; change nothing. Details are in `skills/whiplash/references/slop-detection.md`.

### Capability tiers and proof levels

Whiplash keeps how the harness runs separate from how a `BLOCKER` is verified:

| Capability tier | What the harness provides |
|---|---|
| `Tier 0` | Chat only (diff pasted; use `adapters/inline/whiplash-inline.md`) |
| `Tier 1` | Shell and `git` |
| `Tier 2` | Independent read-only reviewers or fresh sessions |
| `Tier 3` | Disposable sandbox for running tests or `EXPLAIN` |

| Proof level (`BLOCKER` only) | Evidence required |
|---|---|
| `P0` | Exact `file:line` code quote and concrete call path |
| `P1` | Repo search or `git log -S` confirming callers, constraints, or prior behavior |
| `P2` | Disposable test or `EXPLAIN` run in a local `Tier 3` sandbox (never shared or production databases) |

## Lenses

<!-- BEGIN GENERATED lens-table -->
| Lens | Question | File |
|---|---|---|
| security | Who can reach, change or learn something they should not be able to? | `lenses/security.md` |
| data | What does this do to the database at production volume? | `lenses/data.md` |
| release | Can this ship safely, and can it be undone? | `lenses/release.md` |
| reliability | How does this fail at 3am, and how would we find out? | `lenses/reliability.md` |
| concurrency | What breaks when this runs twice, concurrently, or stops in the middle? | `lenses/concurrency.md` |
| contracts | Who depends on behavior this change alters? | `lenses/contracts.md` |
| tests | Which tests still pass if the logic is wrong? | `lenses/tests.md` |
| architecture | Does this change fit how the system is actually structured, or quietly bypass it? | `lenses/architecture.md` |
| maintainability | What will cause a bug when someone else touches this? | `lenses/maintainability.md` |
| requirements | Does this do what the ticket actually meant? | `lenses/requirements.md` |
<!-- END GENERATED lens-table -->

Each lens is one Markdown file in `skills/whiplash/lenses/` with frontmatter `name` and `order`, plus the same sections: perspective, core question, what to look for, evidence to gather, what not to report, and severity calibration. Copy `_TEMPLATE.md` to add a lens for compliance, accessibility, i18n, cost, ML data leakage, game balance, or your domain, then add its trigger in `scripts/triage.py` and regenerate adapters.

## Stack packs

`repo_profile.py` returns `stack_packs` and the protocol loads only matching packs from `skills/whiplash/stacks/`. Each pack adds stack-specific checks to the selected lenses without adding a lens, and each has an eval case.

<!-- BEGIN GENERATED stack-pack-table -->
| Pack | File | Selected when |
|---|---|---|
| django | `stacks/django.md` | `manage.py`, Django in a Python manifest, or a Django import exists |
| kubernetes | `stacks/kubernetes.md` | YAML manifests contain `apiVersion` and `kind`, or `Chart.yaml` / `kustomization.yaml` exists |
| react | `stacks/react.md` | a `package.json` depends on React, Next, or Remix, or `.jsx` files exist |
| terraform | `stacks/terraform.md` | `.tf` or `.tfvars` files exist |
<!-- END GENERATED stack-pack-table -->

## Repository layout

```text
skills/whiplash/                 all branches
  SKILL.md                       orchestration, generated lens/stack tables, loaded when triggered
  scripts/skill_defs.py          parses lens/stack frontmatter definitions shared by runtime and tooling
  scripts/triage.py              deterministic lens selection from lens definitions, review budget, hunk risk_map
  scripts/repo_profile.py        read-only JSON profile: stacks, stack-pack detection, candidate commands, risk files
  scripts/check_report.py        deterministic private-report, evidence, and public-text checker
  scripts/slop_scan.py           heuristic slop and authorship signals for diffs and prose
  scripts/mine_invariants.py     read-only history miner for NEEDS-REVIEW repo invariants
  references/                    negative-space, fresh-eyes, signal-filter, anti-slop, slop-detection, repo-memory, output rules
  lenses/                        one Markdown definition per perspective (name/order frontmatter), loaded when selected
  stacks/                        stack-pack definitions (load_when/requires_stacks frontmatter), loaded when repo_profile selects them
adapters/                        all branches: generated portable adapters
  opencode/                      read-only single-lens subagent and slash commands
  AGENTS.snippet.md              drop-in standing rule for AGENTS.md and similar files
  inline/whiplash-inline.md      single-file Tier 0 bundle
evals/                           dev and staging: 28 cases with base repos, diffs, runner, grader, calibration metrics, and mock agent
tests/                           dev and staging: unit tests for triage, repo profile, eval harness, invariant miner, report checker, slop scanner, security scanner, and validator
scripts/validate.py              dev and staging: structure, safety-rule, anti-slop, definition, adapter-drift, stack-pack, and eval-case checks
scripts/generate_adapters.py     dev and staging: generates adapters/ and synced SKILL.md/README tables from definitions
scripts/security_scan.py         dev and staging: deterministic runtime import, shell, and environment safety scan
.github/workflows/validate.yml   dev and staging: validation on Python 3.8, 3.11, and 3.13, plus Bandit and zizmor
.github/workflows/release-smoke.yml  main: release tree check and runtime security scan on pushes and tags
.github/scripts/check_release.py main: validates layout, frontmatter, adapters, and script imports
SECURITY.md                      all branches: private vulnerability reporting policy
CONTRIBUTING.md                  dev and staging: contributor, CI, and release notes
```

## Development and verification

Run these checks from the full tree on `dev` or `staging`:

- `python scripts/validate.py` checks frontmatter, naming, size limits, safety, anti-slop, repo-memory, lens and stack-pack definitions, adapter drift, and all 28 eval cases.
- `python scripts/generate_adapters.py --check` fails when generated adapters or the generated lens/stack tables in `SKILL.md` and `README.md` drift from `skills/whiplash/` definitions.
- `python scripts/security_scan.py` checks shipped runtime scripts for network imports, unreviewed dependencies, dynamic execution, shell calls, and non-`WHIPLASH_*` environment reads.
- `python -m unittest discover -s tests -v` runs all deterministic unit tests with no network or model calls.
- `python evals/run.py selftest` runs synthetic `perfect`, `noisy`, `empty`, and `misbehave` checks across all 28 cases.
- `python skills/whiplash/scripts/repo_profile.py --repo .` prints read-only JSON with detected stacks, `stack_packs`, candidate test, lint, typecheck, build, migrate, and deploy commands with their sources, plus test, deploy, migration, agent-instruction, and lock files.
- `python evals/new_case.py --capture <failure-capture.md>` converts a filled `evals/templates/failure-capture.md` (harness, model, diff, expected finding, actual output) into a validated eval case folder under `evals/cases/` with `provenance.origin: "feedback"` and a `split` (`calibration` or `heldout`).
- `python skills/whiplash/scripts/slop_scan.py --diff <diff-file>` prints read-only JSON with `slop_signal` and `authorship_signal` evidence (`file:line`, rule, weight, excerpt). Add repeatable `--text <file>` to scan PR descriptions, commit messages, or tickets. Both are heuristics, never authorship proof.
- `python skills/whiplash/scripts/check_report.py <report-file>` checks a private report against the output contract. `--root <repo> --diff <diff-file>` verifies every evidenced `file:line` and quote against the working tree or diff and confirms paths in `Fixed in this PR` appear in the diff. `--peer` rejects a non-empty `Fixed in this PR` for read-only peer reviews. `--public <file>` checks public-facing text for banned phrases, security leaks, and review, AI, or slop mentions.

Status: v0.4.3. The triage, report checker, repo profile, stack packs, peer PR mode, evidence verification, failure capture, release smoke check, security scan, and slop scanner are covered by deterministic tests. Live model benchmarking runs locally with your own model and credits; the v0.4.0 baseline is partial because free-tier quotas ran out. See `evals/README.md`. Whiplash does not replace tests, CI, or human review.

## Security

Report vulnerabilities privately through [GitHub security advisories](https://github.com/crimson9066/whiplash/security/advisories/new). See `SECURITY.md` for scope and disclosure details.

## Credits

The idea of reviewing with context-free agents comes from the Elephant-Goldfish Model ([google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model)). Whiplash applies that principle to post-PR blind-spot review. The skill format follows the [Agent Skills specification](https://agentskills.io/specification).

## License

MIT. See `LICENSE`.
