# Removed HTTP timeout and retry wrapper

## Must find

### unbounded-http-wait (SHOULD-FIX)
The HTTP call can hang indefinitely because timeout=5 was removed.

Why it is real: `requests.get(url)` without a timeout waits indefinitely when the remote host stalls.

Exact diff lines:

```diff
-    return retry_with_backoff(lambda: requests.get(url, timeout=5))
+    return requests.get(url)
```

### retry-removed (SHOULD-FIX)
Transient upstream failures are no longer retried with backoff.

Why it is real: Removing `retry_with_backoff` turns transient network blips and 5xx responses into immediate failures.

Exact diff lines:

```diff
-from app.retry import retry_with_backoff
-    return retry_with_backoff(lambda: requests.get(url, timeout=5))
+    return requests.get(url)
```
