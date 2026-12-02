# b0afaed review remediation — implementation plan (`remediation_plan`)

Objective: close the accepted findings RC-001, RC-002, PG-001, PG-003, DOC-002 and DOC-001 in production code and docs. The requirements are REQ-001, REQ-002, REQ-004, REQ-006, REQ-007 and REQ-008, all under the REQ-009 invariants. Test-only findings RC-003 and PG-002 (REQ-003, REQ-005) are owned by tester in TESTING; see [verification-plan.md](verification-plan.md). The task order is in [tasks.md](tasks.md).

## Verified current state (HEAD `b0afaed`)

- **`knowledge_return_correction.py`**
  - `tester_failure_policy` returns `invalid_or_stale_evidence` in two places:
    - at :310-311, for any unpinned ref;
    - at :346, as the fall-through after probes that swallow their own failures at :318-319 and :344-345.
  - `prepare` turns that value into `correction_uncertain` (:413-415).
  - `uncorrectable` re-raises everything except `correction_ineligible`, `correction_identity_mismatch` and `correction_preflight_invalid` (:868-877).
  - `repair_pins` catches every `CheckError` from `optional_regular_path` (:143-146), so absence and unsafety become indistinguishable.
  - `resolve` calls `verify_tester_correction_inputs(..., boundary)` before its `try` (:577-578; the `try` starts at :597). That check re-reads every pinned evidence digest (:297-301). For PRE, the evidence includes `manifest_ref`, which is also in the correction's `allowed_paths` (`canonical_artifacts`, :157-158).
  - On a retry, `prepare` checks `first["evidence"]` (:398) and compares the recomputed pins to the first attempt's pins (:403-404). Neither code is in the uncorrectable allowlist.
- **`knowledge_stage_evidence.validate_tester_delivery`** (:756-779) collects report evidence paths and turns each into `dependency_pointer` (:321, `evidence_bytes`). Every collected path must therefore exist as a regular file at a POSIX path, or validation fails. The fields:
  - PRE: `observations[].evidence_refs` and `blockers[].evidence_ref`.
  - Final: `case_results[].evidence_refs` and `origin_evidence_ref`, plus `failures[].stack_trace_ref`, `file_refs` and `artifact_refs`.
- **`same_facts`** (:550-553) lets an unpinned `_ref`/`_refs` value change only through a pinned repair. Without one, the corrected report must carry the same raw value.
- **`check_knowledge_targets.optional_regular_path`** (:645-669):
  - raises `input_unreadable` for a non-POSIX path;
  - returns `None` when a path component is absent;
  - raises `input_unreadable` for a symlink or reparse point, a non-directory ancestor or a non-regular leaf;
  - lets other `OSError`s propagate.
- **`knowledge-core-task-guard.mjs`**
  - For every non-read tool in a harness/enrolled workflow, `guardWrite` runs `verifyWorktree` (3 `git rev-parse` spawns) and `requireCurrentOwner` (python when `recovery_authority`/`owner_transfers` is set) (:831-838; the correction branch is :812-814).
  - `before` repeats both (:907-912).
  - `.omp/extensions/advisor-reconciliation-gate.mjs:131-138` calls `guardWrite(event)`, then `before(event,{commit:false})`, then `before(event)`, all with the same `event` object.
- **`knowledge_worktree.same_directory`** (:98-108) uses `os.path.samefile`. It has no nonzero-inode guard and does not check that `right` is absolute. The JS reference is `sameDirectory` at `knowledge-core-task-guard.mjs:60-69`.
- **`RUNTIME_CONTRACT.md:580`** and the refusal at `knowledge_return_correction.py:415` say "obtain genuine evidence or use existing authorized fresh execution". No code path from a held, completed and claimed tester boundary reaches such an execution: the guard refuses redispatch at :945-946. Contract line :576 already names the real exits for holds: "existing parent interrupted/partial/quarantine-successor recovery". The matching operations are `core-record-partial`, `core-interrupted` and `core-recovery-status` (`knowledge_runtime.py:441`).

## Decisions

### DEC-001 — RC-001: what counts as certain-ineligible original evidence, and how non-POSIX refs are treated

An original ref is **certain-ineligible** only when all of the following hold:
1. it is unpinned, meaning it is neither a key in `evidence` nor a key in `repairs`;
2. its raw value appears in the delivery's evidence-bearing field set, i.e. the exact field map that `validate_tester_delivery` resolves through `dependency_pointer` (see CHG-002);
3. its **raw** value is either:
   - not a workspace-relative POSIX path (`relative_posix` is false). This includes absolute paths, backslashes, `:line` suffixes and control characters. **Or:**
   - a POSIX path for which `optional_regular_path(root, raw)` returns `None`, i.e. a component is absent.

