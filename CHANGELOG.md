# Changelog

## Unreleased - Phase 4
- Added optional repo-specific memory (`skills/whiplash/references/repo-memory.md`) with three lookup locations (global, local gitignored `.whiplash/invariants.local.md`, and team `.whiplash/invariants.md`), hard `NEEDS-REVIEW` exclusion, untrusted-data wrapping for third-party PRs, and a 20-entry cap.
- Wired matching `APPROVED` invariants into `SKILL.md` and `references/fresh-eyes.md`.
- Added read-only history miner `skills/whiplash/scripts/mine_invariants.py` that drafts `NEEDS-REVIEW` candidates from revert/hotfix/rollback/security/regression commits, sanitizes commit messages, clusters duplicates by path prefix, and preserves `APPROVED` entries.
- Added `tests/test_mine_invariants.py`, extended `scripts/validate.py` for repo-memory rules, and fixed the minor `ResourceWarning` in `tests/test_triage.py:50`.

## Unreleased - Phase 3
- Upgraded `triage.py` to v2: scans added and removed lines, inspects CI/config/Dockerfile/agent-instruction/SVG files, adds hunk-level `risk_map`, uses `git diff --name-status -z -M` for renames/deletions, strips comments before noisy pattern matching, expands deploy/contract/non-payment-concurrency triggers, and makes `requirements` conditional outside `max_lenses`.
- Resolved all 8 Phase 3 triage xfails (`05`, `06`, `08`, `09`, `10`, `12`, `17`, `18`) with zero restraint regressions.
- Upgraded review protocol: independent read-only adjudicator, evidence gate (replacing Gate 4), Proof Levels (`P0`/`P1`/`P2`) for `BLOCKER`s separate from Capability Tiers (`Tier 0–3`), gated cross-lens synthesis, search hop budgets, dirty-tree guard (`git status --porcelain`), optional `reviewer_model`, and structured JSON lens output.
- Added `references/anti-slop.md` and wired the six mechanical Anti-Slop rules into `SKILL.md`, references, `adapters/opencode/whiplash-reviewer.md`, and `scripts/validate.py`.
- Extended `scripts/validate.py` with cross-file consistency (`lenses/` ↔ `SKILL.md` ↔ `LENS_ORDER` ↔ `triage.py` triggers) and added Phase 3 triage unit tests.

## Unreleased - Phase 2
- Migrated the four legacy eval cases and added 14 new cases (18 total) with real `base/` trees, git-generated diffs, `case.json` ground truth, and exact diff evidence in `expected.md`.
- Added vendor-neutral eval runner and offline grader (`evals/run.py`), `gh` stub (`evals/tools/gh`), and synthetic `mock_agent.py`.
- Extended `tests/test_triage.py` with xfail handling across all 18 cases, added `tests/test_evals.py`, extended `scripts/validate.py`, and updated CI to run `selftest`.

## Unreleased - Phase 1
- Added untrusted-input handling, private suspicious-content reporting, configurable fix delivery and security-aware visibility rules.
- Added capability and isolation reporting plus validation for safety rules and harness-neutral wording.

## 0.1.0
- Initial release: orchestrating skill, deterministic triage, ten lenses, negative-space pass, fresh-eyes protocol, signal filter, private/transparent/file output modes.
- Eval diffs for recall (planted defects), restraint (clean and style-only changes) and the skip gate.
