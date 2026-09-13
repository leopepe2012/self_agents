---
name: skills-discovery
description: Use when a new development prompt arrives to classify the task, generate focused search keywords, and find 2-3 relevant project or user skills before loading their instructions.
---

# Skills discovery

The optional session hook runs `scripts/build_skill_map.py` to write `.agents/skills/skill-map.md`; each agent runtime registers it through its project hook or extension configuration.

At the start of a task, classify the requested action; a prompt may have more than one intent. Pick 3-6 high-signal search terms: the action, its deliverable or failure, and any technology or domain named in the prompt or confirmed in the project. Include close synonyms only when the first search misses a likely skill.

| Intent | Search keywords |
| --- | --- |
| Plan, clarify requirements, explore options | `brainstorming`, `plan`, `writing-plans`, `requirements`, `interview`, `grill`, `exploring`, `architecture`, `specification` |
| Implement, edit, fix, refactor, or test code | `editing`, `implementation`, `debugging`, `bugfix`, `refactoring`, `migration`, `testing`, `clean-code`, `ponytail` |
| Review code or a change | `review`, `code-review`, `pull-request`, `diff`, `audit`, `review-checklist`, `security`, `performance`, `compatibility`, `ponytail` |
| Commit or summarize changes | `commit`, `git`, `review-change`, `summary`, `release-notes` |
| Update documentation or a task list | `document`, `documentation`, `readme`, `changelog`, `task-list`, `checklist` |

Search the map's names and descriptions with targeted text search rather than loading the whole map. Its `Agent` column identifies Codex, Claude, OMP, or shared entries. The hook discovers `SKILL.md` files in project and user skill folders; `plugin-cache` rows are candidates and may include inactive plugins. Check the runtime's available-skill catalog to confirm enabled skills and find skills absent from the map. If the map is missing, stale, or has no plausible match, inspect project- and user-scope skill names, descriptions, and paths before opening full skill files. Rank direct action and deliverable matches above generic keyword matches; prefer project guidance when equally applicable. Read and use the best 2-3 skills, or fewer if fewer apply. Count required companion skills where possible, but honor explicit prerequisites. A keyword match alone does not make a skill applicable: check its trigger and scope before using it.