**Why this is certain.** For any candidate correction, `same_facts` (DEC context above) forces the raw value to stay unchanged. The validator's `dependency_pointer` on that value then always fails. So no correction can pass, whatever any party does.
- A **non-POSIX** raw value fails deterministically, based only on the immutable original bytes. **Decision:** treat it as certain, under the new diagnostic.
- **Absence** is re-observed at every `prepare`/`uncorrectable` call, including the recomputation inside `commit_uncorrectable`. If the file reappears, the classification changes and the commit refuses.

**Stays held as `correction_uncertain`.** Any unpinned ref that fails condition 2, any POSIX ref where `optional_regular_path` raises `CheckError` (unsafe), and any `OSError` (unreadable, which propagates as it does today). When certain and uncertain refs are mixed, the result is held. The :346 fall-through and the probe failures are never reclassified.

**Name.** The policy value is `missing_original_evidence`. `prepare` maps it to `reject("correction_ineligible", ...)`. The held value stays `invalid_or_stale_evidence`. Its refusal message carries the diagnostic token `unclassified_or_unproved` and names the DEC-004 exit.

**Rejected.** Treating every `invalid_or_stale_evidence` as ineligible would contradict `RUNTIME_CONTRACT.md:580` and the comment at :872-874.

### DEC-002 — RC-002: classification rather than snapshot restore

When pinned evidence drifts after a **settled `correction_failed`** attempt, and the drift is confined to that attempt's `allowed_paths`, it is classified as certain ineligibility.

**Proof of certainty.** For each drifted ref, the current bytes must have the same digest as that ref's entry in the last lineage resolution's `attempt_snapshots`. That resolution is read through the digest-checked `pointer` and must have outcome `correction_failed`. The evidence then proves the bytes are the attempt's own retained output, and a retry could never pass `same_facts` against `first["evidence"]`.

**Rejected alternative: snapshot restore.** Writing the original snapshot back into the workspace would be a harness-authored mutation with no owning boundary. It would break the "original bytes never move / no automatic edits" contract and act as an automatic retry precondition. It would also need new authority and new recovery semantics.

**Cost.** Classification is read-only and deterministic. It gives up the remaining correction budget only in the case where that budget can never succeed.

### DEC-003 — PG-001: cache only within one event; tool classes stay as they are

Successful `verifyWorktree` and `requireCurrentOwner` results are cached in the guard closure, in a `WeakMap` keyed by the `tool_call` `event` object, so the cache lives no longer than that single event's three-phase handling.
- **Key.** Each entry is valid only for an exact key tuple:
  - check kind (`worktree` or `owner`);
  - `fs.realpathSync(root)`;
  - workflow ID;
  - the expected session argument (owner check only);
  - the SHA-256 of the raw bytes of the state file, the retained binding (or a marker that it is absent), the occupant (or a marker that it is absent), and the pinned worktree-identity evidence.
- **Re-reads.** The key files are re-read on every lookup. These are cheap file reads with no spawn. Any byte change misses the cache and re-verifies.
- **Failures** are never stored.

**Rejected: a cross-event cache.** `verifyWorktree` depends on live git facts: `rev-parse` output, which follows the gitfile, `commondir`, the environment and filesystem identity. `current_binding` reads owner-lineage evidence. Neither is fully byte-addressed by the key, so a cross-event cache could return a stale integrity answer, which the hard constraint forbids.

**Rejected: narrowing verification by tool class.** `bash` and unknown tools can mutate. Skipping them would weaken fail-closed behaviour, and maintaining a list of non-mutating tools is an unverified security surface. Skipping `guardWrite` verification for `task` would also drop the sub-agent path, where `before()` returns before it verifies.

**Accepted residual.** Each non-read executor call still costs 3 git spawns and at most 1 python spawn. If python is unavailable, enrolled non-read tools stay blocked. That is the fail-closed price; `ignored_runtime_ref` batching is out of scope.

### DEC-004 — DOC-002: the real exit

