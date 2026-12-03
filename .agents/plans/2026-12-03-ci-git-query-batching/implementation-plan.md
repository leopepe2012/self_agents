# CI git-query batching and default-activation sharding — implementation plan

Status: proposal pending user approval. Requirements: [spec.md](spec.md). Tasks: [tasks.md](tasks.md). Verification: [verification-plan.md](verification-plan.md). Evidence: exploration report `.agents/orchestration/runtime/WF-CI-OPTIMIZE-20261203-F-evidence/handoffs/exploration-report-explorer.md` (cited "Expl §N").

## Verified current state

- `ignored_runtime_ref` (`check_knowledge_targets.py:1326-1335`): workflow ID → canonical ref → ownership → `optional_regular_path` → `tracked_exact(ref)` (one `git ls-files -z -- :(literal)ref`) **or** `git check-ignore -q -- ref` → `scope_error("Runtime evidence must be ignored and untracked", ref)` (code `scope_evidence_invalid`, `:1272-1273`). Two subprocesses per accepted call.
- Profile of `test_active_bug` (167 s): 7208 `git()` calls / 143 s; 2973 `ignored_runtime_ref` calls / 119 s; 2721 of them via `knowledge_core.check_pointer_identity`; 76 `closed()` calls; 35 publications under `observe_state_commit` (21 `knowledge_transition._publish`, 14 `knowledge_activation._publish_update`); `knowledge_core.resolve`/`prepare` run outside that decorator. `closed()` re-reads every `boundary_history` pointer per call (`knowledge_core.py:115-143`), so the same refs are re-checked in every pass → quadratic growth with history.
- Same-pass write-then-recheck exists: provenance `store` checks then writes; `verify_appended` re-checks the new ref (`knowledge_transition.py:621-627`, Expl §1).
- Probe (git 2.47, run during planning): `git check-ignore --stdin -z -v -n` emits one 4-field NUL record `<source>\0<line>\0<pattern>\0<path>\0` per input; tracked and non-matching inputs have empty `source`/`pattern`; a `!negated` pattern under an excluded parent directory is still reported as ignored by the parent rule — identical to per-path `check-ignore -q` results for the same inputs (ignored, negated, tracked, nonexistent, newline-in-name).
- Inline duplicates: `knowledge_lifecycle.current_binding` (`:43-50`, message "Core binding must be ignored and untracked") and `knowledge_recovery_control.control_ref` (`:43-48`, "Publication control must be ignored and untracked"), each one call per operation, not in the profile hot path.
- CI: four jobs, all Python 3.12. `validate` runs the 2468 s default-activation step; other jobs ≤ ~5 min. VP-014/017 (`test_contract_validators.py:1743-2181`) parse the workflow as text and require one per-file discover step for four suites that live only in `v5-compatibility-fixtures`.

## Decisions

**DEC-001 — Bounded membership pass (REQ-002, REQ-003).**
- Add a reentrant context manager `evidence_membership_pass()` in `check_knowledge_targets.py`, backed by a `contextvars.ContextVar` (thread/async isolated, no module-global state). Outermost entry creates an empty pass; nested entries reuse it; outermost exit (normal or exception) discards it.
- Pass scopes (outermost wins): `runtime_state_publication.observe_state_commit` wrapper (every state publisher), `knowledge_candidate_validation.candidate_errors`, and `knowledge_core.closed`. Not: CLI `main`, `git()`, or any process-lifetime scope.
- Snapshot key: (resolved root path string, workflow ID). Different fixture roots never share answers.
- Consistency boundary (documented, not stronger): inside one pass, Git index/ignore membership is the state Git reported at the pass's first query for that key. Production code inspected performs no staging, commit or ignore-rule edit inside these scopes (Expl §1). External writers are not excluded today either (the per-call check was already time-of-check). The next pass re-queries.
- Same-pass write-then-recheck is safe: creating a regular file changes neither the index nor ignore rules; `check-ignore` matches a path identically whether or not it exists (leading components are matched as directories, and `optional_regular_path` still requires the leaf to be a regular file or absent). Hence a ref answered before it was written keeps a correct answer after it is written. Invariant the implementer must keep: production never writes a `.gitignore` (or other ignore source) inside a pass; no planned code does.

