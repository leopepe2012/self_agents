"""Explicit offline recovery with an independently controlled signing authority.

The signature authenticates the external assertion, not the actual process tree.
The authority must independently establish cessation of main, all children and
detached writers, prevent restart, and retain its source evidence. No private
key is handled by the harness. An unprovisioned workflow remains fail-closed.
"""
from __future__ import annotations
import base64
import copy
import json
import os
import re
import subprocess
from pathlib import Path

from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes,
    evidence_bytes, ignored_runtime_ref, optional_regular_path, strict_json,
    strict_v6_git_boundary, capture_v2_baseline)
from knowledge_bootstrap import canonical_bytes, _temporary, _sync_dir, verify_default_policy
from knowledge_core import pointer, closed, context, require_claim, reconcile, MUTATION, REVIEW, RESOLUTION
from knowledge_lifecycle import BINDING, inspect_lifecycle
from knowledge_provenance import store
from runtime_state_publication import state_lock, replace_locked
from workflow_definition import requires_default, TERMINAL
import knowledge_worktree as worktree

ROOT=".agents/orchestration/runtime/"
SHA=re.compile(r"^[0-9a-f]{64}$")
UNKNOWN={"unknown","admitted","started","completed","failed","aborted"}


def reject(message):
    raise CheckError("core_owner_recovery_invalid",message)


def verify_signature(key,envelope):
    script=Path(__file__).with_name("knowledge_recovery_signature.mjs")
    try:
        result=subprocess.run(["node",str(script)],input=json.dumps({"key":key,"envelope":envelope}),
            capture_output=True,text=True,encoding="utf-8",timeout=15,check=False)
    except (OSError,subprocess.TimeoutExpired) as exc:
        reject("External signature verifier unavailable: "+str(exc))
    if result.returncode:
        reject("External retirement signature rejected: "+result.stderr[:300])
    return json.loads(result.stdout)


def raw_binding(root,workflow):
    from knowledge_lifecycle import current_binding
    return current_binding(root,workflow,raw=True)


def snapshot_ref(workflow,kind,digest):
    if kind not in ("binding","state") or not isinstance(digest,str) or not SHA.fullmatch(digest):
        reject("Invalid owner recovery snapshot identity")
    return {"ref":ROOT+workflow+"-evidence/core-owner-"+kind+"-"+digest+".bin","sha256":digest}


def retain_snapshot(root,workflow,kind,raw):
    ref=snapshot_ref(workflow,kind,digest_bytes(raw))
    ignored_runtime_ref(root,workflow,ref["ref"])
    target=root/ref["ref"]
    temp=_temporary(target.parent,raw)
    try:
        try:
            os.link(temp,target)
        except FileExistsError:
            pass
        evidence_bytes(root,ref["ref"],ref["sha256"])
        _sync_dir(target.parent)
    finally:
        temp.unlink(missing_ok=True)
    return ref


def read_snapshot(root,workflow,kind,digest,*,historical=False):
    ref=snapshot_ref(workflow,kind,digest)
    return strict_json(pointer(root,workflow,ref,json=False,historical=historical),ref["ref"],
                       "core_owner_recovery_invalid")


def authority(root,workflow,k,*,historical=False):
    ref=k.get("recovery_authority")
    if not ref:
        reject("Independent recovery authority was not provisioned before execution")
    value=pointer(root,workflow,ref,historical=historical)
    if (set(value)!={"contract","workflow_id","initial_owner","binding_sha256","public_key"}
            or value["contract"]!="knowledge-core-recovery-authority/v1" or value["workflow_id"]!=workflow
            or not SHA.fullmatch(value["initial_owner"]) or not SHA.fullmatch(value["binding_sha256"])):
        reject("Invalid pinned recovery authority")
    record=read_snapshot(root,workflow,"binding",value["binding_sha256"],historical=historical)
    if (not isinstance(record,dict) or record.get("contract")!="knowledge-core-session-binding/v1"
            or record.get("workflow_id")!=workflow or record.get("state_ref")!=ROOT+workflow+".json"
            or record.get("session_sha256")!=value["initial_owner"]
            or not isinstance(value["public_key"],str)
            or record.get("recovery_public_key_sha256")!=digest_bytes(value["public_key"].encode("utf-8"))):
        reject("Retained original binding differs from authority pin")
    return value


