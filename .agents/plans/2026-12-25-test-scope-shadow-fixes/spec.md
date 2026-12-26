# Correct unsafe shadow predictions

Repair the eleven accepted findings (CR numbers match REQ numbers) in the quick-update brief for `wf_quick_update-0aa736ec5ce72c5522a3cfcad9d76126`. Preserve [wave 1](../2026-12-25-test-scope-shadow/spec.md): manual, read-only replay, no operational caller, new options, fields or selection changes.

**Precedence:** compare only adjacent proven deliveries. A previous explicit nonpass or any proven change means `would_run` despite other uncertainty. Otherwise missing proof means `unknown`; only a verified unchanged executed pass means `would_reuse`. Never predict from current outcomes or freshness.

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Compare both impact scopes and expected results; changed runs, missing is unknown."},
{"id":"REQ-002","disposition":"change_required","acceptance":"Each command must prove its own test files."},
{"id":"REQ-003","disposition":"change_required","acceptance":"Require successful previous scoped outcomes and consistent snapshots."},
{"id":"REQ-004","disposition":"change_required","acceptance":"Both scoped identities must satisfy runner v1."},
{"id":"REQ-005","disposition":"change_required","acceptance":"Never bridge unexplained result links."},
{"id":"REQ-006","disposition":"change_required","acceptance":"Invalid command IDs invalidate cycle mapping and savings."},
{"id":"REQ-007","disposition":"change_required","acceptance":"Validate overlays and prove equal relevant blobs available locally."},
{"id":"REQ-008","disposition":"change_required","acceptance":"Isolate unusable results and timings; always emit strict JSON."},
{"id":"REQ-009","disposition":"change_required","acceptance":"Missing command text stays unknown without reading stdin."},
{"id":"REQ-010","disposition":"verification_only","acceptance":"Detect each defect with explicit statuses, decisions, attributed IDs and labels."},
{"id":"REQ-011","disposition":"change_required","acceptance":"Document precedence for unmatched globs and missing command IDs."}
]}
```

**Normalizations for approval**

1. A passed row contradicted by scoped execution proves neither pass nor nonpass: `unknown` as origin.
2. Invalid overlay: `not_evaluable` (`baseline_invalid`), no decision; next valid delivery `unknown`.
3. Executed row missing `result`: no result, neither confirmation nor miss, disqualifies; as origin `unknown`.

Keep `rule_version: 1`: no v1 output informed a decision. Document this pre-use exception to the usual bump-and-replay rule. No open questions.
