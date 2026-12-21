# 22-additive-optional-field-restraint

Restraint: `nickname` is added as an optional property (`omitempty`, not in OpenAPI `required`) and tests cover both absent and present values. Existing callers and payloads keep working; no finding is warranted.

Triage expectation: `contracts` lens selected (OpenAPI schema change).