def signed(root,workflow,k,ref,*,historical=False):
    a=authority(root,workflow,k,historical=historical)
    envelope=pointer(root,workflow,ref,historical=historical)
    v=verify_signature(a["public_key"],envelope)
    keys={"contract","workflow_id","authority","binding_sha256","previous_transfer",
          "old_owner","new_owner","state_sha256","history_digest","history_count","boundary_count",
          "intent","boundary","claim","native_lifecycle","markers","lease","observed_snapshot",
          "reason","cessation_evidence","all_execution_stopped","restart_prevented"}
    if (not isinstance(v,dict) or set(v)!=keys or v["contract"]!="knowledge-core-owner-retirement/v1"
            or v["workflow_id"]!=workflow or v["authority"]!=k["recovery_authority"]
            or v["binding_sha256"]!=a["binding_sha256"]
            or any(not isinstance(v[n],str) or not SHA.fullmatch(v[n]) for n in ("old_owner","new_owner","state_sha256","history_digest"))
            or v["old_owner"]==v["new_owner"]
            or any(type(v[n]) is not int or v[n]<0 for n in ("history_count","boundary_count"))
            or v["all_execution_stopped"] is not True or v["restart_prevented"] is not True
            or not isinstance(v["reason"],str) or not v["reason"].strip()
            or not isinstance(v["cessation_evidence"],list) or not v["cessation_evidence"]
            or not isinstance(v["markers"],list)):
        reject("Invalid signed retirement identity or cessation assertion")
    for p in v["cessation_evidence"]:
        pointer(root,workflow,p,json=False,historical=historical)
    return v


def transfers(root,workflow,k,*,historical=False):
    refs=k.get("owner_transfers",[])
    if not isinstance(refs,list):
        reject("Invalid owner transfer lineage")
    if not refs:
        return []
    a=authority(root,workflow,k,historical=historical)
    owner=a["initial_owner"]
    previous=None
    end=0
    seen={owner}
    result=[]
    history=k.get("boundary_history",[])
    prefix=[]
    for ref in refs:
        v=signed(root,workflow,k,ref,historical=historical)
        count=v["boundary_count"]
        prior_state=read_snapshot(root,workflow,"state",v["state_sha256"],historical=historical)
        if not isinstance(prior_state,dict) or not requires_default(prior_state) or prior_state.get("workflow_id")!=workflow or prior_state.get("current_state") in TERMINAL:
            reject("Retained pre-retirement state identity differs")
        prior_k=prior_state["execution"]["project_knowledge"]
        prior_history=prior_state.get("history",[])
        if (prior_k.get("recovery_authority")!=k["recovery_authority"]
                or prior_k.get("owner_transfers",[])!=prefix
                or prior_k.get("boundary_history",[])!=history[:count]
                or prior_k.get("intent")!=v["intent"]
                or (prior_k.get("outstanding_boundary") or prior_k.get("expected_review"))!=v["boundary"]
                or prior_k.get("dispatch_claim")!=v["claim"]
                or len(prior_history)!=v["history_count"]
                or canonical_digest(prior_history)!=v["history_digest"]):
            reject("Retained pre-retirement state differs from signed observation")
        if (v["old_owner"]!=owner or v["new_owner"] in seen or v["previous_transfer"]!=previous
                or count<end or count>len(history)):
            reject("Owner transfer chain is out of order or reuses retired owner")
        if v["boundary"] is not None:
            if count>=len(history):
                reject("Owner retirement has no retained interrupted resolution")
            e=pointer(root,workflow,history[count],historical=historical)
            if (e.get("external_cessation")!=ref or e.get("boundary")!=v["boundary"]
                    or e.get("claim")!=v["claim"] or e.get("outcome")!="interrupted"):
                reject("Owner retirement does not close its exact claim")
            # The signed state SHA already commits the sealed revision; do not
            # extend the v1 signature schema or trust a caller-selected seal.
            from knowledge_delivery_revision import current_revision
            b=pointer(root,workflow,v["boundary"],historical=historical)
            if current_revision(root,prior_state,v["boundary"],b,historical=historical)!=e.get("delivery_revision"):
                reject("Retirement resolution differs from signed pre-retirement delivery revision")
            end=count+1
        else:
            if any(v[n] is not None for n in ("claim","native_lifecycle","lease","observed_snapshot")) or v["markers"]:
                reject("Idle owner retirement contains execution evidence")
            end=count
        result.append((ref,v,end))
        owner=v["new_owner"]
        seen.add(owner)
        previous=ref
        prefix.append(ref)
    return result


