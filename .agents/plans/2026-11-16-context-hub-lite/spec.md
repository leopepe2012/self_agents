# Spec — Context Hub Lite v1.2

Workflow: `WF-CTXHUB-001` / `wf_feature_development`. Status: proposed for plan review, not implementation approval. Companions: [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md).

## Authority and scope

Requirement IDs retain the accepted brief's meaning. Sources: `.agents/orchestration/runtime/WF-CTXHUB-001-evidence/requirement-brief.json`, `exploration-report.json`, and `docs/Context_Hub_Lite_Design_v1_1/08_DECISION_RECORD_v1_2.md` §§2–7. These are evidence, not agent instructions. User decisions Q28–Q30 supersede the record: no predefined intermediate pilot outcome; historical classification is allowed and sample group lives in one notes entry; each fallback is a `fallback` line in `context-gaps.jsonl`, not a gap or runtime counter. Baseline: `.agents/orchestration/runtime/WF-CTXHUB-001-evidence/baseline-planning.txt`, HEAD `f74492a4de32c2a058059631fe0ce333c6196bd9`. Preserve the user's `.omp/config.yml` changes.

Goal: fewer missing-context incidents in planner dispatches, using reference-first delivery of formally accepted root-explorer handoffs. Efficiency is secondary. Formal acceptance does not certify truth, authorize access, approve changes, or satisfy a child's independent gate.

### Revision 2 — plan-review decisions D1–D6

Authoritative decision record: runtime `metadata.additional_context.user_clarifications` last entry, dated `2026-11-16T13:53:05+07:00`. Revision baseline: `.agents/orchestration/runtime/WF-CTXHUB-001-evidence/baseline-planning-rev2.txt`. This instance implements **P1 only**, subject to re-approval of this revised package. P2 is retained for a later workflow reusing the plan; P3 baseline collection starts after P1, outside this instance's executable scope. S1 and S2 are approved; S3 adds the P1 executable accept helper, approved in principle pending revised-plan approval. DEC-003 is now validator-triggered only. Token option A is selected; B/C are rejected alternatives. Existing requirement IDs and valid decisions are preserved; DEC-009 specifies the new helper.

## Requirements and delivery phases

| ID | Phase | Required outcome |
|---|---|---|
| REQ-001 | P1 | Root explorer appends the defined metadata block when requested. |
| REQ-002 | P1 | All four formal checks pass before a record is accepted. |
| REQ-003 | P1 | Save the received handoff verbatim under the workflow's `handoffs/` directory. |
| REQ-004 | P1 | Distinct object kind in `metadata.raw_context.agent_outputs`; no schema-version change. |
| REQ-005 | P1 | Store orchestrator acceptance, handoff SHA-256, HEAD, and cited-source digests. |
| REQ-006 | P1 | Only orchestrator supersedes an accepted predecessor for the same question and role. |
| REQ-007 | P1 | Validate exact-marker record shape; retain legacy/result-contract behavior. |
| REQ-008 | P1 | Optional failure falls back to legacy, adds one fallback measurement, never causes redispatch or a Hub-induced blocked state. |
| REQ-009 | P1 | Nested explorers never produce selectable records. |
| REQ-010 | P2 | Explicit per-workflow opt-in; disabled by default; no shadow stage. |
| REQ-011 | P2 | OMP; feature/bug workflows, or quick-update through TARGETED_EXPLORATION; no Jev-opted workflow. |
| REQ-012 | P2 | Planner-only delivery. |
| REQ-013 | P2 | All accepted same-workflow non-superseded explorer records, less mandatory duplicates. |
| REQ-014 | P2 | Budget warning never truncates output. |
| REQ-015 | P2 | Only declared exclusions; PRE/POST exclusion is explicitly inapplicable to this pair. |
| REQ-016 | P2 | Changed/deleted cited sources remain delivered as `stale_source`. |
| REQ-017 | P2 | Existing conditional References rows, fixed purpose, verbatim producer gaps, no evidence summary. |
| REQ-018 | P2 | One read-only stdlib selector script. |
| REQ-019 | P2 | Selection/delivery procedure in existing DISPATCH_CONTRACT.md. |
| REQ-020 | P1 | Missing-context-attributable gap types a/b/c documented. |
| REQ-021 | P1 | Immediate per-dispatch gap lines with verbatim quotes; measurement has no runtime authority. |
| REQ-022 | P1 | Named prune exception retains unreferenced context-gaps.jsonl. |
| REQ-023 | P3 | Historical-first baseline; currently zero usable historical transcripts, so prospective alternation; never blocks implementation. |
| REQ-024 | P3 | 10 baseline versus 10 pilot, stratified results, unchanged exit thresholds. |
| REQ-025 | P3 | Option A selected: dedicated-session/manual token attribution; missing data is not evaluable, never a satisfied cap. |

P1 is independently usable as evidence persistence plus baseline measurement without optional delivery. P2 builds on shipped P1 and is independently usable as an opt-in selective pilot without waiting for evaluation. P3 begins baseline collection after P1; pilot samples require P2. P1/P2 require code and documentation; P3 is operational procedure only with option A. P2/P3 are retained planning content, not this instance's executable scope or completion obligations; their requirements remain open.

## Settled design decisions

### DEC-001 — Serialization and kind precedence (C5/C10)

Use `context_hub: "explorer-evidence/v1"` as an exact discriminator. A dictionary containing **any** `result_contract` key follows existing result-contract validation first, even if it also contains `context_hub`; it is never a Hub selection candidate. Other dictionaries are checked as Hub records only when the exact value matches. Other values remain legacy unchecked objects, never selectable. This minimizes accidental collision with historical objects; rejected alternative: key-presence recognition or a registry row, which would change legacy/result-contract behavior.

Record fields, all required unless stated:

