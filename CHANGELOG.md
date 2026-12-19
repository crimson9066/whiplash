# Changelog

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