**DEC-002 — Lazy batched priming inside `ignored_runtime_ref` (REQ-001, REQ-004).**
- Only when a pass is active, and only after the unchanged workflow/canonical/ownership/`optional_regular_path` checks, the Git membership part consults the pass snapshot for (root, workflow). On the first such query the snapshot is primed with exactly two `git()` calls using the existing wrapper, env and error codes:
  1. tracked set: `ls-files -z -- :(literal)<RUNTIME_PREFIX>` (all tracked paths under the runtime prefix);
  2. ignore set: `check-ignore --stdin -z -v -n` over the workflow's existing files (`<prefix><wf>.json` plus a recursive listing of `<prefix><wf>-evidence/`, as POSIX relative paths), `allowed=(0, 1)`; an input is ignored iff its record's pattern is nonempty and does not start with `!`. Parse records by the returned pathname, never by order; an input with no ignored record is not ignored.
- Lookup: tracked entries for a ref are `[e for e in tracked if e == ref or e.startswith(ref + "/")]`, then the existing `tracked_exact` ambiguity rule and refusal apply unchanged. A ref absent from the ignore snapshot (created after priming, or nonexistent at priming) gets today's live `check-ignore -q` once and the answer is memoized in the pass. Keys are exact strings — no case folding, so a case-variant ref on Windows misses the memo and takes the live path.
- Outside a pass the function body is today's code path. `tracked_exact`, `tracked_index_entry` and `git()` keep their current behavior for all other callers.

**DEC-003 — Inline checks excluded (constraint).** `knowledge_lifecycle.current_binding` and `knowledge_recovery_control.control_ref` keep live `tracked_exact` + `check-ignore -q`: distinct refs (binding/control files, not workflow-evidence pointers), distinct messages and error codes, one call per operation, absent from the profile hot path. Routing them through the pass would add contract risk for no measurable gain.

**DEC-004 — Deterministic stdlib shard runner (REQ-005, REQ-006).**
- New `.agents/scripts/unittest_shard.py` (stdlib only). It loads `test_knowledge_default_activation.py` with the same semantics as `python -m unittest discover -s .agents/tests -p "test_knowledge_default_activation.py"` (same top-level dir, so IDs equal discovery IDs) and flattens the suite to test IDs.
- `partition(test_ids, shard_count, weights=WEIGHTS) -> list[list[str]]` is a pure total function: greedy longest-processing-time over known weights (method name → baseline seconds from Expl §5), ties and unknown IDs ordered by ID with a default weight, unknown IDs assigned after known ones. Raises `ValueError` when a weight key matches no discovered method (stale table), when `shard_count < 1`, or when any shard would be empty.
- CLI `--shard K --of N` recomputes the full partition from fresh discovery, asserts union == discovered and pairwise disjoint, then runs only shard K with `TextTestRunner(verbosity=2, durations=0)` (Python 3.12 per-test durations for REQ-009 evidence). Exit nonzero on loader errors (`unittest.loader._FailedTest`), test failure/error, stale weights, or empty shard. `--list` prints the shard's IDs without running.
- N = 4. Baseline LPT gives shards ≈ 820 / ~550 / ~550 / ~550 s pre-P1, so even without P1 the slowest shard ≈ 14 min; P1 lowers all shards.

**DEC-005 — CI layout (REQ-005, REQ-007, REQ-008, REQ-009).**
- New job `default-activation` (ubuntu-latest, checkout `fetch-depth: 0`, Python 3.12), `strategy: { fail-fast: false, matrix: { shard: [1, 2, 3, 4] } }`, one step `python .agents/scripts/unittest_shard.py --shard ${{ matrix.shard }} --of 4`. `fail-fast: false` keeps every shard's failures visible.
- `validate`: delete the whole-file default-activation step; add one step `python -m unittest discover -s .agents/tests -p "test_unittest_shard.py" -v`; everything else unchanged (keeps the full `test_knowledge_bootstrap.py` and full `node --test …task_guard.mjs …native_guard.mjs`).
- `harness-profile-validation`: drop only the line `python -m unittest discover … 'test_knowledge_bootstrap.py' -k vp -v` (step keeps `test_knowledge_worktree.HarnessOccupantTests`); change the native step to `node --test '--test-name-pattern=^VP-' .agents/tests/test_advisor_reconciliation_stage3.mjs`, keeping its `if: ${{ !cancelled() }}`.
- `v5-compatibility-fixtures` and `windows-knowledge-publication`: unchanged (the four VP-014/017 enrolled steps stay byte-identical).
- Triggers (`on:` block) unchanged.

## Change map

