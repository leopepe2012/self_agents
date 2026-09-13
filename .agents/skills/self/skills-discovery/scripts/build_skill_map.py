"""Build a small, searchable map of project and user skills at session start."""

import json
import os
import tempfile
from pathlib import Path


def read_metadata(path: Path) -> tuple[str, str] | None:
    """Read only the name and description from a skill's YAML frontmatter."""
    with path.open(encoding="utf-8-sig") as skill:
        if skill.readline().strip() != "---":
            return None
        values: dict[str, str] = {}
        block = ""
        lines: list[str] = []
        for line in skill:
            if line.strip() == "---":
                break
            if block and line.startswith((" ", "\t")):
                lines.append(line.strip())
                continue
            if block:
                values[block] = " ".join(lines)
                block, lines = "", []
            key, separator, raw = line.partition(":")
            if separator and key in ("name", "description"):
                value = raw.strip()
                if value.startswith((">", "|")):
                    block = key
                else:
                    try:
                        values[key] = json.loads(value) if value.startswith('"') else value.strip("'")
                    except json.JSONDecodeError:
                        values[key] = value.strip('"')
        if block:
            values[block] = " ".join(lines)
    name = values.get("name", "").strip() or path.parent.name
    description = values.get("description", "").strip()
    return (name, description) if description else None


def user_skill_roots(home: Path, codex_home: Path) -> list[tuple[Path, str, str]]:
    """Return known Codex, Claude, and OMP skill trees and plugin candidates."""
    claude_cache = Path(os.environ.get("CLAUDE_CODE_PLUGIN_CACHE_DIR", home / ".claude" / "plugins" / "cache"))
    omp_profile = os.environ.get("OMP_PROFILE") or os.environ.get("PI_PROFILE")
    omp_agent = Path(os.environ.get("PI_CODING_AGENT_DIR") or (
        home / ".omp" / "profiles" / omp_profile / "agent" if omp_profile else home / ".omp" / "agent"
    ))
    return [
        (home / ".agents" / "skills", "user", "codex"),
        (codex_home / "skills", "user", "codex"),
        (home / ".claude" / "skills", "user", "claude"),
        (omp_agent / "skills", "user", "omp"),
        (codex_home / "plugins" / "cache", "plugin-cache", "codex"),
        (claude_cache, "plugin-cache", "claude"),
        (home / ".omp" / "plugins" / "node_modules", "plugin-cache", "omp"),
        (home / ".omp" / "plugins" / "cache", "plugin-cache", "omp"),
    ]


def create_map(project: Path, user_roots: list[tuple[Path, str, str]]) -> Path:
    """Write a Markdown index without loading skill bodies into agent context."""
    project = project.resolve()
    roots = [
        (project / ".agents" / "skills", "project", "shared"),
        (project / ".claude" / "skills", "project", "claude"),
        (project / ".codex" / "skills", "project", "codex"),
        (project / ".omp" / "skills", "project", "omp"),
        (project / "skills", "project", "shared"),
    ] + user_roots
    rows: list[tuple[str, str, str, str, str]] = []
    seen: set[Path] = set()
    for root, scope, agent in roots:
        if not root.is_dir():
            continue
        for skill_file in root.rglob("SKILL.md"):
            resolved = skill_file.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            metadata = read_metadata(skill_file)
            if not metadata:
                continue
            folder = skill_file.parent.resolve()
            folder_text = "./" + folder.relative_to(project).as_posix() if scope == "project" else folder.as_posix()
            rows.append((*metadata, scope, agent, folder_text))
    rows.sort(key=lambda row: (row[2] != "project", row[2] == "plugin-cache", row[0].casefold(), row[3], row[4]))
    escape = lambda value: value.replace("|", "\\|").replace("\n", " ")
    content = "# Skill map\n\n| Name | Description | Scope | Agent | Folder |\n| --- | --- | --- | --- | --- |\n"
    content += "".join(f"| {escape(name)} | {escape(description)} | {scope} | {agent} | `{folder}` |\n" for name, description, scope, agent, folder in rows)
    destination = project / ".agents" / "skills" / "skill-map.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.read_text(encoding="utf-8") == content:
        return destination
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent, delete=False) as output:
        output.write(content)
        temporary = Path(output.name)
    try:
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


if __name__ == "__main__":
    project_root = next(parent.parent for parent in Path(__file__).resolve().parents if parent.name == ".agents")
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    path = create_map(project_root, user_skill_roots(Path.home(), codex_home))
    print(f"Skill map loaded: {path.relative_to(project_root).as_posix()}")
