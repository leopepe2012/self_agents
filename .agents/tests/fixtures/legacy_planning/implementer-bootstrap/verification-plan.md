# Verification plan — Implementer project-gate bootstrap

```yaml
verification_plan:
  objective: Prove the shared bootstrap contract, conditional runtime enablement, advisory skill handoff, compatibility preservation, and provider delivery for every enabled runtime.
  source_acceptance_criteria:
    - spec.md requirements R-BOOT-01 through R-EVID-01
    - approved source plan .agents/plans/2026-10-14-implementer-project-gate-bootstrap.md
  environment:
    prerequisites:
      - Node.js with node:test
      - Python 3.12
      - provider runtime and credentials only for a runtime selected for enabled delivery verification
    constraints:
      - No new test dependency.
      - Provider attempt timeout is 180 seconds, maximum two temporary-fixture attempts per runtime, total live-probe budget 20 minutes; production-wiring confirmation runs only after a successful temporary probe.
      - Missing runtime or credentials yields not_verified and no production registration.
      - PRE test-design budget is 12 minutes with one amendment batch; runner time is tracked separately.
  pre_implementation_baseline:
    expected_outcome: expected_missing_contract
    classification: expected_red
    reason: planned_missing_contract
    rules:
      - Assert the planned module/extension path or validator behavior explicitly before import/execute; module-not-found, missing tool, and harness failure are not valid red evidence.
      - Keep baseline artifacts limited to shared CLI behavior, OMP latch behavior, and missing hook-target validation.
    entries:
      - artifact: .agents/tests/project-gate-bootstrap.test.mjs
        obligations: [R-BOOT-02, R-BOOT-03, R-BOOT-04]
      - artifact: .omp/extensions/project-gate-bootstrap.test.mjs
        obligations: [R-BOOT-05]
      - artifact: existing Python validator test modules
        obligations: [R-MAP-01, R-EVID-01]
  cases:
    - id: VP-001
      objective: Verify the frozen shared builder and CLI contract.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [bootstrap content identity, role filtering, child workspace discovery, real-path containment, CLI stdout protocol]
      risk_tags: [shared/core utility, global-runtime]
      triggers: []
      setup: [temporary repository/worktree fixtures with root/runtime gates, nested cwd, spaces, outside-root symlink where supported]
      inputs: implementer, non-implementer, unknown role, invalid payload, missing gate, oversized gate, Codex root override/root gate/catalog fallback, Claude root gate/catalog fallback, and native OMP gate
      steps: [execute node test artifact against shared module and CLI]
      expected_result: Exact path/SHA and compact read_original context are returned by default for confirmed implementer using the bounded bootstrap order; optional inline is complete and below a verified hard cap; the selector does not claim nested/custom authoritative discovery; other/unknown roles follow skipped/diagnostic rules; outside-root paths are unread; stdout remains valid protocol JSON and diagnostics remain on stderr.
      evidence_required: [command, exit code, assertion names/output]
    - id: VP-002
      objective: Verify OMP implementer filtering and once-per-runtime lifecycle.
      level: unit
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [OMP project-gate extension, before_agent_start role identity, extension-runtime latch]
      risk_tags: [global-runtime]
      triggers: []
      setup: [provider-free fake pi handler and fresh extension instances]
      inputs: main, non-implementer, unknown child, confirmed implementer, fallback, repeated turn, new runtime
      steps: [execute OMP extension node test]
      expected_result: Only confirmed implementer receives one hidden bootstrap/fallback per extension runtime; unknown identity does not consume the latch; a new runtime injects again.
      evidence_required: [command, exit code, assertion output]
    - id: VP-003
      objective: Verify orchestrator suggestions remain advisory and implementer decisions are traceable.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [dispatch skill_suggestions, implementer skill_decisions, mandatory skill triggers]
      risk_tags: []
      triggers: []
      setup: [contract fixtures for empty, applicable, missing, and stale suggestions]
      inputs: empty suggestions and mixed loaded/skipped/additional decisions
      steps: [run contract-validator tests and inspect canonical contract markers]
      expected_result: Suggestions originate from orchestrator with rationale, empty is valid, hook selects none, implementer reports actual decisions, and mandatory higher-authority triggers remain effective.
      evidence_required: [fixture names, validator command, exit code]
    - id: VP-004
      objective: Preserve permissions, transitions, preflight ownership, and unrelated hooks.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [Claude boundary hooks, OMP boundary extension, workflow transitions, agent sandbox and approval metadata]
      risk_tags: [security-boundary, global-runtime]
      triggers: []
      setup: [current repository contracts]
      inputs: actual implementation diff
      steps: [run existing boundary tests and agent/workflow validators; inspect diff for dependency, state, permission, and transition changes]
      expected_result: Existing controls still pass and the delta introduces no write blocker, persisted session state, dependency, permission change, or transition change.
      evidence_required: [commands, exit codes, diff assessment]
    - id: VP-005
      objective: Verify repository hook command targets and skill-map fallback are valid.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [SessionStart command targets, skill-map discovery maintenance, validator fixtures]
      risk_tags: [global-runtime]
      triggers: []
      setup: [fixture with valid target and fixture with missing repository target]
      inputs: Codex and Claude hook configurations
      steps: [run validator/audit negative tests and static commands]
      expected_result: No configured repository command points to a missing script; the valid discovery/maintenance path is documented; the missing-target fixture fails deterministically.
      evidence_required: [negative fixture output, static command exit codes]
    - id: VP-006
      objective: Verify runtime status and conditional registration remain consistent.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [runtime compatibility manifest, runtime adapter registrations, validators and audit]
      risk_tags: [global-runtime]
      triggers: []
      setup: [fixtures for verified, unsupported, and not_verified statuses]
      inputs: each runtime status paired with present or absent adapter registration
      steps: [run runtime compatibility audit tests and static audit]
      expected_result: Verified runtime without registration and unverified runtime with registration fail; unsupported/not_verified runtime without registration passes with explicit deferral; static pass never promotes delivery status.
      evidence_required: [fixture matrix, command, exit code]
    - id: VP-007
      objective: Verify temporary adapter delivery before registration and production delivery for every runtime subsequently enabled.
      level: functional
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [temporary probe hook, provider-backed child bootstrap delivery, production registration, first child action, authoritative gate resolution, read_original flow]
      risk_tags: [global-runtime]
      triggers: []
      setup: [read-only implementer probe, version capture, independent marker path/content, runtime trace or diagnostic]
      inputs: one normal gate and, when size limit is relevant, one oversized fixture gate; skill_suggestions.items is empty
      steps: [probe the unregistered adapter through a temporary fixture, capture hook invocation/output and child resolution, stop after 180 seconds, retry once only for transient launch, register only on success, repeat once through production wiring]
      expected_result: A successful temporary probe records verified and is followed by matching production delivery before child action; unavailable/repeatedly failing capability remains not_verified and unregistered; unsupported capability is recorded with source. Path/SHA and delivery mode match child workspace, read_original causes the original gate to be read before action, and permissions remain unchanged.
      evidence_required: [runtime/version, invocation trace, protocol output, child-observed marker and resolved gate, attempt duration/result]
  execution_order: [VP-001, VP-002, VP-003, VP-005, VP-006, VP-004, VP-007]
  verification_mapping:
    - requirement_or_case_ids: [R-BOOT-01]
      observable_surface: enabled runtime child startup and first action
      expected_result: Temporary adapter delivery is verified before registration, and every registered runtime then delivers the correct bootstrap before confirmed implementer action.
      existing_check: null
      coverage_gap: provider-backed delivery unverified
      artifact_action: create
      source_ref: spec.md R-BOOT-01
    - requirement_or_case_ids: [R-BOOT-02]
      observable_surface: shared builder and CLI context metadata
      expected_result: Path/SHA identify the selected file; inline is complete and read_original is explicit and untruncated; authoritative resolution remains separate.
      existing_check: null
      coverage_gap: shared module and tests absent
      artifact_action: create
      source_ref: spec.md R-BOOT-02
    - requirement_or_case_ids: [R-BOOT-03]
      observable_surface: builder/CLI role and error result
      expected_result: Confirmed implementer gets injected/fallback; other role is skipped; unknown/invalid input is diagnostic-only.
      existing_check: null
      coverage_gap: shared module and tests absent
      artifact_action: create
      source_ref: spec.md R-BOOT-03
    - requirement_or_case_ids: [R-BOOT-04]
      observable_surface: fixture workspace discovery and resolved read path
      expected_result: Child checkout is used, runtime filename semantics are preserved, and outside-root paths are rejected.
      existing_check: null
      coverage_gap: discovery and containment tests absent
      artifact_action: create
      source_ref: spec.md R-BOOT-04
    - requirement_or_case_ids: [R-BOOT-05]
      observable_surface: OMP before_agent_start handler across repeated/fresh extension instances
      expected_result: One injection per confirmed implementer runtime with correct latch behavior.
      existing_check: .omp/extensions/workflow-bootstrap-reminder.test.mjs provides only the analogous top-level latch pattern
      coverage_gap: implementer project-gate extension absent
      artifact_action: create
      source_ref: spec.md R-BOOT-05
    - requirement_or_case_ids: [R-SKILL-01, R-SKILL-02]
      observable_surface: dispatch and implementer handoff contracts
      expected_result: Suggestions are rationale-backed and advisory; decisions reflect actual reads/skips/additions without weakening mandatory triggers.
      existing_check: null
      coverage_gap: fields and fixtures absent
      artifact_action: extend
      source_ref: spec.md R-SKILL-01 and R-SKILL-02
    - requirement_or_case_ids: [R-COMPAT-01]
      observable_surface: existing boundary tests, validators, config and diff
      expected_result: Current permissions, transitions, preflight ownership, and unrelated hooks remain unchanged and passing.
      existing_check: Claude/OMP boundary tests and existing agent/workflow validators
      coverage_gap: bootstrap coexistence assertions absent
      artifact_action: extend
      source_ref: spec.md R-COMPAT-01
    - requirement_or_case_ids: [R-MAP-01]
      observable_surface: configured SessionStart command targets and negative validator fixture
      expected_result: No hook references a missing repository script and future missing targets fail validation.
      existing_check: audit_runtime_compatibility.py currently checks SessionStart presence only
      coverage_gap: target-existence validation absent
      artifact_action: extend
      source_ref: spec.md R-MAP-01
    - requirement_or_case_ids: [R-EVID-01]
      observable_surface: compatibility status/provenance and adapter registration matrix
      expected_result: Only verified runtimes are registered; unsupported/not_verified deferrals are explicit; static evidence cannot claim delivery.
      existing_check: runtime compatibility manifest/audit has manual probe lists but no status-gated registration
      coverage_gap: status schema and conditional wiring validation absent
      artifact_action: extend
      source_ref: spec.md R-EVID-01
  non_goals:
    - Proving semantic compliance with every injected rule.
    - Blocking writes or handoffs based on bootstrap acknowledgement.
    - Testing unregistered unsupported/not_verified runtime delivery.
  zero_obligation_rationale: null
```

Final testing uses one consolidated assessment/amendment batch. A new harness/dependency, unverified consumer behavior, required second expanding batch, or exhaustion of the 12-minute design budget produces a gap report and re-scope instead of silent expansion.
