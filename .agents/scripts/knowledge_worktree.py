"""Durable, cooperating staged-core worktree ownership.

One lease per Git worktree, not per workflow. No timeout, PID-based stealing,
or automatic recovery: an uncertain dispatch must remain blocked. This is not
a sandbox or interception of independent runners or arbitrary filesystem writes.
"""
from __future__ import annotations

import os

from check_knowledge_targets import (
    CheckError, git, require_git_root, tracked_exact, optional_regular_path,
    read_optional_bytes, strict_json, valid_workflow_id,
)
from knowledge_bootstrap import canonical_bytes, _sync_dir

REF = ".agents/orchestration/runtime/.knowledge-core-worktree-lease.json"


def refuse(message):
    raise CheckError("core_worktree_lease_invalid", message)


def location(root):
    require_git_root(root)
    optional_regular_path(root, REF)
    if tracked_exact(root, REF) or git(root, "check-ignore", "-q", "--", REF, allowed=(0, 1)).returncode:
        refuse("Worktree lease must be ignored and untracked")
    return root / REF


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


def acquire(root, workflow, boundary):
    target = location(root)
    data = canonical_bytes(identity(workflow, boundary))
    try:
        with target.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        refuse("Worktree already leased; reconcile original owner, never steal")
    _sync_dir(target.parent)


def require_owner(root, workflow, boundary):
    location(root)
    raw = read_optional_bytes(root, REF)
    if raw is None or raw != canonical_bytes(identity(workflow, boundary)):
        refuse("Worktree lease is missing, incomplete or belongs to another boundary")


def release(root, workflow, boundary):
    # Caller must have committed resolution and must still hold its state lock.
    require_owner(root, workflow, boundary)
    target = location(root)
    target.unlink()
    _sync_dir(target.parent)


def require_free(root):
    location(root)
    if read_optional_bytes(root, REF) is not None:
        refuse("Worktree is leased by an outstanding dispatch")


def require_parent_idle(root, workflow):
    valid_workflow_id(workflow)
    for name in ("core-parent-live.json","core-delegated-writer-live.json"):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/{name}"
        if optional_regular_path(root, ref) is not None:
            refuse("Actual core parent/delegated writer lifecycle still live or unresolved")
