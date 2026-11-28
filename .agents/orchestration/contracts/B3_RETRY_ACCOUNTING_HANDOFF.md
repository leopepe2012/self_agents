# B3 implementation handoff — retry accounting

**Current status:** staged source implementation and final regression pass completed; writer remains disabled. The final review checkpoint below supersedes the historical slice statuses. No activation or migration certification.

Baseline: merged B2 `10faf57a1453724f9e41b1e4276506d91d1f7d0f`. Development and CI are confined to chiendao1808-dev/self_agents.

## G04/G05 implementation decisions (staged, not activated)

- Retain logical slot and separate immutable ordinal from execution capacity. Authoritative arm reserves E, consumes D and, for subsequent allocations, W. Prepare is free. Derive from verified boundary/resolution lineage; no independent mutable counters.
- Every actual or uncertain-but-safely-resolved execution consumes E. Only positively verified native veto releases E in this first slice. Infrastructure classification from model text, report status, native failed/aborted or timeout is insufficient; the infra-only evidence adapter is still pending.
- Policy defaults match D05: E2/I2/C2/N1/D5/W20. Initial workflow/role overrides may tighten defaults; raising limits is reserved for T03 explicit authorization. Role overrides cannot relax workflow caps or set workflow-wide budget. Policy identity and reservation digest bind the workflow and knowledge policy.
- Same-slot retry after rejected return charges C once; sealed successors separately charge C. Native veto retry charges N at allocation, never at predecessor settlement. No aggregate or recovery refund.
- Existing v6/B2 behavior and enrollment switches remain unchanged until integrated live/historical readers, native guard, policy pinning and all category checks are implemented together. No migration, no topology expansion.

## Scope of first commit

B3-T01 foundation: pure validated policy/reservation/replay engine and executable accounting traces in existing activation suite. Not yet connected to bootstrap, prepare/arm, recovery, history or writer profile. Do not treat it as runtime enforcement or completed T01.

Next: integrate staged B3 profile + policy pin; verify exact reservation at arm and replay; integrate active correction limit and pending validation; native veto and evidence-backed infra settlement; extension receipt and diagnostic facade. Preserve strict existing testing/review/schedule limits. Run complete CI and final review before requesting merge.


## Second staged slice — verified replay / RC05 bridge

- Reuse B2's exact immutable delivery-chain reader for correction counting,
  including current pending seal and historical replay. Initial seal costs
  zero; a rejected predecessor's redispatch consumes C at allocation even
  when the successor has not delivered a report. Never refund aggregate
  dispatch or workflow recovery counts.
- Reject closed lineage with missing settlement, incompatible outcome and
  disposition, boolean ordinals and missing verified sealed-revision counts.
  Verify policy pointer shape; propagate snapshot/chain validation errors.
- `prepare_reservation` is a read-only proposal over already core-verified
  records; `replay_verified_lineage` accepts a verified current pending
  boundary and revision. These functions do not authenticate evidence by
  themselves or publish reservations. Runtime integration must obtain the
  pending boundary/revision from authoritative state and recompute at arm.
- Regression fixtures cover RC05 allocation and settlement, pending
  supersession, duplicate/foreign identity, missing snapshot propagation,
  unclosed records and workflow-wide recovery cap.

Status: T01 in progress; reader/profile pin, authoritative arm/replay,
and live B3 correction-limit integration still pending. B2 writer and
existing workflow/profile semantics are unchanged. No activation.


## Third staged slice — B3 profile, publication and replay

- B3 inherits B2 delivery/disposition semantics; profile selector rejects mixed
  retry fields. Fresh enrollment and live writer are disabled by default;
  historical reader is independent. Optional project configuration
  .agents/orchestration/retry-policy.json has a workflows object keyed by
  delivery workflow, each with optional limits and roles dictionaries.
  Values are validated and normalized at bootstrap; no mid-instance config read.
- Core prepare derives reservation, arm recomputes exact boundary under
  existing CAS/lease, claim/context and candidate validation check pending
  accounting, closed history replays typed reservations and B2 revision chain.
  Legacy limits and independent schedule/review/testing guards remain.
- RC05 uses typed correction count at redelivery and artifact rejection; prior
  B2 chain format and hard cap remain. Native hook recognizes B3 but Python
  claim remains authoritative and staged writer is disabled.
- Recovery status includes read-only accounting projection. No native infra-only
  source has been established. Bounded extension and integrated regressions pending.


## Fourth staged slice — bounded extension and recovery diagnostics

- Explicit extend-retry-budget publication uses the existing CAS lock and
  requires settled current slot/intent and exact stored user confirmation.
  Receipt binds base policy digest, closed lineage prefix, predecessor and
  prior extension. Each exhausted limit may rise exactly one, once per slot
  (workflow recovery once per workflow), never above default+1. This is a
  conservative implementation choice pending combined review. No extension
  while a claim, allocation or partial recovery is outstanding.
