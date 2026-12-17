# Slimmer orchestration contracts — review specification

Reduce mandatory reading and make the applicable rule easy to find **before** its actor acts. Repository size and keyword counts are not success measures. This is a semantic-preservation refactor, plus two observable tooling changes: enforce appendix integrity and report cold-read cost.

Source: `wf-feat-contract-slimming-20261215` evidence handoffs `req-analyzer-brief.md` (requirements, revisions 1–8, A1–A10), `thinker-contract-slimming.md` §§2–3,5,7–10 (supplied migration) and `explorer-inventory.md` §§1–7 (partial baseline). Classification `reusable_with_targeted_revisions`; `revise_existing`. The preliminary A–E proposal is superseded where it conflicts. Preserve the six steps, one owner per rule, existing readers, flat files, loading table, rollback groups and load-set proof. The [implementation plan](implementation-plan.md) makes inventory a prerequisite, protects mixed paragraphs, fixes file/trigger/size decisions and defines tooling; [tasks](tasks.md) and [verification](verification-plan.md) separate authority and proof.

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"verification_only","intent":"Classify all clauses A active, B conditional, C implementation, D history or E duplicate. Assign one reasoned disposition each and trace both directions."},
  {"id":"REQ-002","disposition":"change_required","intent":"Extract legacy, B1–B4, Harness and F/S runtime operations into flat conditional appendices with explicit core prohibition, trigger and fallback."},
  {"id":"REQ-003","disposition":"change_required","intent":"Keep general diagnostics, retry, refusal, cancellation, finalization and holds discoverable in the default core regardless of old heading."},
  {"id":"REQ-004","disposition":"change_required","intent":"Remove only proven history, implementation maps and redundant detail; preserve operational consequences and replay invariants."},
  {"id":"REQ-005","disposition":"change_required","intent":"Organize by concept and operation, separate retention, lifecycle and recovery and retire delivery-code headings without breaking anchors."},
  {"id":"REQ-006","disposition":"change_required","intent":"Enforce required appendix files, correct owner, unique condition, loading row and core link, no copies and resolved targets for all five families."},
  {"id":"REQ-007","disposition":"change_required","intent":"Move pins with their rules; preserve exact wire and parser contracts and every negative mutation; tolerate wrapping only inside prose paragraphs."},
  {"id":"REQ-008","disposition":"change_required","intent":"Repair all directly affected references and preserve each actor's loading and dispatch-assurance boundary."},
  {"id":"REQ-009","disposition":"change_required","intent":"Measure six distinct mandatory file unions before and after using raw fingerprint bytes; growth warns only."},
  {"id":"REQ-010","disposition":"change_required","intent":"Add one maintenance checklist and advisory delivery-code heading and growth diagnostics."},
  {"id":"REQ-011","disposition":"change_required","intent":"Clarify active rules and trim historical detail in DISPATCH, TESTING, PLANNING and RESULT; split further only with proven coverage and savings."},
  {"id":"REQ-012","disposition":"change_required","intent":"Reflow ordinary prose last at roughly 100–120 columns, independently reversible; preserve protected syntax."}
]}
```

## Constraints and review defaults

- **NFR-1 / A1, A2, A6, A7:** No change to runtime behavior, profile retirement, readers/writers, enrollment, recovery authority, schemas, workflow definitions, events, guards, state or retained evidence. Only prose links may change in delivery state models. ORCHESTRATOR changes only loading rows and moved anchors. No unrelated adapter fixes, `workflow_definition.py` diagnostic repair, operating-loop rewrite or user config changes.
- **NFR-2 / A10:** Cut over each group atomically, including references and pins. No dual authority. Neither a range nor a dormant label authorizes deletion.
- **NFR-3 / A3, NFR-4:** Direct `contracts/` siblings; reuse fingerprint discovery, Markdown table and validator. No manifest, new engine, generated index of rules or profile resolver.
- **NFR-5 / A4, A5, A8:** Use raw bytes, not tokens. Use decimal KB, 80,000–100,000 bytes for RUNTIME this delivery, 50–60 KB only a future aspiration. Growth and coded headings warn, never fail automation on size/style alone. The delivery outcome is still reviewed against the measurements.
- **NFR-6:** Existing canonical identity governs, not today's flags. Preserve compatibility, disabled creation and holds. Unknown/mixed state refuses with evidence intact; never choose default by inference.

## Acceptance

| ID | Required result |
|---|---|
| AC-001 | Temporary two-way map accounts for every clause; every §8 scenario contains all applicable rules in the actor's mandatory pre-action set. |
| AC-002 | RUNTIME core at most 100,000 raw bytes. A miss requires review, never a silent waiver or rule cut. |
| AC-003 | Before/after totals and members recorded for all six paths; each of the five default totals decreases. |
| AC-004 | All six canonical commands, contract suites and named knowledge/profile subsets in the verification plan pass. |
| AC-005 | Mutation tests reject deleted files, missing/duplicate/misplaced rows, bad conditions, links, owners, copies and stale anchors. |
| AC-006 | No broken reference to moved/renamed content across live `.agents`, `.omp`, `.codex`, `.claude` consumers or affected domain docs; preserve historical targets without rewriting evidence. |
| AC-007 | No runtime logic, protected state-model bytes, schemas, templates or runtime records changed by migration. |
| AC-008 | No delivery codes in core headings except explicitly retained historical anchors. Retention contains retention only. |
| AC-009 | No additional assured payload for orchestrator-only files. Every required child instruction remains reachable and tested. |
| AC-010 | Independent reviewer records semantic evidence for approval, provenance, ambiguity and no inference from timeout, not just a green validator. |

## PLAN_REVIEW choices

Carry forward the predecessor’s approved choices: decimal KB (A4), advanced Recovery now, Units and Context Hub inline (A9; shared default triggers, no demonstrated net saving), and `harness.contract-loading` for tooling, not a new runtime capability. The successor revision pins AC-005 diagnostics and AC-003/008 advisory output in [implementation steps 1 and 5](implementation-plan.md) and reserves PRE attempts. Scope and acceptance are unchanged; the revised package requires approval.
