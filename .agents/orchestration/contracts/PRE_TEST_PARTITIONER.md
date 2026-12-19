# PRE Test Partitioner — Judge-Assisted Advisory Contract

**Status (2026-10-24): dormant tooling.** Single-tester PRE is the only active
path. Revive partitioned PRE only through the live pilot runbook at
`.agents/maintenance/testing/2026-10-19-pre-partition-live-pilot-runbook.md` with
independently verified concurrent-workspace isolation and canonical
aggregation evidence; nothing in this file waives that requirement. The
partition scripts and tests remain in place as dormant tooling.

**Scope:** approved spec-first `PRE_IMPLEMENT_TESTING` obligations only. This policy
is separate from `TEST_SCOPE_SELECTOR.md` (POST implementation impact selection).
Stage 2 provides **candidate assessment, not parallel execution**. Stage 3 adds a separate filesystem-backed **dispatch preflight** in `validate_pre_partition_dispatch.py` and mandatory independently verified provider capability/isolation evidence; neither Jev nor policy candidate approval alone authorizes parallel testers.

## Stage 3 dispatch guard (moved from DISPATCH_CONTRACT.md)

**Executable guard:** `.agents/scripts/validate_pre_partition_dispatch.py` is the
Stage 3 authority for the frozen dispatch-envelope schema, approved PRE
obligation/partition ownership, identical effective source snapshots (including
modified/untracked files), isolated tester workspaces, exclusive test-only
paths, partial outputs, resource claims and runtime-capability record shape.
Do **not** restate or reinterpret its field-by-field checks in agent prompts.

```bash
python .agents/scripts/validate_pre_partition_dispatch.py \
  --plan <verification-plan.json> --policy <stage2-candidate.json> \
  --dispatch <dispatch-envelope.json> > preflight.json
# After both sibling tester returns (or an attempted run):
python .agents/scripts/validate_pre_partition_dispatch.py \
  --plan <verification-plan.json> --policy <stage2-candidate.json> \
  --dispatch <dispatch-envelope.json> \
  --post-preflight preflight.json > postflight.json
```

Orchestrator owns the call, the real provider/cwd isolation probe, user-approval
and pre-existing Git-state provenance, two **sibling** canonical `tester`
sessions and separate mutation baselines. **Any failed guard or unverified
runtime probe => one tester in normal PRE**. Both guard modes always return
`dispatch_authorized: false`; passing is audit evidence, **not permission**
to activate production parallelism. Canonical aggregation and independently
reviewed real OMP runtime evidence are required before production parallel
PRE activation; consult the live pilot runbook under `.agents/maintenance/testing/`.
Worker deltas are test-only partial artifacts; neither worker nor the pre/post
guard may emit `baseline_ready`. The separate prepare/finalize integration
gate lives in `validate_pre_partition_aggregation.py` (prepare/finalize modes)
and the dormant "Partitioned PRE integration and recovery" pointer in
`TESTING_CONTRACT.md`; only a canonical tester integrator can write combined
PRE test artifacts.

## Ownership and invariants

- `planner` proposes up to two partitions from approved `verification_mapping`;
  assignment uses normalized atomic `pre_obligation_id`, not a 1:1 VP assumption.
  One mapping may cover multiple VP/requirement IDs; multiple mappings may cover one VP.
- `orchestrator` owns structural validation, judge dispatch, policy reduction,
  bounded adjustment, fallback and provenance. Only orchestrator calls
  `jev_judge_batch` for PRE partition feasibility.
- `tester` cannot call Jev, repartition work, invent expected results or expand PRE
  scope. The main/orchestrator cannot modify test artifacts.
- The judge cannot certify workspace isolation, discover repository dependencies,
  change approval, weaken core PRE checks or authorize parallel tester dispatch.
- All outputs from the Stage 2 policy evaluator contain
  `dispatch_authorized: false`; Stage 3 owns runtime isolation/dispatch checks.
- No new PRE state/transition, evidence semantics, runtime schema/version or agent
  routing; preserve zero-obligation and historical plans.

## Deterministic structural preflight

Normalize with `.agents/scripts/validate_pre_partition_proposal.py`. Pin the
approved mapping fingerprint, partition revision (starts at 0), and effective
pre-implementation source/test snapshot fingerprint including any user workspace
changes. `PRE-LEGACY-NNN` positional IDs exist only under that mapping fingerprint.

Before calling Jev, inspect and reference independently verified facts:
- exact-once allocation of approved PRE obligations;
- mappings sharing the same VP case and known mutable test path/fixture/harness;
- known inter-obligation setup, test/resource coupling and dependencies;
- completeness of inspected surfaces and any remaining unknowns;
- actual source/test snapshot identity and approved expected behavior.

An indivisible `verification_mapping` entry cannot be split. Co-locate connected
obligation groups. A known conflict must be resolved deterministically, **not**
by requesting permission from the model. Material unknown/partial structural
evidence forces investigation or sequential fallback. A genuine verification-plan
gap returns to the existing spec/approval route, not a silent scope reduction.

## Batched semantic challenge (advisory)

