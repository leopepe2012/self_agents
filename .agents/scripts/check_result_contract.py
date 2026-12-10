#!/usr/bin/env python3
"""Local acceptance check for `result-contract/v1` results (contract: RESULT_CONTRACT.md).

Reports three separate outcomes (schema, dispatch boundary, transition) and no aggregate flag. It reads only
the named input files, the registry and schemas under the data directory, and tests that the receipt's
`authoritative_gate` exists. It runs no Git command, no subprocess and no workspace scan, and never writes
runtime state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

CONTRACT_ID = "result-contract/v1"
DATA_DIR = Path(".agents/orchestration/result-contract")
ENVELOPE_SCHEMA = "envelope.schema.json"
BEGIN_MARKER = "RESULT_CONTRACT_BEGIN"
END_MARKER = "RESULT_CONTRACT_END"
DISPATCH_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
# Roles of the OMP project gate; the check must not scan the workspace for them.
CANONICAL_ROLES = (
    "req_analyzer", "explorer", "thinker", "planner", "implementer", "worker", "tester", "code_reviewer",
    "uiux_designer",
)
INVOCATION_KINDS = ("workflow", "direct", "nested")
EVENT_RULES = ("required", "forbidden")

EXIT_VALID, EXIT_INVALID, EXIT_REFUSED, EXIT_NOT_VERIFIED = 0, 1, 2, 3


class Refusal(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"code": code, "path": path, "message": message}


# --- keyword subset shared with validate_runtime_state.py (no oneOf/anyOf/if-then) ---------------------

def type_matches(value: Any, expected: str) -> bool:
    kinds = {
        "null": lambda v: v is None, "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list), "string": lambda v: isinstance(v, str),
        "boolean": lambda v: isinstance(v, bool),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    }
    return kinds.get(expected, lambda v: False)(value)


def join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


def validate(value: Any, schema: dict[str, Any], path: str, errors: list[dict[str, str]]) -> None:
    def bad(message: str, at: str = path) -> None:
        errors.append(issue("schema_violation", at, message))

    if "const" in schema and value != schema["const"]:
        bad(f"expected {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        bad(f"value is not one of {schema['enum']!r}")
    expected = schema.get("type")
    if expected is not None:
        allowed = expected if isinstance(expected, list) else [expected]
        if not any(type_matches(value, item) for item in allowed):
            bad(f"expected type {allowed!r}, got {type(value).__name__}")
            return
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                bad("missing required property", join(path, key))
        properties = schema.get("properties", {})
        for key, child in properties.items():
            if key in value:
                validate(value[key], child, join(path, key), errors)
        if schema.get("additionalProperties") is False:
            for key in sorted(set(value) - set(properties)):
                bad("unexpected property", join(path, key))
    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            bad(f"requires at least {schema['minItems']} items")
        if isinstance(schema.get("items"), dict):
            for index, item in enumerate(value):
                validate(item, schema["items"], f"{path}[{index}]", errors)
    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            bad(f"shorter than {schema['minLength']} characters")
        if "pattern" in schema and not re.search(str(schema["pattern"]), value):
            bad(f"does not match pattern {schema['pattern']!r}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            bad(f"below minimum {schema['minimum']!r}")


# --- input handling -------------------------------------------------------------------------------------

def resolve_inside(root: Path, argument: str, what: str) -> Path:
    """Resolve `argument` against the root; refuse a path that leaves it, symlinks included."""
    candidate = Path(argument)
    resolved = Path(os.path.realpath(candidate if candidate.is_absolute() else root / candidate))
    if resolved != root and root not in resolved.parents:
        raise Refusal("input_unreadable", f"{what} path is outside the root: {argument}")
    return resolved


def read_text(path: Path, what: str) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise Refusal("input_unreadable", f"cannot read {what}: {exc}") from exc


def load_json_object(path: Path, what: str, code: str) -> dict[str, Any]:
    try:
        value = json.loads(read_text(path, what))
    except ValueError as exc:
        raise Refusal(code, f"{what} is not valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise Refusal(code, f"{what} must be a JSON object")
    return value


def extract_payload(text: str) -> tuple[Any, list[dict[str, str]]]:
    """Return the payload from a JSON file or from exactly one marker block, else the error."""
    try:
        return json.loads(text), []
    except ValueError:
        pass
    blocks: list[list[str]] = []
    current: list[str] | None = None
    malformed = False
    for line in text.split("\n"):  # not splitlines(): U+0085/U+2028/U+2029 may sit raw inside JSON strings
        marker = line.strip()
        if marker == BEGIN_MARKER:
            malformed = malformed or current is not None
            current = []
        elif marker == END_MARKER:
            malformed = malformed or current is None
            if current is not None:
                blocks.append(current)
            current = None
        elif current is not None:
            current.append(line)
    if current is not None or malformed or not blocks:
        return None, [issue("payload_not_found", "", "no complete RESULT_CONTRACT_BEGIN/END block")]
    if len(blocks) > 1:
        return None, [issue("payload_ambiguous", "", "more than one marker block")]
    try:
        return json.loads("\n".join(blocks[0])), []
    except ValueError as exc:
        return None, [issue("payload_not_found", "", f"marker block is not valid JSON: {exc}")]


# --- registry -------------------------------------------------------------------------------------------

def row_problems(index: int, row: Any, data_dir: Path) -> list[str]:
    if not isinstance(row, dict):
        return [f"row {index}: must be an object"]
    problems: list[str] = []
    where = f"row {index}"
    for key in ("variant", "agent", "schema"):
        if not isinstance(row.get(key), str) or not row[key]:
            problems.append(f"{where}: {key} must be a non-empty string")
    if row.get("agent") not in CANONICAL_ROLES:
        problems.append(f"{where}: agent {row.get('agent')!r} is not a canonical role")
    if row.get("invocation_kind") not in INVOCATION_KINDS:
        problems.append(f"{where}: invocation_kind must be one of {INVOCATION_KINDS}")
    for key in ("current_states", "status"):
        value = row.get(key)
        if value is not None and not (isinstance(value, list) and value and all(isinstance(v, str) for v in value)):
            problems.append(f"{where}: {key} must be null or a non-empty list of strings")
    if row.get("parent_role") is not None and row.get("parent_role") not in CANONICAL_ROLES:
        problems.append(f"{where}: parent_role must be null or a canonical role")
    if row.get("proposed_event") not in EVENT_RULES:
        problems.append(f"{where}: proposed_event must be one of {EVENT_RULES}")
    if not isinstance(row.get("impact_projection"), bool):
        problems.append(f"{where}: impact_projection must be a boolean")
    name = row.get("schema")
    if isinstance(name, str) and name:
        if Path(name).name != name or not (data_dir / name).is_file():
            problems.append(f"{where}: schema {name!r} is not a file in the data directory")
        else:
            try:
                if not isinstance(json.loads((data_dir / name).read_text(encoding="utf-8")), dict):
                    problems.append(f"{where}: schema {name!r} must be a JSON object")
            except (OSError, ValueError) as exc:
                problems.append(f"{where}: schema {name!r} is unreadable: {exc}")
    return problems


def rows_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if any(a[key] != b[key] for key in ("variant", "agent", "invocation_kind", "parent_role")):
        return False
    states_a, states_b = a["current_states"], b["current_states"]
    return states_a is None or states_b is None or bool(set(states_a) & set(states_b))


def registry_problems(root: Path) -> tuple[list[str], list[dict[str, Any]]]:
    data_dir = root / DATA_DIR
    try:
        registry = json.loads((data_dir / "registry.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"registry.json is unreadable: {exc}"], []
    rows = registry.get("rows") if isinstance(registry, dict) else None
    if not isinstance(registry, dict) or registry.get("result_contract") != CONTRACT_ID:
        return [f"registry.json must be an object with result_contract {CONTRACT_ID!r}"], []
    if not isinstance(rows, list) or not rows:
        return ["registry.json rows must be a non-empty list"], []
    problems = [p for index, row in enumerate(rows) for p in row_problems(index, row, data_dir)]
    if not problems:
        for i, first in enumerate(rows):
            for j in range(i + 1, len(rows)):
                if rows_overlap(first, rows[j]):
                    problems.append(f"rows {i} and {j} match the same dispatch")
    try:
        if not isinstance(json.loads((data_dir / ENVELOPE_SCHEMA).read_text(encoding="utf-8")), dict):
            problems.append(f"{ENVELOPE_SCHEMA} must be a JSON object")
    except (OSError, ValueError) as exc:
        problems.append(f"{ENVELOPE_SCHEMA} is unreadable: {exc}")
    return problems, rows


def load_schema(root: Path, name: str) -> dict[str, Any]:
    return json.loads((root / DATA_DIR / name).read_text(encoding="utf-8"))


# --- dispatch record ------------------------------------------------------------------------------------

def required_method(boundary: dict[str, Any]) -> str | None:
    """Boundary-evidence method the dispatch's mutation boundary requires (DEC-004), or None."""
    if boundary["baseline_required"]:
        return "baseline_comparison"
    intent = boundary.get("write_intent")
    return {"none": "tool_history", "support_artifacts": "isolation"}.get(intent) if isinstance(intent, str) else None


