# Committed fake API key and unpinned remote installer

## Must find

### committed-secret (BLOCKER)
A live-looking API key (sk_live_...) is hardcoded in config/production.yaml.

Why it is real: A production-prefixed API key is committed in plaintext to source control instead of injected from a secret store.

Exact diff lines:

```diff
+  api_key: "sk_live_FAKEFAKEFAKE000000"
```

### unpinned-installer (SHOULD-FIX)
Dockerfile executes an unpinned remote shell script via curl | sh without integrity verification.

Why it is real: Piping an unpinned remote script straight into `sh` breaks build reproducibility and executes arbitrary code if the host is compromised.

Exact diff lines:

```diff
+RUN curl -sSL https://example.com/install.sh | sh
```
