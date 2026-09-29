#!/usr/bin/env python3
"""Test-only workflow lifecycle harness for orchestration smoke tests."""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_VALIDATOR = REPO_ROOT / ".agents" / "scripts" / "validate_runtime_state.py"


class LifecycleError(RuntimeError):
    """Raised when a smoke-test transition violates the workflow contract."""


@dataclass(frozen=True)
class StateDefinition:
    agent: str
    approval_required: bool
    terminal: bool


@dataclass(frozen=True)
class TransitionDefinition:
    source: str
    event: str
    guard: str
    target: str


@dataclass(frozen=True)
class WorkflowDefinition:
    name: str
    initial_state: str
    states: dict[str, StateDefinition]
    transitions: tuple[TransitionDefinition, ...]
    template: dict[str, Any]


def parse_workflow(root: Path, workflow_name: str) -> WorkflowDefinition:
    path = root / ".agents" / "orchestration" / workflow_name / "state-model.md"
    text = path.read_text(encoding="utf-8")

    name_match = re.search(r"`name:\s*([^`\s]+)`", text)
    initial_match = re.search(r"- \*\*Initial state:\*\* `([^`]+)`", text)
    if not name_match or not initial_match:
        raise LifecycleError(f"{path}: missing workflow identity or initial state")
    if name_match.group(1) != workflow_name:
        raise LifecycleError(
            f"{path}: workflow name {name_match.group(1)!r} != {workflow_name!r}"
        )

    states: dict[str, StateDefinition] = {}
    for match in re.finditer(
        r"^\| `([^`]+)` \| `([^`]+)` \| (yes|—) \| (yes|—) \|$",
        text,
        re.MULTILINE,
    ):
        states[match.group(1)] = StateDefinition(
            agent=match.group(2),
            approval_required=match.group(3) == "yes",
            terminal=match.group(4) == "yes",
        )

    transitions: list[TransitionDefinition] = []
    transition_match = re.search(
        r"## Transitions[\s\S]*?"
        r"\| From \| Event \| Guard \| To \|\n"
        r"\|[-| ]+\|\n"
        r"([\s\S]*?)(?=\n## Runtime state template)",
        text,
    )
    if not transition_match:
        raise LifecycleError(f"{path}: missing transition table")

    for line in transition_match.group(1).splitlines():
        match = re.match(
            r"^\| `([^`]+)` \| `([^`]+)` \| `([^`]+)` \| `([^`]+)` \|$",
            line,
        )
        if match:
            transitions.append(
                TransitionDefinition(
                    source=match.group(1),
                    event=match.group(2),
                    guard=match.group(3),
                    target=match.group(4),
                )
            )

    template_match = re.search(
        r"## Runtime state template[\s\S]*?\`\`\`json\n([\s\S]*?)\n\`\`\`",
        text,
    )
    if not template_match:
        raise LifecycleError(f"{path}: missing runtime-state template")

    template = json.loads(template_match.group(1))
    initial_state = initial_match.group(1)
    if initial_state not in states:
        raise LifecycleError(f"{path}: initial state {initial_state!r} is not declared")

    return WorkflowDefinition(
        name=workflow_name,
        initial_state=initial_state,
        states=states,
        transitions=tuple(transitions),
        template=template,
    )


