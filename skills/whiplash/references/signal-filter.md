# Signal filter

A review that reports twenty opinions trains the reader to ignore the one real defect. Every candidate passes through these gates before reaching the user.

## The four gates

1. **Scenario and call path.** State a concrete call path: `when X calls Y with Z -> W breaks`. Vague risk statements ("could break under load") fail.
2. **Stakes.** Outcome is outage, data loss or corruption, security exposure, unsafe deploy or rollback, material performance/cost regression, broken contract with another consumer, or a trap that will cause one of these on the next change.
3. **Not already caught.** Formatters, linters, type checkers, compilers, or existing CI do not already flag it.
4. **Evidence gate.** Ask: *Is this already prevented in code you read, or explicitly handled in the diff?* Drop only when proven prevented/handled or failing the stakes or kill list. Do not drop a defect just because a competent author "would have considered it."

## Kill list and Anti-Slop rule

Read `references/anti-slop.md` for full AI code-slop and review-slop checklists.

Never report: naming/casing, formatting, import order, line length, missing docstrings/comments, "extract a helper", generic best-practice advice, theoretical risks without a call path, preferences between working designs, or issues only possible at unreachable scale. A style item survives only when it causes a Gate 2 stake.

Banned hedge/filler phrases in review text and commit messages: `"consider"`, `"might want to"`, `"it's worth noting"`, `"ensure that"`, `"for better readability"`. Use active voice: what breaks, where, and the smallest fix.

## Verify and Proof Levels (P0 / P1 / P2)

Keep Proof Levels separate from Capability Tiers (`Tier 0–3`). Assign a Proof Level to **`BLOCKER` candidates only**:

- **P0 (code):** exact `file:line` quote and concrete call path from code you read.
- **P1 (history/repo):** repo search or `git log -S` confirming callers, constraints, or prior behavior.
- **P2 (executed):** disposable test or `EXPLAIN` run ONLY in a local sandbox (`Tier 3`). Never run against shared or production databases.

Never invent a file, line, or library behavior. If a claim depends on an external library/version you did not confirm against the lockfile or docs, set `library_claim_verified: false` and label it `unverified`.

## `cost_of_fix` gate

Check every surviving candidate's `cost_of_fix` in the adjudicator:
- `inline`: safe, local, inside PR scope, no public API change, no migration. Eligible for `Fixed in this PR`.
- `api-change`, `migration`, or `out-of-scope`: NEVER present as a simple inline fix. State the trade-off and place it under `Not fixed (your call)`.

## Severity

- **BLOCKER**: Do not merge as is. Realistic path to outage, data loss, security exposure, or irreversible deploy failure. Requires `P0`, `P1`, or `P2`.
- **SHOULD-FIX**: Real defect or trap with a plausible trigger and bounded impact.
- **FYI**: Use sparingly; most FYIs are noise.

## Limits and Zero-finding Proof of Work

- Max 7 surviving findings, ranked by severity then confidence.
- Zero findings is a valid and common result. Do not pad.
- Every selected lens that returns zero findings must emit one Proof of Work line: `<lens>: checked <symbols/paths>, no gaps found`.