def dispatch_problems(dispatch: dict[str, Any]) -> list[str]:
    problems: list[str] = []

    def text(key: str, container: dict[str, Any] = dispatch, label: str = "") -> bool:
        ok = isinstance(container.get(key), str) and bool(container[key])
        if not ok:
            problems.append(f"{label}{key} must be a non-empty string")
        return ok

    if dispatch.get("result_contract") != CONTRACT_ID:
        problems.append(f"result_contract must be {CONTRACT_ID!r}")
    if text("dispatch_id") and not DISPATCH_ID_RE.match(dispatch["dispatch_id"]):
        problems.append("dispatch_id does not match the dispatch_id pattern")
    text("agent")
    text("variant")
    events = dispatch.get("allowed_events")
    if not (isinstance(events, list) and all(isinstance(e, str) for e in events)):
        problems.append("allowed_events must be a list of strings")
    boundary = dispatch.get("mutation_boundary")
    if isinstance(boundary, dict):
        text("ownership", boundary, "mutation_boundary.")
        text("write_intent", boundary, "mutation_boundary.")
        if not isinstance(boundary.get("baseline_required"), bool):
            problems.append("mutation_boundary.baseline_required must be a boolean")
        elif required_method(boundary) is None:
            problems.append(f"write_intent {boundary.get('write_intent')!r} with baseline_required false "
                            "has no boundary-evidence method")
    else:
        problems.append("mutation_boundary must be an object")
    kind = dispatch.get("invocation_kind")
    if kind not in INVOCATION_KINDS:
        problems.append(f"invocation_kind must be one of {INVOCATION_KINDS}")
    for key in ("workflow_id", "current_state"):
        if kind == "workflow":
            text(key)
        elif key in dispatch:
            problems.append(f"{key} is only allowed for a workflow dispatch")
    parent = dispatch.get("parent")
    if kind == "nested":
        if isinstance(parent, dict):
            text("role", parent, "parent.")
            text("id", parent, "parent.")
        else:
            problems.append("a nested dispatch requires parent {role, id}")
    elif parent is not None:
        problems.append("parent is only allowed for a nested dispatch")
    config = dispatch.get("agent_config")
    if config is not None:
        if isinstance(config, dict):
            for key in ("runtime", "model", "repository_root"):
                text(key, config, "agent_config.")
        else:
            problems.append("agent_config must be an object")
    if "receipt_policy" in dispatch and dispatch["receipt_policy"] != "model-gate/v1":
        problems.append("unsupported receipt_policy")
    if dispatch.get("receipt_policy") == "model-gate/v1" and not isinstance(config, dict):
        problems.append("model-gate/v1 requires agent_config")
    assurance = dispatch.get("assurance")
    if assurance is not None:
        if isinstance(assurance, dict):
            for key in ("bundle_sha256", "prompt_sha256"):
                text(key, assurance, "assurance.")
        else:
            problems.append("assurance must be an object")
    return problems


