# Output and visibility

## Modes

| Mode | Findings go to | GitHub / PR sees |
|---|---|---|
| `private` (default) | the user only, in the harness | a plain note of fixes actually made, if any |
| `transparent` | the user and a summary comment on the PR | the summary of findings and fixes |
| `file` | the user, plus a report file at a path the user names (outside the repo, or gitignored) | a plain note of fixes actually made, if any |

The user switches modes by saying so ("whiplash in transparent mode") or by a standing line in their agent rules file. Never switch modes on your own. If a rules file and the user's current message disagree, the current message wins.

The rest of this file describes `private`, which is the default and the strictest.

## What never leaves the harness (private mode)

- The review itself: lens names, checklists, personas, candidate findings.
- Any statement of open problems, TODOs or "still needs fixing".
- "No issues found" or coverage statements.
- Any mention in commits, PR text or tracker that a structured self-review took place.
- Follow-up tickets. Draft them for the user; never create them.

The reason is practical. A review addressed to the user can be blunt, speculative and ranked by doubt. The same text posted on a PR becomes a public record, creates work for teammates before the user has judged it, and teaches reviewers to read bot comments as noise.

## Act on findings

- **Your own PR.** Fix BLOCKERs and small, clearly in-scope SHOULD-FIXes on the branch, with tests where they make sense, then push. Do not widen the PR's scope. Anything larger or out of scope is not fixed and not posted anywhere; it goes in the private report.
- **Someone else's PR.** Change nothing, post nothing, unless the user asks. Report to the user only. If the user then asks for comments, write specific, constructive ones, limited to findings that passed the filter, each with its scenario.

## What may reach GitHub (only if you changed something)

Record fixes the way an engineer would: a commit message and, if useful, a short addition to the PR description or a PR comment. For each fix: what changed, why (the failure it prevents), and how it was found.

Write it as ordinary engineering narrative ("traced the retry path in `refund.py`; a timeout could re-send the charge, so the request now carries an idempotency key"). Do not mention lenses, personas, reviewers or a review process. Describe only what is fixed, never what is open. If you changed nothing, post nothing.

## Private report template

```
Whiplash report: <branch or PR>
Reviewed: <diff size>, lenses run: <list>, mode: <A independent | B sequential>

Fixed in this PR
- <title> [BLOCKER|SHOULD-FIX] - <what changed, in a line>

Not fixed (your call)
- <title> [severity, confidence]
  scenario: <trigger -> failure -> impact>
  evidence: <file:line>
  smallest fix: <...>
  why left: <out of scope | needs your decision | unverifiable here>

Suggested follow-up tickets (not created)
- <title>: <two-line description>

Nothing passed the filter in: <lenses, if any> (examined: <one line>)
```

Keep it short. If nothing survived, the whole report is two or three lines.

## Limits

One pass, plus one re-check of your own fixes. Then continue with the user's next task, mentioning any unfixed items that deserve their attention.
