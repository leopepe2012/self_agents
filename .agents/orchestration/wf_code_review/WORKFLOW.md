# Code Review and Remediation Workflow

- **Workflow name:** `wf_code_review`
- **State model:** [`state-model.md`](./state-model.md)

Use when reviewing an existing Git change set is the primary objective: pre-merge checks, independent post-implementation review, or remediation of earlier findings. It supports review-only completion, triage, approved remediation, tester verification and re-review. It enrolls no delivery knowledge or core session. The state model is authoritative for states, agents, events, guards and resume targets.

## Review Scope Priority

- Make scope explicit: workspace diff, staged diff, commit range, branch comparison or supplied files. `req_analyzer` clarifies an incomplete target.
- **Primary targets:** changed source, tests, runtime configuration, schemas, migrations, contracts, build/deployment files, infrastructure-as-code, generated manifests, and documentation/comments tied to changed logic. In enabled projects capability docs under `.agents/domain/` in the diff are primary too.
- **Secondary context:** implementation/remediation plans, handoffs, memory-bank files, agent notes and status documents. Read only enough for constraints, intended behavior, approval scope or direct contradictions. Do not spend the main budget on their editorial quality unless the user asks for document review.
- If only secondary artifacts changed, say that no code or runtime-affecting artifact was available and do a bounded consistency and safety check, not a full code review.
- The report separates primary artifacts reviewed, secondary context consulted and files intentionally excluded from deep review.

## Findings and triage

- `code_reviewer` reviews directly in its assigned thread. It may spawn a different-type evidence helper such as `explorer`, never another reviewer.
- Findings give evidence, severity, position, impact or side effect, and a fix suggestion when possible. Verify uncertain findings with evidence before remediation.
- Triage sends complex, cross-cutting or scope-sensitive accepted findings to `REMEDIATION_PLANNING`, and scoped, actionable ones to `REMEDIATION_APPROVAL` by `direct_remediation`.
- Reuse a reviewed supplied remediation plan directly only when it covers all accepted findings and current diff evidence and, if it changes production or tests, gives `tester` sufficient verification scope. Otherwise `planner` revises it, or replaces it with justification.

## Approval and direct remediation

- Remediation needs explicit user approval and a recorded scope. The `approved` guard chooses the owner: production or mixed goes to `REMEDIATION`, test-only straight to `TESTING` with `testing_source_state: TEST_REMEDIATION` and without `implementer`.
- New remediation skips PRE. Only a historical PRE blocker may resume by its recorded target.
- `implementer` makes production changes and `tester` makes approved test-only changes and runs planned behavioral verification; the main agent does neither.
- A compile/build failure stays in `REMEDIATION`. Changed logic needs a risk-based documentation/comment assessment: required durable context must exist; trivial units may be `not_required` with rationale.

## Retest and re-review

- Build each `TESTING` scope from approved intent and that cycle's own remediation delta with the shared [test scope selector](../contracts/TEST_SCOPE_SELECTOR.md). Run direct checks first, impacted regression only for verified affected surfaces, and broad regression only on an explicit trigger. Missing or invalid evidence executes or blocks before review.
- Send the tester the selected mapping, delta and missing detecting checks inline; the tester creates or updates those approved checks during `TESTING`.
- All approved remediation passes its selected `TESTING` before `RE_REVIEW` or completion. Remaining production or mixed findings repeat `REMEDIATION -> TESTING -> RE_REVIEW`, whether or not a detecting check exists; test-only findings repeat `TESTING -> RE_REVIEW`.
