# Implementation plan

Update the canonical planner contract to require four Markdown artifacts for full, quick, and supplied-plan revision paths. Update orchestrator persistence, dispatch, supplied-plan reuse, and completion instructions. Align affected workflow descriptions and thin runtime summaries. Preserve existing ownership, approval, evidence freshness, and testing contracts.

Scope: instruction Markdown only; no runtime schema, transition, model, or permission changes expected. Existing valid supplied-plan content must be preserved when split across files.

Verification is defined separately in [verification-plan.md](verification-plan.md).

For R5, add the operating contract to canonical orchestration and planner guidance, then align thin runtime summaries. Link tasks to stable requirement IDs and verification cases. Keep runtime guards and approval evidence authoritative; orchestrator owns task status/evidence updates, while solution changes remain planner-owned.
