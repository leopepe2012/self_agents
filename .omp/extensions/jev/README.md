# Jev OMP extension

Project-local OMP extension backed by TypeSafe's official JavaScript/TypeScript SDK.

## Install

From the repository root:

```bash
npm install --prefix .omp/extensions/jev
```

The dependency is pinned to `@typesafe-ai/sdk@0.6.0`. Node.js 20+ is required by the SDK.

## Credentials

Export the API key in the environment that starts OMP:

```bash
export TYPESAFE_API_KEY="..."
omp
```

Do not put the key in `.omp/config.yml`, skill files, agent instructions, or source code.

## Tool

The extension auto-registers `jev_judge`.

- `choice`: criteria is a JSON object, for example `{"pass":null,"fail":null}`.
- `noul`: criteria is optional; when supplied use `{"true":"...","false":"..."}`.
- `score`: criteria is an ordered JSON array with at least two entries.

`state` accepts raw text. If the string is valid JSON it is parsed and sent as structured state.

The TypeSafe client is created lazily on first tool execution, so OMP can start without an API key. The first Jev call will return a clear error until `TYPESAFE_API_KEY` is available.
