# Local S-default trial — approval scope

Prepare a reversible trial for **new** v6 delivery workflows on this worktree. A clean checkout must not start the trial. This delivery, `s-default-local-trial-20261218d`, is unprofiled and stays so. The local control is a proposal, not activation approval.

Revision basis: the current [requirement brief](../../orchestration/runtime/s-default-local-trial-20261218d-evidence/requirement-brief-1.md) and [exploration report](../../orchestration/runtime/s-default-local-trial-20261218d-evidence/exploration-report-1.md), applying the [user decisions](../../orchestration/runtime/s-default-local-trial-20261218b-evidence/user-decisions-2.json). Historical only: the cancelled predecessor's [brief](../../orchestration/runtime/s-default-local-trial-20261218b-evidence/requirement-brief-1.md), [exploration](../../orchestration/runtime/s-default-local-trial-20261218b-evidence/exploration-report-1.md) and [baseline](../../orchestration/runtime/s-default-local-trial-20261218b-evidence/planner-baseline-before-1.json) `5d3720e7932ad397ed01d192ae854815410411bf`, and [20261218c cancellation](../../orchestration/runtime/s-default-local-trial-20261218c-evidence/t1-cancelled-decision.json). Neither predecessor supplies acceptance evidence.

```json
{
 "planning_trace_version":1,
 "requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"Separate fresh S selection from writer permission. On active v6 feature, bug and quick delivery, with S writer available and Harness off, default enrolls pristine unmarked or exact explicit S requests as knowledge-core/flex-v2 with the existing immutable retry pin. Invalid default combinations refuse before enrollment, never downgrade. Preserve opt_in, Harness and all raw identity boundaries."},
  {"id":"REQ-002","disposition":"change_required","acceptance":"Closed stops fresh implicit and explicit S, allows ordinary clean bootstrap with Harness off and retains the enabled writer for existing S. Initialized ordinary, Harness and S workflows keep their own pins, rights and history. A BLOCKED workflow never changes rollout."},
  {"id":"REQ-003","disposition":"regression_only","acceptance":"After interruption leaves an S retry snapshot but no committed profile, ordinary enrollment on that ID refuses without changing the state or evidence. Another clean ID still boots normally. No deletion, adoption by another ID or lock bypass."},
  {"id":"REQ-004","disposition":"change_required","acceptance":"Provide a strictly local, reversible operator control usable by real OMP child processes on this existing worktree without changing candidate bytes. No control means the shipped writer and fresh S remain off. Keep installed interactive and headless acceptance, exact-revision CI and explicit settled activation separate from local tests and plan approval."}
 ]
}
```

Keep `S_PROFILE_WRITER_ENABLED = False` and `.s-rollout.local` absent in this checkout. No restart, CI, release or activation; no commit until `COMPLETED`. Exclude `.omp/config.yml` and `.agents/plans/2026-12-17-windows-ci-optimize/`. Obtain separate approval for the verification revision (VP-012 test correction and local Python 3.14.7).

## Fresh selection only

Unmarked means absent `execution.project_knowledge` or the exact current `fragment(None)`; explicit means exactly `fragment(None, profile=S_CONTRACT_PROFILE)`. No extra keys, malformed states, retired identities, native or pilot mixing. The table assumes active v6 and Harness off.

| Mode | Writer | Unmarked | Explicit S |
|---|---|---|---|
| `opt_in` (shipped) | off | ordinary | refuse |
| `opt_in` | on | ordinary | S |
| `default` | on | S | S |
| `default` | off | refuse | refuse |
| `closed` | on | ordinary | refuse |

`default` also refuses inactive v6 or Harness enrollment. Preserve existing Harness-only eligibility and incompatible-writer refusal. Distinct workflows may share a checkout; each actual main session binds one workflow. Confirmed takeover neither settles work nor changes rollout. Closing is an operator action, not a failure handler. Writer shutdown is **not** rollback. No migration, automatic trial, retry-config edit, guard change, topology change, session restart, external publication or corrective work on the already remediated RV-001. No open design questions. Exact plan approval is still required before test or production writes. See [implementation](implementation-plan.md), [tasks](tasks.md) and [verification](verification-plan.md).
