#!/usr/bin/env python3
"""Fail-closed, read-only validation of implementer/tester artifact dispatch."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path, PurePosixPath

FOUR = ("spec", "implementation_plan", "tasks", "verification_plan")
STATES = {"implementer": {"PREPARE_CODEBASE", "IMPLEMENTATION", "REMEDIATION"},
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
    if role != runtime.get("active_agent"):
        errors.append("agent: does not match runtime.active_agent")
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
    if not isinstance(approval, dict) or not (approval.get("approved_scope") or approval.get("approved_verification_scope")):
        errors.append("approval: nonempty approved scope required")
    assigned = dispatch.get("assignments")
    if not isinstance(assigned, dict):
        return errors + ["assignments: expected object"]
    reqs = selected_ids(assigned, "requirement_ids", errors)
    if role == "implementer":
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