def effective_owner(root,workflow,k,record):
    chain=transfers(root,workflow,k)
    if not k.get("recovery_authority"):
        if k.get("owner_transfers"):
            reject("Owner transfers lack original recovery authority")
        return record["session_sha256"]
    a=authority(root,workflow,k)
    if (a["initial_owner"]!=record["session_sha256"] or a["binding_sha256"]!=digest_bytes(evidence_bytes(root,BINDING))
            or record.get("recovery_public_key_sha256")!=digest_bytes(a["public_key"].encode("utf-8"))):
        reject("Recovery authority differs from original durable binding")
    return chain[-1][1]["new_owner"] if chain else a["initial_owner"]


def owner_for_boundary(root,workflow,k,epoch,ordinal,*,historical=False):
    if not k.get("recovery_authority"):
        return None
    chain=transfers(root,workflow,k,historical=historical)
    if type(epoch) is not int or not 0<=epoch<=len(chain):
        reject("Invalid recovery ownership epoch")
    applicable=sum(end<=ordinal for _,_,end in chain)
    if epoch!=applicable:
        reject("Boundary owner epoch differs from retained transfer order")
    return chain[epoch-1][1]["new_owner"] if epoch else authority(root,workflow,k,historical=historical)["initial_owner"]


def enroll(root,state,request):
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    if (state.get("history")!=[] or k.get("intent") or k.get("recovery_authority")
            or k.get("boundary_history") or set(request)!={"public_key"}):
        reject("Recovery authority may only be provisioned once, before first transition/intent")
    record=raw_binding(root,workflow)
    if not record:
        reject("Recovery authority requires original native binding")
    worktree.require_free(root)
    worktree.require_parent_idle(root,workflow)
    if state.get("metadata",{}).get("raw_context",{}).get("agent_outputs")!=[]:
        reject("Recovery authority requires an empty original output index")
    if not isinstance(request["public_key"],str) or record.get("recovery_public_key_sha256")!=digest_bytes(request["public_key"].encode("utf-8")):
        reject("Public key does not match original operator-provisioned binding pin")
    verify_signature(request["public_key"],None)
    binding_bytes=evidence_bytes(root,BINDING)
    anchor=retain_snapshot(root,workflow,"binding",binding_bytes)
    value={"contract":"knowledge-core-recovery-authority/v1","workflow_id":workflow,
           "initial_owner":record["session_sha256"],"binding_sha256":anchor["sha256"],
           "public_key":request["public_key"]}
    updated=copy.deepcopy(k)
    updated["recovery_authority"]=store(root,workflow,"recovery-authority",value)
    return {"outcome":"recovery_authority_pinned","project_knowledge":updated}


def validate_markers(root,workflow,active,claim,chain,owner,markers,*,historical=False):
    folder=ROOT+workflow+"-evidence/"
    allowed={folder+n:n for n in ("core-parent-live.json","core-delegated-writer-live.json")}
    seen=set()
    for item in markers:
        if not isinstance(item,dict) or set(item)!={"ref","sha256","record","raw"} or item["ref"] not in allowed or item["ref"] in seen:
            reject("Invalid or repeated signed marker identity")
        ref=item["ref"]
        name=allowed[ref]
        seen.add(ref)
        try:
            raw=base64.b64decode(item["raw"],validate=True)
        except (ValueError,TypeError):
            reject("Malformed signed marker bytes")
        if digest_bytes(raw)!=item["sha256"] or base64.b64encode(raw).decode("ascii")!=item["raw"]:
            reject("Signed marker bytes differ from retained digest")
        v=strict_json(raw,ref,"core_owner_recovery_invalid")
        if not isinstance(v,dict) or v!=item["record"]:
            reject("Signed marker record differs from exact bytes")
        if not active or not claim or v.get("workflow_id")!=workflow or v.get("claim")!=claim:
            reject("Retained marker differs from original claim")
        if name=="core-parent-live.json":
            if chain.get("started") is None or v.get("boundary")!=active or v.get("owner")!=owner:
                reject("Retained parent lacks exact native started identity")
            start=pointer(root,workflow,chain["started"],historical=historical)
            admission=pointer(root,workflow,chain["admission"],historical=historical)
            if (v.get("contract")!="knowledge-core-parent/v1" or v.get("id")!=start["child_id"]
                    or v.get("session_sha256")!=start["session_sha256"] or v.get("call_id")!=admission["tool_call_id"]
                    or v.get("state")!=admission["state"] or v.get("role")!=admission["role"]):
                reject("Retained parent differs from native started child")
        else:
            if chain.get("started") is None:
                reject("Retained writer lacks exact native parent")
            start=pointer(root,workflow,chain["started"],historical=historical)
            b=pointer(root,workflow,active,historical=historical)
            if (v.get("contract")!="knowledge-core-delegated-writer/v1" or b["role"]!="implementer"
                    or v.get("parent_id")!=start["child_id"] or not isinstance(v.get("child_id"),str)
                    or not v["child_id"].startswith(start["child_id"]+".")
                    or not isinstance(v.get("parent_tool_call_id"),str) or not v["parent_tool_call_id"]
                    or not isinstance(v.get("allowed_paths"),list) or not set(v["allowed_paths"])<=set(b["allowed_paths"])):
                reject("Retained writer differs from exact claim and scope")

    

