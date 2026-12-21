"""Profile-independent artifact snapshot identity shared by the v6 readers.

The retired S tester delivery revisions (seal, redeliver and sealed correction)
have no reader; only the content-addressed snapshot reference and the evidence
pointer walk remain.
"""
from check_knowledge_targets import CheckError


def reject(message):
    raise CheckError("tester_delivery_revision_invalid",message)


def snapshot_ref(workflow,digest):
    return {"ref":f".agents/orchestration/runtime/{workflow}-evidence/core-artifact-{digest}.bin",
            "sha256":digest}


def flatten(value):
    if isinstance(value,dict) and set(value)=={"ref","sha256"}:
        yield value
    elif isinstance(value,dict):
        for item in value.values():
            yield from flatten(item)
    elif isinstance(value,list):
        for item in value:
            yield from flatten(item)
    else:
        reject("Invalid delivery dependency shape")
