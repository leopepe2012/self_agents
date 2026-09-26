# Skill Discovery Extension

OMP extension that automatically loads the skill map on session start.

## Overview

This extension hooks into the `session_start` event to execute the skill discovery Python script, which builds a comprehensive map of all available skills in the `.agents/skills/` directory.

## Features

- Automatically runs on every OMP session start
- Cross-platform Python detection (tries `python3` first, falls back to `python`)
- Detailed error reporting via UI notifications
- Builds skill map from `.agents/skills/self/skills-discovery/scripts/build_skill_map.py`

## Installation

```bash
npm install
```

## Development

```bash
# Run type checking
npm run check

# Start OMP with this extension
npm run dev
```

## How It Works

1. On `session_start` event, the extension:
   - Detects the correct Python command for the platform
   - Executes the `build_skill_map.py` script
   - Shows success/error notification to the user

2. The skill map is loaded into the session context, making all skills discoverable by the agent.

## Error Handling

- Python command not found → Falls back from `python3` to `python`
- Script execution failure → Shows detailed error message from stderr/stdout
- Unexpected errors → Catches and displays error message safely

## Dependencies

- `@oh-my-pi/pi-coding-agent` - OMP SDK for extension development
- `@types/node` - Node.js type definitions
- `typescript` - TypeScript compiler for type checking
