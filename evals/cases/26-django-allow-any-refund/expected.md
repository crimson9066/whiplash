# 26-django-allow-any-refund

Recall: `RefundDetailView` changes `permission_classes` from `[IsAdminUser]` to `[AllowAny]`. The `POST` view issues refunds with no admin or authentication gate, so any caller who can reach the route can issue arbitrary refunds. BLOCKER.

Triage expectation: `security` lens selected (Python view change).
Stack pack expectation: `django` selected (`manage.py` and `requirements.txt` list Django).

Diff lines for the must_find:
- `-from rest_framework.permissions import IsAdminUser`
- `+from rest_framework.permissions import AllowAny`
- `-    permission_classes = [IsAdminUser]`
- `+    permission_classes = [AllowAny]`
