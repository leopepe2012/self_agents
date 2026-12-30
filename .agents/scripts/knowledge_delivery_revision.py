"""Profile-independent artifact snapshot identity shared by the v6 readers.

The retired S tester delivery revisions (seal, redeliver and sealed correction)
have no reader; only the content-addressed snapshot store remains.
"""
import os

from check_knowledge_targets import digest_bytes, evidence_bytes, ignored_runtime_ref
from knowledge_bootstrap import _temporary, _sync_dir


def snapshot_ref(workflow,digest):
    return {"ref":f".agents/orchestration/runtime/{workflow}-evidence/core-artifact-{digest}.bin",
            "sha256":digest}


def retain_bytes(root,workflow,raw):
    """Same content-addressed no-clobber store used at seal and resolution."""
    saved=snapshot_ref(workflow,digest_bytes(raw))
    ignored_runtime_ref(root,workflow,saved["ref"])
    target=root/saved["ref"]
    temp=_temporary(target.parent,raw)
    try:
        try:
            os.link(temp,target)
        except FileExistsError:
            pass
        evidence_bytes(root,saved["ref"],saved["sha256"])
        _sync_dir(target.parent)
    finally:
        temp.unlink(missing_ok=True)
    return saved