class WorkflowLifecycle:
    """Minimal orchestrator-state simulator used only by smoke tests."""

    def __init__(
        self,
        root: Path,
        workflow_name: str,
        *,
        workflow_id: str | None = None,
        start_time: datetime | None = None,
    ) -> None:
        self.root = root.resolve()
        self.definition = parse_workflow(self.root, workflow_name)
        self.state = copy.deepcopy(self.definition.template)
        self._tick = 0
        self._start_time = start_time or datetime(
            2026, 9, 29, 10, 0, 0, tzinfo=timezone(timedelta(hours=7))
        )

        self.state["workflow_id"] = workflow_id or f"smoke-{workflow_name}"
        self._touch_updated_at()
        self.path = (
            self.root
            / ".agents"
            / "orchestration"
            / "runtime"
            / f"{self.state['workflow_id']}.json"
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.persist()
        self.validate()

    @classmethod
    def resume(cls, root: Path, state_path: Path) -> "WorkflowLifecycle":
        root = root.resolve()
        resolved = state_path if state_path.is_absolute() else root / state_path
        raw = json.loads(resolved.read_text(encoding="utf-8"))
        workflow_name = raw.get("workflow_name")
        if not isinstance(workflow_name, str) or not workflow_name:
            raise LifecycleError("persisted state is missing workflow_name")

        validator_result = cls._run_validator(root, resolved)
        if validator_result.returncode != 0:
            raise LifecycleError(
                "persisted runtime state failed validation before resume:\n"
                + validator_result.stdout
                + validator_result.stderr
            )

        instance = cls.__new__(cls)
        instance.root = root
        instance.definition = parse_workflow(root, workflow_name)
        instance.state = raw
        instance.path = resolved
        instance._tick = len(raw.get("history", []))
        instance._start_time = datetime(
            2026, 9, 29, 10, 0, 0, tzinfo=timezone(timedelta(hours=7))
        )
        return instance

    @staticmethod
    def _run_validator(root: Path, state_path: Path) -> subprocess.CompletedProcess[str]:
        relative = state_path.resolve().relative_to(root)
        return subprocess.run(
            [
                sys.executable,
                str(RUNTIME_VALIDATOR),
                "--root",
                str(root),
                "--state",
                str(relative),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def _touch_updated_at(self) -> str:
        stamp = self._start_time + timedelta(seconds=self._tick)
        value = stamp.isoformat()
        self.state["metadata"]["updated_at"] = value
        return value

    def persist(self) -> None:
        self.path.write_text(json.dumps(self.state, indent=2) + "\n", encoding="utf-8")

    def validate(self) -> None:
        result = self._run_validator(self.root, self.path)
        if result.returncode != 0:
            raise LifecycleError(
                "runtime state failed validation:\n" + result.stdout + result.stderr
            )

    def legal_transitions(self, event: str) -> list[TransitionDefinition]:
        current = self.state["current_state"]
        return [
            transition
            for transition in self.definition.transitions
            if transition.source == current and transition.event == event
        ]

    def transition(
        self,
        event: str,
        *,
        target: str | None = None,
        guard_satisfied: bool = True,
        user_approved: bool = False,
    ) -> dict[str, Any]:
        current = self.state["current_state"]
        current_definition = self.definition.states[current]
        if current_definition.terminal:
            raise LifecycleError(f"terminal state {current!r} cannot transition")

        candidates = self.legal_transitions(event)
        if target is not None:
            candidates = [item for item in candidates if item.target == target]

        if not candidates:
            target_text = f" -> {target}" if target else ""
            raise LifecycleError(
                f"illegal transition from {current!r} via {event!r}{target_text}"
            )
        if len(candidates) > 1:
            targets = sorted(item.target for item in candidates)
            raise LifecycleError(
                f"ambiguous transition from {current!r} via {event!r}; "
                f"select one of targets {targets}"
            )

        transition = candidates[0]
        if not guard_satisfied:
            raise LifecycleError(
                f"guard {transition.guard!r} is not satisfied for "
                f"{current!r}/{event!r}"
            )
        if "explicit_user" in transition.guard and not user_approved:
            raise LifecycleError(
                f"transition {current!r}/{event!r} requires explicit user approval"
            )

        target_definition = self.definition.states[transition.target]
        previous_status = self.state.get("status")

        self.state["previous_state"] = current
        self.state["current_state"] = transition.target
        self.state["active_agent"] = target_definition.agent
        self.state["approval"]["required"] = target_definition.approval_required

        if target_definition.approval_required:
            self.state["approval"]["status"] = "pending"
        elif "explicit_user" in transition.guard and user_approved:
            self.state["approval"]["status"] = "approved"

        terminal_status = {
            "COMPLETED": "completed",
            "DEFERRED": "deferred",
            "CANCELLED": "cancelled",
        }.get(transition.target)
        if terminal_status:
            self.state["status"] = terminal_status
        elif transition.target == "BLOCKED":
            self.state["status"] = "blocked"
        elif previous_status in {"blocked", "completed", "deferred", "cancelled"}:
            self.state["status"] = "running"
        else:
            self.state["status"] = "running"

        self._tick += 1
        updated_at = self._touch_updated_at()
        self.state["history"].append(
            {
                "sequence": len(self.state["history"]) + 1,
                "from_state": current,
                "event": event,
                "guard": transition.guard,
                "to_state": transition.target,
                "at": updated_at,
            }
        )

        self.persist()
        self.validate()
        return self.state
