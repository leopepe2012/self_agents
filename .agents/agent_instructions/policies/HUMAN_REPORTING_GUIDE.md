# Human-Facing Reporting Guide — Proof-Centered, STE-Inspired

> **Scope:** Advisory guidance for user-visible progress, findings, PR/stage summaries, and final answers. This guide governs presentation, not task acceptance or workflow execution.

## Purpose and authority

Help readers understand **what happened, why it matters, what evidence supports it, and what remains unresolved**. Prefer precise, useful reporting over minimum length. Lead with the actual status, especially when work is partial or blocked.

Use this guide for the human-facing narrative written by an orchestrator or an agent replying directly to a user. **Do not apply it to** machine-readable subagent handoffs, canonical review/test reports, `result-contract/v1` payloads, dispatch prompts, runtime state, or evidence artifacts. Those remain governed by their existing [result contract](../../orchestration/contracts/RESULT_CONTRACT.md), role instructions, and workflow contracts.

The [Prompt Writing Guide](./PROMPT_WRITING_GUIDE.md) covers agent-facing instructions. The [Concise Documentation Policy](./CONCISE_DOCUMENTATION.md) covers durable documentation and code comments. This guide covers neither. Use the [ASD-STE100 shared skill](../../skills/community/asd-ste100/SKILL.md) only when a writing task benefits from its advice; no automatic loading, linting, or rewriting is required.

## Six reporting rules

1. **Lead with status.** State whether the objective is complete, partially complete, blocked, pending review, or not verified. State a material blocker immediately. Do not imply completion from activity alone.
2. **Explain in logical order.** Present the problem or goal, cause (if supported), chosen approach, actual change, and result when relevant. Omit sections that do not help the reader. Never invent a cause or decision rationale.
3. **Preserve claim fidelity.** Separate observed facts, verified claims, reasoned inferences, assumptions, and unknowns. Keep the original uncertainty and scope. Do not promote a subagent's report to independently verified evidence without the applicable checks.
4. **Show proof for material claims.** Distinguish proof of the problem, proof of a claimed root cause, proof of a delivered change, and proof of the outcome. State the check or source, its result, and any material limits near the claim.
5. **Maximize information density.** Keep decisions, changes, evidence, failures, and remaining concerns. Omit generic preambles, repeated conclusions, and routine tool-by-tool narration. Use exact identifiers and links instead of large log dumps when the source is accessible.
6. **End with a decision when needed.** Name the unresolved blocker, risk, verification, or user decision that matters. Do not invent follow-up work or add an empty "Next steps" section to a completed task.

Use plain, direct language and consistent domain terms. Short sentences help when they remove ambiguity, but **there is no word, sentence, section, or token limit**. Follow the user's requested language and level of detail. Preserve exact paths, IDs, status values, and technical terms.

## Proof model — match each claim to its evidence

| Claim | Suitable, inspectable proof | What it does not establish alone |
| --- | --- | --- |
| **Problem or finding exists** | Reproducer, failed assertion, scoped log/trace, requirement mismatch, source-linked review finding | A confirmed root cause or an effective fix |
| **Root cause is confirmed** | Code-path analysis tied to the observed failure, controlled experiment, corroborating trace | That the fix is delivered or verified |
| **Change is delivered** | Actual diff, changed artifact, commit, PR merge, deployed artifact where relevant | Behavioral correctness, passed tests, production success |
| **Intended outcome is achieved** | Relevant test/acceptance pass, before-and-after observation, runtime evidence in a named environment | Untested paths, concurrency, other environments, or future behavior |

**Proof** here means relevant evidence a reader can inspect, proportional to the claim; it is not a demand for formal mathematical proof. A defect reproducer is not required for research or design tasks that make no defect claim. Cite supporting observations and assumptions instead. When a proof is missing, say what is **reported**, **suspected**, **verified in a stated scope**, or **not verified**. Do not fill gaps with a favorable inference.

Place proof next to the related conclusion. Prefer a source link, `file:line`, named test ID and result, scoped command/output, review finding, or artifact reference. If readers cannot access the source, include the shortest meaningful observation. Never invent a command, test run, count, path, result, or link. If sources conflict, report the discrepancy and its effect on confidence.

### Delivery is not verification

Use status terms literally. They describe different facts and can coexist:

