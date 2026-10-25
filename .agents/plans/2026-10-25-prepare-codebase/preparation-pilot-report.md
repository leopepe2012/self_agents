# PREPARE_CODEBASE bounded live-agent pilot

Completed on 2026-10-25. Fresh final execution passed, canonical delivery was confirmed, and independent review accepted the bounded pilot with no actionable findings.

## Scope and execution

The user approved review item 2 after the guard fix and manifest sample. This pilot used real planner, implementer and tester turns in the current Codex session against an isolated, Git-ignored fixture. It did not introduce a workflow engine or change production tooling. The fixed A/B API-replacement scenario and both scopes were approved before dispatch; the revision trigger was scripted, not an organically discovered product defect.

The root maintained a [schema-validated runtime](../../orchestration/runtime/2026-10-25-prepare-codebase-pilot.json), four current planning artifacts, scoped approvals, dispatch envelopes, baseline hashes and accepted handoffs. Every implementer/tester stage passed `validate_subagent_dispatch.py` before dispatch; its `dispatch_authorized: false` remains a limitation, not authorization. Tester turns used fresh cycle tokens with explicit `resumed_turn` handling and canonical reports plus done sidecars.

| Stage | Observed evidence |
| --- | --- |
| Preparation A | Created neutral `contract.py` and `obsolete_api.py`; import/neutral-call readiness passed. Manifest bound plan A, and the report recorded ownership hashes. |
| PRE-A | One exact method, two subTests: stable empty contract passed; named greeting assertion-red; zero runtime errors. Planned API revision returned `verification_plan_gap`, not `baseline_ready`. |
| Revision B | PRE returned to planning and approval. Current declaration retained the contract, authorized exact owned cleanup and declared replacement greeting. Direct-PRE shortcut was not used. |
| Preparation B | Checked obsolete path/hash against accepted A ownership before removal, created neutral `greeting.py`, retained contract and seeded marker bytes; compile/import passed. Canonical manifest refreshed to plan B with two surviving entries plus report-linked cleanup disposition. |
| PRE-B | Fresh one-method baseline, three subTests: stable contract passed, named/empty greeting assertion-red, zero runtime errors. Agent review rejected old A plan/manifest/source references. Current report was ready with matching snapshots and new token. |
| Implementation | Modified only `greeting.py` to return `Hello, Ada!` and `Hello!` for the approved inputs. Import/compile passed; current-dispatch handoff listed only that file. |
| Final TESTING | Same B core method executed fresh, exit 0 with all three subTests passing; independent provenance inspection passed. Canonical report records one executed/passed method, zero reused results and two satisfied selected cases. Current-token report delivery and done sidecar were verified. |
| Review | Independent reviewer checked all 16 final input hashes, logs, historical identities, ownership, aggregate selection and reporting limits. No actionable findings; root accepted and completed the pilot. |

The exact lifecycle test was renamed to `test_preparation_revision_requires_no_pending_preparation_for_direct_pre`. Its unchanged topology assertions passed separately; the old name incorrectly implied executable cleanup/snapshot coverage. Current planning selectors were updated; historical runner evidence retained its original IDs.

## Freshness and scope observations

| Identity | Accepted value |
| --- | --- |
| Plan A SHA-256 | `24637174215e0ae31ea4146e14e72c14f86f83118862a80219d1d6d2bc157871` |
| Plan B SHA-256 | `56b9079f1e5849778e883bbf0ea266ea4008284c3aa84d7017dee903959aea17` |
| Preparation manifest A SHA-256 | `f480f575b393dfb9737896a41ac0e0eb4d4cfd0161d00459f56818330fefaf17` |
| Preparation manifest B SHA-256 | `06c96ea916440449e093c48098abdee24a9435900db979a4a9ed3e899d63c8ff` |
| Retained scaffold `contract.py` SHA-256 | `f92046f7c7b01bc070cb6f4e55b2162cfdcc026312c3e432d67a911193c542a1` |
| Final `greeting.py` SHA-256 | `143334b98dd5dbd465441848f432f59445c447f6f2626ada3b2520f95ec5111e` |
| Seeded preexisting marker SHA-256 | `ceccbcf1a59a35d272c4f65c83d13dcb21ad6253490d263ddcecbaeaee9ca0ba` |