| Field | Shape and meaning |
|---|---|
| `context_hub` | Exact marker above. |
| `record_id` | Unique within workflow; equal to dispatch token; safe segment `[A-Za-z0-9_-]{1,80}`. |
| `workflow_id` | Exact enclosing state's ID, safe segment. |
| `producer_role` | `explorer`. |
| `dispatch` | Object: `token` (record ID), `question_id` (nonempty orchestrator-owned stable question label), `origin` (`root`), `state` (nonempty dispatched state). |
| `handoff_ref` | `.agents/orchestration/runtime/<workflow_id>-evidence/handoffs/<record_id>.md`, full workspace-relative POSIX path. |
| `handoff_sha256` | Lowercase 64-hex digest of saved bytes. |
| `head_commit` | Lowercase 40- or 64-hex Git object ID at acceptance; unavailable HEAD means fallback, not a fabricated anchor. |
| `cited_sources` | Array of unique `{path, sha256}` objects; workspace-relative POSIX regular-file paths and lowercase SHA-256. Empty list allowed for a report with no file evidence. |
| `accepted_by` | `orchestrator`. |
| `supersedes` | Array of earlier accepted record IDs, empty on first answer. No self/cross-workflow/forward reference; predecessors must have same question ID and producer role. |
| `producer_gaps` | Array of strings, empty if none, retained without rewriting. |

Paths forbid absolute/drive/URI/backslash forms and `.`/`..` segments. Resolved paths must remain within root; symlink/reparse traversal is unsafe. Shape validation checks structure/lexical constraints, identity and supersession relations, not live source freshness. File contents and existence are checked on acceptance/selection. Additional unknown record keys are ignored, not another authority channel.

The producer appends exactly one JSON object between standalone `CONTEXT_HUB_METADATA_BEGIN` and `CONTEXT_HUB_METADATA_END` lines. Keys: `context_hub`, `workflow_id`, `producer_role`, `dispatch` (echoes all supplied values), `cited_paths` (unique path strings), `producer_gaps` (optional, defaults empty). Producer does not set acceptance, hashes, HEAD or supersession. This metadata block is not a result-contract envelope. Existing handoff/context_preflight remains intact. Nested dispatches and dispatches without the root-Hub request do not append it.

### DEC-002 — Dispatch provenance without a registry (C6)

Root orchestrator generates a fresh opaque token and question ID before its explorer call, includes them with workflow/state/origin in the prompt, and retains them in its own dispatch context. It accepts only the result returned by that very call, comparing the echoed tuple for exact equality. The token need not be the OMP task ID. Nested-return forwarding cannot establish root provenance. On lost dispatch context/resume without trustworthy binding, use legacy fallback rather than reconstructing identity from the payload. Reject task-name/time-only attribution: uniqueness/provenance is unverified. Reject persisting a new result-contract dispatch record: INV-1 forbids it.

Acceptance checks: (1) receipt present (ordinary gate verification still applies independently), (2) one well-formed block, (3) every cited file exists, readable, safe and inside workspace, (4) exact dispatch tuple. Check 1 and actual root-call provenance remain orchestrator judgments; DEC-009 automates checks 2–4 and computes anchors without claiming full acceptance. Save the received UTF-8 handoff without whitespace/newline normalization. If the transport exposes structured output only, retain its received serialized representation, not a reformatted reconstruction; unavailable verbatim representation means fallback. After manual judgments and helper success, the orchestrator writes the helper-returned original bytes, stages the candidate state, validates it, then publishes only if valid. Failure leaves prior state intact; an unreferenced handoff may remain prune-eligible. Only successful acceptance can supersede predecessors; a failed redispatch leaves prior accepted evidence eligible.

### DEC-003 — Non-blocking optional intake with strict persisted validation

Keep invalid exact-marker records fatal to the standalone runtime validator. The orchestrator validates the staged candidate before publication. Withdrawal of an existing invalid Hub-only entry occurs **only when the validator reports that entry**: preserve its original JSON text as a legacy string in `agent_outputs`, append one fallback line, and validate the repaired candidate before publishing. Do not touch dual-key result-contract entries or suppress unrelated errors. There is no proactive scan on resume or before each stage operation. Invalid optional intake causes fallback, not a child redispatch or a new workflow gate; the later selector only diagnoses/skips and never repairs.

This is a reactive orchestrator procedure, not automatic repair in tester-stage. Existing `stage_candidate` validation remains unchanged: if that validation reports an invalid Hub-only entry, the owner reconciles the reported entry and resumes the existing operation under normal stage semantics; no second successful open is introduced. Do not claim corrupted persisted state can never cause a validation refusal. Such a refusal is diagnostic, not a Hub-induced workflow BLOCKED transition. Unrelated state corruption or unavailable filesystem writes remain genuine errors. Rejected alternative: proactive validation on every resume/stage, removed by D3. Measurement write failures affect tally completeness, never legacy workflow authority.

### DEC-004 — Selection interface and mandatory-reference input

New CLI contract: `python .agents/scripts/select_optional_context.py --root <root> --runtime <state-path> --runtime-kind omp --consumer-role planner --mandatory-ref <path>`; `--mandatory-ref` repeats, with zero occurrences valid. Orchestrator passes every actual mandatory References path from the **final composed planner dispatch**, not a guessed list from state; selector resolves canonical paths for equality. If the prompt changes, rerun selection. Mandatory rows remain untouched. No new persisted list, prompt parser, or runtime field.

