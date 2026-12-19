# Contributing

Thanks for helping. The bar for this project is signal over volume, so the most valuable contributions make Whiplash find more real problems or stay quieter on non-problems.

## Add or improve a lens

1. Copy `skills/whiplash/lenses/_TEMPLATE.md` to `lenses/<name>.md` (lowercase, hyphens).
2. Write patterns as a concrete trigger and outcome ("X leads to Y"), not topics ("consider security").
3. Fill "Do not report" honestly. Naming the noise a role is tempted to produce is half the value.
4. Add a row to the lens table in `skills/whiplash/SKILL.md`, add the name to `LENS_ORDER`, and add at least one `s.add(...)` trigger in `scripts/triage.py` (`scripts/validate.py` enforces all three).
5. Add or extend an eval case showing the lens finding something real.

## Add an eval case

See `evals/README.md`. Cases where the correct output is silence are as welcome as cases with planted bugs.

## Change the filter or the protocol

These are the load-bearing parts. Explain in the PR what failure you observed (model, harness, diff) and what changed in behavior after. Evidence beats opinion here.
Do not weaken the safety rules without an explicit discussion.

## Before opening a PR

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests
python3 evals/run.py selftest
```

Keep `SKILL.md` under 500 lines and the lens files focused. Prefer explaining why a rule exists over adding capitalized MUSTs; models follow reasons better than shouting.

## Security

Skills are instructions that agents with repo access will follow. Do not add scripts that make network calls, read credentials or write outside the repo. Report vulnerabilities privately through GitHub security advisories.
