"""Historical worktree-lease identity reader; new dispatches use runtime CAS."""
from __future__ import annotations


from check_knowledge_targets import (
    CheckError, valid_workflow_id,
)

REF = ".agents/orchestration/runtime/.knowledge-core-worktree-lease.json"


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
