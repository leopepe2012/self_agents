# Jev OMP extension

Project-local OMP extension backed by TypeSafe's official JavaScript/TypeScript SDK.

## Prerequisites

Install the following before using the extension locally:

- Node.js 20+
- npm
- OMP / `oh-my-pi`

Verify the runtime:

```bash
node --version
npm --version
omp --version
```

## Install

From the repository root:

```bash
npm install --prefix .omp/extensions/jev
```

The dependency is pinned to:

```text
@typesafe-ai/sdk@0.6.0
```

Do not commit `node_modules`. The extension-local dependency directory is ignored by Git.

## Configure credentials

The SDK reads the TypeSafe API key from `TYPESAFE_API_KEY`.

### Linux / macOS

```bash
export TYPESAFE_API_KEY="your-api-key"
```

### PowerShell

```powershell
$env:TYPESAFE_API_KEY="your-api-key"
```

### Windows cmd

```cmd
set TYPESAFE_API_KEY=your-api-key
```

Do not put the key in:

- `.omp/config.yml`
- skill files
- agent instructions
- source code
- committed shell scripts

## Start OMP

Start OMP from the repository root:

```bash
omp
```

The project-local extension is discovered automatically from:

```text
.omp/extensions/jev/
```

## Tools

The extension auto-registers:

```text
jev_judge
jev_judge_batch
browser_decide
```

Jev is intentionally exposed as an OMP tool rather than configured as an OMP `modelRole`.

### `jev_judge`

Use `jev_judge` for one typed TypeSafe System One judgment over one state.

The tool supports all three TypeSafe System One primitives:

| Primitive | Use |
| --- | --- |
| `choice` | Select one value from a defined set |
| `noul` | Estimate whether a condition is true |
| `score` | Score a value against an ordered rubric |

Parameter notes:

- `choice`: `criteria` is a JSON object, for example `{"pass":null,"fail":null}`.
- `noul`: `criteria` is optional; when supplied use `{"true":"...","false":"..."}`.
- `score`: `criteria` is an ordered JSON array with at least two entries.
- `state`: accepts raw text. If the string is valid JSON it is parsed and sent as structured state.
- `model`: optional TypeSafe model override. If omitted, the SDK default is used.
- `request_timeout_ms`: optional integer `1..10000`. When set, the single SDK call receives `timeout=request_timeout_ms`, `retry.maxRetries=0`, and the same abort signal, so it makes one attempt with that timeout. Omitted, the options stay exactly `{signal}` (SDK default timeout and retries). Invalid values return the normal error envelope before any SDK call. It bounds SDK fetch plus response buffering only, not the whole OMP turn, context preparation, or scheduling. `jev_judge_batch` has no such option. The optional-dispatch shadow pilot uses 3000 ms; see [the pilot contract](../../../.agents/orchestration/contracts/JEV_OPTIONAL_DISPATCH_PILOT.md).

### `browser_decide`

The shared browser workflow is defined in `.agents/skills/browser-automation/SKILL.md`; this tool is an optional OMP-specific adapter, not a dependency of that portable skill.

An optional Playwright action selector: bounded sanitized candidates, intent, action kind and snapshot age go to a single Jev request containing `Choice` + `Noul`. The deterministic result is `READY`, `NEED_ADVISOR` (reasoning should inspect additional DOM evidence) or `ABSTAIN`. `READY` **never authorizes clicking**: check the live DOM, role scope and postcondition. High-risk actions and tester-owned PRE/final semantic selection are excluded. One re-choice after genuinely new evidence is allowed.

Offline gate tests: `npm run test:browser-decision --prefix .omp/extensions/jev`.

### `jev_judge_batch`

Use `jev_judge_batch` when several independent judgments share the same state. The extension sends one TypeSafe `systemOne` request containing one shared state and a named question map.

`questions` is a native nested object keyed by caller-supplied question ID. Each entry uses the same `type`, `instructions`, and optional JSON-encoded `criteria` contract as `jev_judge`.

Example:

```yaml
state: |
  {
    "change": {
      "changed_symbols": ["PaymentService.confirmPayment"],
      "verified_consumers": ["PaymentCallbackHandler"]
    }
  }

questions:
  VP-002:
    type: noul
    instructions: >-
      Does the supplied production delta materially affect the behavior verified
      by VP-002, using only the supplied structural relationship evidence?
    criteria: >-
      {"true":"The changed behavior materially affects this verification case.",
       "false":"The verified relation exists but the changed behavior does not materially affect this case."}

  VP-005:
    type: noul
    instructions: >-
      Does the supplied production delta materially affect the behavior verified
      by VP-005, using only the supplied structural relationship evidence?
```

