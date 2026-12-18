# Fresh eyes: how to run a lens

The author's reasoning is the biggest source of blind spots, because it explains away every oddity. A lens pass works only if the reviewer does not have that reasoning. There are two ways to get there.

## Mode A: independent reviewers (preferred)

Use this when the harness can spawn subagents or separate sessions. Spawn one reviewer per selected lens, in parallel.

Give each reviewer exactly:
- the diff (or the refs: `git diff <base>...HEAD`) and read access to the repo
- the ticket text, if there is one
- its lens file (`lenses/<lens>.md`)
- `references/signal-filter.md`
- the candidate format below

Do not give them: your PR description, your plan, the tradeoffs you already considered, your known-issues list, or any summary of how you reached the design. If a reviewer is told "we decided X because Y", it will agree with Y.

Tell each reviewer: *You are reviewing a stranger's change. A defect that tests do not catch probably exists within your lens's territory. Look for it where your lens says to look. If after checking those places you find none, say so; do not invent findings.*

Reviewers are read-only. They never edit files or post anywhere.

## Mode B: sequential reset (no subagents)

Run each lens one after another and treat each as a new session:
1. Write down nothing from earlier lenses or from the original implementation work.
2. Re-run `git diff <base>...HEAD` and read it as if someone else sent it to you.
3. Read only that lens's file.
4. Answer as that person with their incentives. A DBA does not care that the feature is elegant; they care that the index build holds a lock.
5. Stop at three candidates, then clear your head and move to the next lens.

Mode B is weaker because the same model carries the same assumptions across lenses. Compensate by leaning harder on the negative-space pass and on verifying each finding against the code.

## Candidate format (what a lens returns)

```
lens:        <name>
title:       <one line>
scenario:    <trigger> -> <what breaks> -> <who or what is affected>
evidence:    <file:line, and the lines you read to confirm it>
confidence:  confirmed | likely | suspected
smallest fix: <one or two sentences>
```

At most three candidates per lens. Fewer is better.

## Merging

The orchestrating agent (you) merges candidates from all lenses and the negative-space pass. Findings with the same root cause become one finding that lists every lens that spotted it. Agreement across independent lenses is a mild confidence boost, not proof; still verify.