The [aggregate selection](../../orchestration/runtime/2026-10-25-prepare-codebase-pilot-evidence/aggregate-selection.json) included `contract.py` even though implementation did not modify it. The net workflow production set was exactly `contract.py` plus `greeting.py`; the obsolete scaffold was absent both before preparation A and after cleanup, and the seeded marker was unchanged and excluded. Aggregate context never replaced the one-file implementation handoff.

The existing stage-return checker also rejected the old PRE-A report as delivery for PRE-B: its verdict was `in_progress`, with no delivered report for the current token. This executable token result is separate from agent-operated plan/manifest/source freshness decisions.

## Evidence and corrections

Workspace-local [evidence directory](../../orchestration/runtime/2026-10-25-prepare-codebase-pilot-evidence/) contains the original/B baselines, A/B preparation receipts, immutable `pre-a-execution.json` and `pre-b-execution.json`, raw runner logs, current canonical preparation/base-test/PRE artifacts, implementation report, aggregate selection and final source baseline. Final execution uses `test_pilot_behavior.PilotBehaviorTests.test_pre_b_core_contract` from `fixture/tests`, with fixture root on `PYTHONPATH` and `python -B -m unittest -v`.

Three contained bookkeeping corrections were recorded in `pilot-corrections.json`: the initial PRE-A base-manifest filename was moved to canonical `base-spec-manifest.json` without a duplicate or behavioral rerun; an orchestrator budget-expansion cycle string was changed to the required integer; final delivery was recorded under `dispatch_return.last_verdict`, preserving the schema's allowed `status` value. Runtime validation passed after each coordination correction. These were not classified as framework production defects.

The final tester and reviewer were interrupted by account quota after the fresh runner pass. The final report existed, but the tester sidecar remained `writing_report` and the reviewer had not returned a final verdict. The user explicitly requested continuation. Both roles independently verified all 16 current input hashes and the retained log before accepting the same cycle's evidence; no unchanged-input runner repeat was needed. The sidecar reached `done` at `2026-10-25T16:27:32Z`; the existing return checker confirmed delivery. Wall-clock TESTING exceeded its 20-minute SLO during this interruption (about 101 minutes to closeout); this pilot makes no within-SLO or performance claim.

Completion evidence: [canonical test report](../../orchestration/runtime/2026-10-25-prepare-codebase-pilot-evidence/test-report.json), [final execution](../../orchestration/runtime/2026-10-25-prepare-codebase-pilot-evidence/final-execution.json) and [accepted review receipt](../../orchestration/runtime/2026-10-25-prepare-codebase-pilot-evidence/review-result.json). The runtime records all pilot tasks as completed based on these receipts; hashed planning inputs remain unchanged after final execution.

Local configs used: planner `.codex/agents/planner.toml` (`gpt-6.1-sol`, high, workspace-write, never); implementer `.codex/agents/implementer.toml` (`gpt-5.6-terra`, medium, workspace-write, on-request); tester `.codex/agents/tester.toml` (`gpt-6-luna`, max, workspace-write, on-request). The session's actual approval policy was never. Config hashes and original boundary are in `workspace-baseline.json`; each child returned its independent context preflight receipt.

## Limits

This is a controlled, single-workspace Codex agent pilot using Python standard library, not proof of automatic semantic guards, general scaffold feasibility, provider-hook delivery, OMP/Claude parity, concurrent edits, or Linux execution. The marker simulates preexisting user data; no concurrent user mutation was injected. No scoped-runner interface adoption or broader suite is claimed. A/B assertion-red results are readiness observations, not final passes or reused evidence.

Raw fixture/evidence files are Git-ignored and retained locally; this versioned report preserves the observed outcomes, identities and references but does not make a clean checkout independently reproduce the entire live session. No repository commit/push was performed for this follow-up.
