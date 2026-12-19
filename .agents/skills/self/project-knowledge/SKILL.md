---
name: project-knowledge
description: Use when planning or creating or updating capability knowledge under .agents/domain/ in an enabled project, including approved v2 bootstrap.
---

# Project knowledge

Write for agents first and humans second. Code is the source of truth; use task artifacts to recover rules and reasons, then verify them against code. Keep facts that code alone does not explain, plus a short entry-point map. Use the language of the project's existing docs and aim for 150 lines or fewer.

## Index format

`.agents/domain/index.md` is the only place for capability IDs, doc paths, and source globs. Its presence opts in v1 projects; default v6 delivery and pinned-v5 enrolled pilots resolve pinned policy independently of its existence. Capability docs have no frontmatter or duplicate metadata. Use one table with one row per capability:

| Capability | Doc | Sources |
|---|---|---|
| shop.coupon | .agents/domain/shop/coupon.md | src/coupon/**, tests/coupon/** |

IDs use lowercase letters and digits, with `.`, `_`, or `-` between groups; `unmapped` is reserved. Within a glob, `*` and `?` stay in one segment, `**` spans segments, and a trailing `/` covers everything below. For required or approved capture on first touch without a doc, create `.agents/domain/<domain>/<capability>.md` and add or complete its index row in the same approved change.

## V2 capture policy

For default v6 delivery, a pinned-v5 enrolled pilot or requested read-only preview, follow the [prospective planning contract](../../../orchestration/contracts/PLANNING_CONTRACT.md#knowledge-v2-capture-and-prospective-planning-inactive). The index remains the single registry; its existence is not the v2 policy switch. New durable business or technical behavior is captured in the appropriate existing or new capability. Reuse verified unregistered docs instead of rewriting them just to register a row. Legacy-only enhancement uses task-local evidence; do not launch backfill or inventory work. Leave unsurveyed areas explicit. Only the approved implementer owns persistent mutations; no preview is approval. The seven-section template is unchanged. Default v6 follows the core runtime contract; v1/pilot behavior belongs to the pinned v5 harness.

## Doc template

Use these seven sections, with headings in the project's documentation language:

1. **Purpose**: State what the capability does and where its boundary is.
2. **Business rules and invariants**: Explain the rules callers or maintainers must preserve.
3. **Reasons and decisions**: Record why consequential choices were made, with evidence.
4. **Known pitfalls**: Name non-obvious failure modes or ways to violate an invariant.
5. **Entry points**: Point to the small set of source paths and symbols an agent should inspect first.
6. **Not yet surveyed**: Name the omitted parts. For a new doc, cover only what the task touched and explicitly identify the rest.
7. **Change history**: For each create or update, add a relative Markdown link to the task's planning folder (or a file in it) if the plan is not Git-ignored, including when it is new and uncommitted. If the plan is Git-ignored, record the workflow ID instead. Reference artifacts; do not copy their content.

Optional diagnostics: when explicitly requested, use the [scoped knowledge audit](../../../orchestration/contracts/DISPATCH_CONTRACT.md#scoped-knowledge-audit-and-freshness) for the current paths or capability IDs. Do not scan or backfill unrelated capabilities; freshness is advisory, not proof of truth.
