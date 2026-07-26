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

## Flow

### Requirement and design

```text
+-------+
| START |
+---+---+
    |
    v
+----------------------+
| REQUIREMENT_ANALYSIS |
+----------+-----------+
           |
           | requirements_ready
           v
+----------------------+
| CODEBASE_EXPLORATION |
+----------+-----------+
           |
      +----+------------------------+
      |                             |
      | design_required             | design_not_required
      v                             v
+-------------+<---------------+  +----------+
|   DESIGN    |                |  | PLANNING |
+------+------+                |  +----------+
       |                       |
       | design_ready          | changes_requested
       v                       |
+---------------+--------------+
| DESIGN_REVIEW |
+-------+-------+
        |
        | approved
        v
+----------+
| PLANNING |
+----------+
```

### Planning and approval

```text
+----------+<---------------------------+
| PLANNING |                            |
+----+-----+                            |
     |                                  |
     | plan_ready                       | changes_requested
     v                                  |
+-------------+-------------------------+
| PLAN_REVIEW |
+------+------+ 
       |
  +----+------------------+
  |                       |
  | approved              | rejected
  v                       v
+----------------+   +-----------+
| IMPLEMENTATION |   | CANCELLED |
+----------------+   +-----+-----+
                           |
                           v
                       +---+---+
                       |  END  |
                       +-------+
```

### Implementation and self-verification

```text
+----------------+<---------------------------+
| IMPLEMENTATION |                            |
+-------+--------+                            |
        |                                     |
        | implementation_ready                | verification_failed
        v                                     |
+-------------------+-------------------------+
| SELF_VERIFICATION |
+---------+---------+
          |
          | verification_passed
          v
+-------------+
| CODE_REVIEW |
+-------------+
```

### Review and remediation

```text
+-------------------+<--------------------------+
| SELF_VERIFICATION |                           |
+-------------------+                           | remediation_ready
                                                |
+-------------+                                 |
| CODE_REVIEW |                                 |
+------+------+                                 |
       |                                        |
  +----+--------------------+                   |
  |                         |                   |
  | review_accepted         | findings_found    |
  v                         v                   |
+-----------+         +-------------+           |
| COMPLETED |         | REMEDIATION |-----------+
+-----+-----+         +-------------+
      |
      v
+-----+
| END |
+-----+
```

### Clarification routing

```text
+----------------------+
| REQUIREMENT_ANALYSIS |
+----------+-----------+
           |
           | clarification_needed
           v
+------------------------+
| CLARIFICATION_REQUIRED |
+-----------+------------+
            |
       +----+-------------------+
       |                        |
       | clarification_received | cancelled
       v                        v
+----------------------+  +-----------+
| RESUME STATE ROUTING |  | CANCELLED |
+----+------------+----+  +-----+-----+
     |            |             |
     v            v             v
+----------------------+  +----------+  +-----+
| REQUIREMENT_ANALYSIS |  | PLANNING |  | END |
+----------------------+  +----------+  +-----+
```

### Blocked-state recovery

```text
+------------------+
| ANY ACTIVE STATE |
+--------+---------+
         |
         | blocked
         v
+---------+
| BLOCKED |
+----+----+
     |
     v
+----------------------+
| RESUME STATE ROUTING |
+--+---------+--------+-+
   |         |        |
   v         v        v
+----------------------+  +----------+  +----------------+
| REQUIREMENT_ANALYSIS |  | PLANNING |  | IMPLEMENTATION |
+----------------------+  +----------+  +----------------+
```

### Blocked-state cancellation

```text
+---------+
| BLOCKED |
+----+----+
     |
     | cancelled
     v
+-----------+
| CANCELLED |
+-----+-----+
      |
      v
+-----+
| END |
+-----+
```

## Key Gates

- Requirements must be normalized before exploration.
- Design must be approved when the feature affects UI/UX or design-system behavior.
- The implementation plan must receive explicit user approval.
- Implementation must pass the implementer's diff and compile/build verification.
- Blocking code-review findings must be remediated and re-reviewed.

The YAML state model is authoritative for state definitions, metadata expectations, transition events, and guards.
