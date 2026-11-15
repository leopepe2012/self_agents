# Subagent Dispatch Artifact Guard

## Optional assurance input

`dispatch_assurance.py` accepts a version-1 JSON object with a legacy `dispatch`, objective, typed references, agent configuration, exact mutation paths, inline role payload, allowed events, and optional advisory skills. Unknown top-level fields reject. Active references are frozen; inactive conditional references are only syntax-checked and rendered. Required controls must be supported. After binding, only active `work` references that are explicitly allowed may change.

Use one new direct child of `.agents/orchestration/runtime/` for only `bundle.json`, `prompt.txt`, `binding.json`, optional `submitted-prompt.txt`, `handoff.json`, and `acceptance.json`. It is narrow bookkeeping, never a broad exclusion. Caller-held SHA-256 anchors detect drift; they are not signatures or provider-delivery proof.

For a declared `result-contract/v1` assured dispatch, the orchestrator writes the payload object (not the verbatim text) as `handoff.json` in that directory; the child writes none ([`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md)).

Every orchestrated `implementer` or `tester` dispatch must pin the current four planning artifacts in `runtime.artifacts`: `spec`, `implementation_plan`, `tasks`, and `verification_plan`. Do not infer files from filenames, prose summaries or earlier sessions. Keep existing workflow-specific implementation-plan aliases and historical IDs.

Compose the accompanying natural-language dispatch with
[SUBAGENT_TASK_PROMPT_TEMPLATE.md](./SUBAGENT_TASK_PROMPT_TEMPLATE.md). Its
reference table may name source sections or stable IDs, but this JSON envelope
uses pure workspace-relative file paths, with the stage-return scalars as the
only non-path fields: tester envelopes carry a top-level `cycle_token`
(required) and may carry `handle` (`tracked_task` | `resumed_turn`). The
template does not change the envelope, command, four-artifact intake, or the
validator's `dispatch_authorized: false` result.

## Dispatch envelope

Persist a JSON envelope containing:

```json
{
  "workflow_id": "<current workflow ID>",
  "workflow_name": "wf_feature_development",
  "current_state": "IMPLEMENTATION",
  "agent": "implementer",
  "artifacts": {
    "spec": "<relative path>",
    "implementation_plan": "<relative path>",
    "tasks": "<relative path>",
    "verification_plan": "<relative path>"
  },
  "assignments": {
    "requirement_ids": ["REQ-001"],
    "task_ids": ["TASK-001"]
  }
}
```

For `PRE_IMPLEMENT_TESTING`, use `agent: tester`, `case_ids` rather than `task_ids`, and `artifacts.pre_test_execution_plan`. For `TESTING`, use `artifacts.test_execution_plan`, `artifacts.implementation_or_remediation_report`, `assignments.case_ids`, and `testing_source_state` (`IMPLEMENTATION`, `REMEDIATION`, or `TEST_REMEDIATION`). Both tester states also require the top-level `cycle_token` stage-return identity. All paths are workspace-relative regular UTF-8 files.

## Required preflight

```bash
python .agents/scripts/validate_subagent_dispatch.py \
  --root . \
  --runtime .agents/orchestration/runtime/<instance>.json \
  --dispatch .agents/orchestration/runtime/<envelope>.json
```

A nonzero exit blocks dispatch. Script output includes `valid`, `errors`, and always `dispatch_authorized: false`: a passing linkage check does **not** grant approval, establish the authenticity of an approval, or replace mutation-boundary, PRE, selector, or transition guards. Run independently before *every* dispatch, resume, remediation and redispatch. The child independently opens the exact supplied files and reports a context gap if they are missing, stale or contradictory. Do not silently choose nearby files.

The script checks role/state, current runtime paths, path safety/readability, stable ID text presence, current execution-plan case IDs and required report inputs. It does **not** prove semantic requirement-to-task-to-verification mapping. Continue applying planning-readiness review. For deliberately approved inline-only/no-write handoffs, explicitly review equivalent inline contents and record this exception; never claim the path-based preflight passed.

For a tester dispatch, `python .agents/scripts/tester_stage.py open` builds the envelope above from the current runtime state, runs this preflight through the same `validate()` function, and persists the envelope at `.agents/orchestration/runtime/<workflow_id>-evidence/tester-dispatch-envelope.json`. The standalone command stays the form for implementer and worker dispatches and the fallback when the script cannot run.

## Validation

```bash
python -m unittest discover -s .agents/tests -p test_validate_subagent_dispatch.py -v
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
```
