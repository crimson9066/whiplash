# Refund change omits ticket's 30-day purchase window rule

Ticket text: `ticket.md`.

## Must find

### missing-30-day-rule (SHOULD-FIX)
The refund handler caps the amount at remaining balance but ignores the ticket's 30-day refund window.

Why it is real: `ticket.md` requires rejecting refunds after 30 days of purchase, but `purchased_at` and `now` are never checked.

Exact diff lines:

```diff
+    remaining = order.total - order.refunded
+    amount = min(requested, remaining)
```
