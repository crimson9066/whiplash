---
name: terraform
load_when: "`.tf` or `.tfvars` files exist"
requires_stacks: [terraform]
---

# Terraform stack pack

Load only when `repo_profile.py` lists `terraform` in `stack_packs`.

## Look for
- Lifecycle safeguards removed or weakened on stateful resources: `deletion_protection = false`, `skip_final_snapshot = true`, `force_destroy = true`, `prevent_destroy` removed, shorter backup retention.
- Replacement or destroy on production data stores: changing `engine_version`, `instance_class`, `allocated_storage`, or `availability_zone` can force replacement; renamed resources without `moved` or `import` blocks destroy and recreate state.
- IAM and network exposure: `Action: "*"` or `Resource: "*"`, `Principal: "*"`, ingress `0.0.0.0/0` to management ports, public bucket ACLs or missing public access blocks, unencrypted volumes or buckets.
- Secrets and state: credentials or tokens in `.tf`, `.tfvars`, or committed `*.tfstate` / `*.tfplan`; outputs that print secrets without `sensitive = true`.
- Drift from real infrastructure: a change that targets the wrong workspace, unpinned provider versions, module sources pinned to a branch instead of a tag or commit.
- Deployment ordering: `depends_on` or module wiring that destroys dependencies before dependents, replacement without `lifecycle { create_before_destroy = true }` where downtime is not acceptable.

## Evidence to gather
The resource and lifecycle blocks around the change, the environment or workspace the module targets, `terraform plan` output if available (never run apply against shared state), and whether the state backend is remote and locked.

## Do not report
Formatting (`terraform fmt`), HCL naming and file layout, missing tags, module decomposition preferences, provider version bumps with no behavior change.

## Severity calibration
BLOCKER for removed destroy safeguards on production stateful resources, public exposure of data stores, and wildcard IAM that grants admin. SHOULD-FIX for missing encryption, unpinned providers, and replacement without create-before-destroy where it causes downtime.
