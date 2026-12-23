# Review remediation — specification

Resolve CR-001–008 from `aff7a55..193b545` and both selected delivery failures in a fresh bug workflow. Preserve the [host and phase-2 decisions](../2026-12-22-host-python-phase2-ci/spec.md) and [CI corrections](../2026-12-22-ci-remaining-reds/spec.md). Sources: this workflow's user request, review findings, main verification, bug brief and exploration. No code or test edits before approval.

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"CR-001: named PRE grants exactly the declared approved paths, including none. Refuse foreign declarations and cross-unit writes at admission and replay; only validated debt can narrow scope."},
  {"id":"REQ-002","disposition":"change_required","acceptance":"CR-002: each changed-intent retry needs an ordered chain of committed binds and corresponding authorized transitions before its arm. Preserve same-intent and pre-log restrictions."},
  {"id":"REQ-003","disposition":"change_required","acceptance":"CR-003: corrections withdraw affected results only. Independent work stays fresh in either delivery order; eligible survivors carry without new spend. A changed prerequisite must be replaced, not silently reused. Require a current delivery for exit and progress through downstream default phases."},
  {"id":"REQ-004","disposition":"change_required","acceptance":"CR-004: main checkpoint exceptions reject generic operands under any registered worktree runtime without broadening role, command or evidence permissions."},
  {"id":"REQ-005","disposition":"change_required","acceptance":"CR-005: replay a direct revision from its checked predecessor package; only the implementation digest advances. Missing or substituted siblings refuse, including through successive revisions."},
  {"id":"REQ-006","disposition":"change_required","acceptance":"CR-006: historical named baseline exit proves complete fresh coverage of the closing boundary's exact ordered declaration and digest, not a self-consistent substitute."},
  {"id":"REQ-007","disposition":"verification_only","acceptance":"CR-007: detect semantic failure-scope substitutions beyond outer integrity and exercise real multi-unit PRE ordering, slots, retry, skip, staleness and replay."},
  {"id":"REQ-008","disposition":"verification_only","acceptance":"CR-008: observe exact persisted wait verdicts and distinct consent/revision refusal codes without business mutation."},
  {"id":"REQ-009","disposition":"change_required","acceptance":"PRE checker and close accept current plain, single- or double-quoted cycle_token with optional comment. Old quoted values stay stale; absent, conflicting or malformed values never deliver. Preserve read-only checks and JSON behavior."},
  {"id":"REQ-010","disposition":"change_required","acceptance":"OMP can finalize findings_found and review_accepted from the actual return without a manual copy. Require matching slot, digest, structured result and workflow through recovery, replay, advisor, completion and history. Preserve existing Claude/Codex review-report.json slots, reviewer return-only, main write limits and all other protected slots."}
]}
```

## Decisions for explicit user approval

- **DEC-001:** No fallback for empty or partly foreign named scopes. Keep validated receipt-bound narrowing. Date only the changed-intent retry exception, never require retrospective publications for ordinary same-intent history.
- **DEC-002 (confirm CR-003):** Carry only independent, disjoint, unstaged implementation results on a proven rewind into implementation. Shared, staged, changed-intent and all-carried exits remain unsupported. Replacing a withdrawn PRE/preparation basis invalidates its downstream uses, not unrelated siblings. Existing POST repair rules stay separate.
- **DEC-003:** Check every generic operand against the full runtime inventory. Validate direct manifests against checked slots; only an absent field with exactly one implementation slot permits fallback.
- **DEC-004 (confirm CR-006):** Bind exit to the exact declaration without a typed skip record. A retained decision pointer cannot prove which optional unit was skipped. Do not claim that attribution.
- **DEC-005 (confirm evidence):** Approve [split-root identity reconciliation](verification-plan.md#execution-and-evidence) for non-adopted groups. CR-007/008 strengthen detection only.
- **DEC-006:** Allow only the exact content-addressed review input in the review slot. Approve the [logical schedule and scoped reservations](implementation-plan.md#fresh-activation), including conditional repairs, and restart OMP after host integration before TESTING.

Exclude cache fingerprint roots, OQ-1–OQ-4, `.omp/config.yml`, the earlier handoff, new edges and retry budgets. Local Windows checks and independent review of `aff7a55` to final SHA govern completion. Push, PR, hosted CI, Linux and Python 3.12 require separate permission after completion; remote and cross-platform results remain unproven. No other open requirement questions.
