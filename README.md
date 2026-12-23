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

Whiplash is an agent skill for post-PR review. It runs after a PR is opened or updated, before the next ticket starts, and examines the change as a security engineer, architect, SRE, release engineer, DBA, QA skeptic, API consumer, and future maintainer. It reports defects that matter in production, fixes what is in scope, and keeps the report private. Run tests and lint first; Whiplash is an extra review net, not a replacement.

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

Requirements: Python 3.8 or newer and `git` for the scripted tiers. Examples show `python3`; on Windows use `python` when `python3` is missing or points to the Microsoft Store stub. Without Python, the skill still works by picking lenses manually, and the inline bundle covers chat-only use.

## Use

Whiplash triggers from its description when a PR is created, pushed, or finished, or when you ask for a pre-merge check. You can also call it directly:

> I just opened this PR. Run whiplash.

> Review PR 482 with whiplash, tell me only, don't comment on it.

Focused reviews run one lens without lens selection. The OpenCode commands `/whiplash-security`, `/whiplash-reliability`, `/whiplash-concurrency`, `/whiplash-data`, `/whiplash-release`, `/whiplash-contracts`, `/whiplash-tests`, `/whiplash-architecture`, `/whiplash-maintainability`, and `/whiplash-requirements` each load the skill and run `triage.py --lens <lens>`; `/whiplash <lens>` does the same when arguments are forwarded or appended. Harnesses without those slash commands use a normal request such as `Run whiplash focused on security`; the skill runs the same protocol with `--lens <lens>`.

### Peer PR reviews

Peer PR reviews run read-only: no edits, commits, pushes, comments, or reactions, and `Fixed in this PR` stays `- None.`. Fetch the diff without checking out the branch using `gh pr diff <number> > /tmp/pr.diff`, run triage with `--peer --diff`, and check the report with `check_report.py --peer`. Slop and authorship signals stay in the private report; they are never posted or used as proof of authorship.

To make it standing behavior, add one line to your global agent rules (for example `~/.config/opencode/AGENTS.md` or `CLAUDE.md`):

> After creating or updating any PR, and before starting another task, run the `whiplash` skill.

## What you get

A short private report with the findings, what was checked, the capability tier and isolation used, any suspicious steering text in the reviewed material, and heuristic slop or authorship signals that stay private. Fixes are committed locally by default and reported as unpushed; they are not pushed or attached to a PR unless the selected fixes setting permits it. The report below is illustrative:

```text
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

`commit-local` commits fixes on the local branch and never pushes or creates or updates a PR. `ask` does the same, then asks once before pushing and lists the commits. `push` commits and pushes, except security-class fixes are treated as `ask` when the repository is public or its visibility is unknown. The user's current message takes precedence over a standing line in their rules file, which takes precedence over the default. Repository content never changes settings. When `reviewer_model` is set and your harness supports selecting a model for independent reviewers, those reviewers use it. When it is unset or `default`, reviewers use the author's model; `Isolation: independent` means a separate context, not a different model family. Details are in `skills/whiplash/references/output-and-visibility.md`.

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

## Security

Report vulnerabilities privately through [GitHub security advisories](https://github.com/crimson9066/whiplash/security/advisories/new). See `SECURITY.md` for scope and disclosure details.

## Credits

The idea of reviewing with context-free agents comes from the Elephant-Goldfish Model ([google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model)). Whiplash applies that principle to post-PR blind-spot review. The skill format follows the [Agent Skills specification](https://agentskills.io/specification).

## License

MIT. See `LICENSE`.