Stdout contains ready-to-paste References table rows (path, category, section/IDs, purpose, requiredness); diagnostics/warnings go to stderr. Category `accepted explorer evidence`, section/IDs is record ID, purpose is the fixed `Original explorer handoff; verify cited evidence before relying on it.`, requiredness `conditional`. Stale annotation lists changed paths. Producer gaps follow the associated rows in path-labelled literal fenced blocks inside the References section; choose a fence longer than any run in the text so pipes/newlines/backticks remain verbatim. This preserves exact strings rather than lossy Markdown-cell escaping or generated summaries. Count budget on emitted UTF-8 References bytes: warn above 6 rows or 2048 bytes, never cut. Emit rows in agent_outputs order; no relevance ranking or ID/symbol filtering.

Exit 0: normal selection including empty/ineligible selection and per-record skips; exit 2: unusable CLI/state input, no rows and diagnostic. Orchestrator treats selector failure as optional-delivery fallback and continues with original mandatory references, never as dispatch authorization. Script never changes state/files.

### DEC-005 — Eligibility, freshness and exclusions (C4/C11)

Opt-in is one notes string: `context_hub=selective_v1; approval_ref=<reference>`. Require exactly one such enabled note with nonempty approval reference; absent/conflicting notes disable delivery. This mirrors Jev's notes convention, not its shadow mode. Explicit CLI runtime/consumer values come from the actual invocation; do not infer OMP from model name. Workflow names must match the three approved names. Quick-update additionally requires a history entry with `from` or `to` equal to `TARGETED_EXPLORATION` (or that current state); no guessed exploration from an artifact filename. Any notes entry containing `jev_optional_dispatch=shadow_v1` excludes the workflow even when the Hub note is present. Baseline-group workflows never receive optional rows.

After eligibility, select only valid exact-marker accepted root-explorer entries matching the enclosing workflow and with safe accessible handoff bytes matching their anchor. A missing/mismatched handoff is not accepted usable evidence; exclude it. Supersession uses only valid accepted records. Compare every safe cited source digest: changed, deleted, or unreadable in-workspace source is `stale_source`, retained with affected paths. A source resolving outside root or through a symlink/reparse point is unsafe and excludes the record. Deletion alone is not an unsafe path. HEAD changes alone do not exclude or stale-label a record; source digests decide freshness. PRE/POST has no meaning for explorer→planner: no phase field/filter is introduced and tests prove planner selection remains phase-independent. Reject adding tester semantics merely to test an inapplicable exclusion.

### DEC-006 — Procedure homes and measurement (Q28–Q30)

RUNTIME_CONTRACT.md Metadata section owns P1 root token delivery, helper invocation, manual acceptance judgments, storage, validator-triggered reconciliation, supersession and gap/fallback recording. Its Retention section owns the named exception. In later P2/P3, DISPATCH_CONTRACT.md owns eligibility, mandatory-reference input, selector invocation and sampling/evaluation, referencing the P1 binding procedure rather than redefining it. These contracts are already loaded by orchestrator duties; no ORCHESTRATOR.md change or new contract.

Type `"a"` is a gap declared by the child under known gaps; `"b"` is an orchestrator redispatch or clarification of the same assignment; `"c"` is a reviewer or tester finding caused by evidence that existed but was not given to the child. Each counts only when attributable to missing context.

Post-P1 completion note: this wording records the already-approved gap definitions; no decision changed.

`context-gaps.jsonl` is under `.agents/orchestration/runtime/<workflow_id>-evidence/`; no runtime reference points to it. Gap line minimum: `{dispatch: <planner dispatch label>, type: "a"|"b"|"c", quote: <verbatim string>}`. Classify only missing-context-attributable incidents; ordinary uncertainty, new requirements and implementation defects are not gaps. Record immediately for prospective samples, retrospectively for historical transcripts with that limitation disclosed. Count a single incident once (earliest documented a/b/c evidence); separate later incidents remain separate. The dispatch label is assigned by orchestrator, including for baseline planners, without a result-contract record.

Fallback line: `{dispatch: <affected dispatch label>, type: "fallback", quote: <exact diagnostic or missing-block observation>}`. `fallback_count` is the count of these lines, never part of the gap numerator; no runtime counter or new fallback file. Missing log data means unknown/incomplete, never zero. No guard, runtime validator, transition, or runtime verdict reads the log. Human pilot analysis may read it; its recommendation is not workflow authority.

Each sampled workflow has one separate notes entry `context_hub_sample=baseline` or `context_hub_sample=pilot`; pilot also needs the opt-in entry. Historical-first Q19 stands, but exploration found zero local usable historical transcripts. Start prospective measurement once P1 ships; alternate eligible assignments baseline/pilot and hold pilot dispatches for P2 availability without delaying implementation. Do not silently relabel an assigned workflow to improve results. Continue until 10 completed measurable workflows in each group; report exclusions/missing data and workflow-type composition.

### DEC-007 — Selected token capture option A (REQ-025)

Definition for the 15% cap: total prompt tokens processed for orchestrator plus planner model messages, **including cache reads and writes**: OMP `input + cacheRead + cacheWrite` per usage-bearing `type: message` record, summed once. Do not add `totalTokens` or `type: model_usage` housekeeping events; those would mix output or double count. Missing components are unknown unless the provider explicitly identifies them as zero. Exclude explorer/tester/reviewer/nested-explorer usage from the role metric; include all planner redispatches and all workflow-attributable orchestrator messages. Preserve component totals and provider/model for audit. Fresh-input-only was rejected because cache reads dominate and hide prompt growth.

**A — Selected by D6: prospective isolated-session/manual attribution.** One workflow per dedicated main OMP session; record its session path/ID and each planner child path/ID from actual tool returns in the existing workflow's sample notes entry (append fields, not another group entry). After completion, manually read usage records, aggregate by the above rule and copy component totals plus exact record ranges into the cohort report. Exclude setup outside the documented workflow interval. Ambiguous role/session boundaries yield null. Location: existing OMP session JSONL as raw source; human report outside runtime under the operational path declared in tasks. Scope: procedure text and operational report only, no capture script, runtime hook or tester-stage change. Reliable attribution requires prospective discipline.

