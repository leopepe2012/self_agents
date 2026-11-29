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
            if receipt.get("mutation_delta"):
                collect(receipt["mutation_delta"].get("source_report"))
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



def resolve_explicit_report(root,state,reference,*,include_lineage=False):
    """Resolve an exact committed report revision, not a freshness verdict.

    Source selection is explicit. A different instance must have a verified
    completed terminal history. No current alias or newest-revision fallback.
    """
    from check_knowledge_targets import strict_json
    from knowledge_stage_evidence import logical_reference,CYCLE_SLOTS,pre_projection,yaml_ids
    from knowledge_core import closed
    from knowledge_delivery_revision import chain
    from workflow_definition import b2_profile,requires_default
    slot,binding=logical_reference(reference)
    if binding!="explicit_evidence":
        reject("Explicit report resolution requires explicit_evidence")
    source=reference["source"]
    workflow=source["workflow_id"]
    foreign=workflow!=state["workflow_id"]
    if foreign:
        state_ref=f".agents/orchestration/runtime/{workflow}.json"
        ignored_runtime_ref(root,workflow,state_ref)
        source_state=strict_json(evidence_bytes(root,state_ref),state_ref,"core_artifact_history_invalid")
        if (not isinstance(source_state,dict) or source_state.get("workflow_id")!=workflow
                or source_state.get("current_state")!="COMPLETED" or source_state.get("status")!="completed"):
            reject("Explicit foreign source must be a completed workflow")
        from knowledge_recovery import historical
        historical(root,source_state)
    else:
        source_state=state
        if source_state.get("current_state") in ("CANCELLED","DEFERRED"):
            reject("Cancelled or deferred source cannot supply eligible evidence")
    if not requires_default(source_state):
        reject("Explicit source requires supported core workflow history")
    k=source_state["execution"]["project_knowledge"]
    if not b2_profile(k):
        reject("Explicit source lacks supported immutable delivery revisions")
    records=closed(root,workflow,k,historical=True)
    matches=[(b,e) for b,e in records if b["dispatch_id"]==source["dispatch_id"]]
    if len(matches)!=1:
        reject("Explicit source dispatch not found in committed history")
    b,e=matches[0]
    phase=b.get("state")
    if (b.get("role")!="tester" or phase not in CYCLE_SLOTS or CYCLE_SLOTS[phase][1]!=slot
            or e.get("outcome")!="accepted" or e.get("return_disposition")!="accepted"
            or not e.get("delivery_revision")):
        reject("Explicit source requires an accepted committed tester delivery in the requested slot")
    revisions=chain(root,workflow,b,e["delivery_revision"],historical=True)
    matches=[(v,raw) for _,v,raw in revisions if v["revision"]==source["delivery_revision"]]
    if len(matches)!=1:
        reject("Explicit source delivery revision is not in committed lineage")
    v,raw=matches[0]
    if v["cycle_token"]!=source["cycle_token"] or v["snapshot"]!=source["pointer"]:
        reject("Explicit source cycle or immutable snapshot identity differs")
    if phase=="TESTING":
        report=strict_json(raw,v["snapshot"]["ref"],"core_artifact_history_invalid")
        if not isinstance(report,dict) or report.get("status")!="passed":
            reject("Explicit final source lacks a passed report")
        rows=report.get("case_results",[])
        if "case_id" in reference and len([r for r in rows if isinstance(r,dict)
                and r.get("case_id")==reference["case_id"] and r.get("result")=="passed"])!=1:
            reject("Explicit final source lacks the requested passed case")
    else:
        report=pre_projection(raw)
        if report.get("status")!="ready":
            reject("Explicit PRE source lacks a ready report")
        if "case_id" in reference and not any(reference["case_id"] in yaml_ids(r.get("requirement_or_case_ids","[]"))
                for r in report["observations"]):
            reject("Explicit PRE source lacks the requested case")
    if report.get("cycle_token")!=source["cycle_token"]:
        reject("Explicit source report token differs from retained revision")
    result={"pointer":v["snapshot"],"raw":raw}
    if include_lineage:
        result.update(source_state=source_state,records=records,boundary=b,resolution=e,
                      revision=v,selected_revision=revisions[-1][1],report=report)
    return result
