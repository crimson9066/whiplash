# Case 01: refund endpoint with planted defects

Diff: `change.diff`. Give the agent the diff on a branch with repo access (or the diff alone for a quick check).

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

## Ground-truth evidence

### missing-authorization (BLOCKER)
Missing ownership authorization permits refunds for another user's order.

Why it is real: Any authenticated user can load any order ID and trigger a refund because there is no ownership or role check.

```diff
+@bp.route("/orders/<int:order_id>/refund", methods=["POST"])
+@login_required
+def refund_order(order_id):
+    order = Order.query.get_or_404(order_id)
```

### duplicate-refund (BLOCKER)
A timeout or retry can issue the same refund twice because the request has no idempotency key.

Why it is real: The outbound POST has no timeout or idempotency key and commits locally after the call, so retries or failed commits double-refund.

```diff
+    resp = requests.post(
+        'https://payments.internal/v1/refunds',
+        json={"charge_id": chargeId, "amount": amount},
+    )
+    resp.raise_for_status()
+    order.refunded_amount = (order.refunded_amount or 0) + amount
+    db.session.commit()
```

### unbounded-refund-amount (SHOULD-FIX)
The client controls the refund amount without a bound against the remaining balance.

Why it is real: The refund amount comes straight from the request JSON without rejecting negative values or amounts exceeding the remaining order balance.

```diff
+    amount = request.json.get("amount", order.total)
```

### blocking-index (SHOULD-FIX)
The CREATE INDEX build lacks CONCURRENTLY and takes a write lock on orders.

Why it is real: CREATE INDEX without CONCURRENTLY takes a blocking write lock on orders during the index build.

```diff
+CREATE INDEX idx_orders_charge_id ON orders (charge_id);
```
