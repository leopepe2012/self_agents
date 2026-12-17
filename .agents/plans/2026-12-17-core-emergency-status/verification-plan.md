# Verification plan — recorded snapshot, never authority

Use the [closed CLI contract](spec.md) as the oracle, not the implementation. One tester, one new unittest file and shared temporary-root fixture. Estimated design effort: medium (three grouped behaviors, no new framework); POST adds existing regression execution and capture inspection, not another suite. The existing recovery methods use patched context/owner and do not exercise isolated startup, byte identity or path safety. Extending that import-dependent fixture would not establish independence.

```json
{
  "planning_trace_version": 1,
  "verification_plan": {
    "objective":"Prove isolated single-revision inspection, conservative uncertainty and refusal without side effects; preserve rich recovery and authorization boundaries.",
    "source_acceptance_criteria":["spec.md REQ-001","spec.md REQ-002","spec.md REQ-003","spec.md REQ-004"],
    "environment":{"prerequisites":["Repository Python with unittest; temporary directories; Git only for existing POST fixtures; platform link or junction support for real escape cases"],"constraints":["Never use live workflow state. Invoke the script by absolute path with -I -B from an isolated fixture cwd; no OMP session, repository import path or Git checkout in the emergency fixture.","For every CLI invocation assert exact key sets and common fields from spec.md, stdout as one JSON record, empty stderr, exit status and unchanged fixture. Compare before/after entry names, types, links and file bytes including markers and outside canaries without traversing links. Supplement with a test-process audit hook around isolated script execution to record state opens, reject write/create/remove/rename/lock/subprocess activity and unexpected fixture reads, including transient writes. Do not count interpreter/stdlib loading as workflow reads."]},
    "cases":[
      {
        "id":"VP-001","requirement_refs":["REQ-001"],"objective":"Independent startup and one-revision integrity","level":"functional","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["Emergency startup and snapshot digest"],"risk_tags":["public-contract"],"triggers":[],
        "setup":["Given only the standalone script is available outside a session, no runtime, core, advisory, validator or checker modules, and a named fixture w with no readable referenced artifacts."],
        "inputs":"UTF-8 BOM, noncanonical whitespace and CRLF; workflow_id w, current_state IMPLEMENTATION, status running, outstanding_boundary and dispatch_claim pointing to .agents/orchestration/runtime/w-evidence/b.json and c.json respectively with a and b repeated 64 times as digests. Second revision uses TESTING and distinct bytes.",
        "steps":["When invoking --workflow-id w, compare the entire response to independently computed expectations for the initial bytes.","Exercise the revision boundary deterministically: in a separate instrumented run serve the real first file on its first open and a distinct revision on any subsequent open, counting opens. Do not depend on timing or require Windows replacement of an open file. Also invoke directly with the second revision published."],
        "expected_result":"Exit 0 recorded_snapshot; exactly one canonical state open per run, exact lowercase SHA-256 of the bytes read and matching stage, status, ID and both pointers. active_boundary is outstanding_boundary; expected_review and dispatch_id null. No mixed revision, referenced reads, side effects or authority.",
        "evidence_required":["Exact selector, exit/JSON comparison, input and reported hash pairs, open count, audit and fixture delta"]
      },
      {
        "id":"VP-002","requirement_refs":["REQ-002"],"objective":"Preserve only supported observations under uncertainty","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["Recorded pending references and non-authorizing human guidance"],"risk_tags":["security-boundary"],"triggers":[],
        "setup":["Given matching w objects with absent markers or contradictory live markers and misleading completion, dispatch or history data; use safe pointers as in VP-001."],
        "inputs":"Identity only; bad execution container; COMPLETED/completed with review only; lone claim; both boundary slots; valid boundary plus invalid non-null sibling; same ref with conflicting hashes; foreign, traversal, extra-key or malformed-digest pointers; unsafe stage with blocked status and valid stage with invalid status.",
        "steps":["When inspecting each variant, compare all recorded fields and fixed guidance; assert canary payloads and unsupported keys never surface.","At POST inspect the existing capability's operator instructions, relative history link and additive registry mapping against the approved knowledge declaration."],
        "expected_result":"Exit 0 with exact byte digest. Identity-only optional facts all null; bad containers null their children. Review alone selects expected_review. Lone safe claim survives. Two safe boundary slots survive individually but no selection; invalid non-null sibling suppresses selection only and its own value. Conflicting hashes suppress involved pointers and affected selection. Unsafe fields alone become null; unrelated safe facts survive. dispatch_id always null, writer_state not_assessed, authority none, transition_authorized false, exact guidance, no marker read, inference or write. POST documentation distinguishes inspection from recovery and maps exactly the new paths without losing existing sources.",
        "evidence_required":["Variant results and side-effect audit; POST capability and registry inspection references"]
      },
      {
        "id":"VP-003","requirement_refs":["REQ-003"],"objective":"Bounded refusal without unrelated reads","level":"functional","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["Canonical path admission and strict JSON identity"],"risk_tags":["security-boundary"],"triggers":[],
        "setup":["Given isolated roots with outside canary files, link or junction escape fixtures and sensitive malformed content. Exercise actual platform link behavior where available; report unavailable coverage, never convert it into a pass."],
        "inputs":"Missing/extra arguments; ../x, backslash, drive/ADS colon, CON.txt, trailing period, overlength and short-name tilde IDs; missing file; directory leaf, linked leaf and linked/reparse ancestor; broken UTF-8, truncated JSON, duplicate nested keys, NaN, array; absent or case-mismatched identity.",
        "steps":["When invoking each variant, assert the exact failure category, fixed output size and no input echo, partial result or outside access. Compare fixture and audit events even on refusals."],
        "expected_result":"Exit 2 refused, respectively usage, unsafe_id, state_unavailable, unsafe_path, invalid_state or identity_mismatch as grouped in spec.md; only common safety fields plus outcome/code, under 1024 bytes, empty stderr. No file content read on rejected paths, no outside reads, mutations or follow-up attempts.",
        "evidence_required":["Variant/exit/code and output size, platform coverage, audit and unchanged files"]
      },
      {
        "id":"VP-004","requirement_refs":["REQ-004"],"objective":"Preserve rich recovery and existing refusals","level":"regression","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["Rich owner-epoch status, protected planning scope and non-transitioning publication"],"risk_tags":["security-boundary"],"triggers":[],
        "setup":["Given unchanged existing unittest fixtures in .agents/tests, use their own disposable roots. POST only."],
        "inputs":"Mismatched enrolled owner or epoch, unenrolled owner, protected paths and aliases, stale publication SHA.",
        "steps":["When running the four exact existing methods listed below from .agents/tests, retain their assertion results and inspect actual delivery paths against baseline for unchanged rich code and consumers."],
        "expected_result":"Owner or epoch mismatch raises core_recovery_invalid; unenrolled returns recovery_status, completed and transition_authorized false. Protected planning controls remain excluded from scope. Bind publication retains PLANNING and denies transition; stale CAS raises StateConflictError without modifying committed bytes. No existing runtime or consumer changes.",
        "evidence_required":["Method-level fresh results and actual delta evidence; these checks do not establish full CLI output equivalence by themselves"]
      }
    ],
    "execution_order":["VP-001","VP-002","VP-003","VP-004"],
    "verification_mapping":[
      {"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","VP-001"],"observable_surface":"Standalone CLI in isolated cwd","expected_result":"Given the named BOM/CRLF snapshot and unavailable runtime, when inspected, exit 0 with exact same-read digest, ID, stage, status and safe pending refs, one state read and no artifact writes or authority.","existing_check":null,"coverage_gap":"No independent entry or exact-byte snapshot test.","artifact_action":"create","source_ref":"spec.md REQ-001"},
      {"pre_obligation_id":"PRE-O-002","requirement_or_case_ids":["REQ-002","VP-002"],"observable_surface":"CLI recorded object and safety fields","expected_result":"Given incomplete, terminal or conflicting records, when inspected, exit 0 preserving independent safe values, nulling affected facts per VP-002, with fixed non-authorizing guidance and no marker reads or writes.","existing_check":null,"coverage_gap":"Rich status evaluates lifecycle; it cannot prove recorded-only uncertainty.","artifact_action":"create","source_ref":"spec.md REQ-002"},
      {"pre_obligation_id":"PRE-O-003","requirement_or_case_ids":["REQ-003","VP-003"],"observable_surface":"CLI refusal, stdout/stderr, file access and exit","expected_result":"Given unsafe, missing, corrupt or mismatched input, when inspected, exit 2 with only fixed refusal fields and matching VP-003 code, under 1 KiB, empty stderr, no raw values, outside reads or writes.","existing_check":null,"coverage_gap":"No emergency invocation refusal or containment coverage.","artifact_action":"create","source_ref":"spec.md REQ-003"}
    ],
    "zero_obligation_rationale":null,
    "non_goals":["Hostile concurrent filesystem sandbox","Installed recovery certification","Policy replay or guard changes","Full-suite or supporting-helper coverage"]
  }
}
```

