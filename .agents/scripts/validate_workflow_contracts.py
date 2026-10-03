#!/usr/bin/env python3
"""Validate orchestration workflow/state-model contracts without generating files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
ROOT = DEFAULT_ROOT
ORCHESTRATION_DIR = ROOT / ".agents" / "orchestration"
ORCHESTRATOR_PATH = ORCHESTRATION_DIR / "ORCHESTRATOR.md"

errors: list[str] = []


@dataclass(frozen=True)
class StateRow:
    agent: str
    approval: bool
    terminal: bool


@dataclass
class StateSection:
    agent: str | None
    approval: bool | None
    terminal: bool
    allowed_events: set[str]


@dataclass(frozen=True)
class Transition:
    source: str
    event: str
    guard: str
    target: str


@dataclass
class StateModel:
    path: Path
    name: str | None
    schema_version: int | None
    initial_state: str | None
    terminal_states: set[str]
    state_table: dict[str, StateRow]
    state_sections: dict[str, StateSection]
    transitions: list[Transition]
    runtime_template: dict | None


def show(path: Path | str) -> str:
    try:
        return Path(path).relative_to(ROOT).as_posix()
    except (TypeError, ValueError):
        return str(path)


def fail(path: Path | str, message: str) -> None:
    errors.append(f"{show(path)}: {message}")


def read_text(path: Path) -> str:
    if not path.is_file():
        fail(path, "missing required file")
        return ""
    return path.read_text(encoding="utf-8")


def backtick_values(text: str) -> list[str]:
    return re.findall(r"`([^`]+)`", text)


def parse_state_model(path: Path) -> StateModel:
    text = read_text(path)

    name_match = re.search(r"`name:\s*([^`\s]+)`", text)
    schema_match = re.search(r"`schema_version:\s*(\d+)`", text)
    initial_match = re.search(r"- \*\*Initial state:\*\* `([^`]+)`", text)
    terminal_match = re.search(r"- \*\*Terminal states:\*\* ([^\n]+)", text)

    state_table: dict[str, StateRow] = {}
    table_match = re.search(r"## States\n\n([\s\S]*?)\n\n### `", text)
    if table_match:
        for line in table_match.group(1).splitlines():
            match = re.match(
                r"^\| `([^`]+)` \| `([^`]+)` \| (yes|—) \| (yes|—) \|$",
                line,
            )
            if match:
                state_table[match.group(1)] = StateRow(
                    agent=match.group(2),
                    approval=match.group(3) == "yes",
                    terminal=match.group(4) == "yes",
                )
    else:
        fail(path, "missing states table")

    state_sections: dict[str, StateSection] = {}
    section_pattern = re.compile(
        r"^### `([^`]+)`\n([\s\S]*?)(?=^### `|^## Transitions|\Z)",
        re.MULTILINE,
    )
    for match in section_pattern.finditer(text):
        state = match.group(1)
        body = match.group(2)
        agent_match = re.search(r"- \*\*Agent:\*\* `([^`]+)`", body)
        approval_match = re.search(
            r"- \*\*Approval required:\*\* (yes|no)", body
        )
        allowed_match = re.search(r"- \*\*Allowed events:\*\* ([^\n]+)", body)
        state_sections[state] = StateSection(
            agent=agent_match.group(1) if agent_match else None,
            approval=(approval_match.group(1) == "yes") if approval_match else None,
            terminal=bool(re.search(r"- \*\*Terminal:\*\* yes", body)),
            allowed_events=set(backtick_values(allowed_match.group(1)))
            if allowed_match
            else set(),
        )

    transitions: list[Transition] = []
    transition_match = re.search(
        r"## Transitions[\s\S]*?"
        r"\| From \| Event \| Guard \| To \|\n"
        r"\|[-| ]+\|\n"
        r"([\s\S]*?)(?=\n## Runtime state template)",
        text,
    )
    if transition_match:
        for line in transition_match.group(1).splitlines():
            match = re.match(
                r"^\| `([^`]+)` \| `([^`]+)` \| `([^`]+)` \| `([^`]+)` \|$",
                line,
            )
            if match:
                transitions.append(
                    Transition(
                        source=match.group(1),
                        event=match.group(2),
                        guard=match.group(3),
                        target=match.group(4),
                    )
                )
    else:
        fail(path, "missing transitions table")

    runtime_template = None
    template_match = re.search(
        r"## Runtime state template[\s\S]*?\`\`\`json\n([\s\S]*?)\n\`\`\`",
        text,
    )
    if not template_match:
        fail(path, "missing JSON runtime state template")
    else:
        try:
            runtime_template = json.loads(template_match.group(1))
        except json.JSONDecodeError as exc:
            fail(path, f"invalid runtime state template JSON: {exc}")

    return StateModel(
        path=path,
        name=name_match.group(1) if name_match else None,
        schema_version=int(schema_match.group(1)) if schema_match else None,
        initial_state=initial_match.group(1) if initial_match else None,
        terminal_states=set(backtick_values(terminal_match.group(1)))
        if terminal_match
        else set(),
        state_table=state_table,
        state_sections=state_sections,
        transitions=transitions,
        runtime_template=runtime_template,
    )


def validate_workflow_definition(workflow_dir: Path, model: StateModel) -> None:
    path = workflow_dir / "WORKFLOW.md"
    text = read_text(path)
    if not text:
        return

    name_match = re.search(r"- \*\*Workflow name:\*\* `([^`]+)`", text)
    workflow_name = name_match.group(1) if name_match else None
    if workflow_name != workflow_dir.name:
        fail(path, f"workflow name must be {workflow_dir.name!r}, got {workflow_name!r}")
    if model.name and workflow_name != model.name:
        fail(path, f"workflow name {workflow_name!r} does not match state model {model.name!r}")
    if "[`state-model.md`](./state-model.md)" not in text:
        fail(path, "must reference ./state-model.md as the authoritative state model")


def validate_state_structure(model: StateModel) -> None:
    path = model.path
    table_states = set(model.state_table)
    section_states = set(model.state_sections)

    if not model.name:
        fail(path, "missing state-model name")
    if model.schema_version is None:
        fail(path, "missing schema_version")
    elif model.schema_version < 2:
        fail(path, "schema_version must be >= 2 for the current contract")
    if not model.initial_state:
        fail(path, "missing initial state")
    elif model.initial_state not in table_states:
        fail(path, f"initial state {model.initial_state!r} is not declared")

    if not model.terminal_states:
        fail(path, "must declare at least one terminal state")

    missing_sections = sorted(table_states - section_states)
    extra_sections = sorted(section_states - table_states)
    if missing_sections:
        fail(path, f"states missing detailed sections: {missing_sections}")
    if extra_sections:
        fail(path, f"state sections missing from state table: {extra_sections}")

    for state, row in model.state_table.items():
        section = model.state_sections.get(state)
        if not section:
            continue
        if section.agent != row.agent:
            fail(path, f"{state}: section agent {section.agent!r} != table agent {row.agent!r}")
        if section.approval is None:
            fail(path, f"{state}: missing Approval required metadata")
        elif section.approval != row.approval:
            fail(path, f"{state}: approval metadata disagrees with state table")

        effective_terminal = section.terminal or state in model.terminal_states
        if effective_terminal != row.terminal:
            fail(path, f"{state}: terminal metadata disagrees with state table")

        if row.approval and row.agent != "main":
            fail(path, f"{state}: approval-gated state must be owned by main")

    for state in sorted(model.terminal_states - table_states):
        fail(path, f"terminal state {state!r} is not declared in the state table")

    table_terminals = {state for state, row in model.state_table.items() if row.terminal}
    if table_terminals != model.terminal_states:
        fail(
            path,
            "terminal-state header and state-table terminal flags differ: "
            f"header={sorted(model.terminal_states)}, table={sorted(table_terminals)}",
        )


def validate_transitions(model: StateModel) -> None:
    path = model.path
    states = set(model.state_table)
    events_by_state: dict[str, set[str]] = defaultdict(set)
    seen_rows: set[Transition] = set()

    for transition in model.transitions:
        if transition in seen_rows:
            fail(
                path,
                f"duplicate transition: {transition.source}/{transition.event} -> {transition.target}",
            )
        seen_rows.add(transition)

        if transition.source not in states:
            fail(path, f"transition source {transition.source!r} is not a declared state")
        if transition.target not in states:
            fail(path, f"transition target {transition.target!r} is not a declared state")
        if not transition.guard.strip():
            fail(path, f"{transition.source}/{transition.event}: transition guard is empty")

        events_by_state[transition.source].add(transition.event)

        if transition.source in model.terminal_states:
            fail(path, f"terminal state {transition.source!r} has an outgoing transition")

        source_row = model.state_table.get(transition.source)
        target_row = model.state_table.get(transition.target)

        if (
            source_row
            and source_row.approval
            and transition.event == "approved"
            and "explicit_user" not in transition.guard
        ):
            fail(
                path,
                f"{transition.source}/approved must require explicit user approval in the guard",
            )

        if source_row and source_row.agent == "implementer":
            allowed_targets = {transition.source, "TESTING", "BLOCKED"}
            if transition.target not in allowed_targets:
                fail(
                    path,
                    f"implementer-owned {transition.source} may not transition directly to "
                    f"{transition.target}; production mutation must route through TESTING",
                )

        if transition.event == "tests_passed":
            if not target_row or target_row.agent != "code_reviewer":
                fail(
                    path,
                    f"{transition.source}/tests_passed must route to a code_reviewer-owned state",
                )

        if transition.target == "COMPLETED":
            if not source_row or source_row.agent != "code_reviewer":
                fail(
                    path,
                    f"COMPLETED must be entered from a code_reviewer-owned state, got {transition.source}",
                )

    for state, row in model.state_table.items():
        declared = model.state_sections.get(state, StateSection(None, None, False, set())).allowed_events
        actual = events_by_state.get(state, set())

        if row.terminal:
            if declared:
                fail(path, f"{state}: terminal state declares allowed events {sorted(declared)}")
            if actual:
                fail(path, f"{state}: terminal state has outgoing events {sorted(actual)}")
            continue

        if not actual:
            fail(path, f"{state}: non-terminal state has no outgoing transitions")

        missing = sorted(declared - actual)
        undeclared = sorted(actual - declared)
        if missing:
            fail(path, f"{state}: allowed events without transitions: {missing}")
        if undeclared:
            fail(path, f"{state}: transition events missing from Allowed events: {undeclared}")

    implementer_states = [
        state for state, row in model.state_table.items() if row.agent == "implementer"
    ]
    tester_states = [state for state, row in model.state_table.items() if row.agent == "tester"]
    reviewer_states = [
        state for state, row in model.state_table.items() if row.agent == "code_reviewer"
    ]

    if implementer_states and not tester_states:
        fail(path, "workflow has implementer-owned mutation states but no tester-owned state")
    if implementer_states and not reviewer_states:
        fail(path, "workflow has implementer-owned mutation states but no code_reviewer-owned state")

    for state in implementer_states:
        if not any(
            transition.source == state and transition.target == "TESTING"
            for transition in model.transitions
        ):
            fail(path, f"{state}: implementer-owned state has no successful route to TESTING")


def validate_reachability(model: StateModel) -> None:
    path = model.path
    if not model.initial_state or model.initial_state not in model.state_table:
        return

    adjacency: dict[str, set[str]] = defaultdict(set)
    for transition in model.transitions:
        adjacency[transition.source].add(transition.target)

    reachable = {model.initial_state}
    queue = deque([model.initial_state])
    while queue:
        state = queue.popleft()
        for target in adjacency.get(state, set()):
            if target not in reachable:
                reachable.add(target)
                queue.append(target)

    for state in sorted(set(model.state_table) - reachable):
        fail(path, f"state {state!r} is unreachable from {model.initial_state!r}")
    for terminal in sorted(model.terminal_states - reachable):
        fail(path, f"terminal state {terminal!r} is unreachable from the initial state")


def validate_runtime_template(model: StateModel) -> None:
    path = model.path
    template = model.runtime_template
    if not template:
        return

    required_common = {
        "runtime_schema_version",
        "workflow_id",
        "workflow_name",
        "status",
        "current_state",
        "previous_state",
        "active_agent",
        "request",
        "metadata",
        "history",
    }
    missing = sorted(required_common - set(template))
    if missing:
        fail(path, f"runtime template missing common keys: {missing}")

    if template.get("workflow_name") != model.name:
        fail(
            path,
            f"runtime workflow_name {template.get('workflow_name')!r} != {model.name!r}",
        )
    if template.get("current_state") != model.initial_state:
        fail(
            path,
            f"runtime current_state {template.get('current_state')!r} "
            f"!= initial state {model.initial_state!r}",
        )

    initial_row = model.state_table.get(model.initial_state or "")
    if initial_row and template.get("active_agent") != initial_row.agent:
        fail(
            path,
            f"runtime active_agent {template.get('active_agent')!r} "
            f"!= initial-state agent {initial_row.agent!r}",
        )
    if template.get("runtime_schema_version") != 1:
        fail(path, "runtime template runtime_schema_version must be 1")
    if template.get("status") != "running":
        fail(path, "runtime template status must start as 'running'")

    metadata = template.get("metadata")
    if not isinstance(metadata, dict):
        fail(path, "runtime template metadata must be an object")
    else:
        for key in ("raw_context", "additional_context", "tags", "correlation", "updated_at"):
            if key not in metadata:
                fail(path, f"runtime template metadata missing {key!r}")

    agents = {row.agent for row in model.state_table.values()}
    artifacts = template.get("artifacts")

    if "implementer" in agents:
        if not isinstance(artifacts, dict) or "compile_validation" not in artifacts:
            fail(path, "workflow with implementer states must expose artifacts.compile_validation")
    if "tester" in agents:
        if "testing" not in template:
            fail(path, "workflow with tester states must expose a testing runtime section")
        if not isinstance(artifacts, dict) or "test_report" not in artifacts:
            fail(path, "workflow with tester states must expose artifacts.test_report")
        if not isinstance(artifacts, dict) or "test_execution_plan" not in artifacts:
            fail(path, "workflow with tester states must expose artifacts.test_execution_plan")
    if "code_reviewer" in agents:
        if not isinstance(artifacts, dict) or "review_report" not in artifacts:
            fail(path, "workflow with code_reviewer states must expose artifacts.review_report")
    if any(row.approval for row in model.state_table.values()) and "approval" not in template:
        fail(path, "workflow with approval states must expose an approval runtime section")


def validate_reuse_contract(workflow_dir: Path, model: StateModel) -> None:
    """Check declared evidence gates; dynamic evidence validity remains tester work."""
    shared_contract_text = read_text(ORCHESTRATOR_PATH)
    planner_text = read_text(ROOT / ".agents" / "agent_instructions" / "planner.md")
    state_text = read_text(model.path)
    required_shared_markers = {
        "freshness_policy": "orchestrator missing reuse/freshness declaration",
        "original executed evidence": "orchestrator missing reuse origin declaration",
        "Reuse is invalid": "orchestrator missing reuse invalidation declaration",
        "verification_handoff:": "orchestrator missing verification handoff declaration",
    }
    for marker, message in required_shared_markers.items():
        if marker not in shared_contract_text:
            fail(ORCHESTRATOR_PATH, message)
    if "verification_mapping:" not in planner_text:
        fail(ROOT / ".agents" / "agent_instructions" / "planner.md", "missing verification mapping declaration")
    if "valid `reused` evidence" not in state_text:
        fail(model.path, "missing executed/reused evidence state description")
    for transition in model.transitions:
        if transition.event == "tests_passed" and "valid_evidence" not in transition.guard:
            fail(model.path, "tests_passed guard must require valid evidence")
        if transition.source in {"IMPLEMENTATION", "REMEDIATION"} and transition.event in {"implementation_ready", "fix_ready", "remediation_ready"} and "compile_evidence_valid" not in transition.guard:
            fail(model.path, f"{transition.source}/{transition.event} must require valid compile evidence")


def parse_orchestrator_workflows() -> set[str]:
    text = read_text(ORCHESTRATOR_PATH)
    names: set[str] = set()
    for match in re.finditer(
        r"^\|[^\n]+\| `(wf_[^`]+)` \| \[[^\]]+\]\([^\)]+\) \|$",
        text,
        re.MULTILINE,
    ):
        names.add(match.group(1))
    if not names:
        fail(ORCHESTRATOR_PATH, "could not parse supported workflow catalog")
    return names


def discover_workflows() -> list[Path]:
    if not ORCHESTRATION_DIR.is_dir():
        fail(ORCHESTRATION_DIR, "missing orchestration directory")
        return []

    workflow_dirs = sorted(
        path for path in ORCHESTRATION_DIR.iterdir() if path.is_dir() and path.name.startswith("wf_")
    )
    for directory in workflow_dirs:
        for filename in ("WORKFLOW.md", "state-model.md"):
            if not (directory / filename).is_file():
                fail(directory, f"missing required {filename}")
    return workflow_dirs


def configure_root(root: Path) -> None:
    global ROOT, ORCHESTRATION_DIR, ORCHESTRATOR_PATH
    ROOT = root.resolve()
    ORCHESTRATION_DIR = ROOT / ".agents" / "orchestration"
    ORCHESTRATOR_PATH = ORCHESTRATION_DIR / "ORCHESTRATOR.md"
    errors.clear()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="Repository root to validate. Defaults to the validator's repository.",
    )
    return parser.parse_args()


def main(root: Path = DEFAULT_ROOT) -> int:
    configure_root(root)
    workflow_dirs = discover_workflows()
    discovered_names = {path.name for path in workflow_dirs}
    catalog_names = parse_orchestrator_workflows()

    missing_from_catalog = sorted(discovered_names - catalog_names)
    missing_from_disk = sorted(catalog_names - discovered_names)
    if missing_from_catalog:
        fail(ORCHESTRATOR_PATH, f"workflow directories missing from catalog: {missing_from_catalog}")
    if missing_from_disk:
        fail(ORCHESTRATOR_PATH, f"catalog workflows missing on disk: {missing_from_disk}")

    for workflow_dir in workflow_dirs:
        model = parse_state_model(workflow_dir / "state-model.md")
        if model.name != workflow_dir.name:
            fail(
                model.path,
                f"state-model name must match directory {workflow_dir.name!r}, got {model.name!r}",
            )
        validate_workflow_definition(workflow_dir, model)
        validate_state_structure(model)
        validate_transitions(model)
        validate_reachability(model)
        validate_runtime_template(model)
        validate_reuse_contract(workflow_dir, model)

    if errors:
        print("Workflow contract validation FAILED:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(
        f"Workflow contract validation passed: {len(workflow_dirs)} workflows "
        "have consistent state models, transitions, approvals, and runtime templates."
    )
    return 0


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(main(args.root))
