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

## Tool

The extension auto-registers:

```text
jev_judge
```

Jev is intentionally exposed as an OMP tool rather than configured as an OMP `modelRole`.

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

The TypeSafe client is initialized lazily on the first tool execution. OMP can therefore start without an API key; the first Jev call will return an authentication/configuration error until `TYPESAFE_API_KEY` is available.

## Verify the integration

Example agent request:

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

This is expected when the TypeSafe API key or network access is unavailable. The Jev client is initialized lazily so Jev configuration problems do not prevent OMP startup.
