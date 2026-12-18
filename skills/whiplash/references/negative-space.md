# Negative-space pass

Most expensive bugs are not in the lines that changed. They are in the things that should have changed together with them and did not. A diff only shows what was touched, so you have to go looking for what was not.

Do this pass before the lenses. It takes a few targeted searches, not a repository read.

## Questions

1. **Companions.** What must change together with this diff? Check each of: config and environment variables in every deploy target, secrets and permissions (IAM, RBAC), migrations, feature flags, schema files and generated clients, docs and runbooks that describe the changed behavior, dashboards and alerts, CI steps, seed and fixture data, enum or switch handling elsewhere.
2. **Other users.** For every function, type, column, endpoint, event, flag or config key the diff changed or removed, search the repo for its other users. Anything found outside the diff is either fine or a finding; you only know after looking.
3. **Implicit changes.** What changed without being edited? Default values, ordering, nullability, error types and messages, timeouts, retry counts, serialization of dates and numbers, case sensitivity.
4. **Unenforced assumptions.** What does the new code assume that nothing guarantees? Input is present, list is non-empty, call is fast, caller is authenticated, row exists, clock is monotonic, config is set.
5. **Deploy-time reality.** During a rolling deploy old and new code run together against one database and one queue. What does each version do with data written by the other? What happens to messages and jobs already in flight?
6. **New failure paths.** For every new thing that can fail (network call, parse, lock, write), trace it to where the failure is handled and where a human would see it. A path that ends in a swallowed exception or a log line nobody reads is a finding only if the failure matters.
7. **Silent tests.** Which existing tests would still pass if the new logic were wrong? Which new tests only assert that the code does what the code does?

## How to search

- For each changed symbol: grep for its name, then read the call sites that are not in the diff.
- For each new config key or env var: grep for where it is defined and documented in every environment file.
- For each new external call: look for the timeout, the retry, the error handler, the metric.
- For each removed or renamed public thing: grep outside the repo's own source too (docs, scripts, other services in a monorepo).

## Output

Candidates from this pass go into the same pool as lens findings and face the same filter. Tag them `negative-space`.
