# self_agents

Project-local agent configuration and OMP extensions used by this repository.

This repo contains shared agent instructions, OMP agent adapters, model routing, skills, and extensions such as the TypeSafe AI / Jev integration.

## Local setup

### Prerequisites

Install the following before using the repo locally:

- Git
- Node.js 20+
- npm
- OMP / `oh-my-pi`

Verify the main runtimes:

```bash
node --version
npm --version
omp --version
```

The Jev SDK requires Node.js 20 or newer.

### Clone

```bash
git clone https://github.com/chiendao1808/self_agents.git
cd self_agents
```

Always start OMP from the repository root. Project-local OMP configuration is loaded from:

```text
.omp/config.yml
```

OMP does not walk parent directories looking for another `.omp/` configuration.

## Install project-local extensions

### TypeSafe AI / Jev

The Jev integration is implemented as an OMP extension using TypeSafe's official JavaScript SDK.

Install its dependencies:

```bash
npm install --prefix .omp/extensions/jev
```

This installs the dependency declared in:

```text
.omp/extensions/jev/package.json
```

The current integration pins:

```text
@typesafe-ai/sdk@0.6.0
```

Do not commit `node_modules`. The extension-local directory is already ignored by Git.

## Configure the TypeSafe API key

Create a TypeSafe API key and expose it to the shell that launches OMP:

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

Do not store the API key in:

- `.omp/config.yml`
- agent instruction files
- skill files
- source code
- committed shell scripts

The SDK reads `TYPESAFE_API_KEY` directly from the runtime environment.

## Start OMP

From the repository root:

```bash
omp
```

The project configuration and extensions should now load automatically.

The Jev extension registers the following tool:

```text
jev_judge
```

Jev is intentionally exposed as a tool rather than configured as an OMP `modelRole`.

## Verify the Jev integration

Ask an agent to make a simple Jev judgment, for example:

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

A successful invocation returns structured data containing the model, judgment, probabilities/confidence where applicable, and token usage.

The extension supports all three TypeSafe System One primitives:

| Primitive | Use |
| --- | --- |
| `choice` | Select one value from a defined set |
| `noul` | Estimate whether a condition is true |
| `score` | Score a value against an ordered rubric |

## Skill layout

The canonical TypeSafe skill is stored at:

```text
.agents/skills/community/typesafe-ai/SKILL.md
```

OMP discovers it through the lightweight adapter:

```text
.omp/skills/typesafe-ai/SKILL.md
```

The Jev runtime implementation lives at:

```text
.omp/extensions/jev/
├── index.ts
├── package.json
└── README.md
```

## Other OMP verification commands

Useful commands after changing routing or model configuration:

```bash
omp config get modelRoles --json
omp config get retry.fallbackChains --json
omp config get task.agentModelOverrides --json
omp config get task.agentAdvisor --json
omp models
```

For details about model routing, agents, and fallback behavior, see:

```text
.omp/README.md
.omp/MODEL_CATALOG.md
.omp/WATCHDOG.yml
```

## Updating the Jev SDK

Before upgrading the SDK, review the current TypeSafe documentation and SDK release notes.

Then update:

```text
.omp/extensions/jev/package.json
```

and reinstall:

```bash
rm -rf .omp/extensions/jev/node_modules
npm install --prefix .omp/extensions/jev
```

After upgrading, start a fresh OMP session and verify at least one `choice`, `noul`, and `score` call.

## Troubleshooting

### `No API key was provided`

Ensure `TYPESAFE_API_KEY` is exported in the same shell/session used to start OMP.

### Jev extension dependency cannot be resolved

Run:

```bash
npm install --prefix .omp/extensions/jev
```

and restart OMP.

### Project configuration is not loaded

Make sure OMP was started from the repository root:

```bash
cd self_agents
omp
```

### Jev call fails but OMP starts normally

This is expected when the TypeSafe API key or network access is unavailable. The Jev client is initialized lazily so a Jev configuration problem does not prevent OMP from starting.
