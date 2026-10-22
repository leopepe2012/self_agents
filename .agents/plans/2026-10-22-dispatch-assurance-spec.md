# Dispatch assurance patch — specification

Date: 2026-10-22. Status: implementation authorized by the user's mechanism-review follow-up. This package adds executable assurance to V1; it preserves the historical V1 plans/report and existing approval, testing, ownership and transition contracts.

Package: [Implementation plan](./2026-10-22-dispatch-assurance-implementation-plan.md), [Tasks](./2026-10-22-dispatch-assurance-tasks.md), [Verification plan](./2026-10-22-dispatch-assurance-verification-plan.md).

## Verified problem and scope

`validate_subagent_dispatch.validate(root, runtime, dispatch)` checks four current artifact paths, role/state, stable IDs and approval shape. Its nine `DispatchTests` do not bind additional references or the natural-language prompt. The accepted review reproduced ignored missing-reference and arbitrary-prompt inputs. The 156-line V1 template supplies prose guidance without a renderer or binding mechanism.

Add one standard-library Python module beside the validator, one focused test module and compact active documentation. The supported route is an explicit local `prepare → bind → accept` workflow for implementer, PRE tester and final tester. Native Codex/Claude/OMP interception is unsupported; OMP `before_agent_start` rejection semantics were not verified. No hook/config rewrite, subprocess provider framework, new dependency, Markdown semantic parser or automatic authorization.

## Requirements and observable acceptance

| ID | Required behavior |
| --- | --- |
| REQ-001 | One versioned structured input drives legacy linkage checks, all active required file checks, required role payload validation and a deterministic five-section prompt. Required missing/unreadable/unsafe refs block; explicitly inactive conditional refs need no file. No natural-language condition evaluator. Legacy arbitrary `prompt`/`references` additions cannot claim assurance success. |
| REQ-002 | Freeze root, dispatch/input identity, runtime, active referenced bytes, selected agent config and relevant declared controls. Before binding, any changed frozen input/artifact/config or altered prompt bytes blocks. Trusted caller pins bundle/binding digests outside the editable records. |
| REQ-003 | Binding records only checked prompt bytes. Acceptance requires matching bound dispatch identity, unchanged protected context, canonical `context_preflight`, a successful role-specific result and actual baseline delta within one approved exact file list. Missing/failed/blocked/mismatched results cannot become successful completion. |
| REQ-004 | Baseline actual Git tracked plus nonignored untracked regular-file bytes, preserving pre-existing dirty bytes. Detect out-of-scope additions, modifications and deletions. Reject traversal, symlink/junction/reparse escape and unsafe output placement. Evidence exclusion is one task-specific directory with fixed bookkeeping files; inputs/config/approved work cannot overlap it. |
| REQ-005 | Required unavailable runtime controls block; declared available controls and receipts remain caller/provider evidence, not proof of sandbox enforcement. Skills remain advisory. Instruction authority is limited to the applicable gate and approved canonical contracts; evidence cannot expand permissions. Every result includes `dispatch_authorized: false`. |
| REQ-006 | Preserve legacy `validate` and CLI behavior and nine existing tests. Shorten active template into field/command guidance after the mechanism exists; retain canonical inline PRE/final payloads and gate/testing/scope rules by reference. Preserve V1 history, unrelated `.omp/config.yml`, and capture proportionate byte-preserving backup/TRACE before active edits. |
| REQ-007 | Verify fresh bounded exact methods and one local CLI round trip; report observed provider delivery separately from checked bytes. A parent-assisted live child may supply provider trace, but no static/local success may be called automatic runtime enforcement. |

## Settled boundaries

- **DEC-001:** Add `.agents/scripts/dispatch_assurance.py`; keep the existing validator untouched unless a tiny opt-in pointer is necessary. Its legacy import/CLI remain compatible. New assurance is explicit and rejects unsupported role/state rather than inventing IDs for early/reviewer flows.
- **DEC-002:** Exact file allowlists only; no globs/directory grants. `mutation.allowed_paths` must be a subset of the appropriate runtime approval file list (`approved_scope` for implementer, `approved_verification_scope` for tester). This checks declared approved scope, not approval authenticity.
- **DEC-003:** Caller serializes the mutation window. The mechanism observes before/after bytes; it cannot attribute concurrent writes, detect transient reverted changes, inspect ignored source content or prevent filesystem writes. Report these limits; do not exclude arbitrary workspace trees.
- **DEC-004:** Freeze the entire runtime input through acceptance. Parent updates runtime history/artifact slots/transitions only after `accept`; a needed runtime change requires a new prepare/bind cycle.
- **DEC-005:** SHA-256 records detect drift relative to trusted caller-held anchors; they are not signatures. `bind` cannot authenticate native provider submission. Actual observed delivery requires independent tool/provider trace review.

No blocking product question remains within this bounded route. Source-trust policy, PRE/selector evidence, compile verification and transition decisions remain owned by their existing contracts.
