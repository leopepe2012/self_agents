# req_analyzer playbook: supplied plan review

Load this playbook only when the user, parent, or inspected source supplies an implementation plan, fix plan, remediation plan, rollout plan, or equivalent execution document.

## Procedure

- Preserve the original plan as a source artifact. Do not silently rewrite, replace, or normalize away its decisions.
- Review the supplied plan before recommending that a planner create anything new.
- Compare the plan against verified requirements, acceptance criteria, repository rules, current codebase evidence, dependencies, risks, testing, rollout, rollback, observability, security, documentation, and approval boundaries.
- Classify the plan as `reusable`, `reusable_with_targeted_revisions`, `not_reusable`, or `blocked_by_missing_evidence`.
- When the plan is `reusable`, recommend reusing it and routing it directly to the applicable approval state after required codebase validation. Do not recommend creating a new plan.
- When only bounded gaps exist, identify the exact sections to revise and recommend that `planner` revise the supplied plan rather than recreate it.
- Recommend a replacement plan only when the supplied plan is materially incompatible, unsafe, obsolete, internally contradictory, or missing core implementation decisions. Explain the evidence for that conclusion.
- Return traceable findings with plan section or step references, severity, evidence, and the smallest required revision.

## Required result

Return:
- original plan identity/reference;
- reviewed sections;
- classification;
- reusable scope;
- traceable gaps and risks;
- smallest required revisions;
- plan reuse recommendation: `reuse`, `revise_existing`, or `replace`.

Plan review is evidence analysis only. It is not authorization to implement, approve, or replace the plan.
