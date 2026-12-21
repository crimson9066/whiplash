# Negative-space pass

Most expensive bugs sit in files that did not change. Check what should have changed alongside the diff before running lenses.

## Search hop budgets

Bound every search so reviews stay fast and predictable:
- Max **2 hops** from changed symbols (hop 1: direct caller/consumer/config; hop 2: its caller/consumer).
- Max **5 call sites** read per symbol.
- Max **15 files** read total across the negative-space pass.

If a cap stops your search, record one line stating what you stopped checking (for example, `budget: stopped after 5/14 call sites of format_user`).

## Questions

1. **Companions.** What must change together with this diff? Check config and env vars in every deploy target, secrets and permissions (IAM, RBAC), migrations, feature flags, schema files, generated clients, docs/runbooks, alerts, CI steps, fixtures, and switch/enum handling.
2. **Other users.** For every changed, removed, or renamed function, type, column, endpoint, event, flag, or config key, search for other callers/consumers outside the diff.
3. **Implicit changes.** Check defaults, ordering, nullability, error types, timeouts, retries, serialization, and case sensitivity that shifted without direct edits.
4. **Unenforced assumptions.** Identify what new code assumes without a guarantee: input present, list non-empty, call fast, caller authenticated, row exists, clock monotonic, config set.
5. **Deploy-time reality.** During a rolling deploy, old and new versions share one database and queue. Check compatibility of rows, payloads, and in-flight jobs.
6. **New failure paths.** Trace each new network call, parse, lock, or write to where failure is handled and surfaced.
7. **Silent tests.** List existing tests that still pass if new logic breaks, and new tests that assert nothing meaningful.

8. **AI slop companions.** Check `references/anti-slop.md` section A: duplicated helpers, swallowed errors, invented config keys/fields, weakened checks, bloat, and unclaimed "fixed" claims in PR descriptions.

## How to search

- Start with `risk_map` entries from `triage.py`.
- Search each changed symbol; read up to 5 non-diff call sites.
- Search each new env var or config key across every deploy/env file.
- Check each new outbound call for timeout, retry, error handling, and observability.
- Search removed or renamed public fields across other packages in a monorepo.

## Output

Emit negative-space candidates in the same JSON schema from `references/fresh-eyes.md` with `"lens": "negative-space"`. They go through cross-lens synthesis and adjudication with all other candidates.
