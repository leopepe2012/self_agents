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

## Flow (ASCII)

```text
PRIMARY REVIEW FLOW

  [START]
     |
     v
+---------------+   review_scope_ready   +-------------+
| REVIEW_INTAKE | ----------------------> | DIFF_REVIEW |
+---------------+                         +-------------+
                                                |    |    |
                                  uncertain_findings |    | review_accepted
                                                v    |    v
                                  +---------------------+ +-----------+
                                  | EVIDENCE_VERIFICATION| | COMPLETED |
                                  +---------------------+ +-----------+
                                                |              |
                                         evidence_ready        v
                                                +--------> [END]
                                                |
                                                v
                                           DIFF_REVIEW

  DIFF_REVIEW --findings_found--> REVIEW_TRIAGE

TRIAGE AND REMEDIATION FLOW

+---------------+
| REVIEW_TRIAGE |
+---------------+
     |                  |                    |
     |                  |                    |
all_findings_deferred   | complex_remediation| direct_remediation
     v                  v                    v
+----------+   +----------------------+   +----------------------+
| DEFERRED |   | REMEDIATION_PLANNING |   | REMEDIATION_APPROVAL |
+----------+   +----------------------+   +----------------------+
     |                  |                         |          |
     v             plan_ready                    |          | approved
   [END]                +------------------------+          v
                        |                         |   +-------------+
                        v                         |   | REMEDIATION |
              REMEDIATION_APPROVAL               |   +-------------+
                        ^                         |          |
                        | changes_requested       | remediation_ready
                        +-------------------------+          v
                                                     +-------------------+
                                                     | SELF_VERIFICATION |
                                                     +-------------------+
                                                        |             |
                                         verification_failed          | verification_passed
                                                        v             v
                                                 +-------------+   +-----------+
                                                 | REMEDIATION |   | RE_REVIEW |
                                                 +-------------+   +-----------+
                                                                       |      |
                                                        findings_remain       | review_accepted
                                                                       v      v
                                                                REMEDIATION  COMPLETED --> [END]

  REMEDIATION_APPROVAL --rejected_or_deferred--> DEFERRED --> [END]

CLARIFICATION PATHS

  REVIEW_INTAKE         --clarification_needed--> CLARIFICATION_REQUIRED
  REMEDIATION_PLANNING  --clarification_needed--> CLARIFICATION_REQUIRED

  CLARIFICATION_REQUIRED --clarification_received (intake)--> REVIEW_INTAKE
  CLARIFICATION_REQUIRED --clarification_received (planning)--> REMEDIATION_PLANNING
  CLARIFICATION_REQUIRED --cancelled--------------------------> CANCELLED --> [END]

BLOCKED / RESUME PATHS

  REVIEW_INTAKE -----------blocked----+
  DIFF_REVIEW -------------blocked----+
  EVIDENCE_VERIFICATION ---blocked----+--> BLOCKED
  REMEDIATION -------------blocked----+

  BLOCKED --resume_intake-------> REVIEW_INTAKE
  BLOCKED --resume_review-------> DIFF_REVIEW
  BLOCKED --resume_remediation--> REMEDIATION
```

## Key Gates

- Review scope must be explicit: workspace diff, staged diff, commit range, branch comparison, or supplied files.
- Findings must contain evidence, severity, position, impact or side effect, and a fix suggestion when possible.
- Uncertain findings require evidence verification before remediation.
- Remediation requires explicit user approval and a recorded scope.
- Remediated changes must pass self-verification and re-review.

The YAML state model is authoritative for state definitions, metadata expectations, transition events, and guards.
