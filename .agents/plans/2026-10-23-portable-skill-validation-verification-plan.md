# Portable skill validation verification plan

Source acceptance: [spec](2026-10-23-portable-skill-validation-spec.md), REQ-001 through REQ-004. New capability has no existing executable coverage; use stdlib unittest, grouped subtests and temporary fixtures, not a new test framework. Estimated baseline design: low, four behavior groups; exhaustive unrelated lint/quality cases deferred out of scope.

```yaml
verification_plan:
  objective: Prove structural validation, predictable failures and three-file portability.
  source_acceptance_criteria: [REQ-001, REQ-002, REQ-003, REQ-004]
  environment:
    prerequisites: [Python 3.12, isolated venv with requirements-skill-validation.txt installed, stdlib unittest]
    constraints: [No global installs, no validation-time network, preserve prior dirty files and report, no broad suites]
  cases:
    - id: VP-001
      objective: Valid skills and boundary values pass.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [YAML skill acceptance]
      risk_tags: []
      triggers: []
      setup: [Temporary SKILL.md fixtures]
      inputs: UTF-8 LF and CRLF; folded description; nested metadata; allowed optional root keys; name length 64 and description length 1024; ordinary TODO prose and fenced scaffold examples.
      steps: [Invoke the single-target CLI]
      expected_result: Exit 0 and readable success diagnostic; file bytes unchanged.
      evidence_required: [Exact method IDs, fixture outcomes, exit codes, matching pre/post input snapshots]
    - id: VP-002
      objective: Invalid content fails safely with useful diagnostics.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [YAML and scaffold rejection]
      risk_tags: [security-boundary]
      triggers: []
      setup: [Temporary malformed SKILL.md fixtures]
      inputs: Missing/broken delimiters; malformed/unsafe/nonmapping YAML; duplicate root keys; unknown or nonstring/unhashable keys; missing/blank/nonstring name or description; invalid hyphens/case; lengths 65/1025; angle brackets; description and standalone unfenced body TODO scaffold.
      steps: [Invoke the CLI for grouped invalid cases]
      expected_result: Each returns exit 1 with the relevant failure category and no traceback; no unsafe constructor is executed.
      evidence_required: [Exact method IDs, grouped case outcomes, diagnostics, exits, matching pre/post input snapshots]
    - id: VP-003
      objective: Usage, file and dependency failures remain actionable.
      level: functional
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [CLI failure contract, explicit dependency setup]
      risk_tags: []
      triggers: []
      setup: [Use subprocesses; hide site packages with Python -S for absent PyYAML]
      inputs: Missing/extra CLI arguments; missing directory/SKILL.md; unreadable or invalid UTF-8 file; valid target without PyYAML.
      steps: [Invoke each failure mode; simulate unreadable file portably if permissions do not enforce it]
      expected_result: Usage or missing dependency exits 2; target/read/decode failures exit 1; all emit concise guidance without traceback or install/network attempt.
      evidence_required: [Exact method IDs, diagnostics and exits, matching pre/post input snapshots]
    - id: VP-004
      objective: The copied three-file bundle works independently of repository and cwd.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [Portable script and skill resource resolution]
      risk_tags: []
      triggers: []
      setup: [Copy exactly the three runtime files preserving .agents layout into a temporary foreign root containing spaces and non-ASCII characters; use an unrelated cwd]
      inputs: Valid and invalid external target directories; copied skill entrypoint and relative script/requirements references.
      steps: [Resolve resources relative to copied SKILL.md; run copied script by explicit path against both targets]
      expected_result: Resource paths exist in the copied root; valid target exits 0, invalid YAML exits 1 without traceback; no original checkout or Codex-home resources are required.
      evidence_required: [Exact method IDs, copied-file inventory, subprocess argv/cwd/exits, matching pre/post input snapshots]
    - id: VP-005
      objective: Actual local skills remain compatible with intended upstream acceptance.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [New skill entrypoint, upstream-compatible frontmatter rules]
      risk_tags: []
      triggers: []
      setup: [Install declared dependency into isolated venv; locate the inspected actual upstream quick_validate.py]
      inputs: .agents/skills/self/concise-documentation and .agents/skills/self/skill-validation
      steps: [Run local validator and actual upstream quick_validate.py separately for each explicit target]
      expected_result: All four commands exit 0; concise-documentation and its historical completed report remain unchanged. Upstream is delivery evidence only, never a runtime dependency.
      evidence_required: [Interpreter and dependency version, actual script/target paths, four command outputs and exits, preserved-file hashes]
  execution_order: [VP-001, VP-002, VP-003, VP-004, VP-005]
  verification_mapping:
    - {pre_obligation_id: PRE-O-001, requirement_or_case_ids: [REQ-001, REQ-002, VP-001, VP-002], observable_surface: Explicit target CLI content validation, expected_result: Accepted boundary fixtures exit 0; malformed or invalid fixtures exit 1 without traceback, existing_check: null, coverage_gap: New YAML/scaffold capability has no check, artifact_action: create, source_ref: spec REQ-001 and REQ-002}
    - {pre_obligation_id: PRE-O-002, requirement_or_case_ids: [REQ-001, REQ-003, VP-003], observable_surface: CLI setup and target-read failures, expected_result: Usage/dependency exit 2 and unreadable targets exit 1 with actionable diagnostics, existing_check: null, coverage_gap: No portable CLI failure coverage exists, artifact_action: create, source_ref: spec REQ-001 and REQ-003}
    - {pre_obligation_id: PRE-O-003, requirement_or_case_ids: [REQ-003, REQ-004, VP-004], observable_surface: Copied runtime bundle and skill-relative resources from foreign cwd, expected_result: Three files suffice and external valid/invalid targets return 0/1, existing_check: null, coverage_gap: No independent bundle portability check exists, artifact_action: create, source_ref: spec REQ-003 and REQ-004}
  non_goals: [Semantic quality, link crawling, recursive scans, universal lint framework, broad repository regression]
  zero_obligation_rationale: null
```

PRE: author only these four consolidated behavioral groups; resolve real test method IDs after authoring, not invented IDs from this plan. The absent validator/new skill is a planned missing contract; record expected-red evidence without importing missing production code during test discovery. Shared test file/fixtures imply one sequential baseline, not parallel partitions.

POST: orchestrator selects against actual delta, uses exact method IDs with `run_scoped_tests.py` and paired expected/resolved/executed scope plus current pre/post snapshots. VP-005 is POST-only regression selected when new skill/frontmatter behavior changes; its acceptance is fixed above. Scoped success and four actual-skill command logs, followed by changed-code review/remediation, establish delivery; baseline red or checkboxes do not.
