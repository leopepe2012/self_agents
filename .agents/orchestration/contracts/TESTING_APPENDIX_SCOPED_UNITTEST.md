# Testing Contract Appendix — Scoped unittest execution

**Loading condition:** The current PRE or `TESTING` plan carries a `scoped_execution` group, or the cycle adopted `interface_version: 1` scoped execution.

Conditional part of [`TESTING_CONTRACT.md`](./TESTING_CONTRACT.md). The core stays mandatory; this appendix adds the scoped-runner rules and relaxes no core rule.

### Scoped unittest execution and evidence

For the supported Python `unittest` runner, the orchestrator selects verification obligations and `tester` maps every obligation marked `execute` to exact executable method IDs. A full test-file path, discovery result, wildcard, or command string never substitutes for `expected_test_ids`. Tester deduplicates the method list while preserving every obligation-to-method mapping; one method may support multiple case IDs and runs once per input snapshot, runner profile, and expectation.

Each scoped group must carry nonempty unique `case_ids`, a workspace-relative `cwd`, `granularity: method`, `test_source {module, file}`, nonempty unique `expected_test_ids`, and `input_snapshot {ref, files[{path, sha256}]}`. An intended wider class, file, or suite scope still requires the explicit collected method-ID list and a recorded `expansion_reason`; it is not a fallback to full-file execution.

Tester invokes the frozen runner interface with the plan and group ID:

```text
python .agents/scripts/run_scoped_tests.py --plan <execution-plan.json> --group <group-id> --output <evidence.json>
python .agents/scripts/validate_test_scope_selector.py --root <workspace> --execution-plan <execution-plan.json> --evidence <evidence.json>
```

The runner evidence records interface version, workflow and phase identity, group and case IDs, workspace/test-source identity, expected/resolved/executed method IDs, per-method outcomes, matching input snapshot, integer exit code, and duration. The validator requires exact planned/resolved/executed identity sets, not matching counts. For `TESTING`, every executed method must pass and exit code must be zero. For PRE, all-passed exit-zero evidence requires `pre_classification: passed`; expected-red evidence requires `pre_classification: expected_red`, `expected_red_reason: behavioral_mismatch`, at least one failed assertion outcome, and a nonzero exit code. An `error` outcome is a harness, runtime, or environment exception and never qualifies as expected-red; skipped or unclassified failing evidence is also invalid. `planned_missing_contract` remains a PRE-report readiness exception, not scoped executed evidence. Missing, extra, unresolved, skipped, mismatched-source, stale-snapshot, or incomplete scoped evidence is a gate gap, never permission to run the whole file.

For an adopted `TESTING` scoped group, evidence must also record `post_input_snapshot`, `snapshot_match: true`, and no `snapshot_error`; the post-run snapshot must establish that the executed inputs still match the planned `input_snapshot`. A no-argument `validate_test_scope_selector.py` pass validates static contract wiring only. It does not prove runner execution, scoped evidence, or satisfaction of an adopted execution gate. An adopted current-cycle plan with `interface_version: 1` and scoped groups requires the paired plan and evidence validation invocation above; absent artifact flags, plan, evidence, required snapshot fields, or a snapshot match is a gate gap.

Terminal legacy records remain preserved and read-only. An active workflow adopts scoped execution only through explicit existing metadata/history; after adoption it must not silently downgrade to legacy/static-only validation when plan or evidence is missing.

The scoped runner is tester-owned. Standalone checks that do not support this identity contract continue as separately documented commands; do not claim they have scoped unittest evidence. The persisted `test_report` references scoped evidence by `evidence_ref`; the identity sets `expected/resolved/executed_test_ids` live only in the runner evidence JSON and are not duplicated inside the report.