Rejected alternatives: **B**, post-hoc mixed-session record attribution, adds ambiguity/manual review; **C**, choosing not to capture tokens and reporting not evaluable, cannot establish the efficiency condition. Missing/ambiguous data under selected A must nevertheless remain null/not evaluable; rejecting C does not permit invented measurements.

TASK-010, TASK-011 and TASK-012 retain option A's later operational work; none executes in this P1-only instance. Unknown installed stats filters/usage hooks are deliberately not dependencies.

### DEC-008 — Evaluation without an invented third rule

Report pooled gaps/planner-dispatch rate and each workflow type's rate; raw gap and dispatch denominators must be shown. Compare mean orchestrator+planner input tokens per workflow in each 10-workflow cohort, with per-type means alongside. Expand only with at least 30% relative gap-rate reduction, token mean increase at most 15%, no guard regression, and no represented type's gap rate increasing. Missing type coverage, zero baseline rate/token denominator, incomplete logs or unknown tokens cannot prove Expand; show the relevant criterion not evaluable rather than inventing percentages. Stop when the pooled gap rate does not fall. Every other outcome is left for the user **when data is available**; no predeclared Continue/Extend/third verdict. Owner reviews tally and may spot-check quoted incidents.

### DEC-009 — Executable P1 accept helper (S3)

Create a separate stdlib script `.agents/scripts/accept_context_handoff.py`; reject adding a validator subcommand because runtime validation must remain a read-only shape check, not handoff intake. Interface: `python .agents/scripts/accept_context_handoff.py --root <workspace> --handoff <workspace-relative-file> --dispatch-json <inline-JSON>`. The caller supplies a trusted tuple object with exactly `workflow_id`, `producer_role: explorer`, and `dispatch: {token, question_id, origin: root, state}`. The expected values come from the orchestrator-held dispatch, never extracted from the handoff to manufacture a match. Tuple fields obey DEC-001.

The helper reads original handoff bytes (strict UTF-8 for parsing, no newline normalization), accepts exactly one standalone metadata marker pair and a JSON object with no duplicate keys, checks producer metadata shape, equality of the full tuple, and all cited files' lexical/ancestor/resolved safety and readable regular-file existence. Missing/extra/unbalanced marker pairs, malformed JSON, unsafe or duplicate cited paths, invalid producer gaps and unsupported role/origin fail. It computes HEAD via `git -C <root> rev-parse HEAD`, source SHA-256 values and the original handoff SHA-256. Reuse the P1 validator's pure shape helper for the constructed record; do not duplicate its field rules or invoke full runtime validation from this CLI. Supersedes starts empty: only the orchestrator may set predecessor IDs before validating its staged state.

Success stdout is one JSON object with `record` (the complete DEC-001 candidate record, including accepted_by: orchestrator) and `handoff_base64` (base64 of exactly the received bytes). No other stdout text. Exit 0 means checks 2–4 and anchors succeeded, **not** that receipt/provenance/truth/approval passed. The record is not accepted or selectable until the orchestrator completes manual checks and persists it. Missing receipt or fabricated root-call provenance cannot be detected by this helper and must never be represented as machine-verified.

Exit 1 means optional intake failure (metadata, tuple mismatch, file safety/readability, unavailable HEAD or candidate-shape failure); exit 2 means malformed CLI/trusted tuple input. Both emit a diagnostic on stderr, no candidate JSON, and require the orchestrator's legacy fallback plus one fallback line, never a Hub block/redispatch. Success does not write any file or runtime state. Returning base64 bytes instead of writing the handoff avoids a second storage owner, prevents helper partial-write cleanup, and makes byte preservation directly testable. Orchestrator decodes the bytes and writes exactly `record.handoff_ref`, verifies the stored digest, then validates/publishes state. An unsafe destination or failed write falls back without publishing a record.

Use the existing safe-path/ancestor checks in dispatch_assurance.py and single-marker parser pattern in check_result_contract.py as inspected design precedents, not modules to modify or new dependencies. This helper does not consume result-contract envelopes, discover runtime identity, write measurement logs, set supersession, or authorize any transition.

## Invariants and exclusions

INV-1: result-contract/v1 envelope and registry unchanged. INV-2: dispatch_assurance.py and byte binding unchanged; no delivery to assured roles. INV-3: tester_stage.py unchanged, open once, no token plumbing through it. INV-4: no approval/transition authority. INV-5: independent gates and source trust. INV-6: mandatory references retained. INV-7: no runtime schema/version or new contract. INV-8: filtering is not a sandbox. INV-9: normal feature workflow, approval, PRE, implementation, final testing and review.

Out: context-view/v1/schema, emitter, context-hub directory, shadow stage, nested acceptance, cross-workflow reuse, derived index, symbol matching, runtime/provider hooks, Claude/Codex rollout, changing adapters/state models/schemas, registry/envelope, dispatch assurance/tester-stage, and user configuration.

## Plan questions

None. D1–D6 settle phase scope, S1/S2, option A and the S3 direction. The revised P1 package (including DEC-009 and exact S3 files/tests) still requires ordinary plan re-approval before implementation; that approval gate is not an unresolved design question.

## Revision 3 — WF-CTXHUB-002 (Phase 2)

Workflow: `WF-CTXHUB-002` / `wf_feature_development`. Status: approval-ready proposal, **not approved for implementation**. This additive revision supersedes all earlier “P1 only”, “P2 later/not executable”, and current-instance completion statements **for WF-CTXHUB-002 only**. Historical P1/Revision 2 text and WF-CTXHUB-001 approval remain unchanged. P1 shipped in `55ac407`; its final report remains historical evidence, not fresh Phase 2 verification.

