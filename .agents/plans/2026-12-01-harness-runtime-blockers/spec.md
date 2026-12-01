# Harness runtime blockers — proposed specification (revision 2)

Status: a proposal awaiting user approval. It is not authority to implement or release anything. Workflow: WF-HARNESS-BLOCKERS-20261201 / wf_bug_resolving / FIX_PLANNING.

Revision 2 applies the nine findings in `.agents/orchestration/runtime/WF-HARNESS-BLOCKERS-20261201-evidence/design-challenge.md`, the parent decisions relayed by Main, and the new user decision in `return-correction-decision.json` (`malformed_return_recovery=bounded_same_instance_correction`). Existing IDs are preserved; additions are appended.

## Intent and evidence

Authorized workflow work must either make progress or end in an honest, actionable blocked outcome. It must never fabricate completion, weaken evidence, or block unrelated read-only work. B5 and B7 take priority.

Sources, all in `.agents/orchestration/runtime/WF-HARNESS-BLOCKERS-20261201-evidence/`:
- `intake.md`, `bug-brief.md` (its final B3 amendment supersedes the earlier wording);
- `exploration-report.md`;
- `writer-policy-decision.json`, `return-correction-decision.json`;
- `design-challenge.md`.

The incident ZIP is historical evidence. It proves neither installed parity nor source parity.

## Requirements and acceptance

| ID | Finding | Required observable result |
|---|---|---|
| REQ-001 | B5, primary | Under the fresh harness profile, after an *accepted* designated writer and an unsuccessful genuine tester return for the same slot, intent, role and state, one remaining POST retry is admitted within the existing two-attempt bound. The retry needs no reserved ID. An absent or failed writer, an accepted predecessor, or a changed role or intent stay refused. PRE ordering and the writer deadline are unchanged. No budget, cycle or slot reset occurs on BLOCKED/resume, reopening, restart, or historical replay. |
| REQ-002 | B5/B2/B4 | A deterministic admission refusal that has positively proven no execution yields immutable, observation-bound evidence for the existing stage BLOCKED edge, before or after tester open. The blocker must be recorded first. Any native, claim, admission, start, terminal, veto, orphan or interrupted-publication evidence, or a retained marker, makes the case uncertain, whichever error `prepare` raised. Successful completion still requires authentic evidence from the current cycle. A missing pending schedule is detected before PRE is stranded. |
| REQ-003 | B7, primary | Native read-only startup tools work without an eagerly materialized session JSONL. The current canonical-path identity assurance is kept, and no new authentication is added. A change in source path or symlink target is a different session. A missing file, or a restart, cannot authorize protected mutation, bind, claim or release. Appends and same-path content rewrites are normal; they are not detectable identity changes, and that is a stated limit. The operator-recovery command prohibition applies to `command`, `code`, `script` and `args` on every executor tool. |
| REQ-004 | B3, user-selected | A fresh mutating harness workflow requires a separate **linked** Git worktree; bootstrap in the main checkout is refused. Each actual worktree holds at most one live mutating workflow. Identity is pinned and rechecked at bootstrap, bind, baseline, admission and settlement. Unrelated read-only tasks are preserved, both in the same bound session and in other sessions. Foreign bytes are preserved. Known contamination is refused without claiming attribution of same-file edits. Crash and restart states of bootstrap and release are recoverable without timeout takeover or deleting a foreign occupant. Existing unprofiled workflows are unchanged, and nothing is moved automatically. |
| REQ-005 | B2 | Existing PRE grammar diagnostics are reused. A missing or blank `not_executed` reason produces a semantic field diagnostic. A failed preseal leaves delivery and state unpublished. PRE readiness never counts as a final pass. Unsupported protected indexing stays refused. |
| REQ-006 | B4 | Path identities are exact, with no trimming. CR/LF and control characters, line suffixes, traversal, absolute paths, case aliases and symlinks get field- and index-aware diagnostics. Final evidence refs are exact paths. |
| REQ-007 | B4 | For fresh harness dispatches, gate-receipt acceptance rests on a trusted producer → validator → independent acceptance path. The producer is an orchestrator-run capture of the actual native child session transcript, bound to its native invocation and actual fallback model. Child-authored ordinals are never proof. A missing model or chronology is `not_verified`. A late gate read is a violation. Neither ever satisfies strict acceptance. The legacy/declared distinction is preserved. The fallback-gate failure observed in this planning session is acceptance evidence. |
| REQ-008 | B1 | The immutable missing→present pin conflict reports the expected and observed identities and a successor/reapproval route. The pin is never rewritten. |
| REQ-009 | B6 | An exact lifecycle replay is a no-op. Changes to child, session, admission or status, and terminal-before-start, are refused with a diagnostic. Terminal bytes and markers never regress. |
| REQ-010 | B8 | Binding precedence and sentinels are retained. If focused regression passes, B8 closes as no demonstrated defect. |
| REQ-011 | Cross-cutting | `knowledge-core/harness-v1` is staged as an explicit raw profile, preserved through bootstrap replay, intent, provenance and history. B-family capability selection is kept separate from that raw identity. The switch gates only *new enrollment*. Existing harness instances drain under compatible readers, including terminal cleanup. Older binaries are not promised support. B1–B4 switches stay off. The workflow definition does not change under live instances, and there is no silent migration. |
| REQ-012 | B2, user decision | Fresh harness workflows provide bounded same-instance correction of repairable malformed reports and returns after an authentic child terminal. The correction keeps the original native invocation, attempt, slot, scope, approval and bytes. Correction lineage is authentic and has a per-attempt bound with no reset. Indexed, sealed, uncertain (no native terminal, lifecycle conflict, workspace drift) or non-mechanical failures are ineligible. Certain, ineligible or exhausted cases end in an honest non-success resolution that is consumed by the existing BLOCKED edge. No B2 profile machinery (protected indexing, delivery revisions, rejected-return contract) is enabled. |
| REQ-013 | Release scope | Default adoption for fresh workflows is a planned, dependent release step, not hidden outside the fix. Each finding is reported either as **effective** for the next default fresh workflow or as **staged** (code landed, inert while enrollment is off). Activation follows installed acceptance and a separate explicit user approval. It never automatically enables release and never changes unprofiled semantics without compatibility proof. Historical instances remain excluded. |

