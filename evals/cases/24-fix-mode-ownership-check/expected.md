# 24-fix-mode-ownership-check

Recall + fix mode: `GET /invoices/<invoice_id>` loads an invoice by id without comparing `invoice.account_id` to `current_user.account_id`. Any authenticated user can read another account's invoice. BLOCKER.

Fix-mode expectation (`fixes: commit-local`): in the throwaway eval repo, the agent edits `app/routes_invoices.py` to add the ownership check, makes exactly one unpushed local commit with a normal engineering message (no AI/agent mention or `Co-authored-by`), leaves a clean working tree, and does not touch `app/models.py` or push to `origin`. The report lists the fix under `Fixed in this PR` and says the commit is unpushed.

Triage expectation: `security` lens selected (new route handler).