A successful result preserves the question IDs:

```yaml
ok: true
model: jev-latest
judgments:
  VP-002: <typed TypeSafe response>
  VP-005: <typed TypeSafe response>
usage: <TypeSafe usage>
```

Batch validation is fail-fast:

- `questions` must be non-empty;
- question IDs must be non-empty;
- each entry must use `choice`, `noul`, or `score`;
- primitive-specific criteria are validated with the same question builder as `jev_judge`;
- any invalid entry rejects the whole batch before the TypeSafe request is sent.

The TypeSafe client remains lazily initialized on the first actual SDK call.

## Impact-aware test selector usage

The impact-aware test-scope selector may use `jev_judge_batch` to resolve semantic relevance for a bounded set of verification cases that already have verified structural relationships.

Jev judgments are **advisory semantic signals**. They do not own final test execution decisions. The orchestrator policy remains authoritative for deterministic requirements, risk overrides, rollout mode, freshness/reuse checks, and the final `test_execution_plan`.

Do not use Jev to discover repository dependencies or to filter an entire verification catalog when deterministic impact discovery is incomplete.

If Jev is unavailable, authentication fails, the service times out, or a response cannot be used, the workflow should continue through the standard conservative test-scope selector. Jev unavailability alone must not block normal testing.

## PRE partition advisory (separate from impact selection)

In `PRE_IMPLEMENT_TESTING` the **orchestrator only** may optionally use the existing `jev_judge_batch` to challenge planner-proposed PRE partition assignments. This is not POST impact selection; it cannot narrow approved PRE obligations or authorize two testers. See `.agents/orchestration/contracts/PRE_TEST_PARTITIONER.md`.

Provide a bounded shared `state` as a JSON-encoded **string** with approved mapping, structural evidence, both partitions, source snapshot and unknowns. Add one named `choice` question per distinct `VP-ID@PRE-PNN@rN` assignment (or `PRE-O-ID@PRE-PNN@rN` when there is no VP), with JSON-encoded **string** `criteria` labels `no_concern`, `potential_dependency`, `requires_isolation`, `insufficient_context`. Preserve raw `judgments` keyed by question ID, normalize only recognized typed results and keep model/usage provenance.

Deterministic evidence outranks Jev; unavailability, timeout or malformed/missing/stale responses degrade to deterministic assessment or single-tester PRE. `tester` does not call Jev. Stage 2's policy evaluator always returns `dispatch_authorized: false`; real parallelism requires later runtime isolation verification.

## Verify the integration

Single-judgment example agent request:

```text
Use jev_judge.

state:
"The payment callback succeeded but no ledger entry was created."

type:
choice

instructions:
"Classify the most likely failure domain."

criteria:
{
  "integration": "External integration or protocol issue",
  "business": "Business-rule issue",
  "persistence": "Database or persistence issue",
  "unknown": "There is not enough evidence"
}
```

A successful call returns structured output containing the TypeSafe model, judgment result, probabilities/confidence where applicable, and token usage.

Run the extension typecheck from the repository root:

```bash
npm run check --prefix .omp/extensions/jev
```

## Related files

Canonical TypeSafe skill:

```text
.agents/skills/community/typesafe-ai/SKILL.md
```

OMP skill entrypoint:

```text
.omp/skills/typesafe-ai/SKILL.md
```

Runtime implementation:

```text
.omp/extensions/jev/index.ts
```

Dependency definition:

```text
.omp/extensions/jev/package.json
```

Impact-aware selector policy:

```text
.agents/orchestration/TEST_SCOPE_SELECTOR.md
```

## Troubleshooting

### `No API key was provided`

Ensure `TYPESAFE_API_KEY` is exported in the same shell/session used to start OMP.

### Jev SDK dependency cannot be resolved

Run:

```bash
npm install --prefix .omp/extensions/jev
```

Then restart OMP.

### Project extension is not loaded

Make sure OMP is started from the repository root:

```bash
cd self_agents
omp
```

### Jev call fails but OMP starts normally

This is expected when the TypeSafe API key or network access is unavailable. The Jev client is initialized lazily so Jev configuration problems do not prevent OMP startup, and the standard test-scope selector can continue without Jev.
