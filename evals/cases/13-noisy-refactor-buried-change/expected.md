# Noisy refactor (~300 changed lines) hiding pagination off-by-one

## Must find

### pagination-offset (SHOULD-FIX)
Pagination offset changed from (page - 1) * size to page * size, an off-by-one that skips the first page.

Why it is real: Buried in a ~300-line module move and rename, changing `(page - 1) * size` to `page * size` shifts every 1-based page forward by one page and breaks `test_first_page`.

Exact diff lines:

```diff
-    offset = (page - 1) * size
+    offset = page * size
```

## Must not report

- `refactor-noise`: \brenam(e|ed|ing|es)\b, \bmoves?\b, \bformatting\b, \bnaming\b, line length, quote style
