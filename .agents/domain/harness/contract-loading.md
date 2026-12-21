# Contract loading

## Purpose

The workflow validator checks whether the orchestration guide and its contracts point readers to the right
files. It also reports the raw bytes needed for five cold-read scenarios. It does not select a live workflow,
prove anyone read a file, or authorize a dispatch.

## Business rules and invariants

- `RUNTIME_RECOVERY_CORRECTION.md` is RUNTIME's only required companion. Its name has no `_APPENDIX_`, so the
  validator registers it explicitly beside RUNTIME and applies the same loading-condition, loading-row,
  whole-file owner-link and duplicate-text checks. The retired recovery, S, Harness and Legacy appendices and
  the `s_validation` cold-read scenario are gone; nothing may require or link them, and their absence is not a
  missing appendix.
- Register each required appendix under exactly one core. Keep it beside the core, with a single nonempty
  loading condition, one row in the guide's required-reading table and one whole-file link in its owner.
  A citation to a procedure in another contract is not an ownership declaration.
- Resolve relative links from their source. Keep historical section IDs when changing a heading. A fenced
  example or prose citation cannot supply a loading row. Do not copy long core text into the appendix.
- On success `cold_read_bytes` reports distinct files in scenario order. Totals count raw bytes, including
  line endings. Compare with fixed pre-split baselines, not the files in the current fixture. Growth and
  delivery-code headings warn; missing structural requirements fail.

## Reasons and decisions

Discovery alone misses a deleted final appendix. Compare the expected set with the direct siblings in both
directions. Count each file once per action, not once per reference: shrinking a core can increase cost if
the same action must still read its appendix. Whitespace normalization stops at prose paragraph boundaries
so that unrelated clauses cannot become a match.

## Known pitfalls

A working link does not establish that its condition covers every actor before use. Review ownership,
negative rules, evidence and recovery separately. An orchestrator-only appendix cannot replace a producer
instruction in the child's mandatory inputs. Byte counts are not token counts or evidence of session reuse.

## Entry points

- `.agents/orchestration/ORCHESTRATOR.md`, Required contract loading: authoritative action triggers.
- `.agents/scripts/validate_workflow_contracts.py`: `APPENDICES`, `validate_appendices`,
  `validate_contract_links` and `report_contract_costs`. Run with `--root` to select a fixture.
- `.agents/scripts/contract_fingerprints.py --json`: independent raw file identities and counts.
- `.agents/tests/test_contract_validators.py`: real-text and isolated mutation checks.

## Not yet surveyed

Other Markdown dialects, provider tokenization, installed runtime consumption and role-specific payload sizes
are outside this structural check.

## Change history

- [Replaced the recovery appendix with the explicitly registered recovery and correction owner](../../plans/2026-12-20-sessionless-phase2/).

- [Retired the S, Harness and Legacy appendices and the S cold-read scenario](../../plans/2026-12-20-sessionless-phase2/).

- [Load S guidance for the local trial](../../../.agents/plans/2026-12-17-s-default-local-trial/).

- [Consolidated the S loading condition and cold-read scenario](../../../.agents/plans/2026-12-16-retire-b-f/).

- [Contract loading validation and cold-read reporting](../../../.agents/plans/2026-12-15-contract-slimming/).