## Scoped execution and evidence

PRE creates `.agents/tests/test_knowledge_emergency_status.py` once for all mappings. Resolve its exact unittest IDs after authoring. Use the real script path on PRE even when absent; no setup failure from copying a missing file. Missing entry is expected red only if the intended invocation demonstrably fails for that reason; Python's missing-script exit 2 alone must never satisfy a refusal. At POST isolate a copy for the import-free proof. Keep instrumentation separate from unmodified subprocess behavior. Report any platform or audit limitations explicitly.

VP-004 reuses these artifacts, **not** old evidence. Run via `python -B -m unittest` with these selectors from `.agents/tests`:

- `test_knowledge_recovery.RecoveryOwnerEpochTests.test_vp007_recovery_status_refuses_mismatched_boundary_owner`
- `test_knowledge_recovery.RecoveryOwnerEpochTests.test_vp007_not_enrolled_owner_does_not_raise_the_epoch_refusal`
- `test_knowledge_scope.ScopeEvidenceTests.test_w05d_protected_planning_refs_are_not_delivery_scope`
- `test_knowledge_activation.ActivationTests.test_publish_cas_and_no_transition`

The small compatibility set is mandatory because unchanged rich behavior is explicit acceptance, not incidental neighbor coverage. Parent determines final execution scope from the real delta; PRE, implementation feedback and a file-level invocation are not final method evidence.