| ID | Target | Action | Intent | REQ |
|---|---|---|---|---|
| CHG-001 | `.agents/scripts/check_knowledge_targets.py`: new `evidence_membership_pass`; `ignored_runtime_ref` | modify | DEC-001/002: bounded reentrant pass; lazy two-call priming; memoized live fallback; identical errors; unchanged path outside a pass. | REQ-001..004 |
| CHG-002 | `.agents/scripts/runtime_state_publication.py`: `observe_state_commit` wrapper | modify | Enter the pass around the wrapped publisher call (outermost only matters; reentrant). No change to commit-attempt observation. | REQ-003, REQ-004 |
| CHG-003 | `.agents/scripts/knowledge_candidate_validation.py`: `candidate_errors`; `.agents/scripts/knowledge_core.py`: `closed` | modify | Enter the pass for the function body; no change to verification logic or order. | REQ-002..004 |
| CHG-004 | `.agents/scripts/unittest_shard.py` | create | DEC-004 shard runner. | REQ-005, REQ-006 |
| CHG-005 | `.github/workflows/agent-contracts.yml` | modify | DEC-005 layout. | REQ-005, REQ-007..009 |
| CHG-006 | `docs/domain/harness/core-admission.md` | modify | Add the pass-scoped membership rule and its consistency boundary (DEC-001), the exclusion of inline checks (DEC-003), a pitfall ("never cache `optional_regular_path` or `closed()` integrity; never widen the pass to process lifetime"), entry point `evidence_membership_pass`, and a change-history link to this plan. | REQ-002, REQ-003 |

## Material constraints / handoff

- **Order:** CHG-001 before CHG-002/003 (they import the context manager). CHG-004 before CHG-005. P1 and P2 are otherwise independent.
- **Preserve:** every `CheckError` code/message/path; `optional_regular_path` per call; `closed()` content and lineage checks; `git()` signature, env and allowed-code semantics; `tracked_exact`/`tracked_index_entry` for non-runtime callers; VP-014/017 enrolled steps; `if: ${{ !cancelled() }}` on harness steps.
- **Priming failure:** a priming `git()` failure raises the same `CheckError` code the live call would (`git_unavailable` path via the wrapper); no silent fallback to "accepted".
- **Security:** a stale or wrong snapshot must never turn a refusal into acceptance across passes; within a pass DEC-001 bounds it. Fail-closed parse: unparseable `check-ignore` output raises `CheckError("git_unavailable", …)`.
- **Compatibility/rollback:** no schema, state, contract or CLI change. Rollback = revert the commit; runtime state written under the change is byte-identical in shape.
- **Windows:** exact-string keys; paths from the directory walk converted to POSIX relative form; Windows job still exercises publication through CHG-002.
- **Completion:** all `always` VPs green; VP-013 profile evidence recorded; VP-014 requires a PR run (spec Q2).

```yaml
preparation_targets:
  - surface_id: evidence-membership-pass
    path: .agents/scripts/check_knowledge_targets.py
    kind: method
    signature: evidence_membership_pass() reentrant bounded pass context manager; scaffold is a behavior-neutral no-op
    task_ids: [TASK-001]
    obligation_ids: [VP-003, VP-004, VP-005]
  - surface_id: default-activation-shard-runner
    path: .agents/scripts/unittest_shard.py
    kind: file
    signature: WEIGHTS table, partition(test_ids, shard_count, weights) returning one ID list per shard, CLI --shard K --of N and --list; scaffold raises NotImplementedError
    task_ids: [TASK-001]
    obligation_ids: [VP-006, VP-007]
```

## Knowledge declaration

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-005]
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.knowledge-intent-binding
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.agents/scripts/check_knowledge_targets.py]
    note: The intent-binding doc covers registry pin and schedule rules, which this change does not touch; the new membership-pass rule is captured in core-admission.
  - capability: harness.core-owner-recovery
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/scripts/knowledge_core.py]
    note: closed() only gains a pass scope; owner-recovery rules and outcomes are unchanged.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/scripts/runtime_state_publication.py, .agents/scripts/knowledge_candidate_validation.py, .agents/tests/test_knowledge_scope.py]
    note: Pass-scope wiring and its tests; the durable rule is documented in core-admission.
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.agents/scripts/unittest_shard.py, .github/workflows/agent-contracts.yml, .agents/tests/test_unittest_shard.py, .agents/tests/test_contract_validators.py]
    note: CI scheduling and CI-contract tests without durable capability behavior.
```

Planner-run prospective preview result is reported in the planner handoff; it is a preview, not approval.
