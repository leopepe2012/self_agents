#!/usr/bin/env python3
"""Fail-closed, read-only validation of implementer/tester and delegated worker dispatch."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path, PurePosixPath

FOUR = ("spec", "implementation_plan", "tasks", "verification_plan")
STATES = {"implementer": {"PREPARE_CODEBASE", "IMPLEMENTATION", "REMEDIATION"},
          "worker": {"IMPLEMENTATION", "REMEDIATION"},
          "tester": {"PRE_IMPLEMENT_TESTING", "TESTING"}}
ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")

def artifact(root, path, label, errors):
    if not isinstance(path, str) or not path or "\\" in path:
        errors.append(f"{label}: nonempty POSIX workspace-relative path required")
        return ""
    p = PurePosixPath(path)
    if p.is_absolute() or p.as_posix() != path or any(s in {"", ".", ".."} for s in path.split("/")):
        errors.append(f"{label}: unsafe path")
        return ""
    target = root / path
    if not target.is_file() or target.is_symlink() or not target.resolve().is_relative_to(root):
        errors.append(f"{label}: missing, symlinked or outside workspace")
        return ""
    try:
        contents = target.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        errors.append(f"{label}: unreadable: {exc}")
        return ""
    if not contents.strip():
        errors.append(f"{label}: empty artifact")
    return contents

def selected_ids(data, key, errors):
    values = data.get(key)
    if not isinstance(values, list) or not values or any(not isinstance(v, str) or not ID.fullmatch(v) for v in values):
        errors.append(f"assignments.{key}: nonempty stable ID list required")
        return []
    if len(values) != len(set(values)):
        errors.append(f"assignments.{key}: duplicates")
    return values

def contains(document, ident):
    return bool(re.search(r"(?<![\w-])" + re.escape(ident) + r"(?![\w-])", document))

def validate_worker_delegation(root, runtime, dispatch, errors):
    """Require explicit state-owner-preserving delegation for a bounded production write."""
    if dispatch.get("delegated_owner") != "implementer" or dispatch.get("execution_mode") != "delegated_production":
        errors.append("worker: explicit implementer delegation and delegated_production mode required")
    boundary = dispatch.get("mutation_boundary")
    if not isinstance(boundary, dict) or any((
        boundary.get("ownership") != "approved_production",
        boundary.get("write_intent") != "production",
        boundary.get("baseline_required") is not True,
        not isinstance(boundary.get("approved_scope_ref"), str) or not boundary["approved_scope_ref"].strip(),
        not isinstance(boundary.get("workspace_baseline_ref"), str) or not boundary["workspace_baseline_ref"].strip(),
    )):
        errors.append("worker: approved_production boundary, approval reference and trustworthy baseline required")
    # Nonempty strings are not proof of trustworthy evidence.
    # Validate the artifact paths; freshness/approval remains the parent's duty.
    if isinstance(boundary, dict):
        for field in ("approved_scope_ref", "workspace_baseline_ref"):
            artifact(root, boundary.get(field), f"mutation_boundary.{field}", errors)
    scope = dispatch.get("worker_scope")
    if not isinstance(scope, dict):
        errors.append("worker_scope: explicit operation, allowed_paths and expected_change required")
        return
    paths = scope.get("allowed_paths")
    if scope.get("operation") not in {"replace", "update", "create"}:
        errors.append("worker_scope.operation: allowed values are replace, update, create")
    if not isinstance(scope.get("expected_change"), str) or not scope["expected_change"].strip():
        errors.append("worker_scope.expected_change: nonempty description required")
    if not isinstance(paths, list) or not 1 <= len(paths) <= 8 or len(paths) != len(set(map(str, paths))):
        errors.append("worker_scope.allowed_paths: 1-8 distinct exact paths required")
        return
    approval = runtime.get("approval")
    if not isinstance(approval, dict):
        approval = {}
    if dispatch.get("current_state") == "REMEDIATION":
        if approval.get("remediation_status") not in {"approved", "granted"}:
            errors.append("worker: approved remediation_status required for delegated remediation")
        approved = approval.get("approved_remediation_scope", [])
    else:
        approved = approval.get("approved_scope", [])
    if not isinstance(approved, list):
        approved = []
    for value in paths:
        if not isinstance(value, str) or not value or "\\" in value:
            errors.append("worker_scope.allowed_paths: unsafe non-POSIX path")
            continue
        p = PurePosixPath(value)
        if p.is_absolute() or p.as_posix() != value or any(x in {"", ".", ".."} for x in value.split("/")):
            errors.append(f"worker_scope.allowed_paths: unsafe path {value!r}")
            continue
        target = root / value
        if target.is_symlink() or not target.resolve().is_relative_to(root):
            errors.append(f"worker_scope.allowed_paths: symlink/outside workspace {value!r}")
        if scope.get("operation") in {"replace", "update"} and not target.is_file():
            errors.append(f"worker_scope.allowed_paths: existing regular file required for {value!r}")
        if scope.get("operation") == "create" and target.exists():
            errors.append(f"worker_scope.allowed_paths: create target already exists {value!r}")
        if value not in approved:
            errors.append(f"worker_scope.allowed_paths: {value!r} not in current approved production scope")

def validate(root, runtime, dispatch):
    errors = []
    root = Path(root).resolve()
    if not isinstance(runtime, dict) or not isinstance(dispatch, dict):
        return ["runtime and dispatch must be JSON objects"]
    role, state = dispatch.get("agent"), dispatch.get("current_state")
    if role not in STATES or state not in STATES.get(role, set()):
        errors.append("agent/current_state: invalid role-state pairing")
    for field in ("workflow_id", "workflow_name", "current_state"):
        if not isinstance(dispatch.get(field), str) or not dispatch[field].strip() or dispatch[field] != runtime.get(field):
            errors.append(f"{field}: does not match runtime")
    owner = "implementer" if role == "worker" else role
    if owner != runtime.get("active_agent"):
        errors.append("agent: does not match runtime.active_agent (or delegated worker owner)")
    if role == "worker":
        validate_worker_delegation(root, runtime, dispatch, errors)
    if role == "worker" and str(runtime.get("status", "")).lower() != "running":
        errors.append("worker: runtime must be running for delegated execution")
    if str(runtime.get("status", "")).lower() in {"blocked", "completed", "cancelled", "deferred"}:
        errors.append("runtime: not dispatchable")
    current = runtime.get("artifacts")
    refs = dispatch.get("artifacts")
    if not isinstance(current, dict) or not isinstance(refs, dict):
        return errors + ["artifacts: runtime and dispatch must contain artifact objects"]
    texts = {}
    for key in FOUR:
        if refs.get(key) is None or refs.get(key) != current.get(key):
            errors.append(f"artifacts.{key}: missing or not current runtime artifact")
        texts[key] = artifact(root, refs.get(key), f"artifacts.{key}", errors)
    approval = runtime.get("approval")
    if not isinstance(approval, dict) or approval.get("status") not in {"approved", "granted"}:
        errors.append("approval: approved/granted runtime status required")
    if not isinstance(approval, dict) or not (approval.get("approved_scope") or approval.get("approved_verification_scope") or approval.get("approved_remediation_scope") or approval.get("approved_remediation_verification_scope")):
        errors.append("approval: nonempty approved scope required")
    assigned = dispatch.get("assignments")
    if not isinstance(assigned, dict):
        return errors + ["assignments: expected object"]
    reqs = selected_ids(assigned, "requirement_ids", errors)
    if role in {"implementer", "worker"}:
        tasks = selected_ids(assigned, "task_ids", errors)
        for ident in tasks:
            if not contains(texts["tasks"], ident):
                errors.append(f"task ID {ident}: not present in tasks")
    if role == "tester":
        token = dispatch.get("cycle_token")
        if not isinstance(token, str) or not token.strip():
            errors.append("cycle_token: required for tester dispatch (stage-return identity)")
        handle = dispatch.get("handle")
        if handle is not None and handle not in {"tracked_task", "resumed_turn"}:
            errors.append("handle: must be tracked_task or resumed_turn when present")
        cases = selected_ids(assigned, "case_ids", errors)
        for ident in cases:
            if not contains(texts["verification_plan"], ident):
                errors.append(f"case ID {ident}: not present in verification_plan")
        key = "pre_test_execution_plan" if state == "PRE_IMPLEMENT_TESTING" else "test_execution_plan"
        if current.get(key) is not None and current[key] != refs.get(key):
            errors.append(f"artifacts.{key}: not current runtime artifact")
        execution = artifact(root, refs.get(key), f"artifacts.{key}", errors)
        for ident in cases:
            if not contains(execution, ident):
                errors.append(f"case ID {ident}: not present in {key}")
        if state == "TESTING":
            artifact(root, refs.get("implementation_or_remediation_report"), "artifacts.implementation_or_remediation_report", errors)
            if dispatch.get("testing_source_state") not in {"IMPLEMENTATION", "REMEDIATION", "TEST_REMEDIATION"}:
                errors.append("testing_source_state: missing or invalid")
        elif dispatch.get("testing_source_state") is not None:
            errors.append("PRE must not supply testing_source_state")
    for ident in reqs:
        if not contains(texts["spec"], ident):
            errors.append(f"requirement ID {ident}: not present in spec")
        if not contains(texts["implementation_plan"], ident):
            errors.append(f"requirement ID {ident}: not traced in implementation_plan")
    return errors

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--runtime", type=Path, required=True)
    p.add_argument("--dispatch", type=Path, required=True)
    args = p.parse_args()
    try:
        errors = validate(args.root, json.loads(args.runtime.read_text(encoding="utf-8")),
                          json.loads(args.dispatch.read_text(encoding="utf-8")))
    except (OSError, ValueError, UnicodeError) as exc:
        errors = [f"cannot load inputs: {exc}"]
    print(json.dumps({"valid": not errors, "dispatch_authorized": False, "errors": errors}, indent=2))
    return bool(errors)

if __name__ == "__main__":
    raise SystemExit(main())
