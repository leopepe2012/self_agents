"""Historical lease identity reader and per-workflow lifecycle integrity checks."""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from check_knowledge_targets import (
    CheckError, optional_regular_path, valid_workflow_id, digest_bytes,
    evidence_bytes, read_optional_bytes,
)

REF = ".agents/orchestration/runtime/.knowledge-core-worktree-lease.json"
OCCUPANT = ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json"


def retain_exact(root, ref, raw):
    existing = read_optional_bytes(root, ref)
    if existing is not None:
        if existing != raw:
            raise CheckError("evidence_conflict", "Retained evidence differs: " + ref)
        return
    from knowledge_bootstrap import _temporary, _sync_dir
    target = root / ref
    temporary = _temporary(target.parent, raw)
    try:
        try:
            os.link(temporary, target)
        except FileExistsError:
            pass
        if evidence_bytes(root, ref) != raw:
            raise CheckError("evidence_conflict", "Retained evidence differs: " + ref)
        _sync_dir(target.parent)
    finally:
        temporary.unlink(missing_ok=True)


def same_directory(left, right):
    """Mirror knowledge-core-task-guard.mjs sameDirectory; Python and JS must agree.

    Both absolute strings, both directories, nonzero file ID, equal ID and device.
    A zero ID carries no identity, so it never proves two directories are the same.
    """
    if not all(isinstance(path, str) and Path(path).is_absolute() for path in (left, right)):
        return False
    if left == right:
        return True
    if os.name != "nt":
        return False
    try:
        first, second = os.stat(left), os.stat(right)
    except OSError:
        return False
    return (stat.S_ISDIR(first.st_mode) and stat.S_ISDIR(second.st_mode)
            and first.st_ino != 0 and first.st_ino == second.st_ino and first.st_dev == second.st_dev)


def refuse(message):
    raise CheckError("core_worktree_lease_invalid", message)


def identity(workflow, boundary):
    valid_workflow_id(workflow)
    if (not isinstance(boundary, dict) or set(boundary) != {"ref", "sha256"}
            or not isinstance(boundary["ref"], str)
            or not boundary["ref"].startswith(f".agents/orchestration/runtime/{workflow}-evidence/")
            or not isinstance(boundary["sha256"], str)
            or len(boundary["sha256"]) != 64
            or any(c not in "0123456789abcdef" for c in boundary["sha256"])):
        refuse("Expected exact immutable boundary identity")
    return {"contract": "knowledge-core-worktree-lease/v1", "workflow_id": workflow,
            "boundary": boundary}


def _native_claim(root, workflow, state, k, attempt_id):
    from knowledge_core import MUTATION, REVIEW, pointer, require_claim
    from knowledge_lifecycle import inspect_lifecycle

    mutation, review = k.get("outstanding_boundary"), k.get("expected_review")
    if (mutation is None) == (review is None):
        refuse("Native publication requires exactly one original boundary")
    active = mutation if mutation is not None else review
    boundary = pointer(root, workflow, active)
    claim = require_claim(root, workflow, k, active, boundary)
    if (boundary.get("contract") != (MUTATION if mutation is not None else REVIEW)
            or boundary.get("workflow_id") != workflow or boundary.get("approval_snapshot") != state["approval"]
            or boundary["state"] != state["current_state"] or boundary["role"] != state["active_agent"]
            or (review is not None) != (boundary["role"] == "code_reviewer")
            or type(boundary.get("entry_sequence")) is not int or boundary["entry_sequence"] != len(state["history"])
            or boundary.get("attempt_id") != attempt_id):
        refuse("Native lifecycle claim frontier changed")
    chain = inspect_lifecycle(root, workflow, active, boundary, claim)
    return active, boundary, claim, chain


def _parent_record(state, attempt_id, active, claim, started, call_id):
    if claim and state["active_agent"] not in ("implementer", "code_reviewer"):
        refuse("Claimed role cannot hold a parent marker")
    entry = digest_bytes(json.dumps(state["history"][-1] if state["history"] else None,
                                    ensure_ascii=False, separators=(",", ":")).encode())
    return {"contract": "knowledge-core-parent/v1", "workflow_id": state["workflow_id"],
            "attempt_id": attempt_id, "state": state["current_state"], "role": state["active_agent"],
            "entry": entry, "claim": claim, "boundary": active, "id": started["child_id"],
            "session_sha256": started["session_sha256"], "call_id": call_id}


def require_parent_idle(root, workflow):
    valid_workflow_id(workflow)
    for name in ("core-parent-live.json","core-delegated-writer-live.json"):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/{name}"
        if optional_regular_path(root, ref) is not None:
            refuse("Actual core parent/delegated writer lifecycle still live or unresolved")
