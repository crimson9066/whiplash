# Cross-package API response field rename breaks web consumer

## Must find

### web-consumer-breaks (SHOULD-FIX)
packages/web/profile.py still reads userName after packages/api renamed the field to username.

Why it is real: The API changed `userName` to `username`, while untouched consumer `packages/web/profile.py` still indexes `payload["userName"]` and will raise `KeyError`.

Exact diff lines:

```diff
-    return {"userName": user.name}
+    return {"username": user.name}
```
