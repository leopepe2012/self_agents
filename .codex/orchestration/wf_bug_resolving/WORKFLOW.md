# Bug Resolution Workflow

- **Workflow name:** `wf_bug_resolving`
- **State model:** [`state-model.yaml`](./state-model.yaml)

## Purpose

Use this workflow when existing behavior differs from an expected contract, including defects, regressions, and incident-driven fixes.

The workflow separates verified bug facts from technical clues and root-cause hypotheses. It does not allow planning or implementation to proceed on an unsupported root-cause guess.

## Agents

- `req_analyzer`: extracts bug facts, reproduction steps, actual/expected behavior, priority, impact, and clues.
- `explorer`: traces affected code paths, dependencies, and possible blast radius.
- `planner`: creates a scoped fix plan after evidence is sufficient.
- `implementer`: applies the approved fix and performs self-verification.
- `code_reviewer`: reviews the fix for regressions, side effects, and unresolved findings.

## Flow (ASCII)

```text
PRIMARY FLOW

  [START]
     |
     v
+--------------+   bug_brief_ready   +--------------------+
| BUG_ANALYSIS | -------------------> | IMPACT_EXPLORATION |
+--------------+                      +--------------------+
                                             |
                                      impact_mapped
                                             v
                                   +-----------------------+
                                   | ROOT_CAUSE_ASSESSMENT |
                                   +-----------------------+
                                      |                 |
                          more_evidence_needed          | evidence_sufficient
                                      v                 v
                           +--------------------+   +--------------+
                           | IMPACT_EXPLORATION |   | FIX_PLANNING |
                           +--------------------+   +--------------+
                                                        |
                                                  plan_ready
                                                        v
                                                 +-------------+
                                                 | PLAN_REVIEW |
                                                 +-------------+
                                                    |       |
                                    changes_requested       | approved
                                                    v       v
                                             +--------------+ +----------------+
                                             | FIX_PLANNING | | IMPLEMENTATION |
                                             +--------------+ +----------------+
                                                                  |
                                                            fix_ready
                                                                  v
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

  BUG_ANALYSIS          --clarification_needed--> CLARIFICATION_REQUIRED
  FIX_PLANNING          --clarification_needed--> CLARIFICATION_REQUIRED
  ROOT_CAUSE_ASSESSMENT --user_evidence_needed--> CLARIFICATION_REQUIRED

  CLARIFICATION_REQUIRED --clarification_received (analysis)--> BUG_ANALYSIS
  CLARIFICATION_REQUIRED --clarification_received (planning)--> FIX_PLANNING
  CLARIFICATION_REQUIRED --cancelled---------------------------> CANCELLED --> [END]

BLOCKED / RESUME PATHS

  BUG_ANALYSIS ----------blocked----+
  IMPACT_EXPLORATION ----blocked----+
  ROOT_CAUSE_ASSESSMENT -blocked----+--> BLOCKED
  FIX_PLANNING ----------blocked----+
  IMPLEMENTATION --------blocked----+

  BLOCKED --resume_analysis--------> BUG_ANALYSIS
  BLOCKED --resume_exploration-----> IMPACT_EXPLORATION
  BLOCKED --resume_implementation--> IMPLEMENTATION

REJECTION PATH

  PLAN_REVIEW --rejected--> CANCELLED --> [END]
```

## Key Gates

- The bug brief must distinguish facts, clues, hypotheses, and missing evidence.
- Root-cause assessment must have evidence tied to an execution path, contract, state transition, data condition, or configuration condition.
- The fix plan and scope require explicit user approval.
- The fix must pass diff and compile/build verification.
- Blocking review findings must be remediated and re-reviewed.

The YAML state model is authoritative for state definitions, metadata expectations, transition events, and guards.
