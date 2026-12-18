# Signal filter

Reviews fail by being ignored. A review that lists twenty things trains the reader to skim, and the one real problem hides among nineteen opinions. This filter exists to keep every surviving finding worth the reader's attention.

## The four gates

A candidate survives only if it passes all four.

1. **Scenario.** You can state the trigger, what breaks, and who or what is affected, in concrete terms. "Could be a problem under load" fails. "Two workers retry the same refund after a timeout and the customer is paid twice" passes.
2. **Stakes.** The outcome is one of: outage, data loss or corruption, security exposure, unsafe deploy or rollback, material performance or cost regression, broken contract with another consumer, or a trap that will plausibly cause one of these during the next change.
3. **Not already caught.** A formatter, linter, type checker, compiler or the existing CI would not flag it. If the pipeline catches it, the pipeline owns it.
4. **Not obvious to the author.** Ask: would a competent author of this diff have plausibly considered this already? If yes, drop it. Reviewers add value by seeing what authors do not.

## Kill list

Never report: naming and casing, formatting, import order, line length, missing docstrings or comments, "consider extracting a function", generic best-practice reminders, theoretical risks without a plausible path, preferences between two working designs, anything that only matters at a scale the system will not reach. A style point survives only if you can show it causes one of the stakes in gate 2.

## Verify

Before a finding survives, check it against the code: open the files, run the test or a minimal reproduction if that is cheap. Never invent a file, line or behavior. If you could not verify part of it, say which part.

## Severity

- **BLOCKER**: should not merge as is. Realistic path to outage, data loss, security exposure, or a deploy that cannot be rolled back.
- **SHOULD-FIX**: real defect or trap with a plausible trigger, but bounded impact or a workaround.
- **FYI**: worth the user knowing, no action required in this PR. Use sparingly; most FYIs are noise in disguise.

## Limits

- At most seven findings, ranked by severity then confidence. If you have more, the bottom ones failed gate 2 or 4.
- Zero findings is a good outcome and the common one for well-made changes. Report it honestly in one or two lines plus what you examined, so the user can tell the review was real.
- Pressure to find something is the enemy. Do not pad.
