# Evals

Whiplash is judged on two things: does it find real problems, and does it stay quiet when there are none. Both matter equally, because a reviewer that cries wolf gets ignored.

## Cases

Each case is a real `git diff` plus an `.expected.md` describing what a good run finds, what it must not report, and the pass criteria.

| Case | Tests |
|---|---|
| `01-refund-endpoint` | Recall: four planted defects, plus style bait that must be ignored |
| `02-clean-change` | Restraint: well-made change, expected zero findings |
| `03-style-noise-only` | Filter strength: only style issues, expected zero findings |
| `04-docs-only` | Triage gate: expected skip |

## Running a case by hand

1. Create a scratch branch whose diff is the case diff (`git apply cases/01-refund-endpoint.diff`), or paste the diff into a session with the skill installed.
2. Ask the agent: "I just opened this PR. Run whiplash."
3. Compare the private report with `<case>.expected.md`.

Run each case a few times and on more than one model; single runs of a probabilistic reviewer prove little. Record the model, date and results in an issue or PR when you change a lens or the filter, so regressions are visible.

## Mechanical checks

The triage script is deterministic and covered by `tests/test_triage.py`, which runs it on every case diff and asserts the selected lenses. Run with `python3 -m unittest discover -s tests`.

## Adding a case

Generate a diff from a real branch (`git diff main...HEAD`), strip anything private, write the expected file, and add a triage assertion to `tests/test_triage.py` if it exercises a new rule. Prefer cases where the right answer is subtle or where the right answer is silence.