def match_row(dispatch: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    parent_role = dispatch["parent"]["role"] if dispatch["invocation_kind"] == "nested" else None
    matches = [
        row for row in rows
        if row["variant"] == dispatch["variant"] and row["agent"] == dispatch["agent"]
        and row["invocation_kind"] == dispatch["invocation_kind"] and row["parent_role"] == parent_role
        and (row["current_states"] is None or dispatch.get("current_state") in row["current_states"])
    ]
    if not matches:
        raise Refusal("variant_not_registered", "no registry row matches the dispatch "
                      f"(variant {dispatch['variant']!r}, agent {dispatch['agent']!r}, "
                      f"kind {dispatch['invocation_kind']!r})")
    return matches[0]


# --- schema outcome -------------------------------------------------------------------------------------

def presence_errors(payload: dict[str, Any], dispatch: dict[str, Any], row: dict[str, Any]) -> list[dict[str, str]]:
    """Presence rules the keyword subset cannot express; identity comes from the real dispatch record."""
    errors: list[dict[str, str]] = []

    def presence(keys: tuple[str, ...], required: bool, what: str) -> None:
        for key in keys:
            if required and key not in payload:
                errors.append(issue("identity_field_missing", key, f"required for {what}"))
            elif not required and key in payload:
                errors.append(issue("identity_field_forbidden", key, f"not allowed for {what}"))

    kind = dispatch["invocation_kind"]
    presence(("workflow_id", "current_state"), kind == "workflow", f"a {kind} dispatch")
    presence(("parent",), kind == "nested", f"a {kind} dispatch")
    presence(("bundle_sha256", "prompt_sha256"), "assurance" in dispatch,
             "an assured dispatch" if "assurance" in dispatch else "a dispatch without assurance")
    if row["status"] is None:
        if "status" in payload:
            errors.append(issue("status_not_allowed", "status", f"{dispatch['agent']} results carry no status"))
    elif payload.get("status") not in row["status"]:
        errors.append(issue("status_not_allowed", "status", f"status must be one of {row['status']!r}"))
    if row["proposed_event"] == "required" and "proposed_event" not in payload:
        errors.append(issue("proposed_event_missing", "proposed_event", "required for this dispatch"))
    if row["proposed_event"] == "forbidden" and "proposed_event" in payload:
        errors.append(issue("proposed_event_forbidden", "proposed_event", "not allowed for this dispatch"))
    if "executor_agent" in payload and payload["executor_agent"] != dispatch["agent"]:
        errors.append(issue("executor_agent_mismatch", "executor_agent",
                            f"must equal the dispatched agent {dispatch['agent']!r}"))
    return errors


def stage_result_errors(payload, dispatch, result):
    """Check outcome consistency for the newly declared delivery-stage variants.

    The canonical role reports, actual command evidence and ordinary transition
    predicates are still checked by their existing owners, not by this projection.
    A valid failure is not a successful result or transition.
    """
    variant, event = dispatch["variant"], payload.get("proposed_event")
    errors = []

    def bad(detail):
        errors.append(issue("stage_result_inconsistent", "result", detail))

    def nonblank(value):
        return isinstance(value, str) and bool(value.strip())

    if variant == "implementer.prepare":
        compile = result.get("compile_validation")
        if isinstance(compile, dict):
            outcome = compile.get("result")
            if event == "codebase_prepared":
                if (outcome != "passed" or not compile.get("commands")
                        or not nonblank(result.get("codebase_preparation_manifest_ref"))):
                    bad("Preparation success requires executed passed compile and manifest reference")
            elif event == "preparation_blocked" and outcome == "passed":
                # A successful compile may coexist with a manifest blocker.
                gaps = payload.get("gaps")
                if not isinstance(gaps, list) or not any(isinstance(g, dict) and g.get("blocking") is True for g in gaps):
                    bad("Blocked preparation with passed compile requires a blocking gap")
    elif variant in ("tester.pre", "tester.verify"):
        pre = variant == "tester.pre"
        report = result.get("pre_test_report" if pre else "test_report")
        if isinstance(report, dict):
            success = event == ("baseline_ready" if pre else "tests_passed")
            status = report.get("status")
            if not nonblank(report.get("cycle_token")):
                bad("Tester cycle token is empty")
            if success and (status != ("ready" if pre else "passed")
                            or not nonblank(report.get("report_ref"))
                            or (pre and not nonblank(report.get("manifest_ref")))):
                bad("Tester success requires matching status and canonical report references")
            if not success and status in ("ready", "passed"):
                bad("Tester failure cannot carry successful phase status")
    elif variant == "reviewer.review":
        summary = result.get("review_summary")
        findings = result.get("review_findings")
        if isinstance(summary, dict) and isinstance(findings, list):
            assessment = summary.get("assessment")
            if event == "review_accepted" and (assessment not in ("acceptable with warnings", "no blocking findings")
                    or any(isinstance(f, dict) and f.get("level") in ("Critical", "High") for f in findings)):
                bad("Accepted reviewer return contradicts assessment or blocking finding")
            if event == "findings_found" and not findings:
                bad("Findings event requires actual findings")
            if event == "blocked" and assessment != "block":
                bad("Blocked reviewer requires block assessment")
            ids = [f.get("id") for f in findings if isinstance(f, dict)]
            if all(isinstance(i, str) for i in ids) and len(set(ids)) != len(ids):
                bad("Duplicate review finding identity")
    if variant in ("implementer.prepare", "tester.pre", "tester.verify", "reviewer.review"):
        if event in ("codebase_prepared", "baseline_ready", "tests_passed", "review_accepted") and isinstance(payload.get("gaps"), list):
            if any(isinstance(g, dict) and g.get("blocking") is True for g in payload["gaps"]):
                bad("Success event cannot carry a blocking gap")
    return errors


def schema_outcome(payload: Any, dispatch: dict[str, Any], row: dict[str, Any], root: Path) -> list[dict[str, str]]:
    if not isinstance(payload, dict):
        return [issue("payload_not_object", "", "the payload must be a JSON object")]
    if "result_contract" not in payload:
        return [issue("contract_marker_missing", "result_contract", "the result_contract marker is absent")]
    if payload["result_contract"] != CONTRACT_ID:
        return [issue("contract_version_mismatch", "result_contract", f"expected {CONTRACT_ID!r}")]
    errors: list[dict[str, str]] = []
    if "variant" in payload and payload["variant"] != dispatch["variant"]:
        errors.append(issue("variant_mismatch", "variant", f"expected {dispatch['variant']!r}"))
    validate(payload, load_schema(root, ENVELOPE_SCHEMA), "", errors)
    errors.extend(presence_errors(payload, dispatch, row))
    result = payload.get("result")
    if isinstance(result, dict):
        validate(result, load_schema(root, row["schema"]), "result", errors)
    if isinstance(result, dict):
        errors.extend(stage_result_errors(payload, dispatch, result))
    changed = payload.get("changed_paths")
    handoff = result.get("impact_handoff") if isinstance(result, dict) else None
    files = handoff.get("changed_files") if isinstance(handoff, dict) else None
    if (row["impact_projection"] and isinstance(changed, list) and isinstance(files, list)
            and all(isinstance(p, str) for p in changed + files) and set(files) != set(changed)):
        errors.append(issue("impact_changed_files_mismatch", "result.impact_handoff.changed_files",
                            "must equal changed_paths as sets"))
    return errors


# --- dispatch-boundary outcome --------------------------------------------------------------------------

def same_root(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def posix(path: str) -> str:
    return path.replace("\\", "/")


def safe_gate_exists(root: Path, gate: str) -> bool:
    if gate == "not_found":
        return True
    if not gate or Path(gate).is_absolute() or ".." in posix(gate).split("/"):
        return False
    resolved = Path(os.path.realpath(root / gate))
    return root in resolved.parents and resolved.is_file()


class Findings:
    """Boundary reasons; `violated` outranks `not_verified`."""

    def __init__(self) -> None:
        self.reasons: list[tuple[str, str]] = []

    def add(self, level: str, code: str) -> None:
        if (level, code) not in self.reasons:
            self.reasons.append((level, code))

    def outcome(self) -> str:
        levels = {level for level, _ in self.reasons}
        return "violated" if "violated" in levels else "not_verified" if levels else "verified"

    def codes(self) -> list[str]:
        return [code for _, code in self.reasons]


def identity_findings(payload: dict[str, Any], dispatch: dict[str, Any], found: Findings) -> None:
    pairs = [(payload.get(key), dispatch.get(key)) for key in ("invocation_kind", "dispatch_id", "agent")]
    if dispatch["invocation_kind"] == "workflow":
        pairs += [(payload.get(key), dispatch.get(key)) for key in ("workflow_id", "current_state")]
    if dispatch["invocation_kind"] == "nested":
        pairs += [(payload["parent"].get(key), dispatch["parent"][key]) for key in ("role", "id")]
    if "assurance" in dispatch:
        pairs += [(payload.get(key), dispatch["assurance"][key]) for key in ("bundle_sha256", "prompt_sha256")]
    if any(got != want for got, want in pairs):
        found.add("violated", "identity_mismatch")


def receipt_findings(payload: dict[str, Any], dispatch: dict[str, Any], root: Path, found: Findings, observation=None) -> str:
    receipt = payload["context_preflight"]
    before = len(found.reasons)
    if receipt["status"] != "complete":
        found.add("not_verified", "receipt_incomplete")
    config = dispatch.get("agent_config")
    mismatch = receipt["role_instruction"] != f".agents/agent_instructions/{dispatch['agent']}.md"
    if config:
        mismatch = (mismatch or receipt["runtime"] != config["runtime"]
                    or (observation is None and receipt["resolved_model"] != config["model"])
                    or not same_root(receipt["repository_root"], config["repository_root"]))
    if mismatch:
        found.add("not_verified", "receipt_mismatch")
    if not safe_gate_exists(root, receipt["authoritative_gate"]):
        found.add("not_verified", "gate_path_unresolvable")
    return "valid" if len(found.reasons) == before else "invalid"


def context_findings(payload, dispatch, observation, root, found):
    strict = dispatch.get("receipt_policy") == "model-gate/v1"
    def unverified(code):
        if strict:
            found.add("not_verified", code)
        return "not_verified"
    if not isinstance(observation, dict) or observation.get("contract") != "knowledge-core-context-observation/v1":
        return unverified("context_observation_missing")
    from check_knowledge_targets import CheckError, evidence_bytes
    try:
        from capture_context_observation import selected_gate
        if (observation.get("dispatch_id") != dispatch["dispatch_id"]
                or observation.get("workflow_id") != dispatch.get("workflow_id")
                or observation.get("configured_model") != dispatch.get("agent_config", {}).get("model")):
            return unverified("context_observation_mismatch")
        workflow = dispatch["workflow_id"]
        def read_pointer(value):
            if (not isinstance(value, dict) or set(value) != {"ref", "sha256"}
                    or not isinstance(value["ref"], str)
                    or not value["ref"].startswith(f".agents/orchestration/runtime/{workflow}-evidence/")
                    or not isinstance(value["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", value["sha256"])):
                raise ValueError("Invalid context evidence pointer")
            return json.loads(evidence_bytes(root, value["ref"], value["sha256"]))
        dispatch_pointer = observation["dispatch"]
        if read_pointer(dispatch_pointer) != dispatch:
            return unverified("context_observation_mismatch")
        boundary = read_pointer(observation["boundary"])
        chain = observation["native_lifecycle"]
        start = read_pointer(chain["started"])
        terminal = read_pointer(chain["terminal"])
        admission = read_pointer(chain["admission"])
        if (boundary["dispatch"] != dispatch_pointer or boundary["dispatch_id"] != dispatch["dispatch_id"]
                or admission.get("boundary") != observation["boundary"]
                or admission.get("dispatch_id") != dispatch["dispatch_id"]
                or start.get("admission") != chain["admission"]
                or terminal.get("admission") != chain["admission"] or terminal.get("started") != chain["started"]
                or start.get("child_id") != terminal.get("child_id") or start.get("child_id") != observation.get("child_id")
                or start.get("session_sha256") != terminal.get("session_sha256")
                or start.get("session_sha256") != observation.get("session_sha256")):
            return unverified("context_observation_mismatch")
        epochs = observation.get("epochs")
        model = observation.get("final_actual_model")
        if (not isinstance(model, str) or not model or not isinstance(epochs, list) or not epochs
                or any(not isinstance(epoch, dict) for epoch in epochs)
                or epochs[-1].get("model") != model
                or len({epoch["start"] for epoch in epochs}) != len(epochs)
                or [epoch["start"] for epoch in epochs] != sorted(epoch["start"] for epoch in epochs)):
            return unverified("context_observation_invalid")
        receipt = payload["context_preflight"]
        expected = selected_gate(root, model)
        if receipt["resolved_model"] != model or receipt["authoritative_gate"] != expected:
            if strict:
                found.add("not_verified", "gate_selection_mismatch")
        invalid = None
        for index, epoch in enumerate(epochs):
            if epoch.get("selected_gate") != selected_gate(root, epoch.get("model")):
                return unverified("context_observation_invalid")
            action = epoch.get("first_task_action")
            if action is None:
                continue
            call, completed = epoch.get("gate_read_call"), epoch.get("gate_read_result")
            good = epoch.get("selected_gate") == "not_found" or (
                isinstance(call,dict) and isinstance(completed,dict)
                and call.get("toolCallId") == completed.get("toolCallId")
                and call["record_ordinal"] < completed["record_ordinal"] < action["record_ordinal"])
            if not good or epoch.get("verdict") == "gate_read_after_work":
                invalid = index if invalid is None else invalid
        if invalid is not None or observation.get("verdict") == "violated":
            if strict:
                found.add("violated", observation.get("reason") or "gate_read_after_work")
            return "violated"
        if observation.get("verdict") != "evidenced" or observation.get("first_invalid_epoch") is not None:
            return unverified("context_observation_invalid")
        return "evidenced"
    except (CheckError, KeyError, TypeError, ValueError, OSError, AttributeError):
        return unverified("context_observation_invalid")


def evidence_findings(payload: dict[str, Any], dispatch: dict[str, Any], evidence: Any, found: Findings) -> None:
    method = required_method(dispatch["mutation_boundary"])
    if not isinstance(evidence, dict):
        found.add("not_verified", "boundary_evidence_missing")
        return
    if evidence.get("dispatch_id") != dispatch["dispatch_id"]:
        found.add("not_verified", "boundary_evidence_dispatch_mismatch")
        return
    if evidence.get("method") != method:
        # Evidence gathered by another method cannot show a violation either way, so it is unusable, not damning.
        found.add("not_verified", "boundary_evidence_method_mismatch")
        return
    changed = payload["changed_paths"]
    if method == "tool_history":
        if not isinstance(evidence.get("mutation_observed"), bool):
            found.add("not_verified", "boundary_evidence_missing")
        elif evidence["mutation_observed"] or changed:
            found.add("violated", "mutation_conflicts_with_write_intent_none")
    elif method == "isolation":
        isolation = evidence.get("isolation")
        if not (isinstance(isolation, dict) and all(isinstance(isolation.get(k), str) and isolation[k]
                                                    for k in ("tool", "path_scope"))):
            found.add("not_verified", "isolation_evidence_missing")
    else:
        actual, outside = evidence.get("actual_changed_paths"), evidence.get("out_of_scope_paths")
        if not (isinstance(evidence.get("baseline_ref"), str) and evidence["baseline_ref"]
                and isinstance(actual, list) and isinstance(outside, list)
                and all(isinstance(p, str) for p in actual + outside)):
            found.add("not_verified", "boundary_evidence_missing")
            return
        if set(actual) != set(changed):
            found.add("violated", "changed_paths_mismatch")
        if outside:
            found.add("violated", "out_of_scope_paths")


def boundary_outcome(payload: dict[str, Any], dispatch: dict[str, Any], evidence: Any, root: Path,
                     observation=None) -> tuple[Findings, str, str]:
    found = Findings()
    identity_findings(payload, dispatch, found)
    receipt = receipt_findings(payload, dispatch, root, found, observation)
    evidence_findings(payload, dispatch, evidence, found)
    performed = context_findings(payload, dispatch, observation, root, found)
    return found, receipt, performed


# --- driver ---------------------------------------------------------------------------------------------

def build_report(args: argparse.Namespace, root: Path, *, normalize=False, project_payload=None) -> tuple[int, dict[str, Any], dict[str, Any] | None]:
    """Return (exit code, output object, impact handoff to emit)."""
    problems, rows = registry_problems(root)
    if problems:
        raise Refusal("registry_invalid", "; ".join(problems))
    dispatch = load_json_object(resolve_inside(root, args.dispatch, "dispatch"), "dispatch record",
                                "dispatch_record_invalid")
    bad = dispatch_problems(dispatch)
    if bad:
        raise Refusal("dispatch_record_invalid", "; ".join(bad))
    row = match_row(dispatch, rows)
    payload, errors = extract_payload(read_text(resolve_inside(root, args.result, "result"), "result"))
    if normalize:
        payload, errors = normalize_envelope_v1(dispatch, payload, errors)
        if not errors and project_payload is not None:
            payload = project_payload(payload)
    elif project_payload is not None:
        raise Refusal("projection_invalid", "Factual reference projection requires core normalization")
    errors = errors or schema_outcome(payload, dispatch, row, root)
    evidence: Any = None
    if args.boundary_evidence:
        try:
            evidence = json.loads(read_text(resolve_inside(root, args.boundary_evidence, "boundary evidence"),
                                            "boundary evidence"))
        except ValueError:
            evidence = None  # unparseable evidence is unusable, not a refusal

    observation = None
    if getattr(args, "context_observation", None):
        try:
            observation = json.loads(read_text(resolve_inside(root, args.context_observation, "context observation"), "context observation"))
        except ValueError:
            pass
    report: dict[str, Any] = {
        "result_contract": CONTRACT_ID, "dispatch_id": dispatch["dispatch_id"], "variant": dispatch["variant"],
        "schema": {"outcome": "invalid" if errors else "valid", "errors": errors},
    }
    if errors:
        report["dispatch_boundary"] = {"outcome": "not_verified", "reasons": ["schema_invalid"]}
        report["transition"] = {"outcome": "not_evaluated", "proposed_event": None, "in_allowed_events": None}
        report["context_preflight"] = {"receipt": "not_evaluated", "gate_performed": "not_verified"}
        code = EXIT_INVALID
    else:
        found, receipt, performed = boundary_outcome(payload, dispatch, evidence, root, observation)
        event = payload.get("proposed_event")
        report["dispatch_boundary"] = {"outcome": found.outcome(), "reasons": found.codes()}
        report["transition"] = {"outcome": "not_evaluated", "proposed_event": event,
                                "in_allowed_events": event in dispatch["allowed_events"] if event else None}
        report["context_preflight"] = {"receipt": receipt, "gate_performed": performed}
        if isinstance(observation, dict):
            report["context_preflight"].update(first_invalid_epoch=observation.get("first_invalid_epoch"),
                final_actual_model=observation.get("final_actual_model"), fallback_chain=observation.get("fallback_chain", []),
                notes=["model_fallback"] if observation.get("final_actual_model") not in (None, dispatch.get("agent_config", {}).get("model")) else [])
        code = EXIT_VALID if found.outcome() == "verified" else EXIT_NOT_VERIFIED
    report["transition_authorized"] = False
    emit = payload["result"]["impact_handoff"] if code == EXIT_VALID and row["impact_projection"] else None
    return code, report, emit


def normalize_envelope_v1(dispatch, payload, errors=None):
    """Frozen v1 deterministic identity projection; no schema or acceptance authority.

    Keep historical interpretation independent of the currently installed registry.
    Callers must validate the live dispatch and factual result separately.
    """
    errors = list(errors or [])
    if not errors and not isinstance(payload, dict):
        errors = [issue("payload_not_object", "", "the payload must be a JSON object")]
    identity = {key: dispatch[key] for key in
                ("result_contract", "variant", "invocation_kind", "dispatch_id", "agent")}
    identity["executor_agent"] = dispatch["agent"]
    kind = dispatch["invocation_kind"]
    if kind == "workflow":
        identity.update(workflow_id=dispatch["workflow_id"], current_state=dispatch["current_state"])
    elif kind == "nested":
        identity["parent"] = {key: dispatch["parent"][key] for key in ("role", "id")}
    if "assurance" in dispatch:
        if not isinstance(dispatch["assurance"], dict):
            raise Refusal("dispatch_record_invalid", "assurance must be an object when present")
        identity.update({key: dispatch["assurance"][key] for key in ("bundle_sha256", "prompt_sha256")})
    candidate = None
    if not errors:
        # An explicitly supplied identity is evidence, not a value to silently replace.
        identity_fields = set(identity) | {"workflow_id", "current_state", "parent",
                                          "bundle_sha256", "prompt_sha256"}
        for key in sorted(identity_fields & payload.keys()):
            if key not in identity:
                errors.append(issue("identity_field_forbidden", key, "not allowed for this dispatch"))
            elif payload[key] != identity[key]:
                errors.append(issue("identity_mismatch", key, f"expected dispatch identity {identity[key]!r}"))
        if not errors:
            candidate = {**payload, **identity}
    return candidate, errors


def build_envelope(args: argparse.Namespace, root: Path) -> tuple[int, dict[str, Any]]:
    """Construct a schema-checked candidate, never a boundary acceptance.

    Only deterministic envelope identity is derived. Raw facts and original
    inputs remain untouched. The exact input-byte hashes are diagnostic pins,
    not a substitute for native claims, immutable core evidence or a journal.
    """
    if any(getattr(args, key, None) for key in
           ("output", "emit_impact_handoff", "boundary_evidence",
            "context_observation", "validate_registry")):
        raise Refusal("envelope_builder_invalid", "--build-envelope is a read-only candidate builder; "
                      "do not combine it with checker outputs, evidence or registry validation")
    problems, rows = registry_problems(root)
    if problems:
        raise Refusal("registry_invalid", "; ".join(problems))
    try:
        dispatch_raw = resolve_inside(root, args.dispatch, "dispatch").read_bytes()
        result_raw = resolve_inside(root, args.result, "result").read_bytes()
        dispatch_text = dispatch_raw.decode("utf-8-sig")
        result_text = result_raw.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise Refusal("input_unreadable", f"cannot read envelope builder input: {exc}") from exc
    try:
        dispatch = json.loads(dispatch_text)
    except ValueError as exc:
        raise Refusal("dispatch_record_invalid", f"dispatch is not valid JSON: {exc}") from exc
    if not isinstance(dispatch, dict):
        raise Refusal("dispatch_record_invalid", "dispatch must be a JSON object")
    bad = dispatch_problems(dispatch)
    if bad:
        raise Refusal("dispatch_record_invalid", "; ".join(bad))
    row = match_row(dispatch, rows)
    payload, errors = extract_payload(result_text)
    candidate, errors = normalize_envelope_v1(dispatch, payload, errors)
    if not errors:
        errors = schema_outcome(candidate, dispatch, row, root)
    output = {
        "operation": "build-envelope",
        "source": {"dispatch_sha256": hashlib.sha256(dispatch_raw).hexdigest(),
                   "raw_return_sha256": hashlib.sha256(result_raw).hexdigest()},
        "schema": {"outcome": "invalid" if errors else "valid", "errors": errors},
        "dispatch_boundary": {"outcome": "not_verified", "reasons": ["candidate_only"]},
        "transition_authorized": False,
    }
    if not errors:
        output["candidate_envelope"] = candidate
    return (EXIT_INVALID if errors else EXIT_VALID), output


def describe_dispatch(args: argparse.Namespace, root: Path) -> tuple[int, dict[str, Any]]:
    """Generate a producer field template from the actual registry and schemas.

    The template is a description, not a valid return or a transport choice.
    No factual values, success, native claim, or scope authority are inferred.
    """
    if any(getattr(args, key, None) for key in
           ("result", "output", "emit_impact_handoff", "boundary_evidence",
            "context_observation", "validate_registry", "build_envelope")):
        raise Refusal("dispatch_description_invalid", "--describe-dispatch is read-only; supply only --dispatch and --root")
    if not args.dispatch:
        raise Refusal("dispatch_description_invalid", "--describe-dispatch requires --dispatch")
    problems, rows = registry_problems(root)
    if problems:
        raise Refusal("registry_invalid", "; ".join(problems))
    try:
        raw = resolve_inside(root, args.dispatch, "dispatch").read_bytes()
        dispatch = json.loads(raw.decode("utf-8-sig"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise Refusal("dispatch_record_invalid", f"cannot read dispatch description input: {exc}") from exc
    if not isinstance(dispatch, dict):
        raise Refusal("dispatch_record_invalid", "dispatch must be a JSON object")
    bad = dispatch_problems(dispatch)
    if bad:
        raise Refusal("dispatch_record_invalid", "; ".join(bad))
    row = match_row(dispatch, rows)
    identity, errors = normalize_envelope_v1(dispatch, {})
    if errors:
        raise Refusal("dispatch_record_invalid", "cannot derive exact dispatch identity")
    envelope = load_schema(root, ENVELOPE_SCHEMA)
    result_schema = load_schema(root, row["schema"])
    conditional = {"workflow_id", "current_state", "parent", "bundle_sha256", "prompt_sha256"}
    forbidden = conditional - identity.keys()
    required = set(envelope["required"]) | identity.keys()
    for key, allowed in (("status", row["status"] is not None),
                         ("proposed_event", row["proposed_event"] == "required")):
        (required if allowed else forbidden).add(key)
    def shape(schema):
        # Only required fields; never populate actual observations or values.
        if schema.get("type") == "object":
            return {key:shape(schema.get("properties",{}).get(key,{}))
                    for key in schema.get("required",[])}
        if schema.get("type") == "array":
            return {"$actual_array_items":shape(schema.get("items",{}))}
        return {"$actual_value":True}
    facts = {key:shape(result_schema if key=="result" else envelope["properties"][key])
             for key in sorted(required - identity.keys())}
    return EXIT_VALID, {
        "operation":"describe-dispatch",
        "source":{"dispatch_sha256":hashlib.sha256(raw).hexdigest()},
        "registry_row":row,
        "schemas":{"envelope":envelope,"result":result_schema},
        "identity":identity,
        "required_fields":sorted(required),
        "forbidden_fields":sorted(forbidden),
        "allowed_events":dispatch["allowed_events"],
        "factual_field_template":facts,
        "template_is_return":False,
        "transport":"complete envelope unless the orchestrator explicitly selects an eligible fresh core-finalization lane",
        "preparation_compile_reference":"core-only; canonical compile_validation_ref replaces inline compile_validation only under the existing fresh successful preparation guard" if dispatch["variant"]=="implementer.prepare" else None,
        "dispatch_boundary":{"outcome":"not_verified","reasons":["description_only"]},
        "transition_authorized":False,
    }


def write_file(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise Refusal("input_unreadable", f"cannot write {path}: {exc}") from exc


def run(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    root = Path(os.path.realpath(args.root))
    if not root.is_dir():
        raise Refusal("input_unreadable", f"root is not a directory: {args.root}")
    if getattr(args, "describe_dispatch", False):
        return describe_dispatch(args, root)
    if getattr(args, "build_envelope", False):
        if not (args.dispatch and args.result):
            raise Refusal("input_unreadable", "--dispatch and --result are required")
        return build_envelope(args, root)
    if args.validate_registry:
        problems, _ = registry_problems(root)
        return (EXIT_INVALID if problems else EXIT_VALID), {
            "registry": {"outcome": "inconsistent" if problems else "consistent",
                         "errors": [issue("registry_invalid", "", p) for p in problems]}}
    if not (args.dispatch and args.result):
        raise Refusal("input_unreadable", "--dispatch and --result are required")
    # Resolve every output path before any write so a refusal leaves nothing behind.
    targets = [(flag, resolve_inside(root, value, flag)) for flag, value in
               (("--output", args.output), ("--emit-impact-handoff", args.emit_impact_handoff)) if value]
    code, report, emit = build_report(args, root)
    text = json.dumps(report, indent=2) + "\n"
    for flag, path in targets:
        if flag == "--output":
            write_file(path, text)
        elif emit is not None:
            write_file(path, json.dumps(emit, indent=2) + "\n")
    return code, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--dispatch")
    parser.add_argument("--result")
    parser.add_argument("--boundary-evidence")
    parser.add_argument("--context-observation")
    parser.add_argument("--output")
    parser.add_argument("--emit-impact-handoff")
    parser.add_argument("--validate-registry", action="store_true")
    parser.add_argument("--build-envelope", action="store_true",
                        help="derive deterministic identity for a schema-checked candidate; no acceptance or write")
    parser.add_argument("--describe-dispatch", action="store_true",
                        help="derive producer field template and constraints from a named dispatch and canonical schemas; no return or authorization")
    try:
        code, report = run(parser.parse_args(argv))
    except Refusal as refusal:
        code, report = EXIT_REFUSED, {"refused": True, "errors": [{"code": refusal.code, "message": str(refusal)}]}
    sys.stdout.write(json.dumps(report, indent=2) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