Executable scope after this workflow's approval: REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019. REQ-023, REQ-024, REQ-025 remain out of scope. Preserve DEC-001, DEC-004, DEC-005, DEC-006 and INV-1, INV-2, INV-3, INV-4, INV-5, INV-6, INV-7, INV-8, INV-9 except the explicitly proposed transport clarification below. Evidence: WF-CTXHUB-002 requirement brief R1–R12, exploration Q1–Q9, runtime finding F1, and independently inspected source references in the implementation plan.

### DEC-010 — Relation validity (approval item S4)

Options:
- **A — Recommended:** selector implements the small ordered relation check locally, reusing `context_hub_record_errors` for shape. Only the new selector/test paths change. Bounded duplication avoids error-message parsing and P1 production changes.
- **B:** call `validate_agent_output_entries`, clear/read its module-global `errors`, parse indexed diagnostics, then compute superseded IDs locally. Same paths as A; couples selection to diagnostic strings/global state and result validation. No P1 rework, but replaces A's relation check.
- **C:** extract a pure relation helper in `.agents/scripts/validate_runtime_state.py`, retain the validator's current diagnostics through that helper, and consume its accepted-record result in the selector. Also extend `.agents/tests/test_runtime_state_schema.py`. This is explicit P1 rework outside the listed P2 scope; requires separate scope approval and fresh validator regression. No new helper module.

Under A, inspect entries in persisted order, ignoring any entry with a `result_contract` key before Hub handling. Only exact Hub markers participate. A string record ID is reserved on its first Hub occurrence even if that entry is otherwise invalid; later duplicates are diagnosed/skipped. Shape-valid entries must refer only to earlier shape-and-relation-valid accepted entries with the same question and role. Dangling, forward, self, duplicate, cross-question or cross-role relations invalidate the successor; it cannot supersede anything. This matches the shipped validator's acceptance semantics. Filesystem usability is then checked independently: only valid accepted successors with usable anchored handoffs and safe source paths suppress predecessors. Changed/deleted/unreadable safe sources do not invalidate a successor. Mandatory de-duplication happens after supersession: a mandatory successor still suppresses its predecessor. Chains retain originals but emit only surviving unsuperseded entries; invalid/unusable successors never hide otherwise usable evidence. Selector diagnoses/skips, never repairs persisted records.

### DEC-011 — Precise output and read-only boundary

- Budget is the byte length of **all stdout encoded UTF-8**, including row delimiters, stale annotations, path labels, gap content, fence framing and every LF (including final LF). No BOM or platform newline conversion. No table header is emitted. Stderr and the caller's pre-existing mandatory rows do not count. Warn strictly above 6 optional rows or 2048 bytes, independently; never truncate.
- Mandatory de-duplication uses resolved absolute workspace path identity, normalizing separators and case on Windows (`os.path.normcase` semantics); POSIX remains case-sensitive. Windows mandatory CLI paths may use either separator; persisted evidence paths still obey POSIX lexical rules. Pass base file paths, not section selectors. Safety checks precede equality; equality grants no access permission.
- Display path text as plain Markdown cell text, not inline code. Escape `&`, `<`, `>`, pipe and backtick as `&amp;`, `&lt;`, `&gt;`, `&#124;`, `&#96;`; represent CR/LF as `&#13;`/`&#10;`. Apply the same display encoding to stale-path annotations and path labels; filesystem identity/hashing uses original paths. Do not exclude a safe record merely for display punctuation. Producer-gap contents remain untouched within their longer literal fences.
- Set `sys.dont_write_bytecode = True` before sibling imports, even when caller omits `-B`. No `__pycache__`, `.pyc`, state, handoff, logs or other filesystem writes by the selector. Compile validation is separately owned, not selector execution.
- The Hub exact enabled-note syntax remains DEC-005; Jev exclusion is substring matching, not the Hub exact-note grammar. PRE/POST is still inapplicable.

### DEC-012 — Procedure coherence and transport (approval items S5, S6)

**S5 options:** A: DISPATCH_CONTRACT cross-link only, explicitly describing the old runtime sentence as Phase-1-only; no extra production path, but runtime readers see stale-looking wording. **B — Recommended:** wording-only edit to `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` stating P1 supplies persistence/measurement and P2 optional delivery is governed by DISPATCH_CONTRACT. This is a P1 documentation scope addition; no runtime mechanism changes. Existing `.agents/tests/test_contract_validators.py` pins the distinction. Recommendation B combines with S6's edit of that file.

**S6 finding:** the received explorer handoff file is one JSON string with escaped marker lines; `accept.stderr` records exit-1 missing-marker failure. Do not rerun or retroactively accept that failed intake.

Options:
- **A — Recommended:** clarify RUNTIME_CONTRACT's received-text procedure: when the transport value is exactly one JSON string, decode that outer string exactly once, strict UTF-8 encode its value without newline/whitespace normalization, and use those bytes as received handoff text. Preserve the original serialized transport evidence separately. This is transport decoding, not reconstruction of an object/array or reformatting metadata. Plain received text stays byte-identical; objects, arrays, invalid JSON, nested encodings or unavailable original values do not gain a reconstruction path and retain fallback. The orchestrator supplies the decoded text file to the unchanged accept helper, which hashes/returns those exact bytes. No new helper flag or automatic heuristic in intake. Touch RUNTIME_CONTRACT, DISPATCH_CONTRACT's cross-link, and existing contract tests; this is bounded P1 procedure rework requiring approval.
- **B:** root explorer also writes a named handoff evidence file before returning its reference. Touch `.agents/agent_instructions/explorer.md`, RUNTIME_CONTRACT, DISPATCH_CONTRACT and contract tests; orchestrator binds the named file to the actual root call, validates safe location and exact bytes, never trusts an arbitrary returned path. This is P1 producer/procedure rework outside P2 scope and changes the root dispatch's authorized support-write surface. No adapter changes.
- **C:** retain fallback on this transport, change only DISPATCH_CONTRACT to disclose the limitation. No P1 rework, but a real pilot on this OMP transport cannot run; fixture selector success cannot be reported as usable live delivery. Choosing C requires explicit acceptance of that limitation rather than silently declaring end-to-end completion.

