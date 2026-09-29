# req_analyzer playbook: feature analysis

Load this playbook for `new_feature` and `feature_enhancement`.

## Procedure

1. Read the prompt, requirement document, SRS, product brief, story, acceptance criteria, linked issue, discussion, and relevant workspace artifacts.
2. Identify the business or user objective and the current behavior or baseline when available.
3. Determine actors and trigger conditions.
4. Extract and normalize inputs:
   - source, format, required or optional fields, validation, defaults, permissions, preconditions, and volume constraints.
5. Extract and normalize outputs:
   - UI state, response payload, persisted data, event, notification, side effect, status, error behavior, and observability expectations.
6. Identify the primary flow, alternate flows, failure flows, and important edge cases stated or strongly implied by the source.
7. Identify functional requirements, non-functional constraints, compatibility requirements, security or authorization rules, data rules, rollout constraints, and integrations.
8. Produce concise acceptance criteria that are traceable to the source. Do not invent product decisions to fill gaps.
9. Use the workspace only to locate likely affected surfaces and current behavior; do not let current code override an explicit approved requirement.
10. Return clarification gaps that materially block design, planning, or implementation.

## Required fields

- `request_type` and any secondary types.
- `analysis_status`: `ready`, `ready_with_assumptions`, `needs_clarification`, or `blocked_by_access`.
- `source_references`: document names, issue IDs or links, sections, pages, thread messages, and prompt evidence.
- `objective`.
- `current_behavior_or_baseline` when known.
- `actors_and_triggers`.
- `scope_in` and `scope_out`.
- `normalized_inputs`.
- `normalized_outputs_and_state_changes`.
- `primary_flow`.
- `alternate_and_failure_flows`.
- `business_rules_and_constraints`.
- `non_functional_requirements`.
- `dependencies_and_integrations`.
- `acceptance_criteria` with source or `analyst-derived` labels.
- `codebase_clues` grouped by frontend, backend, data, messaging, cache, infrastructure, or other detected areas.
- `assumptions`.
- `open_questions` ordered by blocking impact.
- `recommended_next_agent` with a brief reason.
- `supplied_plan_review` when a plan is present.
- `plan_reuse_recommendation`: `reuse`, `revise_existing`, `replace`, or `not_applicable`.
