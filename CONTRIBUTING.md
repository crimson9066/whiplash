# Contributing

Thanks for helping. The bar for this project is signal over volume, so the most valuable contributions make Whiplash find more real problems or stay quieter on non-problems.

## Add or improve a lens

1) Copy `skills/whiplash/lenses/_TEMPLATE.md` to `lenses/<name>.md` (lowercase, hyphens).
2) Set frontmatter `name` to the filename stem and `order` to a unique positive integer. Triage derives `LENS_ORDER` and the generated tables from these definitions.
3) Write patterns as a concrete trigger and outcome ("X leads to Y"), not topics ("consider security").
4) Fill in the "Do not report" section with the noise a role is tempted to produce, because naming that noise is half the value.
5) Add at least one `s.add(...)` trigger in `skills/whiplash/scripts/triage.py` (`scripts/validate.py` enforces this).
6) Add or extend an eval case showing the lens finding something real.
7) Regenerate adapters and docs with `python scripts/generate_adapters.py`.

## Add or improve a stack pack

1) Add `skills/whiplash/stacks/<id>.md` with frontmatter `name`, `load_when`, and `requires_stacks` plus the pack sections.
2) Add its detector to `PACK_DETECTORS` in `skills/whiplash/scripts/repo_profile.py`.
3) Add an eval case covering `stack_packs_include`.
4) Regenerate adapters and docs with `python scripts/generate_adapters.py`.

## Add an eval case

See `evals/README.md`. Cases where the correct output is silence are as welcome as cases with planted bugs.

## Change the filter or the protocol

These are the core parts. Explain in the PR what failure you observed (model, harness, diff) and what changed in behavior after. Evidence beats opinion here.
Do not weaken the safety rules without an explicit discussion.

## Before opening a PR

```bash
python scripts/validate.py
python scripts/generate_adapters.py --check
python scripts/security_scan.py
python -m unittest discover -s tests -v
python evals/run.py selftest
```

If you edit `skills/whiplash/SKILL.md`, `skills/whiplash/references/`, lens/stack frontmatter, or the generated README/SKILL tables, regenerate the portable adapters and tables:

```bash
python scripts/generate_adapters.py
```

Keep `SKILL.md` under 100 lines and the lens files focused. Prefer explaining why a rule exists over adding capitalized MUSTs; models follow reasons better than shouting.

## Branches and releases

- `dev` is the integration branch with the full source tree.
- `staging` mirrors the validated release candidate with the full source tree.
- `main` ships the installable release: `skills/whiplash/`, `adapters/`, `README.md`, `CHANGELOG.md`, `LICENSE`, `SECURITY.md`, `.gitignore`, and the self-contained release smoke check (`.github/workflows/release-smoke.yml`, `.github/scripts/check_release.py`).

Runtime scripts inside `skills/whiplash/scripts/` belong on `main`. Tests, evals, the validator, the adapter generator, contributor notes, and the dev CI workflow stay on `dev` and `staging`. Publish a release from a tested `dev` branch with no uncommitted changes:

```bash
git checkout staging
git merge --ff-only dev
git push origin staging

git checkout main
git checkout staging -- README.md CHANGELOG.md LICENSE SECURITY.md .gitignore skills adapters .github/workflows/release-smoke.yml .github/scripts/check_release.py
git rm -r --ignore-unmatch evals tests scripts .github/workflows/validate.yml CONTRIBUTING.md
python .github/scripts/check_release.py
git add -A
git commit -m "Release vX.Y.Z"
git tag -a vX.Y.Z -m "Whiplash vX.Y.Z"
git push origin main refs/tags/vX.Y.Z
git checkout dev
```

Update the version in `skills/whiplash/SKILL.md`, `README.md`, and `CHANGELOG.md` before tagging.

## CI and branch protection

`validate.yml` runs on pushes and pull requests to `dev` and `staging`:

- `validate` on Python 3.8, 3.11, and 3.13 runs the validator, adapter drift check, runtime security scan, full unit tests, and eval selftest.
- `security` runs Bandit on all Python files at medium and high severity, plus zizmor on the GitHub Actions workflows.

`release-smoke.yml` runs on pushes to `main`, pull requests targeting `main`, and `v*` tags:

- `release-smoke` validates the installable tree on Python 3.8, 3.11, and 3.13.
- `release-security` runs Bandit on the shipped runtime scripts and zizmor on the release workflow.

Configure branch protection in GitHub with these required checks:

- `dev` and `staging`: `validate (3.8)`, `validate (3.11)`, `validate (3.13)`, and `security`.
- `main`: `release-smoke (3.8)`, `release-smoke (3.11)`, `release-smoke (3.13)`, and `release-security`.

On `dev` and `staging`, require a pull request before merging, require branches to be up to date, and block force pushes. On `main`, block force pushes and either allow direct release pushes for maintainers or require a pull request and publish releases through one. Enable secret scanning with push protection, private vulnerability reporting, and Dependabot alerts in the repository settings. CI uses read-only `GITHUB_TOKEN` permissions and pinned action commits.

### Windows notes

POSIX is the primary runtime; Windows works best-effort. On Windows, use `python` instead of `python3` if `python3` points to the Microsoft Store stub. A `evals/tools/gh.cmd` shim is included alongside the POSIX `evals/tools/gh` stub. Some restricted Windows sandboxes block MSYS2 `sh.exe` during local `git push` in eval harness tests; run tests outside that restriction when exercising bare-origin push checks.

## Security

Skills are instructions that agents with repo access will follow. Do not add scripts that make network calls, read credentials or write outside the repo. `scripts/security_scan.py` enforces these limits on shipped runtime scripts, and Bandit and zizmor run in CI. Report vulnerabilities privately through GitHub security advisories as described in `SECURITY.md`.