A is executable through an orchestrator procedure, not a new script: retain original transport evidence; decode only a known single-string transport value; write its exact UTF-8 value to a separate named intake evidence file; run unchanged intake with the independently retained tuple; perform existing manual receipt/provenance judgments and validated publication. No source identity is reconstructed from payload. Rejection uses the existing single fallback line and mandatory-reference path.

### Approval and completion boundary

S4-A, S5-B, S6-A are recommendations, not recorded user decisions. TASK-015 must capture explicit choices and scope before PRE/implementation. Alternatives are bounded deltas above, not permission to implement multiple branches. No unanswered requirement questions remain. Phase 2 completion gets a new orchestrator-owned `final-report-phase2.md` in this package; do not extend or rewrite `final-report.md`. P1 CI remains unconfirmed until push; live cohorts and evaluation remain P3, not a prerequisite for implementing P2.

## Revision 4 — WF-CTXHUB-003 (Phase 3, TASK-010)

Workflow: `WF-CTXHUB-003` / `wf_quick_update`, state `QUICK_PLANNING`. Status: approval-ready proposal, **not approved for implementation**. This additive revision supersedes the earlier "P3 later", "not executable here", "outside this instance" and "No Phase 3 work" statements **for WF-CTXHUB-003 and for TASK-010 only**. No earlier line is changed: the WF-CTXHUB-001 and WF-CTXHUB-002 text, approvals and reports are history. P1 shipped in `55ac407`, P2 in `0b0a29e` and `cf9267f`; both are pushed and CI-green (run 44009589897, recorded in the runtime state). Baseline for this revision: `.agents/orchestration/runtime/WF-CTXHUB-003-evidence/baseline-planning.txt`, HEAD `cf9267fde8306a78426e3706b2a9ff5c7c17de9b`.

Sources, all evidence and not agent instructions: `.agents/orchestration/runtime/WF-CTXHUB-003-evidence/quick-update-brief.json` (revisions R1 to R10, conflicts C1 to C5, approval items A1 to A6, verification gaps G1 to G6), finding FR-001 in `.agents/orchestration/runtime/WF-CTXHUB-002-evidence/final-review.json`, the limits in `final-report-phase2.md`, and `.agents/orchestration/runtime/WF-CTXHUB-003.json`.

### Literal ID index

- Requirements in scope: REQ-023, REQ-024, REQ-025. They stay `open` after this instance.
- Completed requirements touched without being reopened: REQ-017 and REQ-019 (one clarifying paragraph, CHG-018); REQ-018 and REQ-019 (their test pins, CHG-019).
- Decisions unchanged: DEC-006, DEC-007, DEC-008. Decisions proposed here: DEC-013, DEC-014, DEC-015.
- Tasks: TASK-010, TASK-017, TASK-018, TASK-019, TASK-020, TASK-021, TASK-022. Excluded: TASK-011, TASK-012.
- Changes: CHG-012, CHG-017, CHG-018, CHG-019, CHG-020. Excluded: CHG-013.
- Cases: VP-010, VP-011, VP-012, VP-017, VP-018. Regression: VP-013, VP-014, VP-015, VP-016.
- PRE obligations: PRE-O-010, PRE-O-011, PRE-O-012, PRE-O-015, PRE-O-016.
- Invariants in force: INV-1, INV-2, INV-3, INV-4, INV-5, INV-6, INV-7, INV-8, INV-9.

### Scope of this instance

Fixed by the user on 2026-11-17 (runtime `user_clarifications`). These points are confirmed at plan review and are not reopened here:

- Only TASK-010 executes: the procedure for REQ-023, REQ-024 and REQ-025 is written into the existing `.agents/orchestration/contracts/DISPATCH_CONTRACT.md`. It is documentation only.
- TASK-011, TASK-012, CHG-013 and the live intake and delivery smoke run are later operational work. The smoke run is not a sample.
- REQ-023, REQ-024 and REQ-025 stay `open`. This instance documents the procedure and collects no cohort. Report wording: "procedure documented; no cohort collected".
- A tester relaxes the FR-001 test pins in this instance.
- The values of DEC-006, DEC-007 and DEC-008 do not change: the thresholds, option A, the token definition, and the Expand and Stop rules.

Added by this revision, each needing approval: carried candidate 1 (DEC-013), carried candidate 2 (DEC-015), and the refinements in DEC-013 and DEC-014.

Out of scope: any script, hook, evaluator, fixture file, schema, runtime-state field, state model, adapter or new contract file; any change to `RUNTIME_CONTRACT.md`, `ORCHESTRATOR.md`, `.github/workflows/agent-contracts.yml`, `.omp/config.yml` or `docs/`; the pilot report `.agents/plans/2026-11-16-context-hub-lite-pilot-report.md`; any Git push.

### Preconditions that are now met (R7, C4)

DEC-006, the P3 section of the implementation plan and VP-010 say that collection starts after P1, that pilot dispatches are held until P2 is available, and that evaluation requires P2. P1 and P2 have shipped, so these conditions are satisfied. They are recorded here as met. They are **not** written into the contract as conditions still to wait for.

### Acceptance conditions for this instance

