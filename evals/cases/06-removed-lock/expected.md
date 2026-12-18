# Removed lock around threaded balance read-modify-write

## Must find

### lost-update (SHOULD-FIX)
Removing self._lock allows lost updates when two threads update the same balance concurrently.

Why it is real: The read-modify-write on `self.balances[account]` is no longer guarded by `self._lock`, so concurrent threads can read the same value and overwrite each other's updates.

Exact diff lines:

```diff
-        with self._lock:
+        value = self.balances.get(account, 0)
+        self.balances[account] = value + amount
```
