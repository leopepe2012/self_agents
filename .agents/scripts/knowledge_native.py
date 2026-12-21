"""Refusal of the retired native pilot journal on core lifecycle paths.

The OMP hook owns native lifecycle correlation for core attempts. The pilot
`knowledge-native/v1` journal and its adoption identities have no reader in v6;
a workflow that still carries either is refused rather than read.
"""
from __future__ import annotations

from check_knowledge_targets import CheckError


def refuse(message):
    raise CheckError("native_knowledge_invalid", message)


def journal(root, state):
    """Return None for a workflow without pilot native evidence; refuse any retained pilot journal."""
    k = state.get("execution", {}).get("project_knowledge") or {}
    if "native_adoption_ref" in k or "native_guard" in k:
        refuse("Retired native pilot enrollment has no reader")
    from check_knowledge_targets import read_optional_bytes
    workflow = state["workflow_id"]
    ref = f".agents/orchestration/runtime/{workflow}-evidence/knowledge-native.json"
    # A retained journal is evidence that this workflow was pilot-enrolled.
    if read_optional_bytes(root, ref) is not None:
        refuse("Native enrollment was removed; the retired pilot journal has no reader")
    return None
