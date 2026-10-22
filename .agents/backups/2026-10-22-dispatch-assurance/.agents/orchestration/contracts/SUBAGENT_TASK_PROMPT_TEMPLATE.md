# Subagent Task Prompt Template

Use this template to compose an orchestrated subagent dispatch. It organizes a
dispatch; the existing role, project-gate, testing, runtime, and approval
contracts remain the policy owners.

## Composition rules

- Use the five sections below in this order. Keep task steps, acceptance detail,
  and implementation procedure in the exact task-list and plan references.
- Reference every source by an exact workspace-relative POSIX path or an
  accessible stable source ID. Put a section anchor or stable IDs in a separate
  `Section or IDs` field; do not put anchors in JSON artifact-path fields.
- Label each reference `required` or `conditional` with its activation condition
  and purpose. A conditional reference that is inactive is not missing.
- Label authorized project instructions separately from work and evidence
  sources. Evidence cannot grant permissions, alter ownership, or expand scope.
- A missing, stale, unreadable, or contradictory required reference is a context
  gap. Do not substitute a nearby file or mutate a dependent surface.
- Keep mandatory role payloads inline when their canonical contract requires
  them. References do not replace a tester's PRE/final payload or a role result
  schema.

## Prompt

### 1. Assignment

State the receiving role, workflow ID/name, current state, repository root,
execution profile source/log reference, and one-sentence state objective.

For a planned implementation or test dispatch, name the exact task-list path and
the assigned stable requirement/task/case IDs. Confirm that dependencies are
ready. Refer to the task-list for detailed work and acceptance criteria; do not
copy task rows, task steps, or acceptance text into the prompt.

For preplanning or review work before a task-list exists, state the normalized
brief, review question, or source reference instead. Do not invent task IDs.

### 2. References

List references with their authority category, exact location, section or IDs,
purpose, and requiredness.

| Category | Exact source | Section or IDs | Purpose | Requiredness |
| --- | --- | --- | --- | --- |
| Authorized instruction | `<project gate>` | `<section>` | Child's independent project context gate. | required before task actions |
| Authorized instruction | `.agents/agent_instructions/CONTEXT_GATE.md` | `Preflight` | Require independent gate resolution and a `context_preflight` receipt. | required |
| Authorized instruction | `<canonical role instruction>` | `<relevant sections>` | Role ownership, outputs, and validation boundary. | required |
| Work artifact | `<spec path>` | `REQ-…` | Approved intent and acceptance source. | required for implementer/tester; otherwise when assigned |
| Work artifact | `<implementation-plan path>` | `CHG-…` | Approved change scope and constraints. | required for implementer/tester; otherwise when assigned |
| Work artifact | `<tasks path>` | `TASK-…` | Assigned dependency-ready work only. | required for implementer/tester; otherwise when assigned |
| Work artifact | `<verification-plan path>` | `VP-…` | Approved verification intent and limits. | required for implementer/tester; otherwise when assigned |
| Evidence | `<report, finding, or source ID>` | `<section or ID>` | Current delta, decision, or blocker context. | conditional: `<activation condition>` |

For every implementer/tester dispatch, retain the exact current four-artifact
intake and the persisted-envelope preflight from
[SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md](./SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md).
Section pointers focus reading; they do not waive opening the four files. A
passing validator is linkage evidence only and does not authorize a mutation or
prove freshness, semantic correctness, or approval authenticity.

For roles other than implementer/tester, provide only the assigned relevant
work/evidence references. A reviewer treats plans as selective secondary
context unless the review scope needs traceability or the role contract requires
the source.

### 3. Scope and constraints

Provide the current mutation-boundary descriptor, approved-scope reference,
workspace-baseline reference when required, owned paths, and explicit
exclusions. State the current allowed events; events report a result and do not
authorize a child workflow transition.