- Historical allocation replays extension epochs; prior reservations and
  consumed counters are retained. RC05 correction readers honor effective
  cap while bounding chain length. Ordinary schedule/approval/cycle/review
  guards remain independent. Confirmation is orchestrator-recorded evidence
  within the existing trust boundary, not cryptographic proof of human action.
- Native lifecycle currently exposes only status, child and session identity.
  No trusted infrastructure-only cause exists in this adapter; do not infer
  it from failed/aborted, timeout, model text or a clean delta alone. T08
  positive infrastructure exemption remains blocked pending runner evidence.
  Recovery status explicitly reports this limitation.
- Source-level fixtures added. Runtime writer remains disabled; no G04/G05
  activation or installed certification claim.


## Fifth staged slice — initial policy integrity

- Canonical immutable bootstrap snapshot core-retry-policy.json is persisted
  before state CAS; proposal is read-only and refuses conflicting orphan bytes.
  State pin must match exact snapshot bytes and digest, including before first
  dispatch. No fallback enrollment over retained B3 snapshot.
- Legacy profiles refuse B3 policy fields. Native guard verifies canonical
  pointer; Python readers validate normalized values and snapshot equality.
- Added bootstrap tamper and confirmation mismatch tests. No activation.


## Sixth staged slice — independent infrastructure adapter and integrated test

- Opt-in external Ed25519 evidence uses the pre-provisioned independent
  recovery authority (distinct signed statement type, no private key in
  harness). Observer must establish actual transient provider/runner cause
  and absence of task execution, retain source bytes and correlate exact
  boundary, claim, owner, terminal chain and baseline. Existing terminal
  and reconciliation guards still apply; exact unchanged workspace is
  independently checked live. No accepted/malformed return, sealed delivery,
  external retirement or partial mutation can qualify.
- Conservative initial scope: mutation boundaries (implementer/tester);
  reviewer retains normal accounting pending an equivalent independently
  verified workspace contract. Unprovisioned authority or unknown failures
  receive no exemption. This is a supported external evidence interface,
  not proof that OMP emits reliable provider error causes or that an actual
  external observer is installed. No native automatic classification.
- Integrated active-v6 synthetic fixture exercises arm/claim, signed
  interruption, forged identity and mutation rejection, infrastructure
  allocation, unknown failure charge, stale CAS, extension publication,
  ordinal continuity, historical replay without Git, and tampered evidence.
- Writer stays disabled. Actual external observer deployment, review,
  current CI and full G04/G05 matrix are not yet certified.


## Final hardening and review checkpoint

Verified source revision: `0748a111d9cecc3476999d0e0dc16bfe36871c09`; source tree `036fdd6cd61a27a4042f1d51b428c71840d095a7`.
Both push run 46042365412 and pull_request run 46042373828 completed
successfully (validate, v5-compatibility-fixtures, windows-knowledge-publication).
The final documentation-only consolidation and squash will have a new SHA;
these results refer to the verified pre-squash revision, not a future run.

- FR01: extension publication checks exact derived logical slot, intent,
  active role and BLOCKED resume target/preceding stage. Historical B3 replay
  derives each slot from retained transition history. Negative slot/intent/
  resume tests passed in the regression suite.
- FR02: active-v6 synthetic runner integration now settles attempt three
  after extension; B3 PRE/final delivery, redelivery and review lifecycle
  fixtures cover feature, bug and quick workflows. The initial CI failure
  was the stale cycle-mismatch error expectation; corrected by 0748a11
  without weakening the guard. Full current suite passed.
- FR03: B3 tester boundaries pin unique opened cycle tokens. Metrics use
  derived dispatch ordinal and a read-only retry projection; summary
  derives current settlement and slot counters from authoritative lineage.
  Missing measurement is not an accounting fact. Legacy metrics remain
  observational.
- FR04: Python and JS readers reject mixed profiles and compare immutable
  policy snapshots. v6 topology and delivery workflow membership unchanged.
  B1/B2 paths, active v6, staged v5 and Windows publication fixtures passed.
  Existing schedule, review and testing guards remain independent.
  This is staged-source compatibility evidence, not a complete installed
  G05 release/migration/rollback certification.
- FR05: source review of the retry engine, extension publication, signed
  infrastructure evidence, cycle binding, historical replay, telemetry,
  and profile guards reconciled the above findings. No GitHub review
  comments were present at the verified checkpoint. This was the implementing
  assistant's review, not a separately executed independent reviewer session.

### Merge versus activation boundary

The proposed merge is reader-first and leaves B3_PROFILE_WRITER_ENABLED
false. No active-instance migration is authorized. Remaining activation
concerns are explicitly carried forward: independent external infrastructure
observer deployment and key custody, installed OMP end-to-end evidence,
reviewer infrastructure exemption (conservative accounting until supported),
full G04/G05 release compatibility and rollback/quiescence evidence,
and supported migration policy. Signed synthetic evidence tests do not
establish that a real observer is deployed. Extension +1 once per exhausted
limit is the proposed conservative implementation bound; explicit user
confirmation remains required for each extension. Neither a merge nor CI
pass authorizes activation. Separate user review/merge confirmation remains
required.
