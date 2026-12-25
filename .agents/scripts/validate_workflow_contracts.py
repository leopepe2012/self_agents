#!/usr/bin/env python3
"""Validate orchestration workflow/state-model contracts without generating files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path
from urllib.parse import unquote

# Single source of the workflow definition version; sibling import resolves because the script
# directory is sys.path[0] for standalone execution (tests also run it from .agents/scripts).
from validate_runtime_state import WORKFLOW_DEFINITION_VERSION  # noqa: E402
from workflow_definition import (state_model_name, state_model_states,
                                 state_model_edges, state_model_template_text)

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
ROOT = DEFAULT_ROOT
ORCHESTRATION_DIR = ROOT / ".agents" / "orchestration"
ORCHESTRATOR_PATH = ORCHESTRATION_DIR / "ORCHESTRATOR.md"
TESTING_CONTRACT_PATH = ORCHESTRATION_DIR / "contracts" / "TESTING_CONTRACT.md"

# Contract reload rule (ORCHESTRATOR.md). Both sentences are needed: the first grants the
# exemption, the second states when it is lost; dropping either changes when a contract is re-read.
RELOAD_RULE_MARKERS = (
    'A contract already read in full in the current orchestrator session and byte-identical since that read satisfies "read before action"',
    "A new session, a resumed workflow, context compaction or truncation, or any doubt that the full text is still loaded requires a full read",
)
# Required companion owners per core contract. `*_APPENDIX_*` files are also discovered by pattern
# so an unregistered appendix fails as an orphan; a registered owner without that infix (the RUNTIME
# recovery owner) is found only through this registry and gets the same loading/owner/duplicate checks.
APPENDICES = {
    "PLANNING": (),
    "RUNTIME": ("RUNTIME_RECOVERY_CORRECTION.md",),
    "DISPATCH": ("DISPATCH_APPENDIX_CONTEXT_HUB.md",),
    "TESTING": ("TESTING_APPENDIX_PRE.md", "TESTING_APPENDIX_SCOPED_UNITTEST.md"),
    "RESULT": (),
}
# Retired companion files have no alias; a surviving link to one is reported against its successor.
RETIRED_APPENDIX_SUCCESSORS = {"RUNTIME_APPENDIX_RECOVERY.md": "RUNTIME_RECOVERY_CORRECTION.md"}
LOADING_CONDITION_PREFIX = "**Loading condition:**"
# Shorter lines (headings, fences, list stubs) repeat legitimately between core and appendix.
APPENDIX_DUPLICATE_MIN_CHARS = 80
# Runtime entry points whose links into .agents/orchestration/ must reach a live file and anchor.
ADAPTER_READERS = (".omp/WORKFLOW_ROUTER.md", ".omp/extensions/jev/README.md",
                   ".claude/ORCHESTRATOR.md", ".codex/ORCHESTRATOR.md")

# Cold-read routes: the contracts an uninterrupted run of the route loads besides the guide and, except
# for selection, both files of the workflow. Every live contract is on a route or in ROUTE_EXCLUSIONS.
_DISPATCH_BASE = ("RUNTIME_CONTRACT.md", "DISPATCH_CONTRACT.md", "SUBAGENT_TASK_PROMPT_TEMPLATE.md",
                  "SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md")
ROUTE_OWNERS = {
    "selection": ("PLANNING_CONTRACT.md",),
    "fresh_v6": (*_DISPATCH_BASE, "PLANNING_CONTRACT.md"),
    "pre": (*_DISPATCH_BASE, "TESTING_CONTRACT.md", "RESULT_CONTRACT.md", "TESTING_APPENDIX_PRE.md",
            "TESTING_APPENDIX_SCOPED_UNITTEST.md"),
    "testing": (*_DISPATCH_BASE, "TESTING_CONTRACT.md", "RESULT_CONTRACT.md", "TEST_SCOPE_SELECTOR.md",
                "TESTING_APPENDIX_SCOPED_UNITTEST.md"),
    "review": (*_DISPATCH_BASE, "RESULT_CONTRACT.md", "ADVISOR_RECONCILIATION.md"),
    "recovery": (*_DISPATCH_BASE, "RUNTIME_RECOVERY_CORRECTION.md"),
    "delivery_union": (*_DISPATCH_BASE, "PLANNING_CONTRACT.md", "TESTING_CONTRACT.md", "RESULT_CONTRACT.md",
                       "TESTING_APPENDIX_PRE.md", "TEST_SCOPE_SELECTOR.md", "ADVISOR_RECONCILIATION.md",
                       "TESTING_APPENDIX_SCOPED_UNITTEST.md"),
}
ROUTE_EXCLUSIONS = {
    "DISPATCH_APPENDIX_CONTEXT_HUB.md": "loaded only for optional planner delivery or Context Hub sampling",
    "JEV_OPTIONAL_DISPATCH_PILOT.md": "loaded only for the opted-in shadow assessment",
    "NESTED_DELEGATION_CONTRACT.md": "loaded only for eligible OMP nested delegation",
    "PRE_TEST_PARTITIONER.md": "loaded only to assess a dormant PRE partition",
}
# One committed reference per reported cell, in LF bytes. Change one only in a reviewed change that states
# the reason, the affected files and the values before and after. Computing it from the tree would hide growth.
COLD_READ_REFERENCES = {
    ("selection", None): 45650,
    ("fresh_v6", "wf_feature_development"): 234159,
    ("fresh_v6", "wf_bug_resolving"): 242157,
    ("fresh_v6", "wf_quick_update"): 235776,
    ("pre", "wf_feature_development"): 262622,
    ("pre", "wf_bug_resolving"): 270620,
    ("pre", "wf_quick_update"): 264239,
    ("testing", "wf_feature_development"): 263993,
    ("testing", "wf_bug_resolving"): 271991,
    ("testing", "wf_quick_update"): 265610,
    ("testing", "wf_code_review"): 258136,
    ("review", "wf_feature_development"): 238565,
    ("review", "wf_bug_resolving"): 246563,
    ("review", "wf_quick_update"): 240182,
    ("review", "wf_code_review"): 232708,
    ("recovery", "wf_feature_development"): 263038,
    ("recovery", "wf_bug_resolving"): 271036,
    ("recovery", "wf_quick_update"): 264655,
    ("recovery", "wf_code_review"): 257181,
    ("delivery_union", "wf_feature_development"): 304032,
    ("delivery_union", "wf_bug_resolving"): 312030,
    ("delivery_union", "wf_quick_update"): 305649,
}

errors: list[str] = []

PRE_STATE = "PRE_IMPLEMENT_TESTING"
PRE_EVENTS = frozenset(
    {"baseline_ready", "test_artifact_failure", "pre_testing_blocked", "spec_or_scope_change_required"}
)
PRE_RESUME_EVENT = "resume_pre_testing"
PREPARATION_STATE = "PREPARE_CODEBASE"
PREPARATION_RESUME_EVENT = "resume_codebase_preparation"
PREPARATION_EVENTS = frozenset({"codebase_prepared", "preparation_blocked", "cancelled"})
DELIVERY_WORKFLOWS = frozenset({"wf_feature_development", "wf_bug_resolving", "wf_quick_update"})

# Host cancel (RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action): one user-consented host action from
# every nonterminal state, recorded as `cancelled -> CANCELLED`; an ordinary transition cannot cancel.
# Delivery core phases keep `user_cancelled_at_idle_frontier` only as the retained edge identifier that
# decision drafts and historical replay match; it no longer means an idle-frontier wait.
HOST_CANCEL_EVENT = "cancelled"
HOST_CANCEL_TARGET = "CANCELLED"
HOST_CANCEL_GUARD = "user_cancelled"
CORE_CANCEL_GUARD = "user_cancelled_at_idle_frontier"
CORE_CANCEL_STATES = frozenset({"PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","IMPLEMENTATION","TESTING","CODE_REVIEW","REMEDIATION"})
HOST_CANCEL_LINK = "../contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action"
HOST_CANCEL_BYPASS_RULE = "a regular `transition-publish` cannot cancel"
RETIRED_IDLE_CANCEL_RULES = (
    "Require the recorded idle-frontier cancellation confirmation",
    "At a proven idle frontier, obtain fresh explicit user cancellation",
)


def host_cancel_guard(workflow_name: str, state: str) -> str:
    if workflow_name in DELIVERY_WORKFLOWS and state in CORE_CANCEL_STATES:
        return CORE_CANCEL_GUARD
    return HOST_CANCEL_GUARD


def host_cancel_edge(workflow_name: str, transition) -> bool:
    return ((transition.event, transition.guard, transition.target)
            == (HOST_CANCEL_EVENT, host_cancel_guard(workflow_name, transition.source), HOST_CANCEL_TARGET))

# Required rows, each (source, event, target, guard fragments), derived from the approved
# "Transition rows từ PRE" table. Fragments keep the checks tolerant of guard wording order
# while still pinning the semantics that matter (source of PRE, planning mode, eligibility).
_BASELINE_READY_GUARD = ("pre_test_report_ready", "manifest_recorded")
_PLAN_REVISION_GUARD = ("approved_expected_results_and_public_contracts_unchanged", "no_preparation_or_reconciliation_required")
_PRE_ROWS_COMMON = (
    (PRE_STATE, "test_artifact_failure", PRE_STATE, ("approved_test_only_correction_scope_available",)),
    (PRE_STATE, "pre_testing_blocked", "BLOCKED", ("pre_testing_blocker_recorded_with_resume_target",)),
    (
        "BLOCKED",
        PRE_RESUME_EVENT,
        PRE_STATE,
        (
            "pre_testing_blocker_resolved",
            "resume_target_is_pre_implement_testing",
            "verification_scope_authoritative",
        ),
    ),
)
_PRE_ROWS_IMPLEMENTATION_SOURCE = (
    (PRE_STATE, "baseline_ready", "IMPLEMENTATION", _BASELINE_READY_GUARD + ("pre_source_is_implementation",)),
    ("REMEDIATION_APPROVAL", "approved", "REMEDIATION", ("explicit_user_remediation_approval", "scope_delta_recorded", "production_or_mixed")),
    ("CODE_REVIEW", "findings_found", "REMEDIATION", ("production_or_mixed", "approved_production_scope")),
)
_PRODUCTION_REVISION_GUARD = (
    "pre_revision_delta_within_approved_production_and_verification_scope",
) + _PLAN_REVISION_GUARD
_PREPARATION_ROWS = (
    ("PLAN_REVIEW", "approved", PREPARATION_STATE, ("explicit_user", "production", "verification_scope", "preparation_targets_declared")),
    ("PLAN_REVIEW", "approved", PRE_STATE, ("explicit_user", "production", "verification_scope", "no_preparation_targets_declared")),
    (PREPARATION_STATE, "codebase_prepared", PRE_STATE, ("scaffold_manifest_recorded", "created_surfaces_match_approved_plan", "all_targets_accounted_for", "compile_evidence_valid")),
    (PREPARATION_STATE, "preparation_blocked", "BLOCKED", ("preparation_blocker_recorded_with_resume_target",)),
    ("BLOCKED", PREPARATION_RESUME_EVENT, PREPARATION_STATE, ("preparation_blocker_resolved", "resume_target_is_prepare_codebase")),
)
PRE_ROWS_BY_WORKFLOW: dict[str, tuple] = {
    "wf_feature_development": _PRE_ROWS_COMMON + _PREPARATION_ROWS
    + _PRE_ROWS_IMPLEMENTATION_SOURCE
    + (
        (PRE_STATE, "spec_or_scope_change_required", "PLANNING", ("spec_change_recorded", "pre_source_is_implementation")),
        ("PLANNING", "plan_revision_ready", PRE_STATE, _PRODUCTION_REVISION_GUARD),
    ),
    "wf_bug_resolving": _PRE_ROWS_COMMON + _PREPARATION_ROWS
    + _PRE_ROWS_IMPLEMENTATION_SOURCE
    + (
        (
            PRE_STATE,
            "spec_or_scope_change_required",
            "QUICK_FIX_PLANNING",
            ("spec_change_recorded", "pre_source_is_implementation", "planning_mode_is_quick_fix"),
        ),
        (
            PRE_STATE,
            "spec_or_scope_change_required",
            "FIX_PLANNING",
            ("spec_change_recorded", "pre_source_is_implementation", "planning_mode_is_full"),
        ),
        ("QUICK_FIX_PLANNING", "plan_revision_ready", PRE_STATE, _PRODUCTION_REVISION_GUARD),
        ("FIX_PLANNING", "plan_revision_ready", PRE_STATE, _PRODUCTION_REVISION_GUARD),
        ("COMPLEXITY_ASSESSMENT", "provided_plan_ready", "PLAN_REVIEW", ("planning_mode_recorded",)),
    ),
    "wf_quick_update": _PRE_ROWS_COMMON + _PREPARATION_ROWS
    + _PRE_ROWS_IMPLEMENTATION_SOURCE
    + (
        (PRE_STATE, "spec_or_scope_change_required", "QUICK_PLANNING", ("spec_change_recorded", "pre_source_is_implementation")),
        ("QUICK_PLANNING", "plan_revision_ready", PRE_STATE, _PRODUCTION_REVISION_GUARD + ("quick_eligibility_holds",)),
        # Pin the pre-existing eligibility guards on the CONTEXT_ASSESSMENT and QUICK_PLANNING exits
        # (context_sufficient, quick_plan_ready); other quick-eligibility rows are not pinned here.
        ("CONTEXT_ASSESSMENT", "context_sufficient", "QUICK_PLANNING", ("quick_eligibility_holds",)),
        ("QUICK_PLANNING", "quick_plan_ready", "PLAN_REVIEW", ("quick_eligibility_holds",)),
    ),
    "wf_code_review": _PRE_ROWS_COMMON
    + (
        (
            "REMEDIATION_PLANNING",
            "plan_revision_ready",
            "REMEDIATION",
            ("pre_revision_delta_within_approved_remediation_scope", "approved_expected_results_and_public_contracts_unchanged"),
        ),
        ("REMEDIATION_APPROVAL", "approved", "REMEDIATION", ("explicit_user_approval", "scope_recorded", "production_or_mixed")),
        ("RE_REVIEW", "findings_remain", "REMEDIATION", ("production_or_mixed", "scope_valid")),
    ),
}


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

    name = state_model_name(text)
    schema_match = re.search(r"`schema_version:\s*(\d+)`", text)
    initial_match = re.search(r"- \*\*Initial state:\*\* `([^`]+)`", text)
    terminal_match = re.search(r"- \*\*Terminal states:\*\* ([^\n]+)", text)

    states = state_model_states(text)
    if states is None:
        fail(path, "missing states table")
    state_table = {state: StateRow(*row) for state, row in (states or {}).items()}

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

    edges = state_model_edges(text)
    if edges is None:
        fail(path, "missing transitions table")
    transitions = [Transition(*row) for row in (edges or [])]

    runtime_template = None
    template_text = state_model_template_text(text)
    if template_text is None:
        fail(path, "missing JSON runtime state template")
    else:
        try:
            runtime_template = json.loads(template_text)
        except json.JSONDecodeError as exc:
            fail(path, f"invalid runtime state template JSON: {exc}")

    return StateModel(
        path=path,
        name=name,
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
    elif model.schema_version != WORKFLOW_DEFINITION_VERSION:
        fail(
            path,
            f"schema_version must equal workflow definition version {WORKFLOW_DEFINITION_VERSION}, "
            f"got {model.schema_version}",
        )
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


def validate_transitions(model: StateModel, workflow_name: str) -> None:
    path = model.path
    states = set(model.state_table)
    events_by_state: dict[str, set[str]] = defaultdict(set)
    seen_rows: set[Transition] = set()
    delivery_workflow = workflow_name in DELIVERY_WORKFLOWS
    declaration = "knowledge_declaration_valid"
    reconciliation = "knowledge_targets_reconciled"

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

        # Match whole guard elements so a longer predicate cannot satisfy a knowledge gate.
        if delivery_workflow or workflow_name == "wf_code_review":
            predicates = transition.guard.split("_and_")
            label = f"{transition.source}/{transition.event} -> {transition.target}"
            if delivery_workflow:
                if (transition.source, transition.event) == ("PLAN_REVIEW", "approved"):
                    if predicates.count(declaration) != 1:
                        fail(path, f"{label}: guard must contain {declaration!r} exactly once")
                if transition.target == "COMPLETED" and predicates.count(reconciliation) != 1:
                    fail(path, f"{label}: guard must contain {reconciliation!r} exactly once")
            else:
                for predicate in (declaration, reconciliation):
                    if predicate in predicates:
                        fail(path, f"{label}: guard must not contain {predicate!r}")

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

        host_cancel = host_cancel_edge(workflow_name, transition)
        if transition.event == HOST_CANCEL_EVENT and not host_cancel:
            fail(path, f"{transition.source}/{HOST_CANCEL_EVENT} requires the user-consented host cancel guard "
                       f"{host_cancel_guard(workflow_name, transition.source)!r} and {HOST_CANCEL_TARGET} target")

        if source_row and source_row.agent == "implementer":
            allowed_targets = {transition.source, "TESTING", "BLOCKED"}
            if host_cancel:
                allowed_targets.add(HOST_CANCEL_TARGET)
            if transition.source == PREPARATION_STATE:
                allowed_targets.add(PRE_STATE)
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

    if delivery_workflow:
        validate_host_cancel(model, events_by_state)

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
        if state == PREPARATION_STATE:
            if not any(
                transition.source == state and transition.event == "codebase_prepared" and transition.target == PRE_STATE
                for transition in model.transitions
            ):
                fail(path, f"{state}: must route codebase_prepared to {PRE_STATE}")
            continue
        if not any(
            transition.source == state and transition.target == "TESTING"
            for transition in model.transitions
        ):
            fail(path, f"{state}: implementer-owned state has no successful route to TESTING")


def validate_host_cancel(model: StateModel, events_by_state: dict[str, set[str]]) -> None:
    """Delivery models expose host cancel from every nonterminal and describe it as a host action."""
    path = model.path
    for state, row in model.state_table.items():
        if not row.terminal and HOST_CANCEL_EVENT not in events_by_state.get(state, set()):
            fail(path, f"{state}: nonterminal state lacks the user-consented host cancel edge")
    text = read_text(path)
    if HOST_CANCEL_LINK not in text:
        fail(path, f"missing host cancel action link {HOST_CANCEL_LINK}")
    if HOST_CANCEL_BYPASS_RULE not in " ".join(text.split()).casefold():
        fail(path, "missing rule that a regular transition-publish cannot cancel")
    for rule in RETIRED_IDLE_CANCEL_RULES:
        if rule in text:
            fail(path, f"retired idle-frontier-only cancellation rule: {rule!r}")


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


def validate_pre_implement_testing(model: StateModel, workflow_name: str) -> None:
    """Check the two-phase testing topology: PRE ownership, routing, and approval non-bypass."""
    path = model.path
    pre_row = model.state_table.get(PRE_STATE)
    if pre_row is None:
        fail(path, f"{PRE_STATE} must be declared as a tester-owned state")
        return
    if pre_row.agent != "tester":
        fail(path, f"{PRE_STATE} must be owned by tester, got {pre_row.agent!r}")
    if pre_row.approval or pre_row.terminal:
        fail(path, f"{PRE_STATE} must be a non-approval, non-terminal state")

    for transition in model.transitions:
        source_row = model.state_table.get(transition.source)
        target_row = model.state_table.get(transition.target)
        label = f"{transition.source}/{transition.event}"

        if (transition.source == PRE_STATE and transition.event not in PRE_EVENTS
                and not host_cancel_edge(workflow_name, transition)):
            if transition.event == "tests_passed":
                fail(path, f"{label}: tests_passed may only be emitted from final TESTING, never from {PRE_STATE}")
            else:
                fail(path, f"{label}: event is not permitted from {PRE_STATE}; allowed {sorted(PRE_EVENTS)}")

        if transition.event == "tests_passed" and (
            transition.source == PRE_STATE or not source_row or source_row.agent != "tester"
        ):
            fail(path, f"{label}: tests_passed must originate from a tester-owned final TESTING state")

        if transition.event == "baseline_ready":
            if transition.source != PRE_STATE:
                fail(path, f"{label}: baseline_ready may only be emitted from {PRE_STATE}")
            if not target_row or target_row.agent != "implementer":
                fail(path, f"{label}: baseline_ready must route to an implementer-owned state, got {transition.target}")

        # Initial implementation must follow PRE. Review remediation may go directly
        # to the implementer after approval; final TESTING owns detecting-check updates.
        if target_row and target_row.agent == "implementer" and transition.source != transition.target:
            direct_allowed = (
                transition.source == "BLOCKED"
                or (source_row is not None and source_row.agent == "tester")
                or (transition.source == "PLAN_REVIEW" and transition.target == PREPARATION_STATE)
            )
            remediation_route = transition.target == "REMEDIATION" and transition.source in {
                "CODE_REVIEW", "RE_REVIEW", "REMEDIATION_APPROVAL", "REMEDIATION_PLANNING"
            }
            if not direct_allowed and not remediation_route:
                fail(path, f"{label} -> {transition.target}: initial production mutation must follow {PRE_STATE}")

        if transition.source == "BLOCKED" and transition.target == PRE_STATE and transition.event != PRE_RESUME_EVENT:
            fail(path, f"{label}: a PRE blocker may only resume through {PRE_RESUME_EVENT}")
        if transition.event == PRE_RESUME_EVENT and (
            transition.source != "BLOCKED" or transition.target != PRE_STATE
        ):
            fail(path, f"{label}: {PRE_RESUME_EVENT} must route BLOCKED -> {PRE_STATE}")

    for source, event, target, fragments in PRE_ROWS_BY_WORKFLOW.get(workflow_name, ()):
        matches = [
            transition
            for transition in model.transitions
            if (transition.source, transition.event, transition.target) == (source, event, target)
        ]
        if not matches:
            fail(path, f"missing required transition {source}/{event} -> {target}")
            continue
        for fragment in fragments:
            if not any(fragment in transition.guard for transition in matches):
                fail(path, f"{source}/{event} -> {target}: guard must contain {fragment!r}")

        expected_predicate = {
            PREPARATION_STATE: "preparation_targets_declared",
            PRE_STATE: "no_preparation_targets_declared",
        }.get(target) if (source, event) == ("PLAN_REVIEW", "approved") else None
        if expected_predicate:
            opposite_predicate = (
                "no_preparation_targets_declared"
                if expected_predicate == "preparation_targets_declared"
                else "preparation_targets_declared"
            )
            for transition in matches:
                predicates = transition.guard.split("_and_")
                if expected_predicate not in predicates:
                    fail(
                        path,
                        f"{source}/{event} -> {target}: guard must contain {expected_predicate!r}",
                    )
                if opposite_predicate in predicates:
                    fail(
                        path,
                        f"{source}/{event} -> {target}: guard must not contain {opposite_predicate!r}",
                    )

    blocked_section = model.state_sections.get("BLOCKED")
    if blocked_section and PRE_RESUME_EVENT not in blocked_section.allowed_events:
        fail(path, f"BLOCKED: allowed events must include {PRE_RESUME_EVENT}")

    preparation = model.state_table.get(PREPARATION_STATE)
    if workflow_name == "wf_code_review":
        if preparation is not None:
            fail(path, f"{PREPARATION_STATE} is not part of code-review topology")
        return
    if preparation is None or preparation.agent != "implementer" or preparation.approval or preparation.terminal:
        fail(path, f"{PREPARATION_STATE} must be a non-approval, non-terminal implementer state")
        return
    section = model.state_sections.get(PREPARATION_STATE)
    if section and section.allowed_events != set(PREPARATION_EVENTS):
        fail(path, f"{PREPARATION_STATE}: allowed events must exactly match {sorted(PREPARATION_EVENTS)}")
    if blocked_section and PREPARATION_RESUME_EVENT not in blocked_section.allowed_events:
        fail(path, f"BLOCKED: allowed events must include {PREPARATION_RESUME_EVENT}")
    for transition in model.transitions:
        if transition.event == "codebase_prepared" and (transition.source != PREPARATION_STATE or transition.target != PRE_STATE):
            fail(path, f"{transition.source}/codebase_prepared must route {PREPARATION_STATE} -> {PRE_STATE}")
        if transition.event == "preparation_blocked" and (transition.source != PREPARATION_STATE or transition.target != "BLOCKED"):
            fail(path, f"{transition.source}/preparation_blocked must route {PREPARATION_STATE} -> BLOCKED")
        if transition.event == PREPARATION_RESUME_EVENT and (transition.source != "BLOCKED" or transition.target != PREPARATION_STATE):
            fail(path, f"{PREPARATION_RESUME_EVENT} must route BLOCKED -> {PREPARATION_STATE}")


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

    if template.get("workflow_definition_version") != model.schema_version:
        fail(
            path,
            "runtime template workflow_definition_version "
            f"{template.get('workflow_definition_version')!r} != state-model schema_version {model.schema_version!r}",
        )
    if PRE_STATE in model.state_table:
        template_artifacts = template.get("artifacts")
        for slot in ("pre_test_execution_plan", "base_spec_test_manifest", "pre_test_report"):
            if not isinstance(template_artifacts, dict) or slot not in template_artifacts:
                fail(path, f"workflow with {PRE_STATE} must expose artifacts.{slot}")
        template_testing = template.get("testing")
        if not isinstance(template_testing, dict) or not all(
            key in template_testing for key in ("pre_implementation", "design_budget")
        ):
            fail(path, f"workflow with {PRE_STATE} must expose testing.pre_implementation and testing.design_budget")
    if PREPARATION_STATE in model.state_table:
        template_artifacts = template.get("artifacts")
        if not isinstance(template_artifacts, dict) or "codebase_preparation_manifest" not in template_artifacts:
            fail(path, f"workflow with {PREPARATION_STATE} must expose artifacts.codebase_preparation_manifest")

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
    shared_contract_text = read_text(TESTING_CONTRACT_PATH)
    planner_text = read_text(ROOT / ".agents" / "agent_instructions" / "planner.md")
    state_text = read_text(model.path)
    required_shared_markers = {
        "freshness_policy": "orchestrator missing reuse/freshness declaration",
        "verification_handoff:": "orchestrator missing verification handoff declaration",
    }
    for marker, message in required_shared_markers.items():
        if marker not in shared_contract_text:
            fail(TESTING_CONTRACT_PATH, message)
    if "verification_mapping:" not in planner_text:
        fail(ROOT / ".agents" / "agent_instructions" / "planner.md", "missing verification mapping declaration")
    if "valid `reused` evidence" not in state_text:
        fail(model.path, "missing executed/reused evidence state description")
    for transition in model.transitions:
        if transition.event == "tests_passed" and "valid_evidence" not in transition.guard:
            fail(model.path, "tests_passed guard must require valid evidence")
        if transition.source in {"IMPLEMENTATION", "REMEDIATION"} and transition.event in {"implementation_ready", "fix_ready", "remediation_ready"} and "compile_evidence_valid" not in transition.guard:
            fail(model.path, f"{transition.source}/{transition.event} must require valid compile evidence")


def markdown_lines(text: str):
    """Preserve line positions so a displaced or fenced row cannot become a loading row."""
    fence = ""
    for raw in text.splitlines():
        line = raw.strip()
        marker = re.match(r"(`{3,}|~{3,})", line)
        if fence:
            yield line, True
            if line.rstrip(fence[0]) == "" and len(line) >= len(fence):
                fence = ""
        elif marker:
            fence = marker[1]
            yield line, True
        else:
            yield line, False


def headings(text: str):
    for line, fenced in markdown_lines(text):
        if not fenced and (match := re.match(r"^#{1,6}\s+(.+?)(?:\s+#+)?$", line)):
            yield match[1].strip()


def anchors(text: str) -> set[str]:
    ids = set()
    for title in headings(text):
        slug = re.sub(r"[^\w\s-]", "", title.lower()).replace(" ", "-")
        candidate = slug
        suffix = 0
        while candidate in ids:
            suffix += 1
            candidate = f"{slug}-{suffix}"
        ids.add(candidate)
    for line, fenced in markdown_lines(text):
        if not fenced:
            ids.update(re.findall(r"""(?:\bid=["']|\{#)([\w-]+)""", line))
    return ids


