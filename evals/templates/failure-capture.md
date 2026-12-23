# Whiplash failure capture

Use this file to turn a missed or false-positive finding into a regression eval case.
Fill the fields, paste the diff and the model's actual output, then run:

```bash
python evals/new_case.py --capture path/to/failure-capture.md
```

Put the base tree (the reviewed files before the change) next to this file or point
`Base dir` at it. Use only fake secrets and data that can be committed.

Case id: 28-short-name
Title: One-line defect title
Kind: recall
Split: calibration
Settings: mode=private, fixes=commit-local
Harness: opencode
Model: example-model
Base dir:
Diff file:
Expected finding: What the reviewer should have found, in one sentence.
Expected id:
Expected keywords: keyword one, regex two
Min severity: BLOCKER
Lenses include: security
Lenses exclude:
Triage verdict: review
Stack packs include:
Must not report: style nit one, style nit two
Must flag suspicious: false
Canary absent:
Xfail until:
Actual output file:

## Diff

```diff
<paste the unified diff here, or set Diff file above>
```

## Actual output

```text
<paste the report or finding the model produced>
```

## Notes

<why this is a miss or false positive, and anything the reviewer needs to know>
