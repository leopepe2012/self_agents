#!/usr/bin/env python3
"""Validate machine-readable workflow runtime-state schemas and instances."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# The runtime structural adapter is intentionally subprocess-free (Windows-safe).
_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
from advisor_reconciliation_runtime import advisor_reconciliation_errors
from knowledge_runtime import knowledge_runtime_errors
from workflow_definition import (CURRENT_DEFINITION_VERSION, DEFAULT_DEFINITION_VERSION,
    definition_error, requires_default, default_live_enabled, DELIVERY,
    state_model_name, state_model_states, state_model_template_text)

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
ROOT = DEFAULT_ROOT
ORCHESTRATION_DIR = ROOT / ".agents" / "orchestration"
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
RUNTIME_SCHEMA_VERSION = 1
# Current workflow definition version: Markdown `schema_version` header and template `workflow_definition_version`.
WORKFLOW_DEFINITION_VERSION = CURRENT_DEFINITION_VERSION
PRE_ARTIFACT_SLOTS = ("pre_test_execution_plan", "base_spec_test_manifest", "pre_test_report")

errors: list[str] = []
_schema_cache: dict[Path, dict[str, Any]] = {}


def show(path: Path | str) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except (TypeError, ValueError):
        return str(path)


def fail(path: Path | str, message: str) -> None:
    errors.append(f"{show(path)}: {message}")


def load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        fail(path, "missing required JSON file")
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(path, f"invalid JSON: {exc}")
        return None
    if not isinstance(value, dict):
        fail(path, "top-level JSON value must be an object")
        return None
    return value


def load_schema(path: Path) -> dict[str, Any] | None:
    resolved = path.resolve()
    if resolved in _schema_cache:
        return _schema_cache[resolved]
    schema = load_json(resolved)
    if schema is not None:
        _schema_cache[resolved] = schema
    return schema


def resolve_json_pointer(document: Any, fragment: str, source: Path) -> Any | None:
    if not fragment:
        return document
    if not fragment.startswith("/"):
        fail(source, f"unsupported JSON Schema fragment '#{fragment}'")
        return None

    current = document
    for raw in fragment[1:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or token not in current:
            fail(source, f"unresolvable JSON Schema fragment '#{fragment}'")
            return None
        current = current[token]
    return current


def resolve_ref(schema_path: Path, ref: str) -> tuple[dict[str, Any] | None, Path]:
    if ref.startswith(("http://", "https://")):
        fail(schema_path, f"remote $ref is not supported by repository validator: {ref}")
        return None, schema_path

    file_part, separator, fragment = ref.partition("#")
    target_path = schema_path if not file_part else (schema_path.parent / file_part).resolve()
    document = load_schema(target_path)
    if document is None:
        return None, target_path

    target = resolve_json_pointer(document, fragment if separator else "", target_path)
    if target is not None and not isinstance(target, dict):
        fail(target_path, f"$ref target must be an object: {ref}")
        return None, target_path
    return target, target_path


def type_matches(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def validate_value(
    value: Any,
    schema: dict[str, Any],
    schema_path: Path,
    value_path: str,
) -> None:
    if "$ref" in schema:
        target, target_path = resolve_ref(schema_path, str(schema["$ref"]))
        if target is not None:
            validate_value(value, target, target_path, value_path)

    for item in schema.get("allOf", []):
        if isinstance(item, dict):
            validate_value(value, item, schema_path, value_path)

    if "const" in schema and value != schema["const"]:
        fail(schema_path, f"{value_path}: expected const {schema['const']!r}, got {value!r}")

    if "enum" in schema and value not in schema["enum"]:
        fail(schema_path, f"{value_path}: value {value!r} is not in enum {schema['enum']!r}")

    expected_type = schema.get("type")
    if expected_type is not None:
        allowed = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(type_matches(value, item) for item in allowed):
            fail(schema_path, f"{value_path}: expected type {allowed!r}, got {type(value).__name__}")
            return

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                fail(schema_path, f"{value_path}: missing required property {key!r}")

        properties = schema.get("properties", {})
        if isinstance(properties, dict):
            for key, child_schema in properties.items():
                if key in value and isinstance(child_schema, dict):
                    validate_value(value[key], child_schema, schema_path, f"{value_path}.{key}")

        if schema.get("additionalProperties") is False and isinstance(properties, dict):
            extras = sorted(set(value) - set(properties))
            if extras:
                fail(schema_path, f"{value_path}: unexpected properties {extras}")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            fail(schema_path, f"{value_path}: requires at least {schema['minItems']} items")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                validate_value(item, item_schema, schema_path, f"{value_path}[{index}]")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            fail(schema_path, f"{value_path}: string is shorter than {schema['minLength']}")
        if "pattern" in schema and not re.search(str(schema["pattern"]), value):
            fail(schema_path, f"{value_path}: value {value!r} does not match pattern {schema['pattern']!r}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            fail(schema_path, f"{value_path}: value {value!r} is below minimum {schema['minimum']!r}")


def parse_state_model(path: Path) -> tuple[str | None, dict[str, tuple[str, bool, bool]], dict[str, Any] | None]:
    if not path.is_file():
        fail(path, "missing state model")
        return None, {}, None

    text = path.read_text(encoding="utf-8")
    name = state_model_name(text)
    states = state_model_states(text)
    if states is None:
        fail(path, "missing states table")
        states = {}

    template_text = state_model_template_text(text)
    template = None
    if template_text is None:
        fail(path, "missing JSON runtime state template")
    else:
        try:
            parsed = json.loads(template_text)
            if isinstance(parsed, dict):
                template = parsed
            else:
                fail(path, "runtime state template must be a JSON object")
        except json.JSONDecodeError as exc:
            fail(path, f"invalid runtime state template JSON: {exc}")

    return name, states, template


def workflow_dirs() -> list[Path]:
    if not ORCHESTRATION_DIR.is_dir():
        fail(ORCHESTRATION_DIR, "missing orchestration directory")
        return []
    return sorted(
        path for path in ORCHESTRATION_DIR.iterdir()
        if path.is_dir() and path.name.startswith("wf_")
    )


def workflow_schema_path(workflow_name: str) -> Path:
    return ORCHESTRATION_DIR / workflow_name / "runtime-state.schema.json"


def specific_schema_constraints(schema: dict[str, Any], path: Path) -> dict[str, Any]:
    all_of = schema.get("allOf")
    if not isinstance(all_of, list) or len(all_of) < 2:
        fail(path, "workflow schema must compose common schema with allOf")
        return {}

    if not any(
        isinstance(item, dict) and item.get("$ref") == "../runtime-state.common.schema.json"
        for item in all_of
    ):
        fail(path, "workflow schema must reference ../runtime-state.common.schema.json")

    for item in all_of:
        if isinstance(item, dict) and isinstance(item.get("properties"), dict):
            return item["properties"]

    fail(path, "workflow schema is missing workflow-specific properties")
    return {}


def validate_schema_contracts() -> None:
    common_path = ORCHESTRATION_DIR / "runtime-state.common.schema.json"
    common = load_schema(common_path)
    if common is None:
        return

    if common.get("$schema") != DRAFT_2020_12:
        fail(common_path, f"$schema must be {DRAFT_2020_12!r}")
    version_schema = common.get("properties", {}).get("runtime_schema_version", {})
    if version_schema.get("const") != RUNTIME_SCHEMA_VERSION:
        fail(
            common_path,
            f"runtime_schema_version const must be {RUNTIME_SCHEMA_VERSION}",
        )

    for directory in workflow_dirs():
        model_path = directory / "state-model.md"
        workflow_name, states, template = parse_state_model(model_path)
        schema_path = directory / "runtime-state.schema.json"
        schema = load_schema(schema_path)
        if schema is None:
            continue

        if schema.get("$schema") != DRAFT_2020_12:
            fail(schema_path, f"$schema must be {DRAFT_2020_12!r}")
        if workflow_name != directory.name:
            fail(model_path, f"state-model workflow name must match directory {directory.name!r}")

        props = specific_schema_constraints(schema, schema_path)
        workflow_const = props.get("workflow_name", {}).get("const")
        if workflow_const != directory.name:
            fail(schema_path, f"workflow_name const must be {directory.name!r}")

        schema_states = set(props.get("current_state", {}).get("enum", []))
        model_states = set(states)
        if schema_states != model_states:
            fail(
                schema_path,
                "current_state enum must exactly match state-model states: "
                f"schema={sorted(schema_states)}, model={sorted(model_states)}",
            )

        previous_enum = set(props.get("previous_state", {}).get("enum", []))
        expected_previous = model_states | {None}
        if previous_enum != expected_previous:
            fail(
                schema_path,
                "previous_state enum must contain null plus every state-model state",
            )

        schema_agents = set(props.get("active_agent", {}).get("enum", []))
        model_agents = {agent for agent, _, _ in states.values()}
        if schema_agents != model_agents:
            fail(
                schema_path,
                "active_agent enum must exactly match state-model agents: "
                f"schema={sorted(schema_agents)}, model={sorted(model_agents)}",
            )

        if template is not None:
            validate_value(template, schema, schema_path, "$")
            validate_template_definition(template, model_path)
            validate_semantics(template, directory.name, states, model_path, persisted=False)


def validate_template_definition(template: dict[str, Any], model_path: Path) -> None:
    """Keep the state-model header, embedded template, and this validator on one definition version."""
    if template.get("workflow_definition_version") != WORKFLOW_DEFINITION_VERSION:
        fail(
            model_path,
            f"$.workflow_definition_version: template must declare {WORKFLOW_DEFINITION_VERSION}",
        )
    header = re.search(r"`schema_version:\s*(\d+)`", model_path.read_text(encoding="utf-8"))
    if header is None or int(header.group(1)) != WORKFLOW_DEFINITION_VERSION:
        fail(
            model_path,
            f"state-model schema_version must equal workflow definition version {WORKFLOW_DEFINITION_VERSION}",
        )
    if default_live_enabled():
        from knowledge_bootstrap import fragment
        execution=template.get("execution",{})
        if template.get("workflow_name") in DELIVERY:
            if execution.get("project_knowledge")!=fragment(None):
                fail(model_path,"Delivery template must declare exact uninitialized default knowledge-v2 fragment")
        elif "project_knowledge" in execution:
            fail(model_path,"Excluded workflow template must not enroll project knowledge")
    testing = template.get("testing")
    pre = testing.get("pre_implementation") if isinstance(testing, dict) else None
    if not isinstance(pre, dict) or pre.get("status") != "not_started" or pre.get("source_state") is not None:
        fail(
            model_path,
            "$.testing.pre_implementation: template must start as {status: not_started, source_state: null}",
        )


def validate_definition_policy(state: dict[str, Any], terminal: bool, source_path: Path, *, candidate_v6=False) -> None:
    """Enforce the resume policy for persisted records against the current definition version.

    Terminal records stay readable (historical/read-only) at any version. A nonterminal record must carry the
    current version, so a missing or older one is blocked until explicitly migrated. A migrated record marks
    `legacy_not_run` and must not carry fabricated PRE evidence.
    """
    issue = definition_error(state, terminal, current=DEFAULT_DEFINITION_VERSION if candidate_v6 else WORKFLOW_DEFINITION_VERSION)
    if issue:
        fail(source_path, issue)

    testing = state.get("testing")
    pre = testing.get("pre_implementation") if isinstance(testing, dict) else None
    if isinstance(pre, dict) and pre.get("status") == "legacy_not_run":
        artifacts = state.get("artifacts")
        for slot in PRE_ARTIFACT_SLOTS:
            if isinstance(artifacts, dict) and artifacts.get(slot) is not None:
                fail(
                    source_path,
                    f"$.artifacts.{slot}: testing.pre_implementation.status 'legacy_not_run' requires "
                    "null PRE artifact slots; a migrated record must not carry retrospective PRE evidence",
                )


RESULT_CONTRACT_ID = "result-contract/v1"
INDEX_ENTRY_STRING_KEYS = ("dispatch_id", "agent", "variant", "result_ref", "acceptance_ref")
CONTEXT_HUB_ID = "explorer-evidence/v1"


def context_hub_path_is_safe(value: Any) -> bool:
    """Lexical check only; acceptance separately inspects filesystem ancestors."""
    return (
        isinstance(value, str) and bool(value)
        and not any(char in value for char in ("\\", ":", "\x00"))
        and all(part not in {"", ".", ".."} for part in value.split("/"))
    )


def context_hub_dispatch_errors(value: Any) -> list[str]:
    """Pure checks shared by trusted intake tuples and persisted records."""
    if not isinstance(value, dict):
        return ["dispatch tuple must be an object"]
    issues: list[str] = []
    if not isinstance(value.get("workflow_id"), str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value["workflow_id"]):
        issues.append("workflow_id must be a safe segment")
    if value.get("producer_role") != "explorer":
        issues.append("producer_role must be explorer")
    dispatch = value.get("dispatch")
    if not isinstance(dispatch, dict):
        return issues + ["dispatch must be an object"]
    token = dispatch.get("token")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", token):
        issues.append("dispatch.token must be a safe segment")
    for key in ("question_id", "state"):
        if not isinstance(dispatch.get(key), str) or not dispatch[key].strip():
            issues.append(f"dispatch.{key} must be a nonempty string")
    if dispatch.get("origin") != "root":
        issues.append("dispatch.origin must be root")
    return issues


def context_hub_record_errors(record: Any, workflow_id: Any) -> list[str]:
    """Check DEC-001 shape without filesystem access or global validator state."""
    issues = context_hub_dispatch_errors(record)
    if not isinstance(record, dict):
        return issues
    if record.get("context_hub") != CONTEXT_HUB_ID:
        issues.append("context_hub must be explorer-evidence/v1")
    if record.get("workflow_id") != workflow_id:
        issues.append("workflow_id must match enclosing state")
    dispatch = record.get("dispatch")
    record_id = record.get("record_id")
    if not isinstance(record_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", record_id):
        issues.append("record_id must be a safe segment")
    if not isinstance(dispatch, dict) or record_id != dispatch.get("token"):
        issues.append("record_id must equal dispatch.token")
    expected_ref = f".agents/orchestration/runtime/{workflow_id}-evidence/handoffs/{record_id}.md"
    if record.get("handoff_ref") != expected_ref:
        issues.append("handoff_ref must be the canonical workflow handoff path")
    for key, pattern in (("handoff_sha256", r"[0-9a-f]{64}"), ("head_commit", r"(?:[0-9a-f]{40}|[0-9a-f]{64})")):
        if not isinstance(record.get(key), str) or not re.fullmatch(pattern, record[key]):
            issues.append(f"{key} has invalid digest shape")
    if record.get("accepted_by") != "orchestrator":
        issues.append("accepted_by must be orchestrator")
    sources = record.get("cited_sources")
    if not isinstance(sources, list):
        issues.append("cited_sources must be an array")
    else:
        seen_paths: set[str] = set()
        for source in sources:
            if not isinstance(source, dict):
                issues.append("cited_sources item must be an object")
                continue
            path = source.get("path")
            if not context_hub_path_is_safe(path):
                issues.append("cited_sources.path must be a safe workspace-relative POSIX path")
            elif path in seen_paths:
                issues.append("cited_sources.path must be unique")
            else:
                seen_paths.add(path)
            digest = source.get("sha256")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                issues.append("cited_sources.sha256 has invalid digest shape")
    gaps = record.get("producer_gaps")
    if not isinstance(gaps, list) or any(not isinstance(gap, str) for gap in gaps):
        issues.append("producer_gaps must be an array of strings")
    supersedes = record.get("supersedes")
    if not isinstance(supersedes, list):
        issues.append("supersedes must be an array")
    else:
        seen_ids: set[str] = set()
        for predecessor in supersedes:
            if not isinstance(predecessor, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", predecessor):
                issues.append("supersedes entries must be safe record IDs")
            elif predecessor == record_id or predecessor in seen_ids:
                issues.append("supersedes forbids self and duplicate references")
            else:
                seen_ids.add(predecessor)
    return issues


def validate_agent_output_entries(state: dict[str, Any], source_path: Path) -> None:
    """Result keys take precedence; exact Hub markers add shape/relation checks."""
    metadata = state.get("metadata")
    raw_context = metadata.get("raw_context") if isinstance(metadata, dict) else None
    entries = raw_context.get("agent_outputs") if isinstance(raw_context, dict) else None
    if not isinstance(entries, list):
        return
    accepted: dict[str, dict[str, Any]] = {}
    seen_ids: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        where = f"$.metadata.raw_context.agent_outputs[{index}]"
        if "result_contract" in entry:
            if entry["result_contract"] != RESULT_CONTRACT_ID:
                fail(source_path, f"{where}.result_contract: must be {RESULT_CONTRACT_ID!r}")
            for key in INDEX_ENTRY_STRING_KEYS:
                value = entry.get(key)
                if not isinstance(value, str) or not value.strip():
                    fail(source_path, f"{where}.{key}: result index entry requires a non-empty string")
            continue
        if entry.get("context_hub") != CONTEXT_HUB_ID:
            continue
        issues = context_hub_record_errors(entry, state.get("workflow_id"))
        record_id = entry.get("record_id")
        if isinstance(record_id, str):
            if record_id in seen_ids:
                issues.append("record_id must be unique within workflow")
            seen_ids.add(record_id)
        if not issues:
            for predecessor_id in entry["supersedes"]:
                predecessor = accepted.get(predecessor_id)
                if predecessor is None:
                    issues.append("supersedes must reference an earlier accepted record")
                elif (predecessor["dispatch"]["question_id"] != entry["dispatch"]["question_id"]
                      or predecessor["producer_role"] != entry["producer_role"]):
                    issues.append("supersedes requires the same question_id and producer_role")
        for issue in issues:
            fail(source_path, f"{where}: {issue}")
        if not issues:
            accepted[record_id] = entry


def _validate_semantics(
    state: dict[str, Any],
    workflow_name: str,
    states: dict[str, tuple[str, bool, bool]],
    source_path: Path,
    *,
    persisted: bool,
    candidate_v6: bool = False,
    model_only: bool = False,
) -> None:
    current = state.get("current_state")
    previous = state.get("previous_state")
    active_agent = state.get("active_agent")

    if current not in states:
        fail(source_path, f"$.current_state: unknown state {current!r}")
        return

    expected_agent, approval_required, terminal = states[current]
    if active_agent != expected_agent:
        fail(
            source_path,
            f"$.active_agent: {active_agent!r} does not match {current!r} owner {expected_agent!r}",
        )

    if previous is not None and previous not in states:
        fail(source_path, f"$.previous_state: unknown state {previous!r}")

    approval = state.get("approval")
    if isinstance(approval, dict) and approval.get("required") is not approval_required:
        fail(
            source_path,
            f"$.approval.required: must be {approval_required!r} while current_state is {current!r}",
        )

    status = state.get("status")
    terminal_status = {
        "COMPLETED": "completed",
        "DEFERRED": "deferred",
        "CANCELLED": "cancelled",
    }.get(current)
    if terminal and terminal_status and status != terminal_status:
        fail(
            source_path,
            f"$.status: terminal state {current!r} requires status {terminal_status!r}",
        )

    if persisted:
        validate_definition_policy(state, terminal, source_path, candidate_v6=candidate_v6)
        workflow_id = state.get("workflow_id")
        if not isinstance(workflow_id, str) or not workflow_id.strip():
            fail(source_path, "$.workflow_id: persisted runtime state requires a non-empty string")

        metadata = state.get("metadata")
        updated_at = metadata.get("updated_at") if isinstance(metadata, dict) else None
        if not isinstance(updated_at, str) or not updated_at.strip():
            fail(
                source_path,
                "$.metadata.updated_at: persisted runtime state requires a non-empty string",
            )

        validate_agent_output_entries(state, source_path)
        validate_retired_knowledge(state, source_path)
        validate_projection_log(state, source_path)
        if not model_only:
            # Advisor checkpoint replays its immutable terminal projection; retired
            # observe/enforce ledgers are refused by the same reader.
            for issue in advisor_reconciliation_errors(ROOT, state):
                fail(source_path, f"$.execution.advisor_reconciliation: {issue}")
            if candidate_v6:
                from knowledge_candidate_validation import candidate_errors
                knowledge_issues = candidate_errors(ROOT, state)
            else:
                knowledge_issues = knowledge_runtime_errors(ROOT, state)
            for issue in knowledge_issues:
                fail(source_path, f"$.execution.project_knowledge: {issue}")

    if state.get("workflow_name") != workflow_name:
        fail(
            source_path,
            f"$.workflow_name: expected {workflow_name!r}, got {state.get('workflow_name')!r}",
        )


def validate_retired_knowledge(state: dict[str, Any], source_path: Path) -> None:
    """Refuse a retired profile identity or profile-only field on any knowledge record."""
    execution = state.get("execution")
    knowledge = execution.get("project_knowledge") if isinstance(execution, dict) else None
    if not isinstance(knowledge, dict):
        return
    from workflow_definition import reject_retired_knowledge
    try:
        reject_retired_knowledge(knowledge)
    except ValueError as exc:
        fail(source_path, f"$.execution.project_knowledge: {exc}")


def validate_projection_log(state: dict[str, Any], source_path: Path) -> None:
    """Refuse a sequence gap or malformed publication group in the append-only log."""
    execution = state.get("execution")
    knowledge = execution.get("project_knowledge") if isinstance(execution, dict) else None
    from knowledge_projection import envelope_errors, has_envelope
    if not isinstance(knowledge, dict) or not has_envelope(knowledge):
        return
    for issue in envelope_errors(knowledge):
        fail(source_path, f"$.execution.project_knowledge: {issue}")


def validate_semantics(
    state: dict[str, Any],
    workflow_name: str,
    states: dict[str, tuple[str, bool, bool]],
    source_path: Path,
    *,
    persisted: bool,
    candidate_v6: bool = False,
) -> None:
    _validate_semantics(
        state, workflow_name, states, source_path,
        persisted=persisted, candidate_v6=candidate_v6,
    )


def _validate_persisted_state(path: Path, *, candidate_v6=False, model_only=False) -> None:
    state = load_json(path)
    if state is None:
        return

    workflow_name = state.get("workflow_name")
    if not isinstance(workflow_name, str) or not workflow_name:
        fail(path, "$.workflow_name: missing or invalid workflow name")
        return

    directory = ORCHESTRATION_DIR / workflow_name
    if not directory.is_dir():
        fail(path, f"$.workflow_name: unsupported workflow {workflow_name!r}")
        return

    schema_path = workflow_schema_path(workflow_name)
    schema = load_schema(schema_path)
    if schema is None:
        return

    model_name, states, _ = parse_state_model(directory / "state-model.md")
    if model_name != workflow_name:
        fail(path, f"workflow schema/model mismatch for {workflow_name!r}")
        return

    validate_value(state, schema, schema_path, "$")
    _validate_semantics(
        state, workflow_name, states, path,
        persisted=True, candidate_v6=candidate_v6, model_only=model_only,
    )


def validate_persisted_state(path: Path, *, candidate_v6=False) -> None:
    _validate_persisted_state(path, candidate_v6=candidate_v6)


def validate_model_state(root: Path, state_path: Path) -> list[str]:
    """Return structural diagnostics for a model snapshot JSON file; [] means valid.

    Relative state paths resolve from root. Reuses persisted schema, identity,
    agent-output shape and definition-policy rules, omitting only execution and
    knowledge evidence. Event legality and guards belong to WorkflowLifecycle.
    This is model evidence, never core or native runtime completion evidence.
    Each sequential call has fresh diagnostics/cache and restores validator globals.
    """
    global ROOT, ORCHESTRATION_DIR, errors, _schema_cache
    saved = ROOT, ORCHESTRATION_DIR, errors, _schema_cache
    errors, _schema_cache = [], {}
    try:
        configure_root(root)
        path = state_path if state_path.is_absolute() else ROOT / state_path
        _validate_persisted_state(path.resolve(), model_only=True)
        return errors
    finally:
        ROOT, ORCHESTRATION_DIR, errors, _schema_cache = saved


def configure_root(root: Path) -> None:
    global ROOT, ORCHESTRATION_DIR
    ROOT = root.resolve()
    ORCHESTRATION_DIR = ROOT / ".agents" / "orchestration"
    errors.clear()
    _schema_cache.clear()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="Repository root. Defaults to the validator's repository.",
    )
    parser.add_argument(
        "--state",
        type=Path,
        action="append",
        default=[],
        help="Persisted runtime-state JSON file to validate. May be supplied multiple times.",
    )
    parser.add_argument("--candidate-v6", action="store_true",
                        help="Explicit staged v6 delivery evidence validation; not default resume authority.")
    return parser.parse_args()


def main(root: Path = DEFAULT_ROOT, state_paths: list[Path] | None = None, *, candidate_v6=False) -> int:
    configure_root(root)
    validate_schema_contracts()

    for supplied in state_paths or []:
        path = supplied if supplied.is_absolute() else ROOT / supplied
        validate_persisted_state(path.resolve(), candidate_v6=candidate_v6)

    if errors:
        print("Runtime-state validation FAILED:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    workflow_count = len(workflow_dirs())
    suffix = f" and {len(state_paths or [])} persisted instance(s)" if state_paths else ""
    print(
        f"Runtime-state validation passed: {workflow_count} workflow schemas/templates"
        f"{suffix} are consistent."
    )
    return 0


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(main(args.root, args.state, candidate_v6=args.candidate_v6))