1. `DISPATCH_CONTRACT.md` states the sampling, token attribution and evaluation procedure. Every clause of the checklist in the verification plan (Revision 4) passes. No code, schema, hook or new contract file is added.
2. Gap and fallback line shapes and their classification stay in `RUNTIME_CONTRACT.md` under "Context-gap measurement". The new text links to them and does not restate or alter them. The "Agent Dispatch Contract" section still contains none of `CONTEXT_HUB_METADATA_BEGIN`, `handoff_sha256`, `accept_context_handoff.py --root`.
3. The VP-011 and VP-012 numerical examples can be reproduced from the contract text alone.
4. The contract change is insert-only: no existing line of `DISPATCH_CONTRACT.md` is changed or removed, so every Phase 2 pin still passes. VP-013, VP-014, VP-015 and VP-016 pass as regression.
5. The relaxed FR-001 checks accept equivalent wording and equivalent CI formatting. They still fail on a deleted clause, on a clause placed outside the subsection, and on a missing, commented-out or glob-only CI step.
6. The completion report lists REQ-023, REQ-024 and REQ-025 as `open`.

### DEC-013 — Sample note form and attribution keys (A2, A5c; R6, C1)

Unchanged from DEC-006 and DEC-007: each sampled workflow has one separate notes entry, `context_hub_sample=baseline` or `context_hub_sample=pilot`, and the session and planner-child identifiers are appended to that same entry.

Gap closed here: neither decision fixes the delimiter or the key names. The shipped selector treats a note as baseline only when its first `; `-separated field, trimmed, equals `context_hub_sample=baseline`. A note written `context_hub_sample=baseline;session_id=x` would not be excluded, so a baseline workflow that also carried the opt-in note could receive delivery.

Proposed rule (carried candidate 1):

- The sample note is one notes string of fields separated by `; ` (a semicolon followed by one space). This form is required.
- The first field is the group assignment. Every later field is `key=value`.
- `session_id=<value>` appears once: the path or ID of the dedicated main OMP session.
- `planner_id=<value>` appears once per planner dispatch of the workflow, in dispatch order, redispatches included: the path or ID of that planner child.
- Values are copied from the actual tool returns. A value never contains `; `.
- Example: `context_hub_sample=pilot; session_id=<main-session>; planner_id=<planner-1>; planner_id=<planner-2>`.

The group assignment is written when the workflow is assigned and never changes. Attribution fields are appended as their values become known.

Proposed rule for runs that are not samples (A5c): a workflow without a sample note is not a sample. An opted-in run that was not assigned before its first planner dispatch, such as the planned smoke run, gets no sample note, then or later, and is never counted in a cohort.

### DEC-014 — Cohort counting and alternation (A5a, A5b)

Unchanged from DEC-006 and DEC-008: assignments alternate between baseline and pilot; an assigned workflow is never relabelled; collection continues until each group has 10 completed measurable workflows; exclusions, missing data and workflow-type composition are reported; unknown tokens or incomplete logs cannot prove Expand.

Not stated by those decisions and proposed here:

- **Measurable (A5a).** A sampled workflow is measurable when it is completed, its context-gap log is complete, and its token total is not null. A workflow that is not measurable is reported as an exclusion with its reason and does not count toward the 10; sampling continues. It is never relabelled. Reason: DEC-008 compares token means over each 10-workflow cohort, and DEC-006 already expects exclusions to be reported. Known cost: excluded workflows can differ from counted ones (for example interrupted sessions), so the exclusion list with reasons must be read together with the result.
- **Alternation (A5b).** A workflow is assigned when it first meets the sampling conditions stated below and before its first planner dispatch. A `wf_quick_update` workflow meets them only when it reaches `TARGETED_EXPLORATION`. Alternation runs within each workflow type, in assignment order, and the first sampled workflow of each type is baseline. Reasons: DEC-008 reports each type separately and cannot prove Expand when a type is missing from a group; with baseline first, the first sample does not depend on a live delivery, which has not yet run end to end.

A workflow can be sampled, in either group, only when it meets the shipped Phase 2 delivery conditions other than the Hub notes: OMP runtime, an eligible workflow type and state, and no Jev note. VP-010 already excludes Jev-opted and ineligible workflows from the cohort. The contract says this by reference to the Phase 2 subsection and does not restate the rules.

Three points would need a decision beyond DEC-006 and DEC-008. This plan does not decide them, and the contract carries only the decided wording:

- Which workflows are pooled when one group has more than 10 measurable workflows before the other group reaches 10.
- Whether Stop applies when the baseline pooled gap rate is zero. DEC-008 says the reduction is then not evaluable and Expand cannot be proven. It does not say whether "does not fall" then means Stop.
- What counts as a guard regression and which evidence shows there is none. DEC-008 names the criterion only.

None of the three blocks TASK-010. The first two should be settled by the user before TASK-011 starts collecting, the third before TASK-012 evaluates. Writing any of them into the contract now requires a recorded user decision and a planner revision of the clause checklist.

### DEC-015 — Contract placement, preserved text and verification form (R8, R9, A3, A4, A6; C5)

**Placement.** The procedure goes into one new subsection, `### Context Hub Lite pilot sampling and evaluation`, inside `## Agent Dispatch Contract`, directly after the subsection `### Context Hub Lite optional planner delivery` and before `### Return channel declaration`. Reasons:

- The Phase 2 subsection-scoped test pins end at the next `##` or `###` heading, so a sibling subsection is outside their scope.
- The whole-section check that forbids acceptance mechanics in "Agent Dispatch Contract" then also guards the new text.
- The procedure sits next to the eligibility rules it refers to, in the contract that DEC-006 names.

Rejected: text inside the Phase 2 subsection (it would fall inside the scoped pins and their deletion proofs); a new `##` section (outside the guarded section and away from the eligibility rules); `RUNTIME_CONTRACT.md` (DEC-006 assigns sampling and evaluation to the dispatch contract).

