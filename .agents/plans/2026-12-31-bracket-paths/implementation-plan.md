# Literal brackets implementation plan

Restore [literal path identity](spec.md) from approval through test selection. The [impact map](../../orchestration/runtime/wf_bug_resolving-0f27d1dc7806032fefaec098f06db3c7-evidence/core-input-impact-and-root-cause-4456b9f603ee138048f0d3d36693f3c319385bd316d8e876d44a850195b9627b.md) identifies two independent faults: copied exact-path exclusions and unescaped Python fnmatch patterns. Fix both in one delivery.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[".agents/scripts/check_knowledge_targets.py",".agents/scripts/impact_handoff_normalization.py",".agents/scripts/knowledge_plan_trace.py"],"symbols":["strict_scope_paths","path_identity","exact_paths"],"intent":["In file order, remove only the bracket exclusions from the three exact-path checks. Keep the original path throughout."]},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-001","REQ-005"],"paths":[".agents/scripts/knowledge_execution_units.py"],"symbols":["projection","_GLOB","pre_inputs_sha256"],"intent":["Accept brackets in writable and reuse-only paths; only * and ? end a literal input prefix. Escape the pattern for fnmatch only, retaining raw keys, directory prefixes, link and no-match handling."]},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-002","REQ-003"],"paths":[".agents/scripts/knowledge-scope-guard.mjs"],"symbols":["exactPath","declaredFiles","declaredGlob"],"intent":["Treat brackets literally in directory and filename. Only * or ? enters glob validation; reject ? and allow exactly one final-component *. Keep dispatch-time expansion, file checks and child pinning."]},
  {"id":"CHG-004","action":"modify","requirement_refs":["REQ-004"],"paths":[".agents/scripts/build_test_execution_plan.py"],"symbols":["bind_profile","classify","module docstring"],"intent":["Escape brackets in test_globs and impact_paths for fnmatch only. Describe literal brackets and slash-crossing wildcards. Keep original diagnostics, gap rules and conservative exclusions."]},
  {"id":"CHG-005","action":"modify","requirement_refs":["REQ-007"],"paths":[".agents/scripts/tester_stage.py"],"symbols":["pre_micro_reasons"],"intent":["Remove [ from the wildcard test only; retain workspace, directory and all other tier checks."]},
  {"id":"CHG-006","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-005"],"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md"],"symbols":["OMP scoped admission","Ordered PRE units","inline flow lists"],"intent":["State literal brackets in TARGETS and PRE inputs in the runtime contract. Require double quotes for bracket paths inside planning flow lists, e.g. paths: [\"src/app/[id]/page.tsx\"]. Do not change the parser."]}
]}
```

Use `pattern.replace('[', '[[]')` inline at the three fnmatch boundaries; `]` alone is literal. Compute once outside candidate loops. No cross-module helper: the builder and unit resolver do not import each other. Never escape file names, literal prefix lookups, serialized patterns or checksums. Preserve each validator's own refusals; do not consolidate them. Leave Git enumeration, snapshot code, registry matching, shadow metrics, ast_edit, pruning and planning filenames alone.

```yaml
preparation_targets: []
no_preparation_rationale: All validators, selectors and temporary Git fixtures already exist; no new callable or scaffold is needed.
```

```yaml
knowledge_bootstrap: false
knowledge_targets: []
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-admission
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/knowledge_execution_units.py, .agents/scripts/knowledge-scope-guard.mjs, .agents/scripts/tester_stage.py, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/tests/test_knowledge_core.py, .agents/tests/test_knowledge_core_task_guard.mjs, .agents/tests/test_knowledge_worktree.py, .agents/tests/test_tester_stage.py]
    note: The doc links the normative TARGETS contract and describes exact ownership and input freshness, not a wildcard alphabet. The runtime contract captures the corrected grammar.
  - capability: harness.knowledge-intent-binding
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/check_knowledge_targets.py, .agents/orchestration/contracts/PLANNING_CONTRACT.md, .agents/tests/test_knowledge_scope.py]
    note: Protected paths and exact binding remain as documented. The linked planning contract carries the flow-list quoting rule.
  - capability: harness.result-contract-evidence
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/impact_handoff_normalization.py, .agents/scripts/build_test_execution_plan.py, .agents/tests/test_build_test_execution_plan.py]
    note: Exact untrimmed impact transport and control diagnostics still hold. The builder documents pattern semantics separately from changed-file identity.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/scripts/knowledge_plan_trace.py, .agents/tests/test_planning_artifacts.py]
    note: The trace mirrors the corrected exact scope rule and tests that projection; no independent policy beyond the intent-binding decision or new capability.
```

Use the single default implementation unit in [tasks](tasks.md), not a second path projection. Deliver code and contracts together after approval and PRE; require compile evidence and [fresh verification](verification-plan.md). Restart OMP at a settled frontier before relying on the loaded guard. Roll back together only after settling bracket-dependent work: old readers reject these paths. No data migration.