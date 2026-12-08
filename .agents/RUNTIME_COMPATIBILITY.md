# Runtime Compatibility Audit

This document describes how the repository verifies assumptions about the Claude Code, Codex, and OMP runtimes. It is a maintenance/audit guide, not an executable agent instruction source.

The machine-readable inventory is [`runtime-compatibility.json`](./runtime-compatibility.json).

## Implementer project-gate bootstrap

Each runtime records `project_gate_bootstrap.delivery_status` as `verified`, `unsupported`, or `not_verified`. Production hook/extension registration is permitted only for `verified`; static checks and source review do not promote delivery status. A `not_verified` or `unsupported` adapter remains unregistered while its shared module may still be unit-tested. A registered entry records runtime version, a workspace-contained versioned evidence file, and a delivery trace. Re-probe after a relevant runtime upgrade or hook/extension contract change.

OMP is registered after the production provider probe recorded `before_agent_start` delivery to a confirmed `implementer` child on `omp/18.11.3`. The durable, sanitized evidence is [omp-production-probe.json](./evidence/runtime-compatibility/implementer-bootstrap/evidence/omp-production-probe.json); it records the production config registration and confirms that the child read the original gate before its first action. Codex and Claude remain `not_verified` and deferred.

The original probe and its [runtime outcomes summary](./evidence/runtime-compatibility/implementer-bootstrap/evidence/runtime-outcomes-summary.json) are retained byte-for-byte. Historical approved-scope, snapshot, and ignored-runtime references inside these records describe the capture, not the current checkout; the [original versioned package](https://github.com/chiendao1808/self_agents/tree/0a631ec0ae768b583e85d74868097a239b2c71f1/.agents/plans/2026-10-18-implementer-bootstrap) preserves the historical tracked files. This relocation is not a new provider probe or runtime certification.

## Audit layers

### Static repository audit

Required in CI:

```bash
python .agents/scripts/audit_runtime_compatibility.py
```

This validates the runtime assumptions that are represented by repository files:

- Claude `PreToolUse` hook wiring, subagent `agent_type` usage in the boundary hook, and child context-gate instructions.
- Codex per-role sandbox/approval profiles and child context-gate instructions.
- OMP project extension wiring, ESM/default-exported factory contract, `tool_call`/agent-identity contract usage, per-agent tool surfaces, disabled generic agents, and child gate preflight.
- The compatibility manifest itself, including source provenance and review date.

The static audit intentionally overlaps selected contract-validator checks. Compatibility-sensitive assumptions should fail close even when they are also structural agent-contract invariants.

### Live executable audit

Opt-in on a developer workstation:

```bash
python .agents/scripts/audit_runtime_compatibility.py --live
```

The live audit discovers `claude`, `codex`, and `omp` on `PATH`, records their version command success, and checks a small stable help surface. Missing runtimes are warnings because CI and contributor machines are not required to install all three.

To require every runtime locally:

```bash
python .agents/scripts/audit_runtime_compatibility.py --strict-live
```

Machine-readable output:

```bash
python .agents/scripts/audit_runtime_compatibility.py --live --json
```

A successful version/help probe proves only that the installed executable still exposes the expected public CLI surface. It does **not** prove provider-backed child-session behavior.

### Provider-backed manual probes

The manifest lists runtime behaviors that require a real spawned child/session and therefore remain explicit manual probes. In particular:

- Claude: protected custom subagents should surface the expected `agent_type` to `PreToolUse`; each child should independently perform context-gate preflight.
- Codex: effective spawned-agent sandbox behavior should match the role TOML, especially read-only `code_reviewer` and write-capable `planner`; each child should perform its own context-gate preflight.
- OMP: child sessions should load the project extension, report the expected `ctx.agent.name`, block prohibited reviewer mutations, and perform model-sensitive gate resolution.

For bootstrap delivery, capture hook invocation, protocol output, the child-observed compact context, and the child's original-gate read before the first action. The compact payload points to the original gate by path and SHA-256; it does not claim to contain all project instructions.

These probes should be rerun after a material runtime upgrade, after changing agent dispatch/config formats, or when observed behavior disagrees with the static contract.

## Runtime-specific local tests

Claude boundary behavior:

```bash
node .claude/hooks/enforce-agent-boundaries.test.js
```

OMP boundary behavior and extension-module factory contract:

```bash
node .omp/extensions/enforce-agent-boundaries.test.mjs
```

The boundary extension is an explicit ESM module (`.mjs`) with a default-exported factory. Do not convert it to CommonJS `module.exports`; current OMP extension loading expects an importable module whose resolved factory is the module itself or its `default` export.

OMP project/live compatibility probe:

```bash
bun test .omp/tests/omp-config.test.js
```

The OMP test derives model-role expectations from the current project config rather than duplicating the active model catalog. Its provider-free live probe automatically skips when `omp` is unavailable.

## Capability source refresh

`runtime-compatibility.json` records the public upstream references used to justify runtime-specific assumptions and a `reviewed_on` date. The static audit emits a warning when the review is older than 120 days.

When refreshing the audit:

1. Check the upstream runtime documentation/source listed in the manifest.
2. Verify that the repository integration still uses supported public surfaces.
3. Run static and direct hook tests.
4. Run `--live` and the OMP live compatibility test on a workstation with the relevant runtimes installed.
5. Perform the provider-backed manual probes for any runtime whose child/session semantics materially changed.
6. Update `reviewed_on` only after the source review is complete.

Do not encode undocumented behavior as a hard compatibility requirement merely because it happens to work in one runtime build.