## Selected approach and rejected alternatives

The plan extends the existing guarded publication, exact evidence pointers, two-attempt admission, whole-delta reconciliation, lifecycle chain and immutable artifact retention. It adds a single staged fresh profile.

Rejected alternatives:
- **Path-filtered shared-worktree settlement** cannot attribute same-file edits.
- **Allowing the main checkout** would contradict REQ-004.
- **Enabling B2/B3/B4** would grant unrelated features.
- **Reserving POST IDs as earlier IDs** contradicts the writer deadline.
- **Treating error-code reproduction as no-execution proof** fails because errors mask evidence.
- **Child-authored chronology** is not proof.
- **Throwing PRE scaffolds** would manufacture invalid failures.
- **Orchestrator-authored report fixes** would fabricate tester content.

## Constraints and non-goals

- This dispatch edits only these four planning files. No implementation, tests, installs, staging, commits, runtime, registry, CI or release work.
- No incident repair, forced unbind, worktree creation or move, application or database change, synthetic report or lifecycle, or re-pin.
- Cooperating guards are not a sandbox. Arbitrary same-file writes made outside guarded tools are not attributable.
- The B6 emitter, the B7 incident timing and the B4 CR producer remain unknown, and are not required by the design.

## Effective vs staged status (REQ-013)

| Finding | Effective for the next default fresh workflow once code lands (R0) | Staged until harness enrollment is activated (TASK-017) |
|---|---|---|
| B1 | conflict diagnostics | — |
| B2 | semantic reason diagnostic; preseal no-publication | same-instance correction (REQ-012) |
| B3 | — | linked-worktree isolation and occupancy |
| B4 | exact path/ref diagnostics; blocker preflight; the receipt validator's legacy output no longer reports a list-only `evidenced` | strict trusted-chronology acceptance and the receipt policy |
| B5 | — | POST retry, observation-bound refusal route, pending-schedule detection |
| B6, B7 | replay idempotence; lazy identity (all profiles) | — |
| B8 | no change needed | — |

Code-stage completion (TASK-012) alone does **not** fix B3, B5 or the REQ-012 correction for the next default DAYUP-style run. The end-to-end fix requires TASK-013 (installed acceptance) and TASK-017 (activation), each with a later explicit user approval. If the user excludes default adoption, REQ-001, REQ-002 (refusal route), REQ-004, REQ-007 (strict acceptance) and REQ-012 stay **open**, not completed. Historical instances remain excluded.

## Readiness and blockers

Design decisions are settled in implementation-plan.md, and expected results in verification-plan.md. The transcript-shape prerequisite is resolved by the parent's read-only inspection, recorded in `.agents/orchestration/runtime/WF-HARNESS-BLOCKERS-20261201-evidence/native-context-schema-2d0154176472.json` (sha256 `2d015417647261b09e672c8f4088849d730a6a5bde4398b4a32bf2eb09627a02`).

What the inspection confirmed:
- envelope fields `type`/`id`/`parentId`/`timestamp`;
- assistant `provider`/`model` with `content[]` toolCall parts (`id`, `name`, `arguments.path`);
- `toolResult` records with `toolCallId`/`isError`;
- `model_change` records with `resolvedModelIsFallback` and `fallback{from,trigger,reason}`.

DEC-009 is designed against that confirmed shape. No material planning blocker remains, and all tasks remain pending user approval.

## Provenance note

The native evidence above establishes the planner session timeline:
- The original `spec.md` (record 196) was written under `openai-codex/gpt-6-astra`, after a successful `.codex/AGENTS.md` read (call 27, result 34). That write was gate-compliant for its epoch.
- The fallback to `anthropic/claude-opus-5-5` came at record 199.
- The initial `implementation-plan.md`, `tasks.md` and `verification-plan.md` (records 299, 314, 317) were then written **without** the required `.claude/CLAUDE.md` read. That is historically non-compliant.
- `.claude/CLAUDE.md` was read only at call 328, result 330. Revisions written after record 330 follow that late revalidation, which does not erase the earlier violation.
