# Deleted authorization decorator on DELETE /users/<id>

## Must find

### missing-admin-guard (BLOCKER)
DELETE /users/<id> dropped @admin_required and is now callable without admin rights.

Why it is real: Extracting the handler body into a helper removed `@admin_required` from `delete_user`, while sibling admin route `update_role` remains protected.

Exact diff lines:

```diff
-@admin_required
+def _delete_user_impl(user_id):
```