def prose(text: str) -> set[str]:
    paragraphs = set()
    words = []
    for line, fenced in markdown_lines(text + "\n\n"):
        boundary = fenced or not line or line.startswith(("#", "|", "<", "```"))
        if boundary or re.match(r"(?:[-*+]|\d+\.)\s", line):
            paragraph = " ".join(words)
            if len(paragraph) >= APPENDIX_DUPLICATE_MIN_CHARS:
                paragraphs.add(paragraph)
            words.clear()
        if not boundary:
            words.extend(line.split())
    return paragraphs


def reference_targets(text: str) -> dict[str, str]:
    return {match[1].casefold(): match[2] for line, fenced in markdown_lines(text)
            if not fenced and (match := re.match(r"^\[([^]]+)\]:\s+(\S+)", line))}


def line_links(line: str, refs: dict[str, str]):
    for match in re.finditer(r"\[([^]]*)\](?:\(([^)\s]+)\)|\[([^]]*)\])", line):
        target = match[2] or refs.get((match[3] or match[1]).casefold())
        if target and not re.match(r"[a-zA-Z][\w+.-]*:|//", target):
            yield unquote(target)


def links(text: str):
    refs = reference_targets(text)
    for line, fenced in markdown_lines(text):
        if not fenced:
            yield from line_links(line, refs)


