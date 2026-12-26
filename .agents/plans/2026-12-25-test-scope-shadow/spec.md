# Test scope shadow — wave 1

Measure avoidable reruns and failures reuse would hide, without participating in delivery. [Approved design](design.md) · [Implementation](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Normal main command analyzes all or named workflow IDs; stdout is one JSON object."},
{"id":"REQ-002","disposition":"change_required","acceptance":"Checkout and evidence stay byte-identical. No tests, agents, caches or writes."},
{"id":"REQ-003","disposition":"verification_only","acceptance":"No workflow, extension or contract step invokes the analyzer. No switch."},
{"id":"REQ-004","disposition":"change_required","acceptance":"Replay ordered delivered TESTING cycles using verified retained pointers and baseline identities only. Report rule version."},
{"id":"REQ-005","disposition":"change_required","acceptance":"Missing, unmatched, corrupt, undelivered or unsupported evidence yields unknown or not_evaluable locally, never invented zero."},
{"id":"REQ-006","disposition":"change_required","acceptance":"Flag unexplained broad unittest commands with seconds, case IDs and mandatory status where known. Other runners: not_evaluated."},
{"id":"REQ-007","disposition":"change_required","acceptance":"From delivery two classify every selection once. Prior nonpass or proven change wins over uncertainty. Only identical, freshly passed checks would_reuse; reused pass alone is unknown."},
{"id":"REQ-008","disposition":"change_required","acceptance":"Compare verified scoped methods, runner, source and relative cwd across dispatches, not labels. Otherwise compare exact command and cwd."},
{"id":"REQ-009","disposition":"change_required","acceptance":"Compare test files and impact matches including additions, deletions and relevant reported test edits."},
{"id":"REQ-010","disposition":"change_required","acceptance":"Ignore current outcomes until scoring. Show freshness separately."},
{"id":"REQ-011","disposition":"change_required","acceptance":"Fresh failures against predicted reuse are misses including separately listed tooling failures. Only fresh passes confirm."},
{"id":"REQ-012","disposition":"change_required","acceptance":"Count each fully reusable timed command once; separate freshness-blocked seconds. Missing timing or mapping is unknown."},
{"id":"REQ-013","disposition":"change_required","acceptance":"List even unqualified reruns. Count qualified reruns, all misses and broad runs; show unknown share and qualified median saving without safety verdict."},
{"id":"REQ-014","disposition":"change_required","acceptance":"Advise impact_paths for every case with known inputs."},
{"id":"REQ-015","disposition":"change_required","acceptance":"Advise command case_ids and runner_seconds plus scoped plan evidence_refs. Reports remain valid with or without additions."},
{"id":"REQ-016","disposition":"regression_only","acceptance":"Selection, verdicts, transitions and validation remain unchanged."}
]}
```

No active mode, promotion decision, plan slimming, parallel PRE, polling, sharding, test optimization, legacy parser or stored output. No blocking questions.