def marker_observation(root,workflow,active,claim,chain,owner):
    result=[]
    folder=ROOT+workflow+"-evidence/"
    for name in ("core-parent-live.json","core-delegated-writer-live.json"):
        ref=folder+name
        if optional_regular_path(root,ref) is None:
            continue
        raw=evidence_bytes(root,ref)
        result.append({"ref":ref,"sha256":digest_bytes(raw),"record":strict_json(raw,ref,"core_owner_recovery_invalid"),
                       "raw":base64.b64encode(raw).decode("ascii")})
    validate_markers(root,workflow,active,claim,chain,owner,result)
    return result


def observe(root,state,request):
    workflow=state["workflow_id"]
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Owner recovery requires live staged v6")
    verify_default_policy(root,state)
    k=state["execution"]["project_knowledge"]
    a=authority(root,workflow,k)
    raw=raw_binding(root,workflow)
    if raw is None:
        reject("Original binding missing")
    old=effective_owner(root,workflow,k,raw)
    new=request["new_owner"]
    if not isinstance(new,str) or not SHA.fullmatch(new) or new==old:
        reject("Expected distinct actual new main session path digest")
    if state["execution"].get("advisor_reconciliation",{}).get("mode") in ("checkpoint","enforce"):
        reject("Independent advisor session recovery must be resolved separately")
    if optional_regular_path(root,ROOT+workflow+"-bootstrap.lock") is not None:
        reject("Retained bootstrap lock requires separate recovery")
    closed(root,workflow,k)
    if k.get("plan_control_window"):
        reject("Resolve exact planner window before owner transfer")
    if k.get("partial_recovery"):
        reject("Resolve previously recorded partial recovery before owner transfer")
    active=k.get("outstanding_boundary") or k.get("expected_review")
    claim=k.get("dispatch_claim")
    chain=None
    lease=None
    snapshot=None
    if active:
        k,intent,workflow=context(root,state)
        b=pointer(root,workflow,active)
        from knowledge_delivery_revision import current_revision
        current_revision(root,state,active,b)
        require_claim(root,workflow,k,active,b)
        if b["native_owner"]!=old or b["state"]!=state["current_state"] or b["role"]!=state["active_agent"]:
            reject("Outstanding boundary differs from original owner/stage")
        worktree.require_owner(root,workflow,active)
        chain=inspect_lifecycle(root,workflow,active,b,claim,owner=old)
        if chain["status"] not in UNKNOWN:
            reject("Use ordinary native veto recovery for known no-start")
        outputs=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs")
        if not isinstance(outputs,list) or any(isinstance(x,dict) and x.get("dispatch_id")==b["dispatch_id"] for x in outputs):
            reject("Indexed ordinary return requires ordinary reconciliation")
        strict_v6_git_boundary(root)
        if b["contract"]==MUTATION:
            snapshot=capture_v2_baseline(root)
            if snapshot["head"]!=pointer(root,workflow,b["baseline"])["head"]:
                reject("Original Git HEAD changed")
        elif b["contract"]==REVIEW:
            if b["cycle"]!=state["execution"]["review_cycle"] or reconcile(root,workflow,k,intent,"review")!=pointer(root,workflow,b["readiness"]):
                reject("Original review readiness changed")
        else:
            reject("Unknown boundary type")
        lease={"ref":worktree.REF,"sha256":digest_bytes(evidence_bytes(root,worktree.REF))}
    else:
        if claim:
            reject("Orphan claim")
        worktree.require_free(root)
    markers=marker_observation(root,workflow,active,claim,chain or {},old)
    ref=ROOT+workflow+".json"
    raw_state=evidence_bytes(root,ref)
    if strict_json(raw_state,ref,"core_owner_recovery_invalid")!=state:
        reject("State changed during recovery observation")
    history=state.get("history",[])
    return {"contract":"knowledge-core-owner-retirement/v1","workflow_id":workflow,
            "authority":k["recovery_authority"],"binding_sha256":a["binding_sha256"],
            "previous_transfer":(k.get("owner_transfers") or [None])[-1],
            "old_owner":old,"new_owner":new,"state_sha256":digest_bytes(raw_state),
            "history_digest":canonical_digest(history),"history_count":len(history),
            "boundary_count":len(k.get("boundary_history",[])),"intent":k.get("intent"),
            "boundary":active,"claim":claim,"native_lifecycle":chain,"markers":markers,
            "lease":lease,"observed_snapshot":snapshot}