Use the registered OMP `jev_judge_batch` with one bounded shared `state`
(JSON encoded string) containing approved behavior, both partitions, verified
structural relations, source snapshot, assumption list, known unknowns, and
the other partition summary.

For each unique VP assignment use a stable
`VP-001@PRE-P01@r0` question ID. If there is no VP case reference for a
mapping, use `PRE-O-001@PRE-P01@r0`. Do not ask redundant questions for
the same VP+partition. Each question should identify possible semantic
cross-batch dependency or resource-isolation concern, not request a final decision.

```yaml
state: '{"approved_mapping_ref":"<ref>","snapshot_ref":"<ref>","partition_revision":0,"partitions":[...],"verified_relations":[],"unknowns":[]}'
questions:
  VP-001@PRE-P01@r0:
    type: choice
    instructions: >-
      Using ONLY supplied evidence, is this VP assignment semantically
      compatible with parallel PRE work in the other partition? Identify
      uncertainty and possible cross-batch coupling without inferring
      unobserved dependencies or approving execution.
    criteria: '{"no_concern":"No concern surfaced","potential_dependency":"Possible dependency to verify","requires_isolation":"Requires verified resource isolation","insufficient_context":"Input evidence insufficient"}'
```

**Tool wire format:** `state` and each `choice.criteria` are JSON-encoded
**strings**, while `questions` is a native question map. The successful
response preserves question IDs under `judgments` with raw TypeSafe typed
objects plus `model` and `usage`. Preserve raw results; normalize only
when the actual installed response shape is recognized. Do **not** assume an
undocumented `ChoiceResponse` field or manufacture numerical confidence.

Normalized advisory outcomes:
`no_concern | potential_dependency | requires_isolation | insufficient_context`.
Save three separate layers: raw keyed model assessment, orchestrator policy
outcome with evidence, and effective partition candidate. A stale, partial or
malformed result cannot trigger a repartition. Jev failure or unavailable tool
never blocks PRE: continue with verified deterministic candidate or sequential.

## Reducer / bounded adjustment

Read-only executable policy demonstration and fixture validator:

```bash
python .agents/scripts/evaluate_pre_partition_policy.py \
  --plan <normalized-verification-plan.json> \
  --assessment <normalized-structural-and-judge-input.json>
```

`assessment` contains:
- `partition_revision` (0..2), exact `plan_fingerprint`,
  `source_snapshot_fingerprint`;
- `structural: {completeness: complete|partial|unknown, evidence_refs: [...],
  unknowns: [...], verified_relations: [{obligation_ids:[A,B], evidence_refs:[...]}]}`;
- optional `judge: {mode: advisory, status: ok, partition_revision,
  plan_fingerprint, source_snapshot_fingerprint,
  response: {ok:true, judgments:{<question-id>: <typed-object>}},
  assessments:[{question_id, outcome, assessment_ref}]}`;
- optional `resolved_judge_concerns` entries with exact `question_id`,
  `resolution: refuted_by_verified_evidence` and concrete `evidence_refs`.

| Evidence | Judge output | Policy |
|---|---|---|
| Verified cross-partition dependency or shared mutable artifact | Any | Move whole connected atomic obligations; if no 2-way result, sequential |
| Structural picture incomplete or material unknown | Even `no_concern` | Investigate or sequential; never accept model assertion |
| Structurally verified independent candidate | `no_concern` | Candidate only, still requires Stage 3 isolation |
| Verified candidate | Uncorroborated `potential_dependency` | Investigate; sequential unless verified refutation |
| Verified candidate | `insufficient_context` | Sequential fallback |
| Verified candidate | `requires_isolation` | Retain isolation requirement, never authorize dispatch |
| Jev absent, stale, partial or malformed | Ignored | Verified deterministic candidate or sequential |

Bounded orchestrator adjustment may reassign **whole approved obligations** only;
max **two** partition revisions, never modify scope or expected results. A
cross-partition verified edge triggers `reassessment_required`, full deterministic
validation and new revision-bound judge questions; *old judgments are invalidated*.
A returned partition that collapses to one group triggers sequential PRE.
A model concern **without corroborated verified evidence** cannot move an
obligation. A documented refutation may retain a candidate despite disagreement.

Reducer outputs: `two_partition_candidate`, `reassessment_required`, or
`sequential_fallback`. Every result has `dispatch_authorized: false` and
`scope_modified: false`, with reasons, revision and trace. It neither inspects
the repository independently nor proves that `evidence_refs` are genuine.
That structural verification and any actual runtime isolation remain
orchestrator responsibilities, with the latter deferred to Stage 3.

## Acceptance boundary

Reject false positive model advice against verified conflict; ignore malformed
or stale judgments; preserve immutable approved PRE scope; accept valid legacy
single-tester PRE; never use PRE judge for POST impact selection or PRE narrowing;
never emit `baseline_ready` based on a partition candidate; preserve existing
PRE expected-red/manifest and POST `tests_passed` evidence semantics.

This stage changes **contracts and a read-only policy evaluator**, not OMP
runtime wiring, tester ownership or workflow topology.
