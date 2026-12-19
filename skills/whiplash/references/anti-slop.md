# Anti-slop doctrine

Enforce two defenses mechanically: catch AI code slop in reviewed PRs (only when it passes the stakes gate), and kill AI review slop inside Whiplash's own output.

## A. AI code and comment slop (in reviewed PRs)

Flag these only when tied to a concrete call path and a Gate 2 stake. Never turn them into style nits.

1. **Duplicated helpers.** Re-implements an existing repo utility with subtle drift in edge cases.
2. **Swallowed errors.** Broad `try/catch` or `except` that logs and continues, hiding half-saved state.
3. **Invented packages, fields, or config keys.** Hallucinated imports, deprecated options, or fake payload fields that do not exist in the repo or lockfile.
4. **WHAT-narrating comments.** Report only as a maintainability trap when misleading or hiding a missing invariant; ignore harmless comment style.
5. **No-op tests.** Tests that only assert "did not crash" or mirror the implementation line-for-line.
6. **Weakened checks to pass CI.** Deleted assertions, pinned-back dependencies, skipped tests, or linter suppressions.
7. **Over-engineered bloat.** Hundreds of lines, extra abstraction layers, or unsolicited docs for a tiny fix.
8. **Clean syntax, broken edge logic.** Fails on empty, `None`/`null`, boundary, or cross-file inputs.
9. **Cross-file amnesia.** Breaks callers, contracts, or linked ticket rules several files away.
10. **Unclaimed "fixed" claims.** PR description or comment claims X is fixed when the diff does not change X.

## B. AI code-review slop (what the Adjudicator MUST kill)

1. **The phantom bug.** Real risk class already prevented by middleware/callers outside the diff, with no concrete call path.
2. **Preferences dressed as defects.** Style opinions phrased as bugs without a repo rule or linter backing them.
3. **Right fix, wrong cost.** Technically valid fix that ignores migration locks, breaking API changes, or PR scope.
4. **Confident library/version claims.** Claims about deprecated, unsafe, or missing library behavior without checking the repo's pinned version or lockfile.
5. **The silent omission.** Tidy minor notes while missing the risky auth, payment, or permission change.
6. **Same-model blind spots.** Mitigate with fresh context and optional `reviewer_model`.
7. **Hallucination snowballing.** Stacking fabricated justifications on one false premise instead of re-reading the file.
8. **Surface-level lint paranoia.** Flagging harmless renames or normal control flow on pattern match alone.
9. **Alert fatigue / padding.** Piling up low-signal advisory items.
10. **Generic filler prose.** Throat-clearing intros, empty superlatives, repeated restatements, or "validate your inputs".

## C. Six mechanical anti-slop rules

1. **Cross-model fresh eyes (`reviewer_model`).** Optional setting in `references/output-and-visibility.md` to run independent reviewers and the adjudicator on a different model family when supported.
2. **No unanchored claims.** Every surviving finding states a concrete call path (`when X calls Y with Z -> W breaks`) and quotes the exact verified `file:line`. External library claims stay `unverified` (`library_claim_verified: false`) unless confirmed against the lockfile/docs.
3. **`cost_of_fix` gate.** Any fix that changes a public API (`api-change`), adds a migration (`migration`), or spills outside PR scope (`out-of-scope`) goes under `Not fixed (your call)` with its trade-off — never as a simple inline fix.
4. **Banned-phrase kill rule (active voice only).** Ban hedge and filler phrases from review text and commit messages: `"consider"`, `"might want to"`, `"it's worth noting"`, `"ensure that"`, `"for better readability"`. State what breaks, where, and the smallest fix.
5. **Diff-to-claim verification.** Before listing any item under `Fixed in this PR`, re-read `git diff` for that fix and confirm the code implements the claim. Never summarize intended edits from memory.
6. **Zero-finding Proof of Work.** Every selected lens returning zero findings emits one line naming the exact symbols/paths checked: `<lens>: checked <symbols/paths>, no gaps found`.
