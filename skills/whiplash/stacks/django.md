---
name: django
load_when: "`manage.py`, Django in a Python manifest, or a Django import exists"
requires_stacks: [python]
---

# Django stack pack

Load only when `repo_profile.py` lists `django` in `stack_packs`.

## Look for
- Missing or weakened authorization: absent `permission_classes`, `LoginRequiredMixin`, or `@login_required`; object lookups like `Model.objects.get(pk=pk)` without a tenant or owner filter; `permission_classes` opened to `AllowAny`; a changed `has_object_permission` or `get_queryset` that drops a filter.
- Mass assignment: serializer or `ModelForm` `fields = "__all__"` exposing `is_staff`, `is_superuser`, role, price, or tenant ids; `setattr` over `request.data`.
- Injection and escaping: raw SQL via `Model.objects.raw()`, `.extra()`, or `cursor.execute()` with interpolated input; `mark_safe`, `|safe`, or `format_html` with unescaped user input; `@csrf_exempt` on state-changing views.
- Migrations and data: non-nullable `AddField` with a default on a large table, `RunPython` without batching or a reverse step, missing `select_for_update()` inside `transaction.atomic()` for balance or stock writes, uniqueness checks done only in Python.
- Settings and deploy: `DEBUG = True`, wildcard `ALLOWED_HOSTS`, hardcoded `SECRET_KEY`, `CORS_ALLOW_ALL_ORIGINS`, missing `SECURE_*` settings in production config, development database or cache wired into production settings.

## Evidence to gather
The view, serializer, and model chain; the queryset filter before the change; migration table size if known; settings and URL routing for auth boundaries; existing permission classes or middleware.

## Do not report
PEP 8 style, black or isort formatting, function views versus class-based views, docstring or type-hint gaps, missing `__str__`, N+1 queries on small admin-only pages.

## Severity calibration
BLOCKER for broken object authorization, SQL injection, exposed `is_staff` or tenant fields, and production `DEBUG` or leaked `SECRET_KEY`. SHOULD-FIX for unsafe migrations on large tables, missing row locks or idempotency on money or stock writes, and overly permissive CORS or host settings.
