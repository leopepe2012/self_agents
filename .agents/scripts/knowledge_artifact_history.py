"""Immutable copies of critical stage artifacts, independent of mutable canonical slots."""
from __future__ import annotations

import os
import re
from check_knowledge_targets import CheckError, evidence_bytes, ignored_runtime_ref
from knowledge_bootstrap import _temporary, _sync_dir


def reject(message):
    raise CheckError("core_artifact_history_invalid",message)


def originals(boundary,resolution,receipt):
    values=[]
    def collect(value):
        if value is None:
            return
        if isinstance(value,dict) and set(value)=={"ref","sha256"}:
            if not isinstance(value["ref"],str) or not re.fullmatch(r"[0-9a-f]{64}",value.get("sha256","")):
                reject("Invalid original stage evidence pointer")
            values.append(value)
        elif isinstance(value,dict):
            for item in value.values():
                collect(item)
        elif isinstance(value,list):
            for item in value:
                collect(item)
        else:
            reject("Unexpected stage dependency shape")
    if resolution.get("return") is not None:
        collect(boundary.get("tester_plan"))
        collect(resolution.get("review_report"))
        if receipt:
            for field in ("tester_plan","tester_delivery","stage_dependencies"):
                collect(receipt.get(field))
    unique={}
    for item in values:
        old=unique.get(item["ref"])
        if old is not None and old!=item:
            reject("Conflicting stage artifact digests")
        unique[item["ref"]]=item
    return [unique[key] for key in sorted(unique)]


def manifest(workflow,boundary,resolution,receipt):
    return [{"original":p,"snapshot":{"ref":f".agents/orchestration/runtime/{workflow}-evidence/core-artifact-{p['sha256']}.bin",
                                       "sha256":p["sha256"]}}
            for p in originals(boundary,resolution,receipt)]


def retain_bytes(root,workflow,raw):
    """Same content-addressed no-clobber store used at seal and resolution."""
    from check_knowledge_targets import digest_bytes
    digest=digest_bytes(raw)
    ref=f".agents/orchestration/runtime/{workflow}-evidence/core-artifact-{digest}.bin"
    ignored_runtime_ref(root,workflow,ref)
    target=root/ref
    temp=_temporary(target.parent,raw)
    try:
        try:
            os.link(temp,target)
        except FileExistsError:
            pass
        evidence_bytes(root,ref,digest)
        _sync_dir(target.parent)
    finally:
        temp.unlink(missing_ok=True)
    return {"ref":ref,"sha256":digest}


def publish(root,workflow,boundary,resolution,receipt):
    pairs=manifest(workflow,boundary,resolution,receipt)
    for pair in pairs:
        source=pair["original"]
        raw=evidence_bytes(root,source["ref"],source["sha256"])
        if retain_bytes(root,workflow,raw)!=pair["snapshot"]:
            reject("Retained artifact identity differs")
    return pairs


def verify(root,workflow,boundary,resolution,receipt,*,historical):
    expected=manifest(workflow,boundary,resolution,receipt)
    if resolution.get("artifact_snapshots",[])!=expected:
        reject("Historical stage artifact snapshot coverage differs")
    from knowledge_core import pointer
    for pair in expected:
        pointer(root,workflow,pair["snapshot"],json=False,historical=historical)
    return {p["original"]["ref"]:p["snapshot"] for p in expected}
