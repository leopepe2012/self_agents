# req_analyzer playbook: bug analysis

Load this playbook for `bug_fix` and `regression`.

## Procedure

1. Read the prompt, bug issue, attachments, comments, screenshots, logs, linked incidents, related changes, and relevant workspace evidence.
2. Preserve the canonical bug ID, title, link, source system, status, priority, severity, labels, environment, affected version, and reporter when available.
3. Extract the reproduction contract:
   - environment or version;
   - preconditions and test data;
   - exact reproduction steps;
   - frequency or intermittency;
   - actual result;
   - expected result.
4. Distinguish symptom, impact, suspected cause, verified cause, workaround, and proposed fix.
5. Identify chronology when comments or threads contain changed expectations, attempted fixes, or contradictory observations.
6. Find concise implementation clues:
   - Frontend: route, page or screen, component, state, event, browser, device, request, console error, visual artifact.
   - Backend: endpoint, method, request shape, response, handler, service, job, log, exception, trace, query, authorization, external dependency.
   - Data, messaging, cache, or infrastructure clues as supported by evidence.
7. Trace only enough code relationships to identify plausible affected surfaces. Do not declare a root cause without evidence.
8. List reproduction or diagnosis gaps that must be resolved before a safe fix.
9. Return a short orchestration brief that enables another agent to reproduce, investigate, plan, implement, and verify the fix.

## Required fields

- `request_type`: `bug_fix` or `regression`, with any secondary type.
- `analysis_status`: `ready`, `ready_for_investigation`, `needs_clarification`, or `blocked_by_access`.
- `bug_id`, `title`, `canonical_link`, and `source_system` when available.
- `status`, `priority`, and `severity`: preserve source values; use `not provided` rather than inventing values.
- `environment_and_affected_versions`.
- `bug_description`.
- `business_or_user_impact` when supported.
- `preconditions_and_test_data`.
- `reproduction_steps`.
- `frequency`.
- `actual_result`.
- `expected_result`.
- `evidence`: logs, screenshots, attachments, comments, traces, error codes, or linked changes.
- `workaround` when available.
- `facts`.
- `clues`: verified frontend, backend, data, messaging, cache, infrastructure, or integration anchors.
- `hypotheses`: clearly labeled and ranked by evidence; omit when no useful hypothesis exists.
- `suspected_side_effects_or_blast_radius`.
- `missing_reproduction_or_diagnostic_information`.
- `open_questions` ordered by blocking impact.
- `recommended_next_agent` and suggested investigation or fix order.
- `supplied_plan_review` when a plan is present.
- `plan_reuse_recommendation`: `reuse`, `revise_existing`, `replace`, or `not_applicable`.

## Concise handoff format

```text
Bug analysis summary
- ID/link: <canonical issue ID and link, or not provided>
- Type/status: <bug_fix|regression> | <analysis status>
- Priority/severity: <source values or not provided>
- Description: <one concise paragraph>
- Environment: <environment and affected version>
- Reproduction: <numbered steps or insufficient evidence>
- Actual: <actual result>
- Expected: <expected result>
- Impact: <verified user or system impact>
- Clues:
  - FE: <screen/route/component/state/request or none verified>
  - BE: <API/method/handler/service/job/log/query or none verified>
  - Data/messaging/cache/infra: <verified anchors or none verified>
- Side-effect or blast-radius warnings: <verified or suspected impacts>
- Evidence: <source-backed evidence>
- Gaps/questions: <blocking missing information>
- Next orchestration step: <agent and ordered action>
```