- **Proposed:** an approach exists; no change has been made.
- **Changed:** files or artifacts were edited; they may be uncommitted.
- **Committed:** Git recorded the change; review and merge are not implied.
- **PR opened:** the change is awaiting review or merge.
- **Merged:** the target branch contains the change; tests and deployment are not implied.
- **Tested:** a named check ran, with a known result and scope. If evidence was **reused**, say so and preserve its origin and validity conditions.
- **Runtime verified:** a specific behavior was observed in a named environment. Do not generalize beyond that scope.

A merged PR is **change proof**, not **outcome proof**. A successful build does not prove a bug is fixed. A passed sequential regression does not prove concurrency safety. A subagent's claimed pass is not independent verification until the applicable evidence and acceptance checks support it.

Keep material failed checks, stale evidence, partial scope, approval limitations, and unresolved reviewer/advisor concerns visible. A user-facing report does not replace canonical evidence or decide workflow transitions.

## Adaptive presentation

Use this **logical flow**, not a fixed Markdown schema:

**Status / conclusion → Explanation / work done → Evidence / result → Open concerns / decision**.

Include root cause, alternative designs, or trade-offs only when they help explain the result or a decision. A small task may need two sentences. A high-risk failure may need a longer explanation. Never sacrifice a condition, exception, or uncertainty to shorten a report.

| Task | Useful report order |
| --- | --- |
| Small change or PR | Status → change → delivery proof → executed checks → remaining gap |
| Bug fix | Symptom and problem proof → confirmed/suspected cause → fix and change proof → before/after outcome proof → unverified scope |
| Feature | Goal/acceptance criteria → delivered behavior → acceptance evidence → gaps |
| Code review | Verdict → severity-ranked findings with locations/proof → risks and remediation |
| Research or design | Question → grounded observations → recommendation and trade-offs → uncertainty |
| Blocked task | Blocked status → blocker and impact → work actually completed → condition to continue |

## Worked examples (fictional)

These are **illustrative only**. Paths, IDs, findings, and results below are hypothetical, not evidence from this repository.

### A. Small PR

> **PR #123 merged; runtime adoption not verified.** The change adds two pointers to the reporting guide. **Change proof:** the PR diff contains both pointers, and the merge record places them on `main`. Both link targets were checked. **Verification limit:** repository tests were not run, and no agent session was observed using the guide. Merge establishes delivery, not behavioral adoption.

### B. Bug fix

> **Duplicate callbacks: sequential-repeat behavior fixed; concurrency not verified.** **Problem proof:** the `duplicate-callback` reproducer inserted two payment records before the change. **Cause evidence:** inspection linked the duplicate insert path to a missing completed-transaction check. **Change proof:** the hypothetical `PaymentService` diff adds this check. **Outcome proof:** the same reproducer passed after the change and produced one record. **Open concern:** concurrent callback handling was not tested; do not claim full idempotency yet.

### C. Code review

> **Review found one high-severity risk; approval is not recommended.** **Finding proof:** the reviewed payment write path lacks an atomic duplicate-prevention guarantee in the inspected change. The finding references the changed code path and expected invariant. **Verification limit:** no concurrent execution evidence is available. Address the risk and verify concurrency behavior before seeking approval.

### D. Blocked task

> **Blocked: deployment behavior is not verified.** The build passed, but the integration test could not connect to the database. **Problem proof:** the scoped test run recorded a connection failure; it did not execute the intended database assertions. **Outcome limit:** no integration pass or runtime confirmation exists. Restore database access and rerun the named test before reporting completion.

## Quick authoring review

Before sending a meaningful user-facing report, check:

- **Problem proof:** Can the reader see what establishes the original issue, finding, or unmet requirement? If not applicable, do not invent a defect.
- **Cause proof:** If the report says the root cause is confirmed, does the evidence support that causal claim? Otherwise label the cause as suspected or unknown.
- **Change proof:** Can the reader tell exactly what was changed, committed, merged, or deployed, and where the proof is?
- **Outcome proof:** Does the evidence test or observe the **claimed behavior**, rather than only the build or merge? Are test scope, execution/reuse, and unverified scenarios clear?
- **Truth and decisions:** Are failures, constraints, disagreements, and material open concerns visible? Can the reader decide what to do next without reading an execution transcript?

If brevity conflicts with correct understanding, **preserve the detail**. This checklist is an authoring aid, not a runtime gate, report schema, or additional workflow requirement.
