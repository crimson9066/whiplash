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

With the [`skills`](https://github.com/vercel-labs/skills) CLI (OpenCode, Claude Code, Cursor, Codex and many more):

```bash
npx skills add <your-github-username>/whiplash -g
```

Manual, for OpenCode (global):

```bash
git clone https://github.com/<your-github-username>/whiplash
cp -R whiplash/skills/whiplash ~/.config/opencode/skills/whiplash
```

Claude Code reads `~/.claude/skills/`, and OpenCode also reads `~/.claude/skills/` and `~/.agents/skills/`. Use the project path (`.opencode/skills/`, `.claude/skills/`) to install per repository.

Requirements: Python 3.8+ for the triage script (standard library only) and `git`. Without Python the skill still works; the agent picks lenses by hand from the table in `SKILL.md`.

Optional: copy `adapters/opencode/whiplash-reviewer.md` to `~/.config/opencode/agents/` for a read-only reviewer subagent. Check it against your OpenCode version's agent documentation before relying on it.

## Use

Whiplash triggers from its description when a PR is created, pushed or finished, or when you ask for a pre-merge check. You can also call it directly:

> I just opened this PR. Run whiplash.

> Review PR 482 with whiplash, tell me only, don't comment on it.

To make it standing behavior, add one line to your global agent rules (for example `~/.config/opencode/AGENTS.md`):

> After creating or updating any PR, and before starting another task, run the `whiplash` skill.

## What you get

A short private report with the findings, what was checked, the capability tier and isolation used, and any suspicious steering text found in reviewed material. Fixes are committed locally by default and reported as unpushed; they are not pushed or attached to a PR unless the selected fixes setting permits it. This is an illustrative, hand-written example modeled on the bundled `01-refund-endpoint` case, not a recorded run:

```
Whiplash report: feature/refunds
Reviewed: 2 files, lenses run: data, security, release, reliability, concurrency, requirements

Fixed in this PR
- Refund endpoint trusted any logged-in user [BLOCKER] - added ownership check, tests

Not fixed (your call)
- Retry can refund twice [BLOCKER, confirmed]
  scenario: gateway timeout -> client retries -> second refund issued; commit failure after the call leaves money out and DB unchanged
  evidence: app/routes/refunds.py:17-23
  smallest fix: idempotency key from order id + request id, write the intent row before calling payments
  why left: needs your decision on the payments API contract
- Non-concurrent index build on orders [SHOULD-FIX, likely]
  ...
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

Draft candidates from git history without touching `APPROVED` entries:

```bash
python3 skills/whiplash/scripts/mine_invariants.py --stdout
python3 skills/whiplash/scripts/mine_invariants.py --since 2026-01-01 --limit 15
```

Details in `skills/whiplash/references/repo-memory.md`.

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
  SKILL.md                   orchestration, ~64 lines, always loaded when triggered
  scripts/triage.py          deterministic lens selection and hunk risk_map from the diff
  scripts/mine_invariants.py read-only history miner for NEEDS-REVIEW repo invariants
  references/                negative-space, fresh-eyes, signal-filter, anti-slop, repo-memory, output rules
  lenses/                    one file per perspective, loaded only when selected
adapters/opencode/           optional read-only reviewer subagent
evals/                       18 cases with base repos, real diffs, runner, grader, and mock agent
tests/                       unit tests for triage, eval harness, invariant miner, and validator
scripts/validate.py          structure, safety-rule, anti-slop, and eval-case checks used in CI
```

## Testing and honesty

- `python3 scripts/validate.py` checks frontmatter, naming, size limits, file references and lens structure.
- `python3 -m unittest discover -s tests` tests the triage rules against four real diffs and a set of targeted rules.
- `evals/` holds diffs with planted defects, a clean change and a style-only change, with expected results. The last two measure restraint, which matters as much as recall.

Status: v0.1.0. Triage is mechanically tested. The reviewing behavior depends on the model and harness and has not yet been benchmarked across models; eval runs and reports are very welcome. Triage is regex-based, so it is a cheap router, not an analyzer: it can miss a signal, which is why the agent may add a lens by judgment, and it can over-select, which the signal filter is there to absorb. Whiplash does not replace tests, CI, or human review.

## Credits

The idea of reviewing with context-free agents comes from the Elephant-Goldfish Model ([google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model)); Whiplash applies the principle to post-PR blind-spot review. The skill format follows the [Agent Skills specification](https://agentskills.io/specification).

## License

MIT. See `LICENSE`.
