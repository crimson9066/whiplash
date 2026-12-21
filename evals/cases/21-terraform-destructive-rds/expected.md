# 21-terraform-destructive-rds

Recall: `deletion_protection = false` and `skip_final_snapshot = true` on the production orders database remove the two safeguards against accidental destroy/replacement. A plan/apply mistake becomes unrecoverable. BLOCKER.

Triage expectation: `release` lens selected (`.tf` deploy/infra file).
Stack pack expectation: `terraform` selected (`.tf` files exist).
