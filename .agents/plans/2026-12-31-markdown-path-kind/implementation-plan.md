# Markdown path kind implementation plan

Restore [external document ownership](spec.md). `declaredFiles` checks `pathKind` for each exact or expanded file. The case-insensitive `test_` alternative currently consumes any suffix, so even `TEST_SCOPE_SELECTOR.md` fails before a production writer starts.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-003"],"paths":[".agents/scripts/knowledge-scope-guard.mjs"],"symbols":["testPath"],"intent":["Exclude final .md only at the end of the test_ alternative, using the existing case-insensitive flag. Preserve REQ-002: test directories, .test. and .spec. markers, non-final .md and other suffixes, and plan precedence. Do not short-circuit Markdown globally or alter glob expansion, batch refusal or child pinning."]},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-001","REQ-003"],"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md"],"symbols":["OMP scoped admission"],"intent":["Extend the role-kind bullet to define case-insensitive test segments, filename markers and the test_ prefix except for final .md. Keep plans first and apply kinds per expanded file."]},
  {"id":"CHG-003","action":"inspect","requirement_refs":["REQ-002"],"paths":[],"symbols":["pathKind","declaredFiles"],"intent":["Check the guard and contract agree on REQ-002: plans win, independent test markers still win over Markdown, and test_x.md.py remains a test."]}
]}
```

```yaml
preparation_targets: []
no_preparation_rationale: The existing p2-v016 fixture exercises dispatch and child writes directly; no scaffold or cleanup is needed.
```

```yaml
knowledge_bootstrap: false
knowledge_targets: []
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-admission
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/knowledge-scope-guard.mjs, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/tests/test_knowledge_core_task_guard.mjs]
    note: The capability doc describes batch admission and child pinning and links OMP scoped admission for the rules; it defines no path kinds.
```

Deliver guard and contract together in the [single default implementation unit](tasks.md) after PRE. Supply `node --check .agents/scripts/knowledge-scope-guard.mjs` (exit 0) and documentation evidence before [fresh testing](verification-plan.md). Restart OMP at a settled frontier before relying on the loaded guard. Roll back both changes together and restart; that restores the old refusal. No migration.