def verify_abandoned(root,workflow,k,b,e,*,historical=False):
    ref=e["external_cessation"]
    v=signed(root,workflow,k,ref,historical=historical)
    if (ref not in k.get("owner_transfers",[]) or v["boundary"]!=e["boundary"] or v["claim"]!=e["claim"]
            or v["old_owner"]!=b.get("native_owner") or v["native_lifecycle"]!=e["native_lifecycle"]
            or e["native_lifecycle"]["status"] not in UNKNOWN):
        reject("External cessation differs from exact abandoned boundary")
    if v["intent"] is None or v["intent"]["sha256"]!=b["intent_digest"] or v["history_count"]<b["entry_sequence"]:
        reject("Signed retirement differs from original intent or stage")
    pointer(root,workflow,v["intent"],historical=historical)
    if v["lease"]!={"ref":worktree.REF,"sha256":digest_bytes(canonical_bytes(worktree.identity(workflow,e["boundary"])))}:
        reject("Signed retirement lease differs from original boundary")
    validate_markers(root,workflow,e["boundary"],e["claim"],v["native_lifecycle"],v["old_owner"],v["markers"],historical=historical)
    actual=inspect_lifecycle(root,workflow,e["boundary"],b,e["claim"],historical=historical,owner=v["old_owner"])
    if actual!=v["native_lifecycle"]:
        reject("Retained native evidence contradicts signed cessation")
    if b["contract"]==MUTATION:
        before=pointer(root,workflow,b["baseline"],historical=historical)
        snapshot=v["observed_snapshot"]
        if not isinstance(snapshot,dict) or set(snapshot)!=set(before) or snapshot["head"]!=before["head"] or snapshot["contract"]!=before["contract"] or not isinstance(snapshot["entries"],dict):
            reject("Signed partial mutation differs from original baseline")
    elif v["observed_snapshot"] is not None:
        reject("Reviewer retirement cannot claim mutation snapshot")


def cleanup(root,state,k,v):
    # After state CAS, only exact retained controls from this signed retirement
    # may be removed. On crash, explicit cleanup repeats under the same lock.
    workflow=state["workflow_id"]
    allowed={ROOT+workflow+"-evidence/"+n for n in ("core-parent-live.json","core-delegated-writer-live.json")}
    if any(m.get("ref") not in allowed for m in v["markers"]):
        reject("Signed cleanup contains foreign marker path")
    for marker in reversed(v["markers"]):
        ref=marker["ref"]
        if optional_regular_path(root,ref) is not None:
            raw=evidence_bytes(root,ref,marker["sha256"])
            if strict_json(raw,ref,"core_owner_recovery_invalid")!=marker["record"]:
                reject("Retired marker changed")
            (root/ref).unlink()
            _sync_dir((root/ref).parent)
    if v["lease"] is not None and optional_regular_path(root,worktree.REF) is not None:
        evidence_bytes(root,worktree.REF,v["lease"]["sha256"])
        worktree.release(root,workflow,v["boundary"])