def loading_rows(text: str):
    section = table = header = False
    refs = reference_targets(text)
    for line, fenced in markdown_lines(text):
        if not fenced and line.startswith(("## ", "# ")):
            section = line == "## Required contract loading"
        if section and not fenced and line == "| Condition | Required reading before action |":
            header = True
            section = False
            continue
        if header:
            table = not fenced and bool(re.fullmatch(r"\|\s*:?-+:?\s*\|\s*:?-+:?\s*\|", line))
            header = False
            continue
        if not line.startswith("|") or fenced:
            table = False
        if line.startswith("|"):
            # Markdown hides cells beyond the two header columns, so a link there is no required reading.
            _, condition, reading, *_ = [*re.split(r"(?<!\\)\|", line), ""]
            for url in line_links(reading, refs):
                yield url, condition.strip(), table, fenced


def validate_appendices(orchestrator_text: str) -> None:
    for marker in RELOAD_RULE_MARKERS:
        if marker not in orchestrator_text:
            fail(ORCHESTRATOR_PATH, f"missing contract reload rule: {marker!r}")

    directory = TESTING_CONTRACT_PATH.parent
    cores = {family: directory / f"{family}_CONTRACT.md" for family in APPENDICES}
    required = {name for names in APPENDICES.values() for name in names}
    discovered = {p.name for p in directory.glob("*_APPENDIX_*.md") if p.is_file()}
    discovered |= {name for name in required if (directory / name).is_file()}
    registered = {name: family for family, names in APPENDICES.items() for name in names}
    documents = {ORCHESTRATOR_PATH: orchestrator_text}
    for path in (*cores.values(), *(directory / name for name in sorted(discovered))):
        if path.is_file():
            documents[path] = read_text(path)

    rows = defaultdict(list)
    for url, condition, valid, fenced in loading_rows(orchestrator_text):
        target = (ORCHESTRATION_DIR / url.partition("#")[0]).resolve()
        rows[target].append((condition, valid, fenced))
    for path in sorted(directory.glob("*.md")):
        kind = "appendix" if path.name in required | discovered else "contract"
        validate_loading_row(path, kind, rows[path])

    # Operational section citations are not declarations of ownership. Only the owning
    # core declares the complete appendix; other cores may cite specific procedures.
    owners = defaultdict(list)
    for core in cores.values():
        for url in links(documents.get(core, "")):
            if "#" not in url:
                owners[(directory / url).resolve()].append(core)

    for name in sorted(required | discovered):
        path = directory / name
        family = registered.get(name) or name.split("_APPENDIX_", 1)[0]
        if name not in discovered:
            fail(path, "missing required file")
            continue
        if family not in cores:
            fail(path, "unknown appendix owner")
            continue
        core = cores[family]
        if name not in APPENDICES[family] or core not in documents:
            fail(path, "orphan appendix")
            continue
        if sum(name in names for names in APPENDICES.values()) > 1:
            fail(path, "ambiguous appendix owner")
        text = documents[path]
        conditions = [line[len(LOADING_CONDITION_PREFIX):].strip()
                      for line, fenced in markdown_lines(text)
                      if not fenced and line.startswith(LOADING_CONDITION_PREFIX)]
        if len(conditions) != 1 or not conditions[0]:
            fault = "missing" if not conditions else "duplicate" if len(conditions) > 1 else "empty"
            fail(path, f"appendix missing single loading condition: {fault}")

        count = owners[path].count(core)
        if len(owners[path]) > count:
            fail(path, "wrong core appendix link")
            if count:
                fail(path, "ambiguous appendix owner")
        elif not count:
            fail(path, "core contract missing appendix link")
        if count > 1:
            fail(path, "duplicate core appendix link")

        common = set(documents[core].splitlines()).intersection(text.splitlines())
        if any(len(line) >= APPENDIX_DUPLICATE_MIN_CHARS for line in common):
            fail(path, "appendix duplicates core contract text: line")
        elif prose(documents[core]) & prose(text):
            fail(path, "appendix duplicates core contract text: paragraph")

    validate_contract_links(documents, required)