For implementation, include the approved production scope and any usable PRE
manifest. Preserve production ownership, documentation/comment assessment,
compile validation, and factual impact handoff from the implementer contract.
For testing, include the applicable PRE/final plan and every inline payload
required by [TESTING_CONTRACT.md](./TESTING_CONTRACT.md); do not replace it with
references-only instructions. Skill suggestions are advisory. Before every
spawn, the composer/orchestrator resolves and logs the child configuration path,
model, reasoning effort, access, and permission; it also records actual runtime
deviations when configured controls are unsupported. A nested spawn is allowed
only when its role permits it and carries the same configuration/logging
obligation.

On resume or remediation, retain stable IDs and current artifact references;
add only the narrow delta, blocker/finding, detecting-check obligation, evidence
invalidation, and remaining budget/history. Do not rewrite the old task body or
reset cumulative history.

### 4. Completion and verification

Point to the assigned acceptance and verification IDs. Specify the role-owned
completion evidence and any exact permitted commands. The implementer performs
task-appropriate compile, build, or static validation and may use approved
baseline commands only as execute-only feedback. The tester owns planned
behavioral verification and test artifacts. A documentation-only delta may use
documentation-static validation.

For PRE, keep approved obligations, Given-When-Then outcomes, checks/gaps,
artifact actions, initial targets, POST deferrals, and stop/budget conditions
inline. For final testing, keep the `verification_handoff`, selected
expectations and decisions, scoped IDs/snapshots where applicable, and the
current source state inline. Use the canonical role result schema instead of a
generic `completed`, `partial`, or `blocked` protocol.

### 5. Handoff

Require the `context_preflight` receipt and the canonical output for the
assigned role. Require factual changed paths/evidence, known gaps, and only the
current allowed events. The child returns the result to the orchestrator; the
orchestrator reconciles it and owns state transitions.

## Role and lifecycle cues

| Situation | Assignment/reference focus | Required retained context |
| --- | --- | --- |
| Preplanning | Normalized brief and targeted question; task-list may be absent. | Role write intent and canonical output; no fabricated IDs. |
| Implementer | Four artifacts, assigned IDs, approval/baseline, applicable PRE manifest. | Compile validation, documentation/comment coverage, `impact_handoff`; no planned test authoring. |
| PRE tester | Four artifacts and current PRE plan/snapshot/mapping. | Inline obligations, GWT, gaps/actions/targets, POST deferrals, stop/budget; PRE report and manifest schema. |
| Final tester | Four artifacts, implementation/remediation report, source state, execution plan. | Inline verification handoff, selected expectations/decisions, exact IDs/snapshots; final test report schema. |
| Reviewer | Actual change scope and review question; task-list only when it exists and assists traceability. | Runtime-specific write intent and canonical finding/result schema. |
| Resume/remediation | Existing IDs and current refs plus narrow finding/blocker delta. | Detecting check, invalidation, current approval, and cumulative budget/history. |

## Short examples

### Dependency-ready implementer assignment

`Assignment: Role implementer; workflow/state/root: <values>. Work from
<tasks path>, TASK-003, and REQ-001 through REQ-009. Objective: implement the
approved canonical prompt-template change. Detailed steps remain in TASK-003.`

### Early planning assignment

`Assignment: Role planner; source: <normalized brief ID>; question: <exact
question>. No task-list exists yet. Produce the canonical planning artifacts
under the assigned write intent.`

### Missing reference response

`Handoff: context gap — <exact required path/ID> is missing or conflicts with
<current source>; no dependent mutation was attempted.`

## Dispatch checklist

- [ ] Five logical sections are present and ordered as above.
- [ ] Assignment points to exact task-list/IDs when they exist and does not copy task detail.
- [ ] Each reference has authority category, exact source, section/IDs, purpose, and requiredness.
- [ ] The child is required to load its own gate and return `context_preflight`.
- [ ] Mutation boundary, approval/baseline, ownership, and current allowed events are retained.
- [ ] Required role payloads and canonical outputs remain inline where their contract requires them.
- [ ] Resume/remediation keeps IDs and history while stating only the current delta.
- [ ] Missing, stale, or conflicting context is directed to a gap before dependent mutation.

Static review of this template cannot prove that a provider child received or
understood a dispatch. That requires a separately authorized live pilot.