- **Certain ineligibility** (DEC-001, DEC-002): `core-correction-prepare` refuses `correction_ineligible`. `core-uncorrectable` then settles `uncorrectable_return` through the stage BLOCKED edge, with the blocker recorded. This is the existing :576 rule.
- **Held class:** the parent stays held. The exit is the existing parent recovery:
  - check with `core-recovery-status`;
  - if `unreconciled_paths` is nonempty, run `core-record-partial` and then restore the exact original baseline;
  - then run `core-interrupted`;
  - when ownership cannot be verified, use quarantine-successor.
- **Remove** "authorized fresh execution". No such route exists from a held, claimed, completed tester boundary.

### DEC-005 — PG-003: parity rule

Return `False` unless both paths are `str` and absolute. Equal strings return `True`. A non-`nt` OS otherwise returns `False`. Otherwise call `os.stat` on both paths and require `stat.S_ISDIR` for each, `st_ino != 0`, and equal `st_ino` and `st_dev`. Any `OSError` returns `False`. The rule follows symlinks, as JS `statSync` does.

## Change map

| ID | Target | Symbols | Action | Intent | REQ |
|---|---|---|---|---|---|
| CHG-001 | `.agents/scripts/knowledge_return_correction.py` | `tester_failure_policy`, `prepare` (:413-415) | modify | Apply the DEC-001 classification before the mechanical/targeted probes, as today. Return `missing_original_evidence` only when every unpinned ref is certain; any uncertain unpinned ref keeps `invalid_or_stale_evidence`. In `prepare`, map `missing_original_evidence` to `correction_ineligible` at the existing position, after `verify_tester_correction_inputs`, `check_context` and the retry pin comparison, so phase, cycle, plan or context drift still holds first. Rewrite the held refusal message as in DEC-001 and DEC-004. Leave the `repair_pins` signature and the persisted `ref_repairs`/`evidence` fields unchanged. Re-inspecting refs that are already unpinned is safe: if a path that was absent becomes present, the result is held. | REQ-001, REQ-007 |
| CHG-002 | `.agents/scripts/knowledge_stage_evidence.py` | `validate_tester_delivery` evidence-path collection (:756-779) | modify (behaviour-preserving) | Expose one shared source for the evidence-bearing field map and path collection, used both by `validate_tester_delivery` and by the CHG-001 policy, so the two cannot diverge. `validate_tester_delivery` must return byte-identical `refs` for every input. The policy applies it to the same projection form the validator uses. | REQ-001 |
| CHG-003 | `.agents/scripts/knowledge_return_correction.py` | `verify_tester_correction_inputs`, `resolve` (:577-578) | modify | Separate the phase, cycle-token and plan-input checks, which always run and hold, from the pinned-evidence digest check, which can now be limited to a subset of refs. In `resolve`, before the `try`, run the phase/cycle/plan checks plus digests for refs **outside** `boundary["allowed_paths"]`. Refs inside allowed paths are left to `same_facts` inside the `try`, where they raise `correction_changes_fact` and become `correction_failed`. `claim` (:509) and `tester_corrected_selection` (:770) keep the full check. | REQ-002 |
| CHG-004 | `.agents/scripts/knowledge_return_correction.py` | `prepare` retry path (:397-404) | modify | With lineage present, :398 checks phase/cycle/plan plus digests of refs outside `first["allowed_paths"]` (holds on mismatch). At the :403 comparison, when the only differences between the recomputed `(repairs, evidence)` and the first attempt's are digests of refs inside `first["allowed_paths"]`, and those digests match the last `correction_failed` resolution's `attempt_snapshots`, reject `correction_ineligible` (DEC-002). Every other difference keeps the current held refusal. `uncorrectable` reaches this through `prepare(eligibility_only=True)` and needs no change. | REQ-002 |
| CHG-005 | `.agents/scripts/knowledge-core-task-guard.mjs` | `createCoreTaskGuard` closure, `guardWrite` (:812-814, :831-838), `before` (:907-912) | modify | Add the DEC-003 event-scoped memo around `verifyWorktree` and `requireCurrentOwner` call sites in `guardWrite`, including the correction branch, and in `before`. Do not change refusal messages, the bypass lists, `bind`/`release` verification, `verifiedBindingOwner` semantics or the python reader. | REQ-004 |
| CHG-006 | `.agents/scripts/knowledge_worktree.py` | `same_directory` | modify | Apply the DEC-005 parity rule. Callers `knowledge_lifecycle.py:57` and `verified_identity` (:122) are unchanged. | REQ-006 |
| CHG-007 | `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` | section "Harness profile admission and correction", lines :576 and :580 | modify | In :580, replace the "authorized fresh execution" clause with the DEC-001 split (certain-missing or unpinnable evidence → `core-uncorrectable`; the held class goes to the DEC-004 exit). Add that a correction child's edit to an allowed pinned artifact is the attempt's own output, settled as `correction_failed`, not drift. Add that retained failed-attempt bytes in pinned evidence are certain ineligibility (DEC-002). Keep the existing validator-asserted literals in this file unchanged. | REQ-007, REQ-002 |
| CHG-008 | `.agents/plans/2026-12-01-harness-runtime-blockers/phase-1-resilience-acceptance.md` | header (:6-7), V04, V05, V18, V21, V25 rows | modify | Set the evaluated checkpoint to `b0afaed` (a squash of `14079dac`; tree identity not verified). Keep PARTIAL / CI BLOCKED, and note that CI run 46902303236 is unverified (HTTP 404). List RC-001, RC-002, PG-001, PG-002, PG-003 and DOC-002 as open residual risks on the affected rows. Re-map V05 and V25 from "missing evidence refusal" to this package's correction checks by package-qualified VP reference and test file (no invented method names). | REQ-008 |
| CHG-009 | `knowledge_lifecycle.py`, `knowledge_recovery.py`, `.omp/extensions/advisor-reconciliation-gate.mjs` | — | inspect | No change. These provide context only and must not be edited. | REQ-009 |