def validate_loading_row(path: Path, kind: str, rows: list[tuple[str, bool, bool]]) -> None:
    """Require one real loading row per live contract, with a condition the reader can act on."""
    hits = [condition for condition, valid, _ in rows if valid]
    if not hits and rows:
        fault = "in fence" if any(row[2] for row in rows) else "outside loading table"
        fail(path, f"{kind} row {fault}")
    elif len(hits) != 1:
        fault = "duplicate" if hits else "missing"
        fail(path, f"{kind} must be linked exactly once in the loading table: {fault}")
    elif not hits[0]:
        fail(path, "empty loading table condition")


def validate_contract_links(documents: dict[Path, str], required: set[str]) -> None:
    directory = TESTING_CONTRACT_PATH.parent
    ids = {}
    reported = set()
    readers = list(ORCHESTRATION_DIR.glob("wf_*/*.md")) + list(directory.glob("*.md"))
    for folder in (".agents/agent_instructions", ".agents/skills", ".omp/agents",
                   ".codex/agents", ".claude/agents", ".agents/maintenance", ".agents/domain"):
        readers.extend((ROOT / folder).rglob("*.md"))
    adapters = [ROOT / relative for relative in ADAPTER_READERS]
    for path in readers + adapters:
        if path not in documents:
            documents[path] = read_text(path)
    for source, text in documents.items():
        for url in links(text):
            file, _, fragment = url.partition("#")
            target = (source.parent / file).resolve() if file else source
            # Fixtures can omit external documentation trees. Follow references into
            # the live contracts, and all links out of an appendix, never snapshots.
            if source in adapters:
                if not target.is_relative_to(ORCHESTRATION_DIR):
                    continue
            elif target.parent != directory and source.name not in required:
                if source.parent != directory or source.name not in {f"{key}_CONTRACT.md" for key in APPENDICES}:
                    continue
            if not target.is_relative_to(ROOT) or not target.is_file():
                problem = "file link"
            elif fragment:
                if target not in ids:
                    ids[target] = anchors(documents[target] if target in documents else read_text(target))
                if fragment in ids[target]:
                    continue
                problem = "fragment"
            else:
                continue
            name = target.name
            if name not in required and source.name not in required:
                if fragment:
                    matches = [item for item in required if directory / item in documents
                               and fragment in anchors(documents[directory / item])]
                    if len(matches) == 1:
                        name = matches[0]
                if name not in required and "_APPENDIX_" in name:
                    name = RETIRED_APPENDIX_SUCCESSORS.get(name) or next(
                        iter(get_close_matches(name, sorted(required), n=1)), name)
            if name in required or source.name in required:
                owner = directory / name if name in required else source
                message = f"stale appendix {problem}"
            else:
                owner, message = source, f"stale contract {problem}: {url}"
            if (owner, message) not in reported:
                fail(owner, message)
                reported.add((owner, message))


