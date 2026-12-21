"""Immutable copies of critical stage artifacts, independent of mutable canonical slots."""
from __future__ import annotations

import os
import re
from check_knowledge_targets import CheckError, evidence_bytes, ignored_runtime_ref
from knowledge_bootstrap import _temporary, _sync_dir

REJECTION="knowledge-core-return-rejection/v1"
BLOCKED_EVENTS={"PREPARE_CODEBASE":"preparation_blocked",
                "PRE_IMPLEMENT_TESTING":"pre_testing_blocked",
                "IMPLEMENTATION":"blocked","REMEDIATION":"blocked",
                "TESTING":"testing_blocked","CODE_REVIEW":"blocked"}


def reject(message):
    raise CheckError("core_artifact_history_invalid",message)


def refuse_rejection(message):
    raise CheckError("core_return_rejection_invalid",message)


def rejected_return(resolution):
    """Explicit `rejected` return disposition: a failed attempt that delivered nothing."""
    return resolution.get("return_disposition")=="rejected"


def verify_blocked_route(source,event,target,blocker):
    """Non-delivery evidence (rejected return, admission refusal, operational blocker)
    may take only the source stage's own BLOCKED edge, with a recorded blocker that
    resumes exactly that stage."""
    if (target!="BLOCKED" or event!=BLOCKED_EVENTS.get(source) or not isinstance(blocker,dict)
            or blocker.get("resume_target")!=source or not isinstance(blocker.get("reason"),str)
            or not blocker["reason"].strip()):
        refuse_rejection("Rejected return requires exact original BLOCKED route and recorded blocker")


def verify_rejected_resolution(root,workflow,boundary,resolution,*,historical=False):
    """Profile-independent evidence of a rejected return.

    Checks the outcome (failed, claimed, native terminal, no ordinary accepted
    evidence), the diagnostic identity, the retained raw/checker/ordinary
    snapshot identities and the exact reconciliation proof. Checker
    classification and delivery lineage stay with the caller. Returns the
    diagnostic and the retained bytes it verified.
    """
    from knowledge_core import pointer,MUTATION,REVIEW
    from knowledge_delivery_revision import snapshot_ref
    from check_knowledge_targets import canonical_digest,strict_json,relative_posix
    def read(ref,*,json=True):
        return pointer(root,workflow,ref,json=json,historical=historical)
    if (not rejected_return(resolution) or resolution.get("outcome")!="failed"
            or any(resolution.get(key) is not None for key in
                   ("receipt","return","acceptance","completed_review_cycle","review_report","result_candidate",
                    "partial_recovery","partial_mutation","interruption"))
            or not resolution.get("claim") or (resolution.get("native_lifecycle") or {}).get("status") not in ("completed","failed","aborted")):
        refuse_rejection("Rejected resolution cannot contain ordinary accepted evidence")
    d=read(resolution["diagnostic"])
    if (d.get("contract")!=REJECTION or d.get("workflow_id")!=workflow or d.get("dispatch_id")!=boundary["dispatch_id"]
            or any(d.get(key)!=resolution.get(key) for key in ("boundary","claim","native_lifecycle"))
            or not isinstance(d.get("correction_unavailable_reason"),str) or not d["correction_unavailable_reason"].strip()):
        refuse_rejection("Rejected diagnostic differs from exact resolution")
    def saved(original,snapshot):
        p=d[original]
        ref=d[snapshot]
        if (not isinstance(p,dict) or set(p)!={"ref","sha256"}
                or not relative_posix(p["ref"]) or not p["ref"].startswith(f".agents/orchestration/runtime/{workflow}-evidence/")
                or ref!=snapshot_ref(workflow,p["sha256"])):
            refuse_rejection("Rejected evidence snapshot identity differs")
        return read(ref,json=False)
    raw=saved("raw_return","raw_snapshot")
    checker=strict_json(saved("checker","checker_snapshot"),"rejected checker","core_return_rejection_invalid")
    ordinary=strict_json(saved("ordinary_evidence","ordinary_snapshot"),"rejected ordinary evidence","core_return_rejection_invalid")
    if boundary["contract"]==MUTATION:
        baseline=read(boundary["baseline"])
        expected={"kind":"exact_original_baseline","baseline":boundary["baseline"],
                  "snapshot_digest":canonical_digest(baseline)}
    elif boundary["contract"]==REVIEW:
        expected={"kind":"exact_review_readiness","readiness":boundary["readiness"]}
    else:
        refuse_rejection("Unknown rejected boundary")
    if d.get("reconciliation")!=expected:
        refuse_rejection("Rejected resolution lacks exact reconciliation proof")
    return {"diagnostic":d,"raw":raw,"checker":checker,"ordinary":ordinary}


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
    """Refuse an explicit committed report revision after verifying the source identity.

    Immutable tester delivery revisions existed only on the retired S profile, so an
    unprofiled v6 source never supplies one. Source selection stays explicit: a different
    instance must still have a verified completed terminal history before the refusal.
    """
    from check_knowledge_targets import strict_json
    from knowledge_stage_evidence import logical_reference
    from workflow_definition import requires_default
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
    reject("Explicit source lacks supported immutable delivery revisions")
