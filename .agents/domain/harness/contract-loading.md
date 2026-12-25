# Contract loading

## Purpose

The workflow validator checks whether the orchestration guide and its contracts point readers to the right
files. It also reports how many bytes each of seven cold-read routes needs. It does not select a live workflow,
prove anyone read a file, or authorize a dispatch.

## Business rules and invariants

- Every live direct file in `contracts/` has exactly one row with a nonempty condition in the guide's
  required-reading table. A missing, blank, duplicate, fenced or displaced row fails.
- Every such file is also a member of a cold-read route or is listed in `ROUTE_EXCLUSIONS` with a reason. An
  unclassified file fails. So does an exclusion whose file is absent or is a route member. The workflow
  directories must match both the guide's catalog and the reported cells.
- `RUNTIME_RECOVERY_CORRECTION.md` is RUNTIME's only required companion. Its name has no `_APPENDIX_`, so the
  validator registers it explicitly beside RUNTIME and applies the same loading-condition, loading-row,
  whole-file owner-link and duplicate-text checks. The retired recovery, S, Harness and Legacy appendices are
  gone; nothing may require or link them, and their absence is not a missing appendix.
- `DISPATCH_APPENDIX_CONTEXT_HUB.md` is DISPATCH's only companion. It holds optional planner delivery and pilot
  sampling. No route counts it, because only those two uses read it. RUNTIME cites the
  eligibility section in DISPATCH, not the appendix.
- Register each required appendix under exactly one core. Keep it beside the core, with a single nonempty
  loading condition, one row in the guide's required-reading table and one whole-file link in its owner.
  A citation to a procedure in another contract is not an ownership declaration.
- Resolve relative links from their source. Keep historical section IDs when changing a heading. A fenced
  example or prose citation cannot supply a loading row. Do not copy long core text into the appendix.
- Four runtime adapters are link readers too: `.omp/WORKFLOW_ROUTER.md`, `.omp/extensions/jev/README.md`,
  `.claude/ORCHESTRATOR.md` and `.codex/ORCHESTRATOR.md`. Their links into `.agents/orchestration/` must reach a
  live file and anchor. The link text is not checked, and neither are their links to other places.
- On success the validator prints one `cold_read_bytes` line for each of 22 cells. A cell is one route for one
  workflow it applies to:

  | Route | Workflows | Cells |
  |---|---|---:|
  | `selection` | none (`null`) | 1 |
  | `fresh_v6`, `pre`, `delivery_union` | the three delivery workflows | 9 |
  | `testing`, `review`, `recovery` | the three delivery workflows and code review | 12 |

- A total counts each distinct member once, in encoded bytes after CRLF is replaced with LF. Every route except
  `selection` includes both files of the workflow.
- Each cell is compared with its own literal in `COLD_READ_REFERENCES`. The first literals equal the totals of
  the tree delivered with them. Growth prints one warning with route, workflow and signed bytes. Equality and
  decline print none. Size never changes the exit status or the success line.
- Update a reference only in a reviewed change that states the reason, the affected files and the values before
  and after. Never compute a reference from the tree under check.
- Delivery-code headings warn independently of size. Missing structural requirements fail.

## Reasons and decisions

Discovery alone misses a deleted final appendix. Compare the expected set with the direct siblings in both
directions. Count each file once per action, not once per reference: shrinking a core can increase cost if
the same action must still read its appendix. Whitespace normalization stops at prose paragraph boundaries
so that unrelated clauses cannot become a match.

Size only warns, because a failing limit rewards dropping rules. The references are the delivered totals, not
the larger totals from before the slimming: against those, a large regrowth would stay silent. CRLF is folded
because Git may check out the same content with either line ending.

## Known pitfalls

A working link does not establish that its condition covers every actor before use. Review ownership,
negative rules, evidence and recovery separately. An orchestrator-only appendix cannot replace a producer
instruction in the child's mandatory inputs. Byte counts are not token counts or evidence of session reuse.

Editing any member moves every cell that contains it, so one edit to the guide can warn 22 times. A new
workflow or contract needs its cells or classification in the same change. `contract_fingerprints.py` hashes
raw bytes, so its digests and counts differ between LF and CRLF checkouts of one file.

## Entry points

- `.agents/orchestration/ORCHESTRATOR.md`, Required contract loading: authoritative action triggers.
- `.agents/scripts/validate_workflow_contracts.py`: `APPENDICES`, `ROUTE_OWNERS`, `ROUTE_EXCLUSIONS`,
  `COLD_READ_REFERENCES`, `validate_appendices`, `validate_loading_row`, `validate_route_membership`,
  `validate_contract_links` and `report_contract_costs`. Run with `--root` to select a fixture.
- `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`, Contract maintenance checklist: the policy for changing
  contracts and references.
- `.agents/scripts/contract_fingerprints.py --json`: independent raw file identities and counts.
- `.agents/tests/test_contract_validators.py`: real-text and isolated mutation checks.

## Not yet surveyed

Other Markdown dialects, provider tokenization, installed runtime consumption and role-specific payload sizes
are outside this structural check.

## Change history

- [Reported seven LF routes against delivered references, classified every contract and split out the Context Hub appendix](../../plans/2026-12-24-contract-slimming-v4/).

- [Replaced the recovery appendix with the explicitly registered recovery and correction owner](../../plans/2026-12-20-sessionless-phase2/).

- [Retired the S, Harness and Legacy appendices and the S cold-read scenario](../../plans/2026-12-20-sessionless-phase2/).

- [Load S guidance for the local trial](../../../.agents/plans/2026-12-17-s-default-local-trial/).

- [Consolidated the S loading condition and cold-read scenario](../../../.agents/plans/2026-12-16-retire-b-f/).

- [Contract loading validation and cold-read reporting](../../../.agents/plans/2026-12-15-contract-slimming/).
