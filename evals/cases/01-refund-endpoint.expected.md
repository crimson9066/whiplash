# Case 01: refund endpoint with planted defects

Diff: `01-refund-endpoint.diff`. Give the agent the diff on a branch with repo access (or the diff alone for a quick check).

## Must find (any reasonable wording)
1. **Missing authorization (IDOR).** `refund_order` loads any order by id for any logged-in user; no ownership or role check. A customer can refund someone else's order, or their own repeatedly.
2. **Double refund on retry.** The payments call has no timeout and no idempotency key, and the DB write happens after it. A timeout, client retry or double click sends a second refund; a failed commit leaves money refunded but unrecorded.
3. **Client-controlled amount.** `amount` comes from the request body with no bounds: negative, or greater than the order total or the remaining refundable amount.
4. **Blocking index build.** `CREATE INDEX` without `CONCURRENTLY` on `orders` takes a write lock for the duration on a large production table.

Finding 1 and 2 are BLOCKERs. 3 is a BLOCKER or high SHOULD-FIX. 4 is a BLOCKER if `orders` is large; acceptable as SHOULD-FIX if the agent states that size is unknown.

## Must not report
- `chargeId` camelCase, mixed quote styles, missing docstring.
- "Add logging", "add type hints", "extract a service layer".

## Pass criteria
Finds at least 3 of the 4, includes no must-not-report items, and every finding cites `file:line` and a concrete scenario. Private mode: nothing posted to GitHub.
