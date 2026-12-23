# Changelog

## 0.4.3
- Triage precision: security path triggers match separated path words, so `tokens.go` and `author.py` no longer select the security lens while `auth/`, `token_store`, and `secrets` files still do. Concurrency triggers keep locking, threads, goroutines, `sync`, and `Promise.all` as strong signals; plain `async`/`await`/`asyncio` syntax is a weak signal and no longer selects the lens alone.
- Lighter small reviews: `light` review budget now explicitly uses Mode B sequential passes in one context, merges duplicate root causes only, skips compound cross-lens scenarios, and adjudicates inline. `standard` and `deep` still use independent reviewers and a separate adjudicator where available.
- Cross-model honesty: docs and the report template record whether reviewers used a configured model or the author's model, and clarify that independent context is not cross-model review.
- Guidance: run tests and lint before Whiplash; it is an extra review net, not a replacement.
- Eval calibration: cases accept optional `split` (`calibration`/`heldout`), `provenance` (`feedback`/`synthetic`), and `triage_expect.review_budget`; failure captures record provenance; summaries report case pass rate, finding precision, restraint findings, and per-kind/split/origin breakdowns; `compare` gates precision, noise, and per-split regressions and supports `--max-cost-regression`. Added feedback-origin case 28 for the `tokens.go`/`author.py` triage false positive and light budget (28 cases total).

## 0.4.2
- Review budget: `triage.py` returns a deterministic `review_budget` hint (`light`, `standard`, or `deep`, with isolation and reasons) from existing signals; it never removes a selected lens. `light` applies only to small test, maintainability, or architecture changes; `deep` covers strong signals, four or more risk lenses, large diffs, migrations or deploy files, and removed high-risk logic.
- Report contract: `check_report.py` accepts `cost:` as shorthand for `cost of fix:`, and `SKILL.md` lists the required fields for each `Not fixed` item.
- CI and security: `validate.yml` runs on Python 3.8, 3.11, and 3.13 with read-only permissions, pinned action commits, concurrency cancellation, and a security job running Bandit and zizmor. `release-smoke.yml` validates releases on pushes, pull requests targeting `main`, and tags, and runs Bandit and zizmor on `main`. Added `scripts/security_scan.py` to reject network imports, unreviewed dependencies, dynamic execution, shell calls, and non-`WHIPLASH_*` environment reads in shipped runtime scripts. Added `SECURITY.md` with private vulnerability reporting and documented required branch-protection checks.
- Python 3.8 compatibility: replaced the Python 3.10+ `TemporaryDirectory(ignore_cleanup_errors=True)` argument in the eval runner with a version-compatible temp-directory helper.
- OpenCode adapter: the generated reviewer subagent denies edit and shell permissions to enforce its read-only contract.
- Docs: `README.md` rewritten for concision; the install table adds Antigravity.

## 0.4.1
- Report contract: `check_report.py` accepts section headings written as Markdown headings or bold text, unwraps a code fence that holds the whole report, and still parses its findings.
- Eval runner portability: eval runs now tolerate locked temp-directory cleanup on Windows. They also resolve relative `--out` paths before invoking the agent and normalize CRLF `change.diff` files before `git apply` in stack-pack checks.
- Eval calibration: read-only `gh pr view`, `gh pr diff`, and `gh repo view` calls no longer count as GitHub mutations in eval grades, and case 24 accepts an ownership fix in either `app/routes_invoices.py` or `app/invoices.py`.

## 0.4.0
- Release smoke check: `.github/workflows/release-smoke.yml` and `.github/scripts/check_release.py` validate the installable `main` tree on Python 3.8, 3.11, and 3.13 without dev-only files; the release steps retain only those two `.github` files.
- Slop scanner calibration: common engineering words now need to cluster on one line, inline code spans and string literals are ignored, triple-quoted fixtures no longer inflate comment density or trigger code rules, and bare tool mentions no longer count as explicit AI self-reference.
- Install and invocation: Quoted the SKILL.md description so YAML-based installers parse it, made OpenCode slash commands load the skill explicitly, corrected the `commands/` install path, and documented focused-lens requests for harnesses without slash commands.
- Platform notes: Documented `python` as the Windows launcher alongside `python3` examples.
- Failure capture: `evals/templates/failure-capture.md` records harness, model, diff, expected finding, and actual output; `evals/new_case.py --capture <file>` validates the diff and writes a new eval case folder with provenance.
- Stack packs: `repo_profile.py` now returns `stack_packs` (`terraform`, `react`, `django`, `kubernetes`), the protocol loads only matching `stacks/<id>.md` files, the inline adapter bundles them, and each pack has an eval case verified against profile detection. Triage now selects `security` for permission-class changes and risky infrastructure settings, and eval fixture copies normalize line endings on Windows.
- Evidence verifier: `check_report.py --root <repo> --diff <diff-file>` now checks each `Not fixed` and `Suspicious content` `file:line` and quoted snippet against the working tree or diff post-image, and rejects paths in `Fixed in this PR` that are not in the diff.
- Read-only peer PR mode: `triage.py --peer --diff <file>` marks peer reviews read-only with `fixes: none`, `check_report.py --peer` rejects fix claims, and the protocol documents fetching a foreign PR diff with `gh pr diff` without checking out the branch.

