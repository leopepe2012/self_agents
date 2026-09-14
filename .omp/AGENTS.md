# OMP project context gate

For every project task, identify the repository root (or workspace root outside Git) and load its instructions for the active model before acting. OMP may have shadowed other context files at this directory depth; an injected file is not proof that the selected gate below was loaded. Read only the explicit candidate paths, and do not read a file twice.

1. At the repository root, select the first existing file:
   - Claude/Anthropic model: `CLAUDE.md` only.
   - Other models: `AGENTS.md` only.
2. Only if no eligible root file exists for the active model, check configuration folders:
   - Claude/Anthropic model: `.claude/CLAUDE.md` only.
   - Other models: `.codex/AGENTS.md` only.
   - If still missing, check `CLAUDE.md` directly under `.cursor/`, `.agents/`, and `.agent/` for Claude models; check `AGENTS.md` only for other models.
3. Follow the selected file and its project references. If no gate exists, continue without one. Apply any deeper directory instructions relevant to files you touch.

When delegating, pass the repository root and have each agent select the gate for its own model.
