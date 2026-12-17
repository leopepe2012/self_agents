# Runtime — Legacy and rehearsal

**Loading condition:** Historical/v5 validation, pilot, requested preview, enforcement or consumption rehearsal, or pinned native H.

Orchestrator only. Apply with [RUNTIME](./RUNTIME_CONTRACT.md). Never enroll or execute a v5 pilot on v6.

### Project knowledge checkpoints

V1 requires the pinned v5 harness, never [definition 6](./RUNTIME_CONTRACT.md#default-v6-core-lifecycle).
The [held S profile](./RUNTIME_APPENDIX_S.md#s-flexible-guard-profile-creation-disabled) is v6 only.

For v1 instances of `wf_feature_development`, `wf_bug_resolving`, and `wf_quick_update`, use the exit code of the planning contract's `check_knowledge_targets.py plan` call as evidence for `knowledge_declaration_valid`. Before `COMPLETED`, run `python .agents/scripts/check_knowledge_targets.py complete --root . --implementation-plan <path> --baseline <pre-implementation-baseline> --workflow-id <id>` for `knowledge_targets_reconciled`. Use the aggregate baseline captured before the first mutating dispatch after plan approval, not the latest dispatch's baseline. A zero exit satisfies the predicate (including `not_enabled`); a nonzero exit forbids the transition, and exit 2 is a blocker. For an undeclared capability in the aggregate, return through plan revision and user approval.

The v1 `result` and `complete` baselines must each be a JSON object with `head` (a commit the repository
resolves) and `hashes` (an object mapping every modified or untracked, non-ignored file at capture to the
lowercase SHA-256 of its raw bytes, including pre-existing dirty files). Other shapes, such as the `pre-baseline.json`
array, are invalid. If comparison needs a configured clean or process filter, the checker refuses (exit 2)
rather than running it.

The final report records whether knowledge was enabled, the knowledge outcome, each capability's decision,
docs created or updated, deviations, and the aggregate baseline path.

### Project knowledge v2 runtime pilot

Batch E checkpoints are mandatory only for explicitly enrolled new pinned-v5 deliveries, not a production default.
Require an explicit user decision before first child dispatch. Never enroll in-flight v1, DIRECT or wf_code_review.
Only the three delivery workflows qualify. Additive enrollment preserves runtime schema 1, definition 5,
default routing and topology. Run installed OMP smoke in a disposable or isolated project, not by fixture proxy.
Default-v2 activation and definition migration need separate release approval after that smoke.

Pin the policy via status, store the returned snapshot JSON with raw SHA-256, and persist one notes entry
`project_knowledge=v2_pilot; approval_ref=<user decision ref>` plus `execution.project_knowledge`:

```json
{
  "mode": "knowledge-v2-pilot",
  "adoption_ref": "<user decision ref>",
  "policy": {"ref": "<workflow evidence path>", "sha256": "<sha>"},
  "plan_check": null,
  "intent": null,
  "results": [],
  "review": null,
  "completion": null
}
```

Use exactly ref/sha256 pointers to immutable JSON under .agents/orchestration/runtime/<workflow_id>-evidence/.
The orchestrator owns state, pins, sequence and approval provenance. Persisted validation checks enrolled shape
and evidence, not user intent or sandboxing. Missing or contradictory markers block. Never remove enrollment
to bypass failure. V1 guards still define topology, but require v2 adapter evidence, never v1 exit codes.
Block the affected route on adapter error, nonzero exit, malformed output or unexpected outcome.

1. Before presenting any plan (including supplied plans), set implementation_plan and run `python .agents/scripts/knowledge_runtime.py --root . --state <runtime> --phase plan --implementation-plan <plan> --planned-path <exact-path> ...`. Pin successful JSON as plan_check. This rehearses additive revision against original intent and discards candidate approval. Include --propose-opt-in-bootstrap only for an explicit missing opt-in proposal. Resolve findings before approval. Declaration/scope changes require normal explicit approval, never a plan_revision_ready bypass.
2. After approval run the intent command below with exact checked plan digest, original pinned policy and approved paths. Store intent object/hash in intent. Set approval.knowledge_approval_ref to the actual approved event reference matching intent.approval_ref. Runtime approved production, verification and remediation lists must use exact strings whose union equals intent paths. Retain immutable previous intent, original baseline and result history. Reconcile all prior accepted mutations before rebind. Rebind and preflight before routing revised mutations. Preserve fulfilled obligations. Clear review/completion on new intent or mutating dispatch. Candidate intent never substitutes for approval.
3. Manual pilot: before each mutation dispatch run `knowledge_runtime.py --root . --state <runtime> --phase preflight`. Require ready or legitimate not_enabled. After every mutating return (including preparation, PRE, test-only, delegated production and remediation), run the adapter with --phase result --dispatch-id <actual unique dispatch> --dispatch-baseline <ref> --dispatch-baseline-sha256 <sha>. Use --allow-pending only under approved staging. Append accepted {dispatch_id, evidence: {ref, sha256}} to results. The adapter derives the current intent's latest accepted result. Preserve prior receipts. Never fabricate returns.
4. Manual pilot: before reviewer dispatch run --phase review and pin successful readiness. Only after actual review acceptance set review to {cycle: <current execution.review_cycle>, evidence: {ref, sha256}, report_ref: <actual artifacts.review_report>, report_sha256: <raw report hash>}. Never synthesize readiness. Invalidate on subsequent mutation or intent revision.
5. Both modes: in CODE_REVIEW immediately before COMPLETED run --phase complete. Require structured terminal success and current non-pending result. Pin completion in the COMPLETED update. Persisted validation requires matching plan/intent/result/review/completion evidence. Historical validation uses receipts, not later Git. Test, review, advisor and approval guards remain independent.

Before every eligible known-scope dispatch use the selective resolver below with pinned policy/intent.
Retain actual selection/read/gap evidence in workflow evidence. Optional fallback never waives enforcement.
Selection and reads never replace semantic review at review or completion.

### Project knowledge v2 preview (inactive)

Batch A/B/C provide read-only primitives; Batch E's explicitly enrolled pilot uses the runtime adapter above.
For the prospective declaration and exact-path preview, see [Planning Contract](./PLANNING_CONTRACT.md#knowledge-v2-capture-and-prospective-planning-inactive).
Run `python .agents/scripts/check_knowledge_targets.py status --root . --contract v2` only when explicitly
inspecting v2. The optional project-owned `.agents/project-knowledge.json` must contain exactly one `mode`
(`auto`, `disabled`, or `opt_in`); absent config resolves to `auto` for the preview and future adopted v2
workflows. The default does not apply to v1. Invalid JSON, duplicate keys and unsupported fields/modes fail.
Policy files and registry inspection reject symlink/reparse-point paths, non-regular files and invalid ancestors.
`disabled` does not inspect the registry. No config or index is created by the checker.

The preview emits `knowledge_contract`, `policy_mode`, `policy_origin` (`v2_default` or `project_config`),
`enabled`, `registry_status` (`missing`, `ready`, `invalid`, `not_inspected`; null if unavailable), `registry_digest`
(raw SHA-256 when read), `initialization_required` (`conditional`, `explicit_approval`, `not_needed`; null
on incomplete inspection), `policy_snapshot`, `policy_drift`, `outcome` and `findings`. Structural readiness
does not establish capability coverage or doc correctness. An enabled malformed index is not disabled. Exit
0 means status was resolved, never plan or transition authorization; exit 1 denotes invalid config/index/snapshot
or removed pinned registry; exit 2 denotes unusable input/path/I/O. If policy cannot be resolved, `enabled`
is unknown, not an opt-out.

For inspection or pilot enrollment, save the returned `policy_snapshot` object as JSON under a workspace-local
evidence path and pass `--policy-snapshot <relative-path>` to status. The snapshot has exactly `contract: v2`,
`policy_mode`, `policy_origin`, `initial_registry_status`, `initial_registry_digest`; only successful initialization
can produce one. The preview preserves its original effective mode and enablement, flags a changed resolved
config mode as `policy_drift: true` without changing policy, reports current registry readiness separately,
and rejects removal of a previously ready registry. An initially missing `opt_in` registry appearing later
does not implicitly enable the pinned workflow. Explicit opt-in initialization requires an approved intent;
status alone does not authorize it. Snapshot shape validation is not provenance, workflow binding, or approval
evidence; a caller-supplied snapshot is never a trusted gate receipt.

Apply [Knowledge provenance and approval](./RUNTIME_CONTRACT.md#knowledge-provenance-and-approval)
for v6 identity, v1 diagnostics (`plan`, `result`, `complete`, `stale`), exclusions, schema and upgrade limits.
Batch E retains its pinned v5 receipt shape.

### Project knowledge v2 enforcement rehearsal (inactive)

The Batch C `intent` and `reconcile` primitives are read-only. Enrolled Batch E pilots must use the runtime
adapter for live checkpoints; the raw commands alone are not gate evidence. The orchestrator owns provenance:
obtain real approval, retain the approved plan digest and exact product/verification/knowledge paths from
that approval, and capture/pin the aggregate Git baseline before the first mutating dispatch (including preparation).
Save the successful status `policy_snapshot` object and its raw SHA-256 in workflow-owned evidence.
Config changes do not silently change pinned enablement; invalid config blocks.

Example bind (all refs workspace-relative; SHA values supplied from trusted evidence, not recomputed from
a changed file to make a check pass):

```bash
python .agents/scripts/check_knowledge_targets.py intent --root . --contract v2 \
  --workflow-id <id> --implementation-plan <plan> --approved-plan-sha256 <sha> \
  --approval-ref <approved-event-id> --policy-snapshot <snapshot> --policy-snapshot-sha256 <sha> \
  --baseline <aggregate-baseline> --baseline-sha256 <sha> --planned-path <exact-path> ...
```

Apply [Knowledge provenance and approval](./RUNTIME_CONTRACT.md#knowledge-provenance-and-approval)
to v2 rehearsal and pilot intent contents, baseline currency, registry transitions, revision lineage,
controls, checkpoint sequence, index ownership and review snapshots. Persist only returned `knowledge_intent`
and raw file SHA-256 in orchestrator-owned runtime evidence (`execution.project_knowledge.intent` for pilots).
Include workflow identity and baseline reference/digest. Approved opt-in initialization uses `--propose-opt-in-bootstrap`.
Disabled stays inactive. For revision use `--previous-intent <ref> --previous-intent-sha256 <sha>` and,
after mutations, `--previous-result <ref> --previous-result-sha256 <sha>`. Preserve immutable prior refs and receipts.
Only explicit rationale-to-capture promotion is allowed. Pass each prior normalized rationale's canonical
SHA-256 via `--supersede-rationale` in plan and bind with new explicit approval, even without PLAN_REVIEW.

Independently verify ownership for `--control-path <exact-ref>` within the plan folder or canonical workflow
evidence/state paths. Pin exact refs in intent. Later calls default to them and cannot change them except
by approved cumulative addition. Use read-only `check_knowledge_targets.py baseline --contract v2 --root .`
before mutation as specified there. V1 format stays unchanged. This is not exhaustive filesystem monitoring.
Block on uncertain ownership or baseline completeness.

```bash
python .agents/scripts/check_knowledge_targets.py reconcile --root . --contract v2 \
  --workflow-id <id> --intent <ref> --intent-sha256 <sha> --phase result \
  --dispatch-baseline <ref> --dispatch-baseline-sha256 <sha>
```

Before each mutating dispatch run the same command with `--phase preflight` (no dispatch baseline); `ready`
or legitimate `not_enabled` is the expected outcome, not a transition permission. Run after every relevant
accepted mutating return (preparation, implementation, delegated production, tester including PRE, remediation)
with that dispatch's verified baseline and the pinned aggregate baseline. An explicit approved multi-dispatch
schedule is bound via `intent --staging-ref <approved-schedule.json>`, exactly `{"writer_dispatch_id":"<id>","before_writer_dispatch_ids":["<id>"]}`.
Reserve distinct orchestrator dispatch IDs before approval. Raw reconcile requires `--dispatch-id` when allowing
pending; only named earlier returns are eligible. The pilot also checks stage and accepted writer deadline;
no pending in final TESTING, review or completion. The designated writer must have an accepted result before
review when a schedule exists. For the explicit OMP native subpilot, the existing advisor session binding
and native task hook correlate the reserved logical ID with the native ID; other runners retain manual evidence
and are not certified. Report outstanding rows/docs individually. Apply the linked provenance rules even
when pending, including unauthorized-path refusal, partial-row restrictions and concurrency limits.
After first acceptance for an intent supply the latest accepted receipt via
`--previous-result <ref> --previous-result-sha256 <sha>` at every later checkpoint to detect reverted
obligations and raw registry-only changes.

Before code review reconcile with `--phase review` without dispatch baseline or pending flag. Retain exact
successful review-readiness JSON and SHA for the actual accepted event/cycle. Before completion run
`--phase complete --review-receipt <accepted-readiness-ref> --review-receipt-sha256 <sha>`.
Apply the linked snapshot and re-review rules even for inactive knowledge.

Apply [Knowledge provenance and approval](./RUNTIME_CONTRACT.md#knowledge-provenance-and-approval)
for authority and structured reconciliation outcomes. Exit 1 means findings, 2 unusable evidence.
Keep accepted dispatch evidence, prevent rollback of completed operations and require all pending work
before review.

Historical pilot compatibility: Batch G changes live pilot evidence shape and requires the v2 baseline; do
not resume pre-G nonterminal pilot records with the new checker or reconstruct past baselines. Finish them
with their pinned previous harness or restart an explicitly approved isolated pilot. Historical completed
records retain receipt-based validation. Use v1/pilot calls only on their pinned v5 harness. Installed-runtime
proof and explicit release acceptance remain separate gates for the v6 candidate.

### Project knowledge v2 consumption rehearsal (inactive)

Follow [verified consumption](./RUNTIME_CONTRACT.md#verified-context-consumption) for selection, recording and reuse.

### OMP native knowledge subpilot (Batch H)

Only for a new explicitly approved OMP v2 pilot with independently approved advisor checkpoint enrollment. Add `execution.project_knowledge.native_guard` equal to `.agents/orchestration/runtime/<id>-evidence/knowledge-native.json`. Use the existing `advisor_checkpoint_bind` to bind the main session; then call `knowledge_dispatch_arm` with workflow_id, reserved logical dispatch_id and role before the first child dispatch (initializes the journal). Arm again before each implementer, tester or code_reviewer task; this is not approval. For the native subpilot, replace manual pilot steps 3–4 with this boundary procedure. The native hook checks state/role and runs preflight with baseline capture or review readiness, saves immutable evidence and the correlated native ID before allowing the single task. It observes terminal child lifecycle through the existing advisor inventory. No parallel or nested tasks in this serialized subpilot. Do not enable advisor checkpoint implicitly or change routing. Missing binding is not a certified pilot; do not proceed without explicit successful bind/arm.

After a mutating return, accept the ordinary role result and run `knowledge_runtime.py --root . --state <runtime> --phase result --dispatch-id <reserved-id>`
(add --allow-pending only when approved). The adapter derives the boundary baseline, rejects mismatched caller
baselines, and requires the matching terminal native event. Pin result as usual. Before another task or completion
outstanding native mutations must be reconciled. For review, use the exact readiness pointer stored in the
native journal; accept only the actual completed reviewer result. The terminal validator verifies native
result and reviewer lineage. Failed/aborted mutation returns still require reconciliation, not a successful
task verdict. A missing lifecycle event blocks; repair evidence through explicit runtime review, never invent
a completion. Manual/non-OMP pilot remains available but not native-certified. No provider attestation or
exhaustive shell/mutation interception is claimed. Do not resume an in-flight manual pilot as native.

For optional context use `--runtime-state <runtime>` on select and record; the accepted mutation epoch invalidates
reuse after any accepted mutation (conservative, not capability-specific). For byte-assured dispatch record
also takes `--assurance-dir <dir> --assurance-input <input> --binding-sha256 <caller-held-hash>`. This verifies
active frozen refs, bundle and binding identities and exact bound prompt; where native journal is enabled
it also checks the observed task prompt hash and terminal event. Without verified delivery/epoch do not reuse
reported reads in enrolled native pilots. Selection remains advisory; record failure does not waive enforcement.
This does not prove provider delivery or agent read execution.