def publish(root,state_ref,expected,operation,request):
    raw=evidence_bytes(root,state_ref,expected)
    state=strict_json(raw,state_ref,"core_owner_recovery_invalid")
    workflow=state["workflow_id"]
    if state_ref!=ROOT+workflow+".json":
        reject("Expected canonical state")
    ignored_runtime_ref(root,workflow,state_ref)
    target=root/state_ref
    with state_lock(target,expected,operation=operation):
        k=state["execution"]["project_knowledge"]
        if not requires_default(state) or state["current_state"] in TERMINAL:
            reject("Owner recovery requires live staged v6")
        if operation=="recover-owner-cleanup":
            closed(root,workflow,k)
            raw=raw_binding(root,workflow)
            if not raw:
                reject("Original binding missing during owner cleanup")
            effective_owner(root,workflow,k,raw)
            chain=transfers(root,workflow,k)
            if not chain or chain[-1][0]!=request["retirement"]:
                reject("Expected exact latest committed owner retirement")
            _,v,end=chain[-1]
            if len(k.get("boundary_history",[]))!=end or k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim") or len(state.get("history",[]))!=v["history_count"]:
                reject("Workflow advanced since owner retirement")
            cleanup(root,state,k,v)
            return {"outcome":"owner_recovery_cleanup","transition_authorized":False}
        v=signed(root,workflow,k,request["retirement"])
        observation=observe(root,state,{"new_owner":v["new_owner"]})
        # The external authority signs the pre-restoration snapshot. The live
        # worktree must now match the original baseline exactly, not that delta.
        if v["boundary"] is not None:
            b=pointer(root,workflow,v["boundary"])
            if b["contract"]==MUTATION:
                if observation["observed_snapshot"]!=pointer(root,workflow,b["baseline"]):
                    reject("Owner retirement requires exact original baseline restoration")
                observation["observed_snapshot"]=v["observed_snapshot"]
        if any(v[key]!=value for key,value in observation.items()):
            reject("Signed retirement differs from actual state, owner, lease or lifecycle")
        updated=copy.deepcopy(k)
        updated.setdefault("owner_transfers",[]).append(request["retirement"])
        if v["boundary"] is not None:
            b=pointer(root,workflow,v["boundary"])
            diag={"contract":"knowledge-core-interrupted/v1","workflow_id":workflow,"boundary":v["boundary"],
                  "dispatch_id":b["dispatch_id"],"outcome":"interrupted","native_lifecycle":v["native_lifecycle"],
                  "external_cessation":request["retirement"]}
            from knowledge_delivery_revision import current_revision
            revision=current_revision(root,state,v["boundary"],b)
            if revision:
                diag.update(delivery_revision=revision,restored_baseline=b["baseline"],
                            return_unavailable_reason="Signed owner cessation without indexed ordinary return: "+v["reason"])
            d=store(root,workflow,"owner-interrupted",diag)
            resolution={"contract":RESOLUTION,"workflow_id":workflow,"dispatch_id":b["dispatch_id"],
                        "boundary":v["boundary"],"outcome":"interrupted","diagnostic":d,
                        "receipt":None,"return":None,"acceptance":None,"claim":v["claim"],
                        "native_lifecycle":v["native_lifecycle"],"external_cessation":request["retirement"]}
            from workflow_definition import b2_profile
            if b2_profile(k):
                from knowledge_return_rejection import RESOLUTION_V2
                resolution.update(contract=RESOLUTION_V2,return_disposition="not_delivered")
                if revision:
                    resolution["delivery_revision"]=revision
            updated.setdefault("boundary_history",[]).append(store(root,workflow,"owner-resolution",resolution))
            updated["outstanding_boundary"]=updated["expected_review"]=None
            updated["review"]=updated["completion"]=None
            updated.pop("dispatch_claim",None)
        retain_snapshot(root,workflow,"state",raw)
        transfers(root,workflow,updated)
        closed(root,workflow,updated)
        state["execution"]["project_knowledge"]=updated
        temp=_temporary(target.parent,canonical_bytes(state))
        try:
            replace_locked(temp,target,expected)
            _sync_dir(target.parent)
        finally:
            temp.unlink(missing_ok=True)
        cleanup(root,state,updated,v)
        return {"outcome":"owner_recovered","new_owner":v["new_owner"],"state_sha256":digest_bytes(evidence_bytes(root,state_ref)),
                "transition_authorized":False,"ordinary_success":False}