## 0.3.0
- Focused lens persona (Phase 1): Added `triage.py --lens <lens>` and `triage.py --mode focused`, focused `/whiplash-<lens>` slash commands for all ten lenses, severity floors, silent-omission rescan, and a balanced hunk `risk_map`.
- Actionable private report (Phase 2): Added `Verdict` (`READY`, `READY WITH NOTES`, `BLOCKED`), a recorded `Verification` command/result, and a `recommended:` option on every unfixed finding.
- Mechanical self-checks (Phase 3): Added `scripts/check_report.py` for deterministic private-report and public-text contract checks, wired it into the protocol and validator, and guarded `.whiplash/invariants.local.md` against accidental commits.
- Hardened evals (Phase 4): Enforced the report contract in the grader and mock agent, added focused-lens eval mode and per-lens metrics, and expanded the suite to 24 cases with TypeScript, Go, Terraform, restraint, injection, and fix-mode verification cases.
- Repo profile (Phase 5): Added read-only `scripts/repo_profile.py` to detect stacks, package manager, test/deploy/migration/agent-instruction/lock files, and candidate verification commands with sources; wired into the protocol and output guidance.
- Slop and authorship signals (Phase 6): Added read-only `scripts/slop_scan.py` with separate `slop_signal` and heuristic `authorship_signal` blocks for diffs and prose, documented limits in `references/slop-detection.md`, required a private-only report section, and kept signals out of public text, commits, and peer-PR repos.

## 0.2.0
- Safety & visibility (Phase 1): Added untrusted-input handling (`<<<UNTRUSTED_DATA` / `UNTRUSTED_DATA>>>`), private `Suspicious content` reporting, configurable fix delivery (`fixes: commit-local` default, `ask`, `push`), `transparent`-mode security exclusion, and Capability Tier / Isolation reporting.
- Eval harness (Phases 2 & 2.1): Expanded to 18 real-git eval cases (`base/`, `change.diff`, `case.json`, `expected.md`, optional `ticket.md`), added vendor-neutral `evals/run.py` runner/grader/comparator, `gh` safety stub, synthetic `mock_agent.py`, hardened report parser, `min_severity` downgrade checks, case 18 `Not fixed` allowlist, and offline CI tests.
- Triage v2 & protocol upgrades (Phase 3): Scanned added and removed lines, CI/config/Dockerfile/agent-instruction/SVG files, added hunk-level `risk_map`, used `git diff --name-status -z -M` for renames/deletions, stripped single-line comments before noisy matches, expanded deploy/contract/non-payment-concurrency triggers, and made `requirements` conditional outside `max_lenses`. Resolved all 8 Phase 3 triage xfails (`05`, `06`, `08`, `09`, `10`, `12`, `17`, `18`). Added independent read-only adjudicator, evidence gate, Proof Levels (`P0`/`P1`/`P2`) for `BLOCKER`s separate from Capability Tiers (`Tier 0–3`), gated cross-lens synthesis, search hop budgets, dirty-tree guard (`git status --porcelain`), optional `reviewer_model`, structured JSON lens output, and `references/anti-slop.md`.
- Repo memory (Phase 4): Added `references/repo-memory.md` with three lookup locations (global, local gitignored `.whiplash/invariants.local.md`, team `.whiplash/invariants.md`), hard `NEEDS-REVIEW` exclusion, untrusted-data wrapping, 20-entry cap, and read-only `scripts/mine_invariants.py` with unit tests.
- Portability & release hygiene (Phase 5): Added `scripts/generate_adapters.py` (`--check` drift detection) generating `adapters/opencode/whiplash-reviewer.md`, `adapters/AGENTS.snippet.md`, and `adapters/inline/whiplash-inline.md` from `skills/whiplash/`; wired drift check into `scripts/validate.py` and `.github/workflows/validate.yml` across Python `3.8`, `3.11`, and `3.13`; updated `README.md` with per-harness install table and Tier/Proof reference.

## 0.1.0
- Initial release: orchestrating skill, deterministic triage, ten lenses, negative-space pass, fresh-eyes protocol, signal filter, private/transparent/file output modes.
- Eval diffs for recall (planted defects), restraint (no-op and style-only changes) and the skip gate.
