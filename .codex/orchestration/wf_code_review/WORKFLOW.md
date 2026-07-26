# Code Review and Remediation Workflow

- **Workflow name:** `wf_code_review`
- **State model:** [`state-model.yaml`](./state-model.yaml)

## Purpose

Use this workflow when reviewing an existing Git change set is the primary objective. It supports review-only completion, issue triage, approved remediation, self-verification, and re-review.

This workflow is also suitable for pre-merge checks, independent post-implementation review, and remediation of findings produced by a previous review cycle.

## Agents

- `req_analyzer`: clarifies the review target when scope, requirements, or source links are incomplete.
- `code_reviewer`: inspects the change set and produces structured findings.
- `explorer`: verifies uncertain impact or side-effect findings when additional codebase evidence is required.
- `planner`: creates a remediation plan only when findings are complex, cross-cutting, or scope-sensitive.
- `implementer`: applies approved remediation and performs self-verification.

## Flow

### Review intake

```text
+-------+
| START |
+---+---+
    |
    v
+---------------+
| REVIEW_INTAKE |
+-------+-------+
        |
        | review_scope_ready
        v
+-------------+
| DIFF_REVIEW |
+-------------+
```

### Evidence verification loop

```text
+-------------+
| DIFF_REVIEW |
+------+------+ 
       |
       | uncertain_findings
       v
+-----------------------+
| EVIDENCE_VERIFICATION |
+-----------+-----------+
            |
            | evidence_ready
            v
+-------------+
| DIFF_REVIEW |
+-------------+
```

### Review outcome routing

```text
+-------------+
| DIFF_REVIEW |
+------+------+ 
       |
  +----+-------------------+
  |                        |
  | review_accepted        | findings_found
  v                        v
+-----------+        +---------------+
| COMPLETED |        | REVIEW_TRIAGE |
+-----+-----+        +---------------+
      |
      v
+-----+
| END |
+-----+
```

### Triage routing

```text
+---------------+
| REVIEW_TRIAGE |
+-------+-------+
        |
   +----+-------------------------+
   |                              |
   | all_findings_deferred        | complex_remediation
   v                              v
+----------+              +----------------------+
| DEFERRED |              | REMEDIATION_PLANNING |
+----+-----+              +----------+-----------+
     |                                |
     |                                | plan_ready
     v                                v
+----+----+                   +----------------------+
|   END   |                   | REMEDIATION_APPROVAL |
+---------+                   +----------------------+
```

```text
+---------------+
| REVIEW_TRIAGE |
+-------+-------+
        |
        | direct_remediation
        v
+----------------------+
| REMEDIATION_APPROVAL |
+----------------------+
```

### Remediation approval

```text
+----------------------+
| REMEDIATION_APPROVAL |
+----------+-----------+
           |
      +----+--------------------+
      |                         |
      | approved                | rejected_or_deferred
      v                         v
+-------------+           +----------+
| REMEDIATION |           | DEFERRED |
+-------------+           +----+-----+
                                |
                                v
                            +---+---+
                            |  END  |
                            +-------+
```

```text
+----------------------+
| REMEDIATION_APPROVAL |
+----------+-----------+
           |
           | changes_requested
           v
+----------------------+
| REMEDIATION_PLANNING |
+----------------------+
```

### Remediation and self-verification

```text
+-------------+<---------------------------+
| REMEDIATION |                            |
+------+------+                            |
       |                                   |
       | remediation_ready                 | verification_failed
       v                                   |
+-------------------+----------------------+
| SELF_VERIFICATION |
+---------+---------+
          |
          | verification_passed
          v
+-----------+
| RE_REVIEW |
+-----------+
```

### Re-review outcome

```text
+-----------+
| RE_REVIEW |
+-----+-----+
      |
 +----+-------------------+
 |                        |
 | review_accepted        | findings_remain
 v                        v
+-----------+       +-------------+
| COMPLETED |       | REMEDIATION |
+-----+-----+       +-------------+
      |
      v
+-----+
| END |
+-----+
```

### Clarification routing

```text
+---------------+
| REVIEW_INTAKE |
+-------+-------+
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
+---------------+        +-----------+
| REVIEW_INTAKE |        | CANCELLED |
+---------------+        +-----+-----+
                               |
                               v
                           +---+---+
                           |  END  |
                           +-------+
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
+---------------+  +-------------+  +-------------+
| REVIEW_INTAKE |  | DIFF_REVIEW |  | REMEDIATION |
+---------------+  +-------------+  +-------------+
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

- Review scope must be explicit: workspace diff, staged diff, commit range, branch comparison, or supplied files.
- Findings must contain evidence, severity, position, impact or side effect, and a fix suggestion when possible.
- Uncertain findings require evidence verification before remediation.
- Remediation requires explicit user approval and a recorded scope.
- Remediated changes must pass self-verification and re-review.

The YAML state model is authoritative for state definitions, metadata expectations, transition events, and guards.
