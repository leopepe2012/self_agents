# Jev OMP extension

Project-local OMP extension backed by TypeSafe's official JavaScript/TypeScript SDK.

## Prerequisites

Install the following before using the extension locally:

- Node.js 22+ (SDK 0.7.0 requires Node 22; Node 22.15+ enables zstd request compression)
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
@typesafe-ai/sdk@0.7.0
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

## OMP / Bun SDK 0.7.0 compatibility

**Known upstream issue:** SDK 0.7.0 on Bun 1.3/1.4 may fail every `systemOne` request with `TypeError: Body already used` (https://github.com/typesafe-ai/typesafe-sdk-js/issues/20, open on 2026-11-21). The extension detects `process.versions.bun` and supplies a narrowly scoped custom fetch that re-streams the response body, following the upstream workaround. Node.js execution retains the SDK transport unmodified. The adapter has offline tests but has **not** been verified here against a live TypeSafe API. Do not remove the workaround until the upstream fix and a Bun regression test are confirmed.

Offline adapter check: `node --test .omp/extensions/jev/bun-fetch.test.mjs`.

### Real transport qualification (FIX-01b)

These tests start an ephemeral HTTP server bound to `127.0.0.1` only, use synthetic responses and a dummy SDK key, and delegate to the actual native fetch (not a mocked response). The server emits headers and a partial body, then stalls; tests require pending post-header work, abort/deadline settlement, server-observed premature response close **before cleanup**, and one request. A bounded watchdog and finally cleanup restore fetch/proxy environment and close sockets/server. No external provider or real API key is needed. Do not run these files with concurrent tests in the same process.

From the repository root:

```sh
node --test .omp/extensions/jev/bun-fetch.loopback.test.mjs
bun test ./.omp/extensions/jev/bun-fetch.loopback.test.mjs
```

The six dependency-free tests exercise the adapter on either shell runtime, including a native-fetch control. With the existing locked extension SDK installed, also run:

```sh
node --test .omp/extensions/jev/jev-transport.loopback.test.mjs
bun test ./.omp/extensions/jev/jev-transport.loopback.test.mjs
```

The five SDK tests use the same runtime-dependent transport selection as the extension (Node native, Bun adapter), explicitly override the endpoint/key, and verify typed HTTP errors, 3000 ms attempt timeout, caller cancellation with default retries and one request. These qualify the SDK transport path, not the entire OMP tool host or its parent-session orchestration. Record exact runtime/SDK versions, commands, counts, and exits. Shell Bun qualification is not embedded OMP qualification. If stalled-body tests fail, distinguish native transport, adapter, SDK and test-host defects before changing production code; retain the existing Bun workaround. The contract CI step runs the dependency-free Node suite. The separate path-filtered Jev regression workflow installs locked dependencies without lifecycle scripts, typechecks and runs all seven suites with pinned Node and Bun. Its results are shell-runtime evidence, not actual OMP host qualification.


## Tools

The extension auto-registers:

```text
jev_judge
jev_judge_batch
jev_image_judge (experimental)
jev_image_judge_batch (experimental)
browser_decide
```

Jev is intentionally exposed as an OMP tool rather than configured as an OMP `modelRole`. For the two generic text tools, use a bounded, unresolved semantic judgment when it can materially inform the next action and the role and outbound data are authorized. Skip deterministic, trivial and already-resolved decisions. Gather missing evidence first and interpret probabilities against evidence and policy. Tool visibility or a credential is not authorization; existing tester, reviewer and specialized workflow restrictions still apply.

### `jev_judge`

Use `jev_judge` for one typed TypeSafe System One judgment over one state.

The tool supports all three TypeSafe System One primitives:

| Primitive | Use |
| --- | --- |
| `choice` | Select one value from a defined set |
| `noul` | Estimate whether a condition is true |
| `score` | Score a value against an ordered rubric |

Parameter notes:

- `choice`: `criteria` is a JSON-encoded string representing an object, for example `"{\"pass\":null,\"fail\":null}"` in JSON arguments.
- `noul`: `criteria` is optional; when supplied, encode an object with optional true/false descriptions as a JSON string.
- `score`: `criteria` is a JSON-encoded string representing an ordered array with at least two entries.
- `state`: accepts raw text or a JSON-encoded object/array. JSON-quoted text retains its legacy decoding behavior; numeric, boolean and null JSON literals remain raw text.
- `model`: optional TypeSafe model override. If omitted, the SDK default is used.
- `request_timeout_ms`: optional integer `1..10000`. When set, the single SDK call receives `timeout=request_timeout_ms`, `retry.maxRetries=0`, and the same abort signal, so it makes one attempt with that timeout. Omitted, the options stay exactly `{signal}` (SDK default timeout and retries). Invalid values return the normal error envelope before any SDK call. It bounds SDK fetch plus response buffering only, not the whole OMP turn, context preparation, or scheduling. `jev_judge_batch` supports the same optional bound; omission preserves its legacy retry behavior. The optional-dispatch shadow pilot uses 3000 ms; see [the pilot contract](../../../.agents/orchestration/contracts/JEV_OPTIONAL_DISPATCH_PILOT.md).


### `jev_image_judge` — experimental and explicitly opt-in

The new SDK 0.7.0 supports image assets (PNG/JPEG) and `box` location judgments with Jev 1.14. This is a **separate** tool: `jev_judge`, `jev_judge_batch` and `browser_decide` retain their text-only caller contracts.

- Require `allow_experimental_images: true` per call **after** verifying the image is approved for transfer to TypeSafe. The flag is a reminder of authorization, not authorization itself.
- `image_base64` is plain base64-encoded PNG/JPEG, never a path, URL, data URI or automatic browser screenshot. The tool rejects malformed data and limits decoded size to 3 MB.
- Optional `state` supplies sanitized text/JSON context (up to 8,000 characters). Use `type: choice | noul | score | box`. `box` has no criteria.
- Uses `model: jev-preview` and the per-request `TypeSafe-Danger-Zone-Images: true` header; does not enable experimental images for other requests.
- Request is limited to a single attempt, without retry, and a bounded SDK timeout (default 10 s; optional `request_timeout_ms` from 1 to 10000).
- `box` returns normalized `top`, `bottom`, `left`, `right` as fractions of image dimensions, **not** DOM coordinates, click authorization or proof an object is present. Use a companion Noul where appropriate and verify observed evidence before action.
- No credentials, cookies, authentication artifacts, sensitive screenshots or user data may be sent without authorization. If Jev is unavailable, keep the deterministic or advisor fallback.
- `browser_decide` remains sanitized DOM/Choice+Noul only. Existing tester/orchestrator responsibilities are unchanged.

Example parameters (replace placeholder with non-sensitive approved fixture bytes):

```yaml
type: box
instructions: "The damaged area on the product"
image_base64: "<PNG-or-JPEG-base64>"
allow_experimental_images: true
```

Offline validation:

```bash
npm run test:image-input --prefix .omp/extensions/jev
npm run check --prefix .omp/extensions/jev
```

SDK 0.7.0 also supports optional zstd compression on Node 22.15+, fixes aborted-response handling, and allows null token counts in reported usage. See the [official release](https://github.com/typesafe-ai/typesafe-sdk-js/releases/tag/v0.7.0).

### `jev_image_judge_batch` — shared image, multiple typed judgments

Provide the same authorized `image_base64` and opt-in as `jev_image_judge` but add a native `questions` object with **1–8** named `choice`, `noul`, `score` or `box` entries. All questions share a **single** image and optional context and run in one TypeSafe `systemOne` request. IDs are preserved; invalid question criteria reject the full batch before the network call. Box should be paired with a separate presence Noul because it always predicts a location, even if the target may be absent.

```yaml
allow_experimental_images: true
image_base64: "<authorized-PNG-or-JPEG-base64>"
state: '{"goal":"locate visible object"}'
questions:
  present:
    type: noul
    instructions: "Is the damaged area of the product visible in the image?"
  area:
    type: box
    instructions: "The damaged area of the product"
```

Use `judgments.present.noul` through deterministic policy before interpreting `judgments.area.box` as a relevant region. Neither judgment authorizes a browser action.

### `browser_decide`

The shared browser workflow is defined in `.agents/skills/self/browser-automation/SKILL.md`; this tool is an optional OMP-specific adapter, not a dependency of that portable skill.

An optional Playwright action selector: bounded sanitized candidates, intent, action kind and snapshot age go to a single Jev request containing `Choice` + `Noul`. The deterministic result is `READY`, `NEED_ADVISOR` (reasoning should inspect additional DOM evidence) or `ABSTAIN`. `READY` **never authorizes clicking**: check the live DOM, role scope and postcondition. High-risk actions and tester-owned PRE/final semantic selection are excluded. One re-choice after genuinely new evidence is allowed.

Offline gate tests: `npm run test:browser-decision --prefix .omp/extensions/jev`.

### `jev_judge_batch`

Use `jev_judge_batch` when several independent judgments share the same state. The extension sends one TypeSafe `systemOne` request containing one shared state and a named question map.

`questions` is a required native nested object keyed by caller-supplied question ID, **not a JSON-encoded string**. Each entry uses the same `type`, `instructions`, and optional JSON-encoded `criteria` contract as `jev_judge`. Empty and reserved `__proto__` question IDs are rejected before transport; raw, parsed and constructed own IDs must match. The registered tool description includes a minimal argument example so a missing nested field in help need not prevent schema discovery.

Minimal argument shape (illustrative placeholders, not a request to execute):

```json
{"state":"<approved evidence>","questions":{"q":{"type":"noul","instructions":"<bounded yes/no question>"}}}
```

Batch only independent judgments that share state and are individually useful. Use a single call for one judgment, not a batch of redundant checks. Each answer is independent; it cannot consume another answer.

#### OMP discovery diagnostics

D00-F observed OMP 19.1.1 main DIRECT help via the native tool bridge: `jev_judge --help` and `jev_judge_batch --help` resolved, but batch help omitted `questions`. The registered source and offline development-facade schema included it. Exact host descriptor/renderer cause, native model-visible completeness, child/WORKFLOW exposure and essential-mode necessity remain unverified. The full argument shape above and the tool description are source-based fallbacks. If the installed bridge advertises `-j/--json`, a JSON argument object with native nested questions is a candidate invocation path; actual host dispatch is not qualified. Do not flatten the record, invent CLI syntax, bypass role restrictions or issue a provider request merely to inspect help.

For B01 local verification, capture installed host/version, role and session context, and both help/available schema outputs for main DIRECT, genuine authorized WORKFLOW, explorer and implementer. Prefer supported no-call introspection; child model probes require separate authorization for model/provider, context/data and budget. Check discoverability of the entire batch shape (or the description/README fallback), not only the tool name. Preserve the current exposure mode and adapter lists unless evidence establishes a narrowly approved need to change them. Report unavailable diagnostics as unknown; never infer effective child exposure from a source allowlist or model self-report alone. Use the [B04a evaluation protocol](../../../.agents/maintenance/jev/2026-11-24-jev-v3.2-evaluation-protocol.md) for E1 or the documented baseline gap; no live Jev calls are authorized by these instructions.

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

### Response integrity (generic text tools)

Both core tools validate the parsed SDK 0.7.0 response before returning `ok: true`. The response must have a nonempty model and exactly the requested own answer IDs (no missing or extra IDs). One unusable answer rejects the entire batch with `INVALID_RESPONSE`; there is no partial-success result or extra retry.

- Choice: matching primitive, requested label, finite confidence and probability values in [0,1], exact probability keys.
- Noul: matching primitive and the numeric `noul` probability in [0,1]. Legacy `probability` aliases are not the SDK 0.7.0 result type.
- Score: matching primitive, finite numeric expected score in [0, rubric length - 1] (fractional scores are valid), finite confidence, exact zero-based probability and legend keys, and legend descriptions corresponding to the original submitted rubric (structural equality for JSON/text descriptions, independent of object key order). A mismatched legend is an unusable response, not an alternative interpretation. This conservative local integrity rule follows the SDK rubric mapping; live provider normalization is not qualified.
- Choice and Score distributions must have probability mass within 0.025 of 1 (the existing browser gate's rounding allowance, reused as a local integrity check; not a documented SDK precision guarantee). No probability normalization, argmax/expected-score recomputation, or semantic confidence threshold is applied.
- Preserve successful raw judgments, model and usage, including additive metadata. Missing/null usage remains permitted for legacy compatibility; if supplied as an object, token counts must each be a nonnegative integer or null.

The error uses the existing safe failure envelope and category-only warning. Specialized image/browser response contracts and policy gates remain unchanged. Structurally valid answers are not proof of semantic correctness or execution authority.

Dependency-free validator tests: `node --test .omp/extensions/jev/response-integrity.test.mjs`.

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

Canonical TypeSafe integration skill (synced from official TypeSafe AI):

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

Portable Jev runtime skill (works across harnesses):

```text
.agents/skills/self/jev-runtime/SKILL.md
```

OMP Jev runtime entrypoint:

```text
.omp/skills/jev-runtime/SKILL.md
```

Impact-aware selector policy:

```text
.agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md
```

## Troubleshooting

### Safe errors from `jev_judge` and `jev_judge_batch`

Core failures keep the existing `isError: true` and `details: { ok: false, error: string }` envelope. The error string starts with a fixed category followed by a safe message; no raw provider error, request content, body, headers or exception cause is copied into the tool error or extension warning. Categories:

- `INVALID_INPUT`, `CLIENT_INITIALIZATION_FAILED`: check the tool parameters or SDK configuration before retrying.
- `ROLE_NOT_AUTHORIZED`: trusted host tester role is denied generic Jev tools before client acquisition or transport. Other role/data rules still apply; absent identity is not an authorization grant.
- `ABORTED`: caller cancellation; stop cancelled work rather than triggering additional semantic calls or reasoning fallback in that cancelled task.
- `TIMEOUT`, `RATE_LIMITED`, `PROVIDER_UNAVAILABLE`: unavailable judgment; use the existing authorized fallback when the parent task is still active.
- `AUTHENTICATION_ERROR`, `PERMISSION_DENIED`, `REQUEST_REJECTED`: check credentials, permissions or request contract as appropriate.
- `INVALID_RESPONSE`: parsed provider result failed integrity validation; do not use any judgment from that response.
- `UNKNOWN_ERROR`: no reliable classification; do not infer a provider status from an error string.

The shared SDK client explicitly disables SDK logging (including environment-requested debug/info logs, which can contain payloads or exception causes). Extension warnings carry the fixed failure category. This does not sanitize OMP's native tool-input/result transcripts, successful provider responses or other components' logs; continue to minimize and authorize all state sent to Jev. Legacy timeout/retry defaults and the separate experimental image/browser result envelopes are unchanged. Core batch additionally accepts the optional single-attempt bound. Image batch rejects reserved or dropped question IDs as well.

### `CLIENT_INITIALIZATION_FAILED`

Ensure `TYPESAFE_API_KEY` is exported in the same shell/session used to start OMP, and verify the SDK configuration. The safe error category does not expose or echo configuration values.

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
