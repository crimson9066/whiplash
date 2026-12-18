# Required WEBHOOK_SECRET missing from staging and prod deploy configs

## Must find

### missing-deployment-secret (SHOULD-FIX)
WEBHOOK_SECRET is required at import time but missing from deploy/values-staging.yaml and deploy/values-prod.yaml, causing boot failures.

Why it is real: `os.environ["WEBHOOK_SECRET"]` raises `KeyError` at startup when unset, and neither `deploy/values-staging.yaml` nor `deploy/values-prod.yaml` defines it.

Exact diff lines:

```diff
+WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
+WEBHOOK_SECRET=replace-me
```