## Ordering and dependencies

- CHG-001 and CHG-002 come first, then CHG-003 and CHG-004 in the same file. They are serialized because they share `prepare` and `verify_tester_correction_inputs`.
- CHG-007 follows CHG-001 to CHG-004, so the contract text describes the final behaviour.
- CHG-005 and CHG-006 are independent of the others.
- CHG-008 comes last.

## Material invariants and risks

- **REQ-009:**
  - no change to `workflow_definition.py`, the `HARNESS_ENROLLMENT_ENABLED` value or the B-family switches;
  - no automatic retry or workspace restoration;
  - no change to persisted boundary, resolution or uncorrectable contracts (`verify_lineage` field comparisons must stay valid for existing lineages);
  - no rewriting of history.
- **Fail-closed direction.** Every new classification only changes a result from held to `correction_ineligible` when certainty is proved. Every ambiguous branch keeps today's refusal code. An unexpected exception in the new code must propagate as it does today and must not be caught into `correction_ineligible`.
- **State bytes.** `prepare` and `uncorrectable` stay pure proposals. Only `commit_uncorrectable`/`correction-commit` publication changes state. Content-addressed `retain_bytes` writes that already exist are unchanged.
- **Risk: divergence between the CHG-002 field map and the validator.** Mitigated by using a single shared source.
- **Risk: RC-002 attempt matching** must use the snapshot digest from the last resolution, never live aliases.
- **Risk: the PG-001 memo** must never outlive its event object or survive a byte change. A cached owner result must not be reused for a different session argument.
- **Compatibility.** Messages change only for the held correction refusal at :415. Guard messages are unchanged, because PG-002 tests assert them exactly.
- **Rollback.** Revert the remediation commit. No data or schema migration is involved.

## Known gaps (non-blocking)

- **The held-class exit depends on `recovery_status`.** It goes through `partial_mutation`/`interrupted`, which call `recovery_status`, and that raises on an owner-epoch mismatch (`knowledge_recovery.py:213-215`). This was the reviewer's side-effect warning and stays out of scope. The RC-001/RC-002 exits do not depend on it.
- **Correction-child deletion of an allowed artifact stays held.** This predates `b0afaed`; fixing it needs a schema change.
- **PG-001 cost is not measured.** The verification asserts spawn counts, not latency.

## Preparation declaration

```yaml
preparation_targets: []
no_preparation_rationale: Remediation modifies existing functions only; this wf_code_review remediation has no PRE stage and introduces no new PRE surface or scaffold to reconcile.
```

## Knowledge declaration

`wf_code_review` is excluded from v6 knowledge binding, so no `knowledge_bootstrap`/`knowledge_targets` declaration applies and no prospective check runs. As an advisory note, `docs/domain/harness/core-admission.md` stays accurate.

## Completion conditions

All CHG entries are applied within scope. Implementer compile evidence:
- `python -m py_compile` on the three changed Python files;
- `node --check .agents/scripts/knowledge-core-task-guard.mjs`.

TESTING then passes the selected verification-plan cases, and RE_REVIEW clears the findings.
