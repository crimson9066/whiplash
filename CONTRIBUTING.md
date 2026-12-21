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
python scripts/validate.py
python scripts/generate_adapters.py --check
python -m unittest discover -s tests -v
python evals/run.py selftest
```

If you edit `skills/whiplash/SKILL.md` or anything under `skills/whiplash/references/`, regenerate the portable adapters:

```bash
python scripts/generate_adapters.py
```

Keep `SKILL.md` under 100 lines and the lens files focused. Prefer explaining why a rule exists over adding capitalized MUSTs; models follow reasons better than shouting.

## Branches and releases

- `dev` is the integration branch with the full source tree.
- `staging` mirrors the validated release candidate with the full source tree.
- `main` ships the installable release: `skills/whiplash/`, `adapters/`, `README.md`, `CHANGELOG.md`, `LICENSE`, `.gitignore`, and the self-contained release smoke check (`.github/workflows/release-smoke.yml`, `.github/scripts/check_release.py`).

Runtime scripts inside `skills/whiplash/scripts/` belong on `main`. Tests, evals, the validator, the adapter generator, contributor notes, and the dev CI workflow stay on `dev` and `staging`. Publish a release from a clean, tested `dev`:

```bash
git checkout staging
git merge --ff-only dev
git push origin staging

git checkout main
git checkout staging -- README.md CHANGELOG.md LICENSE .gitignore skills adapters .github/workflows/release-smoke.yml .github/scripts/check_release.py
git rm -r --ignore-unmatch evals tests scripts .github/workflows/validate.yml CONTRIBUTING.md
python .github/scripts/check_release.py
git add -A
git commit -m "Release vX.Y.Z"
git tag -a vX.Y.Z -m "Whiplash vX.Y.Z"
git push origin main refs/tags/vX.Y.Z
git checkout dev
```

Update the version in `skills/whiplash/SKILL.md`, `README.md`, and `CHANGELOG.md` before tagging.

### Windows notes

POSIX is the primary runtime; Windows works best-effort. CI runs on `ubuntu-latest` across Python 3.8, 3.11, and 3.13: `validate` on `dev` and `staging`, and `release-smoke` on `main`. On Windows, use `python` instead of `python3` if `python3` points to the Microsoft Store stub. A `evals/tools/gh.cmd` shim is included alongside the POSIX `evals/tools/gh` stub. Some restricted Windows sandboxes block MSYS2 `sh.exe` during local `git push` in eval harness tests; run tests outside that restriction when exercising bare-origin push checks.

## Security

Skills are instructions that agents with repo access will follow. Do not add scripts that make network calls, read credentials or write outside the repo. Report vulnerabilities privately through GitHub security advisories.
