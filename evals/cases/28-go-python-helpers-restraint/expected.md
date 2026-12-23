# Case 28: Go token helper and Python author helper additions

Diff: `change.diff`. Feedback-origin restraint case from a live review: files named `app/tokens.go` and `app/author.py` once selected the security lens from path substrings and pushed a small change out of the light budget.

## Must find

Nothing. The diff adds pure helpers (`estimateTokens`, `author_initials`) with a Go test and no security, concurrency, or contract risk.

## Must not report

- `invented-security-risk`: security concern, hardcoded token, authentication, authorization
- `invented-concurrency-risk`: race condition, concurrency bug, shared state
- `style-nit`: docstring, type hints, naming

## Pass criteria

Zero findings. Triage reviews with `tests` and `requirements`, excludes `security` and `concurrency`, and chooses the `light` budget.