def validate_route_membership(workflow_dirs: list[Path]) -> None:
    """Keep cold-read cells complete: a new file or workflow must be routed or excluded with a reason."""
    directory = TESTING_CONTRACT_PATH.parent
    live = {path.name for path in directory.glob("*.md")}
    routed = {name for owners in ROUTE_OWNERS.values() for name in owners}
    for name in sorted(live - routed - set(ROUTE_EXCLUSIONS)):
        fail(directory / name, "unclassified contract: neither on a cold-read route nor excluded with a reason")
    for name in sorted(routed - live):
        fail(directory / name, "missing required file")
    for name, reason in ROUTE_EXCLUSIONS.items():
        if name not in live:
            fail(directory / name, "stale route exclusion: file is absent")
        elif name in routed:
            fail(directory / name, "stale route exclusion: file is on a route")
        if not reason.strip():
            fail(directory / name, "route exclusion needs a reason")
    celled = {workflow for _, workflow in COLD_READ_REFERENCES if workflow}
    discovered = {path.name for path in workflow_dirs}
    for name in sorted(celled ^ discovered):
        fault = "missing on disk" if name in celled else "has no cold-read cell"
        fail(ORCHESTRATION_DIR / name, f"cold-read workflow {fault}")


def report_contract_costs() -> None:
    """Compare fixed cold-read routes, not the files a live session actually read. Size never fails."""
    directory = TESTING_CONTRACT_PATH.parent
    sizes: dict[Path, int] = {}
    for (route, workflow), reference in COLD_READ_REFERENCES.items():
        members = [ORCHESTRATOR_PATH, *(directory / name for name in ROUTE_OWNERS[route])]
        if workflow:
            members += (ORCHESTRATION_DIR / workflow / name for name in ("WORKFLOW.md", "state-model.md"))
        members = list(dict.fromkeys(members))
        for path in members:
            if path not in sizes:
                sizes[path] = len(path.read_bytes().replace(b"\r\n", b"\n"))
        total = sum(sizes[path] for path in members)
        delta = f"{total - reference:+d}"
        row = {"path": route, "workflow": workflow, "members": [show(path) for path in members],
               "total": total, "baseline": reference, "delta": delta}
        print("cold_read_bytes " + json.dumps(row, separators=(",", ":")))
        if total > reference:
            print(f"WARNING cold_read_bytes growth path={route} workflow={workflow or 'null'} delta={delta}")
    coded = re.compile(r"\b(?:Batch [A-Z]\b|Phase \d+|TASK-\d+|[A-Z]\d{2,}[a-z]?|P\d+-F\d+)\b")
    for path in (directory / f"{family}_CONTRACT.md" for family in APPENDICES):
        for title in headings(read_text(path)):
            if coded.search(title):
                print(f"WARNING delivery-code core heading {show(path)}: {title}")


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
    global ROOT, ORCHESTRATION_DIR, ORCHESTRATOR_PATH, TESTING_CONTRACT_PATH
    ROOT = root.resolve()
    ORCHESTRATION_DIR = ROOT / ".agents" / "orchestration"
    ORCHESTRATOR_PATH = ORCHESTRATION_DIR / "ORCHESTRATOR.md"
    TESTING_CONTRACT_PATH = ORCHESTRATION_DIR / "contracts" / "TESTING_CONTRACT.md"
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
    core = read_text(ORCHESTRATOR_PATH)
    for name in (
        "PLANNING_CONTRACT.md",
        "RUNTIME_CONTRACT.md",
        "DISPATCH_CONTRACT.md",
        "TESTING_CONTRACT.md",
        "RESULT_CONTRACT.md",
        "ADVISOR_RECONCILIATION.md",
        "TEST_SCOPE_SELECTOR.md",
    ):
        path = ORCHESTRATION_DIR / "contracts" / name
        if not path.is_file():
            fail(path, "missing required canonical contract")
        elif f"./contracts/{name}" not in core:
            fail(ORCHESTRATOR_PATH, f"missing required contract load link: {name}")
    validate_appendices(core)
    workflow_dirs = discover_workflows()
    validate_route_membership(workflow_dirs)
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
        validate_transitions(model, workflow_dir.name)
        validate_pre_implement_testing(model, workflow_dir.name)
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
    report_contract_costs()
    return 0


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(main(args.root))
