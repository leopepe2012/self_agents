---
name: project-knowledge
description: Use when creating or updating an indexed capability doc under docs/domain/ in an enabled project.
---

# Project knowledge

Write for agents first and humans second. Code is the source of truth; use task artifacts to recover rules and reasons, then verify them against code. Keep facts that code alone does not explain, plus a short entry-point map. Use the language of the project's existing docs and aim for 150 lines or fewer.

## Index format

`docs/domain/index.md` opts the project in and is the only place for capability IDs, doc paths, and source globs. Capability docs have no frontmatter or duplicate metadata. Use one table with one row per capability:

| Capability | Doc | Sources |
|---|---|---|
| shop.coupon | docs/domain/shop/coupon.md | src/coupon/**, tests/coupon/** |

IDs use lowercase letters and digits, with `.`, `_`, or `-` between groups; `unmapped` is reserved. Within a glob, `*` and `?` stay in one segment, `**` spans segments, and a trailing `/` covers everything below. On first touch without a doc, create `docs/domain/<domain>/<capability>.md` and add or complete its index row in the same approved change.

## V2 capture policy (inactive until release acceptance)

For an explicitly requested v2 preview, follow the [prospective planning contract](../../../orchestration/contracts/PLANNING_CONTRACT.md#knowledge-v2-capture-and-prospective-planning-inactive). The index remains the single registry; its existence is no longer the proposed v2 policy switch. New durable business or technical behavior is captured in the appropriate existing or new capability. Reuse verified unregistered docs instead of rewriting them just to register a row. Legacy-only enhancement uses task-local evidence; do not launch backfill or inventory work. Leave unsurveyed areas explicit. Only the approved implementer owns persistent mutations; no preview is approval. Active v1 behavior and the seven-section template are unchanged.

## Doc template

Use these seven sections, with headings in the project's documentation language:

1. **Purpose**: State what the capability does and where its boundary is.
2. **Business rules and invariants**: Explain the rules callers or maintainers must preserve.
3. **Reasons and decisions**: Record why consequential choices were made, with evidence.
4. **Known pitfalls**: Name non-obvious failure modes or ways to violate an invariant.
5. **Entry points**: Point to the small set of source paths and symbols an agent should inspect first.
6. **Not yet surveyed**: Name the omitted parts. For a new doc, cover only what the task touched and explicitly identify the rest.
7. **Change history**: For each create or update, add a relative Markdown link to the task's planning folder (or a file in it) if the plan is not Git-ignored, including when it is new and uncommitted. If the plan is Git-ignored, record the workflow ID instead. Reference artifacts; do not copy their content.
