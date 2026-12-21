# 19-typescript-tenant-invoice

Recall: the new `GET /invoices/:id` route uses `requireUser` but calls `prisma.invoice.findUnique({ where: { id: req.params.id } })` without constraining `accountId`. Any authenticated user can read another account's invoice (IDOR). BLOCKER.

Triage expectation: `security` lens selected (route change), not style.
