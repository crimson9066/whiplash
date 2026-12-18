# Check-then-insert coupon redemption race without unique constraint

## Must find

### double-redemption (SHOULD-FIX)
Two concurrent requests can both pass Redemption.exists() and redeem the once-per-user coupon twice because there is no unique constraint.

Why it is real: Check-then-insert without a database unique constraint on `(user_id, coupon_id)` lets two concurrent requests both observe `exists() == False` and insert duplicate redemptions.

Exact diff lines:

```diff
+    if not Redemption.exists(user_id, coupon_id):
+        return Redemption.create(user_id, coupon_id)
```
