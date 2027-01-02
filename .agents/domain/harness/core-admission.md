# Core admission

## Purpose

Keep bounded core work progressing or return an honest BLOCKED outcome without fabricating a result, resetting an attempt or weakening native lifecycle evidence.

## Business rules and invariants

- Any main can `inspect` by workflow ID. `submit` checks revision and current guards. The same operation ID and public request replay the original result, never another launch. After reply loss use `operation`. The ID locates evidence, not permission.
- `create_workflow` materializes a pristine template; submit `bootstrap-publish` before dispatch. Use `put_evidence` for immutable inputs and `tester_stage` for stage writes. The private server protects channel integrity, not launcher authenticity.
- [Checkout inventory](../../orchestration/contracts/RUNTIME_CONTRACT.md#inventory-classification-and-admission) uses only local `current_state` values. Creation serializes the scan and publication to allow one running workflow per checkout. Unreadable files block creation but only warn external writers.
- [OMP scoped admission](../../orchestration/contracts/RUNTIME_CONTRACT.md#omp-scoped-admission): each external writer item carries one `TARGETS:` line, validated for the whole batch at first spawn and pinned to its started child. A running workflow here refuses the batch unless every writer is a planner. Planners may write declared files across `.agents/plans/` directories in any phase without an attempt.
- The same section gives live pinned external writers two exceptions without new file authority: planners, implementers and workers may query CodeGraph directly or through `bash`, and all four roles may send main a plain message. An eligible role needs a live pin; a role or task text alone grants nothing. Only the core hook rechecks the inventory, for queries and `bash` but not for messages.
- `.omp/bash-policy.json` sets one bash level per role; [levels and defaults](../../../.omp/README.md#bash-rights-by-role). Both hooks apply the same decision to a pinned writer, after the bridge denial. A literal query by a planner, implementer or worker passes before the runtime scan at every level. Under a valid policy `full` skips that scan and reaches runtime state, which Git ignores and cannot restore; the fallback `full` of a tester keeps the scan. A refusal never falls through to the older worker checks.
- The first read of that file holds for the whole OMP process, absence included. Any defect gives all five roles their fallback rights, never more, and warns main at startup.
- A depth-one `code_reviewer` has no pin. Its older Git and `pwd` accepts come first and ignore tool fields; only a valid policy adds `inspect`. Nested and managed callers keep `isSafeInspectionBash` and `isAllowedWorkerBash` unchanged.
- The server's default checkout is assumed, not enforced, and a query may indirectly refresh the ignored index. Direct queries by nested workers and explorers, and by explorers and `req_analyzer` agents started by main, stay available, also under `write_intent: none`.
- Main's own effects need no declaration; runtime paths are refused except in the closed set of read-only [main checkpoint commands](../../orchestration/contracts/RUNTIME_CONTRACT.md#main-checkpoint-commands), matched as a whole command. Every other path operand is checked against the runtime of all registered worktrees, also one nested in the checkout, and a failed worktree listing refuses. No child or external writer has that exception; a writer at `full` under a valid policy does not need it. Host publication commits only approved bytes in `approval.approved_plan_artifacts`; only a sole implementation plan may fall back to `plan_check`. The knowledge-intent `bind` checks the plan digest.
- Claim reserves one attempt with workflow, dispatch, slot, boundary, approval, role, phase, host PID/start and baseline. Only a fresh reservation permits the exact spawn. Admission, actual child start and terminal must agree. The child-session digest is provenance, not authority.
- Each managed writer attempt gets a linked Git root. Check edits and writes against live attempt, phase, role and approved paths. Implementer owns production, tester tests, reviewer no writes. A nested worker needs a separate `delegated-writer` reservation and unchanged parent bytes on reserved paths. Only a verified completed handback can change the parent workspace; its branch does not advance.
- Terminal freezes a commit. Validate the whole delta against current role and scope, then integrate the checked OID by target-base CAS or explicitly reject it. Keep unrelated staged, unstaged and untracked paths; block intersecting dirtiness or changed plan bytes. Host worktrees preserve bytes across CRLF and filter settings. Later edits cannot change a frozen tree. Reconcile pending Git effects before further publication.
- Same-work replacement may retire launched work without a terminal. Terminal plus reconciled delta and `non-delivery` without a terminal remain available under [unresolved-work handling](./core-owner-recovery.md). No scope expansion, result acceptance or refund follows. Only `finalize-return` accepts a core return, reviews included. It checks original boundary, claim, approval, slot, role, scope, exact child terminal, schema, allowed event, actual delta, compile and gaps, tester evidence, review snapshot and advisor evidence. A valid failure stays a failure. One CAS writes index, receipt, resolution and result, clears claim and boundary and advances the review cycle when applicable. Evidence files alone are not a result.
- [Closed work is judged once](../../orchestration/contracts/RUNTIME_CONTRACT.md#evidence-is-judged-once). Completion checks the order of the results still in effect, the exact final test report, open work and debt, approval and applicable advisor evidence. It does not prove closed attempts again.
- Admission failure is not veto proof. An observation-bound refusal requires an eligible stage/code and no uncertain claim, native lifecycle or marker. Transition publication re-observes state, history, intent, dispatch records, markers and approved files under the OS state lock and revision CAS; legacy lock files, guard metadata and unpublished arm artifacts are not observation inputs. The blocker must already exist.
- Every state writer uses the same short-lived OS publication lock with a revision check before writing and again before replacement. Owner death releases it automatically; old state-update and bootstrap lock files stay untouched and inert. Checkout-creation, host, snapshot and advisor-ledger locks are unchanged.
- User-consented host [`cancel`](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action) is available from every nonterminal state in all four workflows, before bootstrap and from `BLOCKED` included. It bypasses damaged controls/history, not authentication, workflow identity, state readability/writability, the actual decision or CAS. Standalone review gains only inspection, user-decision evidence, lookup and cancellation, not delivery creation or dispatch.
- Cancellation reports open attempts, children without terminal evidence, pending publications and unreadable sources without cleanup, Git settlement or writer-path protection. It is not completion; a child may keep writing and the user must inspect `git diff`, workspaces and refs. The new cancellation record supports replay without validating the old chain; callbacks cannot publish after cancellation.
- Callbacks bind the original attempt and claim, never the slot. A replaced attempt's start, terminal and handback return `{"late": true}` and write no state, snapshot, markers or evidence files. Other exact native started/terminal replays stay no-ops; conflicting replay refuses without replacing originals or recreating markers. A replaced or wrong launch reservation still refuses.
- Each approved `work_id` (one per implementation or PRE unit) keeps its own spent attempts across occurrences. Attempt, review and TESTING ceilings [warn instead of refusing](../../orchestration/contracts/RUNTIME_CONTRACT.md#ceiling-warnings). Main relays a new warning verbatim with the affected work and continues without waiting; re-reading the same attempt or transition does not repeat it. Retries still need a new dispatch ID. There is no POST retry-ordinal exception.
- Admission, transition, PRE aggregation and completion read one [effective projection](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#effective-projection). `git=integrated` is not delivery. [Integration debt](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation) comes from real integrated failure or withdrawal of a settling delivery. An active snapshot awaiting finalization blocks forward transition and completion; `not_delivered` ends that wait without failure, debt, pending work, pass or unit closure.
- For a missing or bad return with a held claim, main runs `core-prepare` or `core-review-prepare` with a new dispatch ID for the same slot, phase, role, intent, unit, scope and tester cycle. Store the new boundary and claim record, then submit `claim` with `{boundary,claim}` directly. No arm, terminal or non-delivery step is needed. Without a held claim, arm then claim normally. Prepare is read-only, refuses a different slot and computes `prior` as if the old attempt closed without delivery. Claim checks the full same-work rule; refusal preserves the held claim, boundary and attempt, apart from a recorded refusal.
- One CAS closes the old attempt as `not_delivered` (or `not_started` only for the exact claim's vetoed native chain) and claims the new one, with one operation, one fresh reservation and `publication_seq + 1`. The old resolution has no return, acceptance or delivery receipt. Unintegrated attempts become `rejected` without importing snapshots; integrated attempts keep status, Git receipt, OID and bytes. The replacement starts at current HEAD with a fresh baseline and its own workspace.
- Under the lock remove only matching old parent/delegated markers; its own markers do not block replacement. Keep other markers and the old workspace. The child may still run; inspect its workspace and `git diff`. Reconcile pending snapshot, plan or revert Git CAS first. Replacement still consumes an attempt. A genuine veto does not and permits an unchanged retry without a changed prompt or `reason_ref`. Approval, successors and existing debt remain. Optional `non-delivery` takes `attempt_id` and `reason_ref` without a terminal. It uses the same retirement and no-debt rules.
- A genuine veto callback closes `rejected/not_started`, retains its resolution and clears claim/boundary in one CAS without charging an attempt. A crash after the exact veto file but before CAS uses the same rule on replacement claim or `non-delivery`.
- An unclaimed `arm` or `review-arm` can be repeated for the same work with fresh baseline/preflight or readiness evidence, no attempt and no charge. Different work, stale revision or an existing claim refuses without replacing the old boundary. A debt remediation repeats exactly its `debt_refs`; the orchestrator decides it under the [remediation rules](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation).
- After a crash behind terminal CAS, reconcile the exact snapshot and markers before finalization; keep pin-recovery checks and refuse live delegated writers, foreign markers or wrong OIDs. Reviewers release their exact parent marker under the lock after retaining terminal evidence and before `integrated/no_delta` CAS; after CAS finalize directly.
- The decision's `recovery_resolution` still permits a legal BLOCKED edge after the latest exact `not_started` or `not_delivered`, including review, with the original resume target and evidence. It creates no new resume edge.
- A fresh accepted head refuses another attempt. Only the [verified routes](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#effective-work) reopen work: a declared failure scope for explicit units, a changed test, review or remediation basis, a superseded dependency receipt, a user correction or a stale named PRE unit. Prepare, claim and unit carry share this view.
- A changed intent never admits a retry by itself: each revision step needs its dated bind and then its own authorizing transition before the arm.
- A named PRE unit writes exactly the paths it declares, `[]` included, and a declaration outside the tester approval refuses whole. Its exit covers the declaration of the closing boundary. Which optional unit a skip decision meant is not provable from retained pointers.
- An exit needs a delivery that no correction withdrew and, after a rewind, one accepted in the new entry. Carried unit results alone never exit.
- A terminal workflow permits only [terminal maintenance](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#terminal-maintenance). Its controls and debt do not affect checkout admission. Claims and Git publication do not exclude overlapping paths in other workflows; changes in separate worktrees may conflict at merge.
- Runtime-evidence Git membership is reused only inside an explicit bounded pass: `check_knowledge_targets.evidence_membership_pass()` opens a context-local pass keyed by resolved root and workflow; nested entries share it and the outermost exit discards it. The first membership query for a key primes the pass with one `git ls-files` under the runtime prefix and one batched `git check-ignore --stdin`; a ref absent at priming gets one live `check-ignore -q`, memoized for the rest of the pass. Outside a pass every `ignored_runtime_ref` call stays live. Inside a pass, membership is the state Git reported at the pass's first query for that key; the filesystem check (`optional_regular_path`) and pointer digests are never cached.

- Unfinished approved knowledge never blocks admission; only [completion](../../orchestration/contracts/RUNTIME_CONTRACT.md#knowledge-completeness) judges it. The scope of a [missing-knowledge repair](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#missing-knowledge-repair) has one source, `repair_scope`. Prepare, claim, resolution and the live unit snapshot check each derive it from their own history prefix and approval.
- [Freshness and write authority](../../orchestration/contracts/RUNTIME_CONTRACT.md#knowledge-provenance-and-approval) are separate checks: freshness covers approved paths plus declared PRE `inputs`, authority the writer's whole delta. The full-tree v2 baseline supports shared-checkout audits; its freshness comparison uses only the approved paths.
- Staged exact pinned controls are admitted by worktree content/mode, not index membership. Comparisons receive only verified scope context; standalone no-context checks stay strict.

- Only unprofiled default v6 delivery remains. Python, schema and native admission reject explicit B1–B4, F, S (`flex-v2`) and Harness profile records, pilot enrollment and pinned-v5 records like any unknown profile. There is no migration, fallback, repin, return correction or tester abandonment route.
- Deploy compatible readers and the publication fence together. Quiesce incompatible writers. Restart OMP at a settled frontier before native reliance on the changed guard.

- Advisor warnings never bypass core/native checks or redirect callbacks. CODE_REVIEW and REMEDIATION stop through the user-consented host [`cancel` action](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action), not new BLOCKED resume edges. Preserve uncertain work; separately approve an isolated successor.

- Sequential execution units: unprofiled plans keep the two-owner limit for a shared path (`require_supported_execution`); scope still equals unit paths and overlapping attempts cannot run concurrently. Knowledge documents and the registry never transfer.

## Host adapter protocol

For maintainers of the adapter, the host server or the native hooks. The operating rules are in the [host adapter contract](../../orchestration/contracts/RUNTIME_CONTRACT.md#host-adapter-contract).

**Server process**

- At main `session_start` OMP launches `python -u .agents/scripts/knowledge_runtime.py --host-server` as a direct child at the canonical root and holds its private pipe. The Python core is runtime-neutral; only OMP implements the adapter.
- The server derives the parent PID, start and process observation domain. Its exclusive guard `knowledge-host-<pid>-<start_utc_ticks>-core-update.guard` is in `tempfile.gettempdir()`, not the checkout.
- Windows uses a native snapshot, pins a process handle and rechecks domain, parent PID and handle before requests.
- Linux (`/proc`) and macOS (`ps`, not verified natively) require a FIFO or socket and recheck the parent PID and liveness. Linux starts are boot-relative, not UTC.
- Cross-domain observation is unknown, not proof of exit; see [host identity and liveness](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#host-identity-and-liveness).

**Handshake and requests**

- OMP sends a random 32-byte capability as one lowercase hex line. The server replies `{ready:true,host:{pid,start_utc_ticks,domain}}`. OMP checks readiness, PID and start presence.
- Requests are NDJSON `{capability,root,actor,method,params}`, with the private `reservation` only where required. The capability is verified before dispatch.
- Both secrets stay in memory, never in prompts, argv, logs or workflow state.
- The adapter consumes `{result,reservation}` privately or surfaces `{error}`. It closes on shutdown. After channel loss it inspects durable outcomes instead of reconnecting and replaying effects.
- The core Host supplies `actor()` (`{kind:"main"}` or `{kind:"sub",role,child_id}`), `host_pid()`, platform process `rows()` for authenticated parent-liveness checks. None of these is accepted as a model input.

**Native hooks**

- At `tool_call` match exactly one task and role. Consume the private reservation once at `before_subagent_spawn`.
- Publish `admitted` or a positive synchronous `vetoed` through `native-event` with the original workflow, attempt, call ID, index and role.
- Map `task:subagent:lifecycle` started and completed/failed/aborted to start and terminal with the actual child ID and session file.

**Policy composition and authority**

- OMP gives each extension entry its own copy of every relative import, so entries share no module state. `advisor-reconciliation-gate.mjs` therefore composes core, boundary and nested policy in its own graph, in that order, with one callback per event. All checks get the original input and the first refusal ends the chain.
- The boundary and nested entries keep their full policy and abstain only when the gate is installed in the session of the call. The proof is the `session_start` event object, probed over the local bus on each call. A gate in another session, a missing one or any doubt leaves the entry's own policy active; without the gate's pins and reservations it refuses pinned queries and production workers.
- The channel's request function stays private to the gate graph: never on `globalThis`, the bus, an export or a payload.
- One live attachment owns a checkout, granted only after the handshake. Channel loss or main shutdown revokes it synchronously, with its claims, external pins, nested reservations and pending starts. A child keeps the attachment it started under and never borrows a later one: once that ended it counts as unpinned, even beside a replacement with the same identity. For a production worker, a refused reservation frees the parent’s quota slot. A refusal before the core records the child blocks no new ID. If the reservation reply is uncertain, the child ID stays blocked and a durable reservation may exist. Do not retry. After a successful reservation, a confirmed synchronous failure before start frees the quota slot, but a background failure before start keeps it. Both leave the child ID blocked and the durable reservation live. Once the worker starts, only host settlement of its matching terminal frees the slot and ID. Revocation alone frees neither.
- A nested production worker gets its root message, shell and edits only while its start, session, parent and live marker match. Read-only nesting needs no attachment.

**Process sources**

- Windows: `NtQuerySystemInformation` gives `ProcessId`, `ParentProcessId` and `CreationDate` as UTC .NET ticks in whole microseconds.
- Linux: `/proc/<pid>/stat` and the PID namespace inode of `/proc/self/ns/pid`. Skip only rows that vanished (`ENOENT`, `ESRCH`).
- macOS: `/bin/ps` with UTC `lstart` at one-second resolution.

## Reasons and decisions

CAS and immutable observations prevent an admission error from being mistaken for proof that execution never began. A missing or bad return may be replaced by a new eligible attempt of the same work, even above a ceiling. The old return is never repaired in place, and no execution evidence is manufactured.

Freshness ignores unrelated files because they refused valid work without proving anything about the approved change.

Knowledge is judged once, at the end, because order rules for unfinished documents refused valid work. The cost is one more test and review round when something is missing. The repair stays closed for code until a test really fails, because the review already accepted that code.

The bind, the history entry, the resolution and the receipt keep the few facts that later work needs: role scopes, the resolution used, failed units, the unit aggregate, missing documents, skips, changed paths and earlier passes. Proving old evidence again cost more than it protected. The price is that a later change to intermediate evidence can go unnoticed.

Main declares the failure scope because only a reader of the failed report can judge cause. The host proves identity and membership, so an inferred or blanket scope cannot rerun fresh work.

The policies are composed instead of sharing a registry or bus calls between entries, because either would expose the authenticated channel or mutable authority to other extensions.

## Known pitfalls

Keep all three guard entries enabled. OMP can suspend an extension live without a shutdown event; a suspended gate still looks installed, so its siblings abstain. If the gate does not load, its host tools and advisor capture are missing too: repair the checkout outside OMP and restart. The start-event proof guards against accidents, not against a hostile extension in the same process.

A test that imports two entries normally shares one module graph and cannot detect state that is split in OMP. Use the tagged imports of the `graph-state:` tests.

Accepted limits: a dirty out-of-scope file that needs a clean filter (for example LFS) can still block the capture, although it does not invalidate freshness. In a shared checkout the audit does not look inside untracked nested repositories, at empty junctions, or at a control's index entry alone. A change to an undeclared dependency goes unnoticed.

Never read an empty or partly approved scope as "no unit limit"; falling back to the role scope once let a read-only unit write a sibling's files.

A named PRE ledger in `dispatch_return` only selects the next unit. It proves no result without the accepted boundary and its sealed observation; default PRE history needs neither.

Quiesce workflows and launchers before authorized replacement. BLOCKED does not settle work. Locked bootstrap refuses control drift; a partial retry snapshot prevents ordinary fallback on the same ID.

Never restore/edit a failed return's bytes as orchestrator. A linked worktree is not a sandbox; shell, build or MCP writes can bypass tool checks. Reconcile drift before relying on prior evidence.

Never cache `optional_regular_path` liveness or pointer digests in the membership pass, and never widen the pass to process lifetime or across an operation that stages, commits or edits ignore rules. The pass only batches Git membership; check order, error codes and messages stay contractual, and the next pass must re-query.

Raw read-only result reconciliation runs with the actual armed baseline before finalization. Publish canonical slots, close the tester stage where applicable, then submit `finalize-return` with boundary, raw return, ordinary evidence and the required review report. It creates acceptance itself. Reconciliation success is not acceptance. See the [orchestrator checklist](../../../.agents/orchestration/ORCHESTRATOR.md#operating-loop).

Install compatible readers and writers together. Restart OMP at a settled frontier; do not infer installed acceptance from compile/unit checks. Preserve evidence through the drain.

## Entry points

- `workflow_definition.py`: raw definition validation that refuses retired profile records, and `phase_kind`. `knowledge_runtime.main` passes the selected root through `phase_kind`; `knowledge_bootstrap._publish` binds checked admission to the locked proposal.
- `knowledge_inventory.py`: `inventory` supplies the checkout scan to `knowledge_operations._create_workflow` and the external writer guard.
- `knowledge_operations.py` and `knowledge_snapshot.py`: host operations, attempt history, approval publication, linked roots and CAS integration.
- `knowledge_worktree.py`, `knowledge_bootstrap.py`: workflow markers and bootstrap.
- `runtime_state_publication.py`: shared OS state lock and revision-checked replacement.
- `knowledge_core.py`, `knowledge_recovery.py`, `knowledge_transition.py`: retry, refusal and settlement.
- `knowledge_projection.py`: publication log and fold, `effective_works`, `corrected_records`, `transition_seqs`; `knowledge_core.effective_work` and `reopened_work` supply the verified facts.
- Freshness and authority: `check_knowledge_targets.py` (`strict_v6_git_boundary`, `baseline_matches`, `review_snapshot`), `knowledge_core.py` (`prepare`, `writer_delta`, `claim_dispatch`).
- Named PRE units: `knowledge_execution_units.py` (`pre_inputs_sha256`, `declared_inputs`, `pre_unit_fields`, `verify_pre_rows`, `pre_sealed`, `pre_exit_proof`).
- `knowledge-core-task-guard.mjs`: lazy identity, isolation, native replay and `checkpointCommand`.
- `.omp/extensions/advisor-reconciliation-gate.mjs` (`openChannel`, `remaining`), `nestedDelegationHandlers`, `boundaryToolCall`: composed policy; `announceSuite` and `localSuite` in `knowledge-core-task-guard.mjs`: installation proof; `attach`, `keepAttachment` and `delegatedRoot` there: authority.
- `knowledge-scope-guard.mjs`: external writer `TARGETS:` declarations, batch admission, child pinning, checkout conflicts and `pinnedBash`, the bash decision shared with `.omp/extensions/enforce-agent-boundaries.mjs`.
- `omp-bash-policy.mjs`: policy snapshot, levels and fallback, the `inspect` command check, and the older classifiers. `inspectReviewerBash` in `knowledge-core-task-guard.mjs` is the reviewer's entry.
- `tester_stage.py`: tester open/close and cycle-token validation.
- `knowledge_lifecycle.py`: admission, start, terminal and veto verification.
- `knowledge_core.py`: `finalize_return`, `closed` (closed returns) and `complete`; `knowledge_activation.py`: publication under CAS; `knowledge_candidate_validation.py`: validation of live records.
- `check_knowledge_targets.py`: `evidence_membership_pass` and `ignored_runtime_ref` own the bounded membership rule; its pass scopes are entered by `runtime_state_publication.observe_state_commit`, `knowledge_candidate_validation.candidate_errors` and `knowledge_core.closed`.
- Missing knowledge: `knowledge_core.py` (`complete`), `knowledge_transition.py` (`verify_missing_knowledge`), `knowledge_execution_units.py` (`missing_knowledge_repair`, `repair_scope`).
- Units: `knowledge_execution_units.py` (`projection`, `handover_hops`, `require_supported_execution`, `aggregate`), `knowledge_core.py` (settlement); tests in `test_knowledge_core.py`.
- `knowledge_delivery_revision.py`: retained bytes of approved planning files.

Scripts above without a path live under `.agents/scripts/`, extension functions under `.omp/extensions/`. The normative operational rules are in [RUNTIME_CONTRACT](../../../.agents/orchestration/contracts/RUNTIME_CONTRACT.md).

## Not yet surveyed

Installed acceptance, restart and profile activation are separate work. R0 is staged, not the default. Drain before downgrading; separately approve an isolated successor.

Source-delta review at [`3d12569`](https://github.com/chiendao1808/self_agents/commit/3d12569c9918861fec68c4692475c36cda099a18): static review of changes to the indexed sources since the previous substantive document commit; no installed acceptance, test pass or release approval is inferred.

## Change history

- [Configured `full` reaches runtime state](../../plans/2027-01-01-role-bash-policy/final-report.md#follow-up-2027-01-02-full-reaches-runtime-state).
- [Bash levels by role in one policy file](../../plans/2027-01-01-role-bash-policy/).
- [Nested slot identity and production reservations](../../plans/2026-12-31-nested-slot-identity/).
- [One composed guard graph, session-local abstention and attachment-bound authority](../../plans/2026-12-31-extension-shared-state/).
- [CodeGraph queries and messages to main for pinned external writers](../../plans/2026-12-31-codegraph-access/).
- [Closed work judged once, no history replay, evidence copies or quarantine](../../plans/2026-12-26-guard-simplification-s6/).
- [Freshness limited to the approved scope, PRE freshness per unit](../../plans/2026-12-26-guard-simplification-s5/).
- [Knowledge judged at completion, exact missing-knowledge repair, no knowledge scheduling](../../plans/2026-12-26-guard-simplification-s4/).

- [Attempt, review and TESTING ceilings warn without blocking work](../../plans/2026-12-26-guard-simplification-s3/).

- [Self-closing vetoes, unclaimed same-work re-arms and closure without terminal](../../plans/2026-12-26-guard-simplification-s2/).

- [Atomic same-work replacement without missing-return debt](../../plans/2026-12-26-guard-simplification-s2/).
- [Single-path return acceptance, review persistence and retained evidence checks](../../plans/2026-12-26-guard-simplification-s2/).

- [OS state locking and cancellation without control settlement](../../plans/2026-12-26-guard-simplification-s2/).

- [Checkout-local inventory, serialized creation and planner admission](../../plans/2026-12-26-guard-simplification-s1/).

- [Exact named PRE scope and exit, dated revision retries, current-entry exits and nested runtime operands](../../plans/2026-12-22-review-remediation/).

- [Effective work, declared failure scope, named PRE identity and main checkpoint commands](../../plans/2026-12-22-host-python-phase2-ci/).

- [Per-work attempt budgets, effective projection, integration debt and terminal maintenance](../../plans/2026-12-20-sessionless-phase2/).

- [External writer `TARGETS:` declarations replace scope grants and markers](../../plans/2026-12-20-sessionless-phase2/).

- [Workflow operations, scoped admission and immutable writer integration](../../plans/2026-12-19-sessionless-workflow-authority/).

- [Retired S, Harness, pilot and pinned-v5 admission, correction and abandonment](../../plans/2026-12-20-sessionless-phase2/).

- [Local S default trial and enrollment-only rollback](../../../.agents/plans/2026-12-17-s-default-local-trial/).

- [Shared checkout and workflow-scoped admission](../../../.agents/plans/2026-12-18-worktree-lock-removal/).

- [Shared publisher admission and provisional return assembly](../../../.agents/plans/2026-12-17-core-publisher-s2/implementation-plan.md).

- [Retired B and F admission while retaining protected S operations](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added sequential S execution units (ordered handover chains, per-unit slots, writer frontier, post-writer debt stop, retained edit history, POST routes), held with S: [slice-3b plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3b/implementation-plan.md).
- Classified the remaining live S observation failures at their operation, not by traceback: [CR-003 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3b-cr003/implementation-plan.md).
- Reviewed slice 3b (S-only isolation, historical correction replay, retained debt observations, scoped `unit_before` pins, carry versus repair attribution): [slice-3b review plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3b-review/implementation-plan.md).

- Added disabled S identity, single-source retry policy and bounded S correction/successor selection; unified nested-child and replacement accounting with causal-independence and lineage checks: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Added durable two-sided session selection, retained detached-worktree exclusion and explicit settled exits without core-profile migration: [approved slice-2 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-2/implementation-plan.md).

- Added reader-first F identity, locked tester abandonment/native evidence fencing and approval-stable bounded POST retry: [approved implementation plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-1/implementation-plan.md).

- Added universal pending reservation guards, append-only approved PRE amendments, content-stable staged controls and pre-index reconciliation: [approved plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-06-knowledge-guard-fixes/implementation-plan.md).
- Added pass-scoped runtime-evidence membership batching while preserving admission decisions and inline live checks: [approved implementation plan](https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-12-03-ci-git-query-batching/implementation-plan.md).

- Added harness admission, linked-worktree isolation, observation-bound refusal and bounded correction: [approved implementation plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).

- Parent implementation decision: review boundaries are excluded from correction because they have no mutation baseline/allowed paths. The stable refusal is `correction_not_applicable_review_boundary`; existing review/rejected-return handling is unchanged.
