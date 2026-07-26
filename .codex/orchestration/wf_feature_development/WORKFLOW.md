# Feature Development Workflow

- **Workflow name:** `wf_feature_development`
- **State model:** [`state-model.yaml`](./state-model.yaml)

## Purpose

Use this workflow to deliver a new feature, feature enhancement, or approved behavior-changing technical capability from clarified requirements through implementation and review.

The workflow supports an optional design phase. The orchestrator skips design only when the requirement does not affect user experience, interaction behavior, visual structure, or design-system contracts.

## Agents

- `req_analyzer`: normalizes the feature requirements and identifies missing information.
- `explorer`: maps the relevant codebase, project constraints, and implementation surfaces.
- `designer`: produces or updates design artifacts when design is required.
- `planner`: creates an implementation-ready plan and requests user approval.
- `implementer`: performs approved changes and self-verification.
- `code_reviewer`: reviews the resulting Git change set and returns actionable findings.

## Flow (ASCII)

```text
PRIMARY FLOW

  [START]
     |
     v
+----------------------+     requirements_ready     +----------------------+
| REQUIREMENT_ANALYSIS | --------------------------> | CODEBASE_EXPLORATION |
+----------------------+                             +----------------------+
                                                           |             |
                                              design_required             | design_not_required
                                                           v             v
                                                    +------------+   +----------+
                                                    |   DESIGN   |   | PLANNING |
                                                    +------------+   +----------+
                                                          |              ^
                                                design_ready              |
                                                          v              |
                                                  +---------------+       |
                                                  | DESIGN_REVIEW | ------+
                                                  +---------------+ approved
                                                     |
                                         changes_requested
                                                     v
                                                  +--------+
                                                  | DESIGN |
                                                  +--------+

+----------+   plan_ready   +-------------+   approved   +----------------+
| PLANNING | -------------> | PLAN_REVIEW | -----------> | IMPLEMENTATION |
+----------+                +-------------+              +----------------+
     ^                            |                              |
     |                    changes_requested              implementation_ready
     +----------------------------+                              v
                                                       +-------------------+
                                                       | SELF_VERIFICATION |
                                                       +-------------------+
                                                          |             |
                                           verification_failed          | verification_passed
                                                          v             v
                                                 +----------------+  +-------------+
                                                 | IMPLEMENTATION |  | CODE_REVIEW |
                                                 +----------------+  +-------------+
                                                                        |       |
                                                           findings_found       | review_accepted
                                                                        v       v
                                                                +-------------+ +-----------+
                                                                | REMEDIATION | | COMPLETED |
                                                                +-------------+ +-----------+
                                                                       |              |
                                                           remediation_ready          v
                                                                       +------> [END]
                                                                       |
                                                                       v
                                                              SELF_VERIFICATION

CLARIFICATION PATHS

  REQUIREMENT_ANALYSIS --clarification_needed--> CLARIFICATION_REQUIRED
  PLANNING             --clarification_needed--> CLARIFICATION_REQUIRED

  CLARIFICATION_REQUIRED --clarification_received (analysis)--> REQUIREMENT_ANALYSIS
  CLARIFICATION_REQUIRED --clarification_received (planning)--> PLANNING
  CLARIFICATION_REQUIRED --cancelled---------------------------> CANCELLED --> [END]

BLOCKED / RESUME PATHS

  REQUIREMENT_ANALYSIS ----blocked----+
  CODEBASE_EXPLORATION ----blocked----+
  DESIGN ------------------blocked----+--> BLOCKED
  PLANNING ----------------blocked----+
  IMPLEMENTATION ----------blocked----+

  BLOCKED --resume_analysis--------> REQUIREMENT_ANALYSIS
  BLOCKED --resume_planning--------> PLANNING
  BLOCKED --resume_implementation--> IMPLEMENTATION

REJECTION PATH

  PLAN_REVIEW --rejected--> CANCELLED --> [END]
```

## Key Gates

- Requirements must be normalized before exploration.
- Design must be approved when the feature affects UI/UX or design-system behavior.
- The implementation plan must receive explicit user approval.
- Implementation must pass the implementer's diff and compile/build verification.
- Blocking code-review findings must be remediated and re-reviewed.

The YAML state model is authoritative for state definitions, metadata expectations, transition events, and guards.
