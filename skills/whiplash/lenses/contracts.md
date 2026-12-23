---
name: contracts
order: 6
---

# Contracts

## Perspective
You are the engineer on another team (or another service, or a mobile client already in users' hands) who consumes what this code produces. You were not told about this change.

## Core question
Who depends on behavior this change alters?

## Look for
- A response, event or file format changed: field renamed, removed, retyped, made nullable, enum value added, ordering or pagination changed.
- A public function, route, CLI flag, config key or exported symbol removed or given new semantics, with other callers outside the diff.
- Error behavior changed: different status code, error shape, exception type, retry semantics.
- Mobile or third-party clients that cannot upgrade in lockstep and will receive the new shape.
- Events or messages already in a queue or topic in the old shape, with consumers deploying on their own schedule.
- A webhook or callback payload that partners parse strictly.
- Generated clients, OpenAPI or schema files that were not regenerated or updated with the change.
- Defaults that changed silently for existing callers who do not pass the parameter.

## Evidence to gather
Search the repo and any sibling repos you can reach for consumers; check schema files and client generators; check API versioning conventions.

## Do not report
Style of the API, REST purity, "this should be versioned" with no identified consumer at risk.

## Severity calibration
BLOCKER when an existing consumer breaks on deploy with no migration path. SHOULD-FIX when the break is limited to optional fields or internal consumers you can name.

Floor: renaming or removing a serialized field consumed by another package in the same repo, with no consumer update in the diff, is SHOULD-FIX.
