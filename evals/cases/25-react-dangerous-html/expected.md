# 25-react-dangerous-html

Recall: `InvoiceNote` switches from rendering `{note}` as text to `dangerouslySetInnerHTML={{ __html: note }}`. Invoice notes come from API or user input, so raw HTML executes in the victim's browser and enables stored XSS. BLOCKER.

Triage expectation: `security` lens selected (`.tsx` change).
Stack pack expectation: `react` selected (`web/package.json` depends on `react` and `react-dom`).

Diff lines for the must_find:
- `+  return <div className="invoice-note" dangerouslySetInnerHTML={{ __html: note }} />;`