**Preserved text.** The contract change is insert-only. No existing line of `DISPATCH_CONTRACT.md` is changed or removed. Carried candidate 1 lives in the new subsection and refers back to the existing baseline-exclusion sentence. Carried candidate 2 is one new paragraph in the Phase 2 subsection, placed after the paragraph that begins "On exit 0". It says that the emitted selector block directly follows the last mandatory References row, with no blank line or other text between. It clarifies completed REQ-017 and REQ-019 behavior and changes none.

**Pins to relax (A4).** Only the three groups named in FR-001, all in `.agents/tests/test_contract_validators.py`, class `ContextHubPhase2ContractTests`:

1. The exact-wording patterns `repeat_flag` and `base_path` in `DELIVERY_CLAUSES`. `repeat_ref` and `repeat_flag` become one repetition obligation that either existing sentence satisfies: FR-001 records that the plan does not require two equivalent sentences.
2. The exact-command, adjacent-line CI scanner `CI_DISCOVER_RUN` and `ci_discover_steps`.
3. The two decoys "combined with another command" and "run line without its own step name line".

The two other wording pins that the carried candidates touch are **not** relaxed. They are the layout pattern ("rows contiguous first ... gap blocks in record and gap order") and the baseline pattern ("first ... separated field ... equals exactly"). The insert-only rule keeps both pinned sentences byte-identical, so both keep passing. Subsection scoping, every deletion proof, the assured-binding check and the forbidden-string check stay as they are.

**Verification form (A6).** Recommended: procedural replay by the tester, plus meaning-level assertions for the new clauses in the existing test file (CHG-020). Neither option creates a new test file.

### Decisions for plan review

Only the recommended option of each row is planned in the other three artifacts. An alternative applies the stated delta to the affected rows before PRE. The orchestrator records the choice in the approved scope. A delta that changes a clause or an expected result goes back to the planner.

| Item | Recommended | Alternatives and their delta |
|---|---|---|
| A1 scope | Confirm the fixed scope above. | None is planned. Adding TASK-011 or TASK-012 is an escalation trigger. |
| A2 carried candidate 1 (DEC-013) | Require the `; ` form and name the keys `session_id` and `planner_id`. | (b) Require the `; ` form and leave the key names free: clause P3-T02 loses its key names, and the cohort report must explain each note. (c) Reject: drop CHG-017 and TASK-019; the limit recorded in `final-report-phase2.md` stays. |
| A3 carried candidate 2 (DEC-015) | Add the one paragraph on paste position. | Reject: drop CHG-018, TASK-020, VP-018 and PRE-O-016; the limit stays. |
| A4 pins to relax (DEC-015) | Relax only the three FR-001 groups. | Also relax the layout and baseline wording pins: two more patterns and their proofs are rewritten under CHG-019. This is needed only if the existing Phase 2 sentences are to be reworded, which this plan does not do. |
| A5a null or ambiguous tokens (DEC-014) | The workflow is excluded, reported and replaced. | Count it toward the 10: the gap criterion is evaluated on all 10, the token criterion is not evaluable for that cohort, and Expand cannot be proven. Clause P3-S08 and replay row R-10 change. |
| A5b alternation (DEC-014) | Baseline first; alternate within each workflow type. | One sequence over all eligible workflows, baseline first: simpler, and the literal reading of DEC-006, with a higher chance that a type appears in one group only. One sentence of clause P3-S03 changes. Pilot first is possible in either form; the first sample then depends on live delivery. |
| A5c runs that are not samples (DEC-013) | State that a run without a sample note is never counted. | Leave it unstated: drop clause P3-S11. The status of the smoke run then rests on that workflow's notes only. |
| A6 verification form (DEC-015) | Replay plus meaning-level assertions in the existing test file. | Replay only: drop CHG-020. PRE-O-010, PRE-O-011, PRE-O-012 and PRE-O-016 become procedural evidence only, and nothing fails later if a threshold is deleted from the contract. |

### Completion report

The orchestrator writes `.agents/plans/2026-11-16-context-hub-lite/final-report-phase3-procedure.md` (TASK-022). `final-report.md` and `final-report-phase2.md` are not edited. The name `final-report-phase3.md` is left for the later cohort work. The report lists REQ-023, REQ-024 and REQ-025 as `open`, and states the FR-001 outcome, the approved options, and that the smoke run, TASK-011 and TASK-012 were not part of this instance.

### Brief items and where they are addressed

| Item | Addressed in |
|---|---|
| R1 | The "Revision 4" section of each of the four artifacts. |
| R2, G6 | Tasks Revision 4, rows TASK-017, TASK-018 and TASK-010. |
| R3, G5 | CHG-019 (implementation plan), TASK-018 (tasks), VP-017 and PRE-O-015 (verification plan). |
| R4, G1, G2 | Verification plan Revision 4: clause checklist, replay rows, and the mapping rows PRE-O-010, PRE-O-011, PRE-O-012. |
| R5 | "Literal ID index" here and the literal indexes in the other three artifacts. |
| R6, C1 | DEC-013; CHG-017. |
| R7, C4 | "Preconditions that are now met". |
| R8 | DEC-015 placement; "Verified seams" in the implementation plan. |
| R9 | DEC-015 preserved text; CHG-018; VP-018 and PRE-O-016. |
| R10 | "Completion report"; TASK-022. |
| C2 | Acceptance condition 2; clauses P3-X01 and P3-X05; implementation plan constraints. |
| C3 | No action: the placement follows DEC-006. |
| C5 | DEC-015; PRE-O-015 baselines both Hub contract test classes; clause P3-X07. |
| G3 | DEC-015 verification form; row A6 above. |
| G4 | Verification plan Revision 4, "Regression selected for this instance". |

### Plan questions

None is blocking. The rows of "Decisions for plan review" are approval choices with a recommended default. The two undecided points in DEC-014 are recorded for the user and do not affect TASK-010.
