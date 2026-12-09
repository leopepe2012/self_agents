"""Signed external and explicitly enrolled local cooperative owner recovery.

Local operator assertions are unauthenticated, not independent attestation or
host fencing. Same-OS processes can forge declarations or bypass cooperating
guards. Keyless startup needs no enrollment; unenrolled loss is quarantine-only.
The signed authority accessor remains exclusive to external/B3/B4 consumers.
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
from knowledge_core import pointer, closed, context, require_claim, reconcile, MUTATION, REVIEW, RESOLUTION, same_reconciliation
from knowledge_lifecycle import binding_ref, inspect_lifecycle
from knowledge_provenance import store
from runtime_state_publication import state_lock, replace_locked, read_expected_state, observe_state_commit
from workflow_definition import requires_default, TERMINAL
import knowledge_worktree as worktree

ROOT=".agents/orchestration/runtime/"
SHA=re.compile(r"^[0-9a-f]{64}$")
UNKNOWN={"unknown","admitted","started","completed","failed","aborted"}
LOCAL="local_operator_cooperative"
LOCAL_AUTHORITY="knowledge-core-recovery-authority/local-operator-v1"
DECLARATION="knowledge-core-operator-retirement/v1"
COMMIT="knowledge-core-operator-commit/v1"
_OPERATOR_COMMIT=object()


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


def lineage_authority(root,workflow,k,*,historical=False):
    ref=k.get("recovery_authority")
    if not ref:
        reject("Independent recovery authority was not provisioned before execution")
    value=pointer(root,workflow,ref,historical=historical)
    if value.get("contract")=="knowledge-core-recovery-authority/v1":
        return authority(root,workflow,k,historical=historical)
    if (set(value)!={"contract","workflow_id","initial_owner","binding_sha256","mode","trust_choice"}
            or value.get("contract")!=LOCAL_AUTHORITY or value.get("workflow_id")!=workflow
            or value.get("mode")!=LOCAL
            or any(not isinstance(value.get(n),str) or not SHA.fullmatch(value[n])
                   for n in ("initial_owner","binding_sha256"))):
        reject("Invalid pinned local recovery authority")
    record=read_snapshot(root,workflow,"binding",value["binding_sha256"],historical=historical)
    if (record.get("contract")!="knowledge-core-session-binding/v1" or record.get("workflow_id")!=workflow
            or record.get("state_ref")!=ROOT+workflow+".json" or record.get("session_sha256")!=value["initial_owner"]
            or "recovery_public_key_sha256" in record):
        reject("Retained original binding differs from local authority pin")
    trust_choice(root,workflow,value["trust_choice"],historical=historical)
    return value


def trust_choice(root,workflow,ref,*,historical=False):
    value=pointer(root,workflow,ref,historical=historical)
    if (not isinstance(value,dict) or not isinstance(value.get("answer"),dict)
            or value["answer"].get("recovery_mode")!=LOCAL
            or not isinstance(value.get("accepted_assurance_limit"),str)
            or not value["accepted_assurance_limit"].strip()):
        reject("Local enrollment requires explicit per-workflow trust choice and accepted assurance limit")
    return value


def local_declaration(root,workflow,k,ref,*,historical=False):
    a=lineage_authority(root,workflow,k,historical=historical)
    if a["contract"]!=LOCAL_AUTHORITY:
        reject("Local records require local recovery authority")
    v=pointer(root,workflow,ref,historical=historical)
    observation={"contract","workflow_id","authority","binding_sha256","previous_transfer","old_owner","new_owner",
                 "state_sha256","history_digest","history_count","boundary_count","intent","boundary","claim",
                 "native_lifecycle","markers","lease","observed_snapshot"}
    if (not isinstance(v,dict) or set(v)!=observation|{"assurance","independently_attested","all_execution_stopped",
            "restart_prevented","reason","operator","transcript","operator_evidence"}
            or v.get("contract")!=DECLARATION or v.get("workflow_id")!=workflow
            or v.get("authority")!=k["recovery_authority"] or v.get("binding_sha256")!=a["binding_sha256"]
            or v.get("assurance")!=LOCAL or v.get("independently_attested") is not False
            or v.get("all_execution_stopped") is not True or v.get("restart_prevented") is not True
            or any(not isinstance(v.get(n),str) or not SHA.fullmatch(v[n])
                   for n in ("old_owner","new_owner","state_sha256","history_digest"))
            or v["old_owner"]==v["new_owner"]
            or any(type(v.get(n)) is not int or v[n]<0 for n in ("history_count","boundary_count"))
            or not isinstance(v.get("reason"),str) or not v["reason"].strip()
            or not isinstance(v.get("markers"),list) or not isinstance(v.get("operator_evidence"),list)):
        reject("Invalid local operator declaration")
    operator=v.get("operator")
    if (not isinstance(operator,dict) or set(operator)!={"declared_by","os_user","host","pid","started_at","declared_at"}
            or any(not isinstance(operator[n],str) or not operator[n].strip()
                   for n in ("declared_by","os_user","host","started_at","declared_at"))
            or type(operator["pid"]) is not int or operator["pid"]<=0):
        reject("Invalid local operator audit identity")
    transcript=v.get("transcript")
    token=workflow+" "+canonical_digest({**{n:v[n] for n in observation},"contract":"knowledge-core-owner-retirement/v1"})[:12]
    if (not isinstance(transcript,list) or len(transcript)!=5
            or any(not isinstance(row,dict) or set(row)!={"prompt","answer","at"}
                   or any(not isinstance(row[n],str) or not row[n].strip() for n in row) for row in transcript)
            or [row["answer"] for row in transcript]!=[token,"STOPPED","NO-RESTART",v["reason"],operator["declared_by"]]):
        reject("Invalid local operator confirmation transcript")
    for p in v["operator_evidence"]:
        pointer(root,workflow,p,json=False,historical=historical)
    return v


def retirement(root,workflow,k,ref,*,historical=False):
    a=lineage_authority(root,workflow,k,historical=historical)
    if a["contract"]!=LOCAL_AUTHORITY:
        return signed(root,workflow,k,ref,historical=historical)
    record=pointer(root,workflow,ref,historical=historical)
    if (not isinstance(record,dict) or set(record)!={"contract","workflow_id","authority","declaration",
            "assurance","independently_attested","transcript","committed_at"}
            or record.get("contract")!=COMMIT or record.get("workflow_id")!=workflow
            or record.get("authority")!=k["recovery_authority"] or record.get("assurance")!=LOCAL
            or record.get("independently_attested") is not False
            or not isinstance(record.get("committed_at"),str) or not record["committed_at"].strip()):
        reject("Invalid local operator commit record")
    v=local_declaration(root,workflow,k,record["declaration"],historical=historical)
    transcript=record["transcript"]
    if (not isinstance(transcript,list) or len(transcript)!=1 or not isinstance(transcript[0],dict)
            or set(transcript[0])!={"prompt","answer","at"}
            or any(not isinstance(transcript[0][n],str) or not transcript[0][n].strip() for n in transcript[0])
            or transcript[0]["answer"]!=workflow+" "+record["declaration"]["sha256"][:12]):
        reject("Invalid local commit confirmation transcript")
    return v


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
    a=lineage_authority(root,workflow,k,historical=historical)
    owner=a["initial_owner"]
    previous=None
    end=0
    seen={owner}
    result=[]
    history=k.get("boundary_history",[])
    prefix=[]
    for ref in refs:
        v=retirement(root,workflow,k,ref,historical=historical)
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
            field="operator_cessation" if a["contract"]==LOCAL_AUTHORITY else "external_cessation"
            other="external_cessation" if field=="operator_cessation" else "operator_cessation"
            if (e.get(field)!=ref or e.get(other) is not None or e.get("boundary")!=v["boundary"]
                    or e.get("claim")!=v["claim"] or e.get("outcome")!="interrupted"):
                reject("Owner retirement does not close its exact claim")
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
    a=lineage_authority(root,workflow,k)
    local=a["contract"]==LOCAL_AUTHORITY
    if (a["initial_owner"]!=record["session_sha256"] or a["binding_sha256"]!=digest_bytes(evidence_bytes(root,binding_ref(root,workflow)))
            or ("recovery_public_key_sha256" in record if local else
                record.get("recovery_public_key_sha256")!=digest_bytes(a["public_key"].encode("utf-8")))):
        reject("Recovery authority differs from original durable binding")
    return chain[-1][1]["new_owner"] if chain else a["initial_owner"]


def owner_status(root, state):
    """Read-only verified authority view, not a cessation or takeover decision."""
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    record = raw_binding(root, workflow)
    if not k.get("recovery_authority"):
        if k.get("owner_transfers"):
            reject("Owner transfers lack original recovery authority")
        return {"mode": "not_enrolled", "owner_epoch": None,
                "binding_owner": record["session_sha256"] if record else None,
                "external_recovery_available": False,
                "local_recovery_available": False, "retry_safe": False}
    if record is None:
        reject("Original binding missing; preserve enrolled owner lineage")
    a = lineage_authority(root, workflow, k)
    owner = effective_owner(root, workflow, k, record)
    chain = transfers(root, workflow, k)
    local = a["contract"] == LOCAL_AUTHORITY
    return {"mode": LOCAL if local else "signed",
            "owner_epoch": len(chain), "binding_owner": owner,
            "retired_owners": [v["old_owner"] for _, v, _ in chain],
            "latest_retirement": chain[-1][0] if chain else None,
            "external_recovery_available": not local,
            "local_recovery_available": local, "retry_safe": False,
            "independently_attested": False}


def reconcile_retirement(root, state, ref):
    """Classify the exact state-published pointer, not an orphan record."""
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    status = owner_status(root, state)
    if status["mode"] == "not_enrolled":
        reject("Recovery authority missing during retirement reconciliation")
    chain = transfers(root, workflow, k)
    closed(root, workflow, k)
    matching = [(r, v, end) for r, v, end in chain if r == ref]
    if not matching:
        return {"publication_status": "not_published", "retry_safe": False}
    _, v, end = matching[0]
    # A historical committed transfer is not permission to clean up the
    # current owner's controls; cleanup must still pass its locked guard.
    latest = chain[-1][0] == ref
    cleanup_eligible = (latest and len(k.get("boundary_history", [])) == end
        and not any(k.get(key) for key in ("outstanding_boundary", "expected_review", "dispatch_claim"))
        and len(state.get("history", [])) == v["history_count"])
    return {"publication_status": "committed", "owner_epoch": status["owner_epoch"],
            "binding_owner": status["binding_owner"], "cleanup_eligible": cleanup_eligible,
            "retry_safe": False}


def _owner_at_verified_epoch(chain, initial_owner, epoch, ordinal):
    """Pure epoch lookup over a locally verified transfer chain."""
    if type(epoch) is not int or not 0<=epoch<=len(chain):
        reject("Invalid recovery ownership epoch")
    applicable=sum(end<=ordinal for _,_,end in chain)
    if epoch!=applicable:
        reject("Boundary owner epoch differs from retained transfer order")
    return chain[epoch-1][1]["new_owner"] if epoch else initial_owner


def owner_for_boundary(root,workflow,k,epoch,ordinal,*,historical=False):
    if not k.get("recovery_authority"):
        return None
    chain=transfers(root,workflow,k,historical=historical)
    initial=lineage_authority(root,workflow,k,historical=historical)["initial_owner"] if epoch==0 else None
    return _owner_at_verified_epoch(chain,initial,epoch,ordinal)


def verify_historical_owner_epochs(root,state,records):
    """One read-only audit pass, with no reusable or caller-supplied proof.

    Verify actual authority/transfer/retirement/snapshot bytes, then use the
    same local chain for prefix and ordinal checks. The caller already
    verified the closed resolution records for this exact state. Nothing is
    cached across calls or used as a live mutation/cleanup authorization.
    """
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    if not (k.get("recovery_authority") or k.get("owner_transfers")):
        return
    authority_value=lineage_authority(root,workflow,k,historical=True)
    chain=transfers(root,workflow,k,historical=True)
    history=state.get("history",[])
    for _,v,_ in chain:
        if v["history_count"]>len(history) or canonical_digest(history[:v["history_count"]])!=v["history_digest"]:
            reject("Historical owner transfer differs from ordinary history prefix")
    for ordinal,(b,_) in enumerate(records):
        expected=_owner_at_verified_epoch(chain,authority_value["initial_owner"],b.get("owner_epoch"),ordinal)
        if b.get("native_owner")!=expected:
            reject("Historical boundary owner differs from recovery epoch")


def enroll(root,state,request):
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    if (state.get("history")!=[] or k.get("intent") or k.get("recovery_authority")
            or k.get("boundary_history") or k.get("owner_transfers")
            or set(request) not in ({"public_key"},{"mode","trust_choice"})):
        reject("Recovery authority may only be provisioned once, before first transition/intent")
    record=raw_binding(root,workflow)
    if not record:
        reject("Recovery authority requires original native binding")
    worktree.require_parent_idle(root,workflow)
    if state.get("metadata",{}).get("raw_context",{}).get("agent_outputs")!=[]:
        reject("Recovery authority requires an empty original output index")
    local=set(request)=={"mode","trust_choice"}
    if local:
        if request["mode"]!=LOCAL or "recovery_public_key_sha256" in record:
            reject("Local recovery requires fresh keyless binding")
        trust_choice(root,workflow,request["trust_choice"])
    else:
        if not isinstance(request["public_key"],str) or record.get("recovery_public_key_sha256")!=digest_bytes(request["public_key"].encode("utf-8")):
            reject("Public key does not match original operator-provisioned binding pin")
        verify_signature(request["public_key"],None)
    binding_bytes=evidence_bytes(root,binding_ref(root,workflow))
    anchor=retain_snapshot(root,workflow,"binding",binding_bytes)
    value={"contract":LOCAL_AUTHORITY if local else "knowledge-core-recovery-authority/v1","workflow_id":workflow,
           "initial_owner":record["session_sha256"],"binding_sha256":anchor["sha256"]}
    value.update({"mode":LOCAL,"trust_choice":request["trust_choice"]} if local else {"public_key":request["public_key"]})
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


def observe(root,state,request,*,_locked=False):
    workflow=state["workflow_id"]
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Owner recovery requires live staged v6")
    verify_default_policy(root,state)
    k=state["execution"]["project_knowledge"]
    a=lineage_authority(root,workflow,k)
    raw=raw_binding(root,workflow)
    if raw is None:
        reject("Original binding missing")
    old=effective_owner(root,workflow,k,raw)
    new=request["new_owner"]
    if not isinstance(new,str) or not SHA.fullmatch(new) or new==old or new in {v["old_owner"] for _,v,_ in transfers(root,workflow,k)}:
        reject("Expected distinct actual new main session path digest")
    if state["execution"].get("advisor_reconciliation",{}).get("mode") in ("checkpoint","enforce"):
        reject("Independent advisor session recovery must be resolved separately")
    if optional_regular_path(root,ROOT+workflow+"-bootstrap.lock") is not None:
        reject("Retained bootstrap lock requires separate recovery")
    if not _locked and optional_regular_path(root,ROOT+workflow+"-core-update.lock") is not None:
        reject("Retained publication lock requires core-recover-lock")
    closed(root,workflow,k)
    from knowledge_finalization import require_unprepared
    require_unprepared(root,state,"owner retirement")
    if k.get("plan_control_window"):
        reject("Resolve exact planner window before owner transfer")
    if k.get("partial_recovery"):
        reject("Resolve previously recorded partial recovery before owner transfer")
    if k.get("correction_boundary") or k.get("correction_claim"):
        reject("Resolve exact outstanding correction before owner transfer")
    if k.get("outstanding_boundary") and k.get("expected_review"):
        reject("Ambiguous outstanding owner boundaries")
    worktree.verify_identity(root,state)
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
        if (b["native_owner"]!=old or b["state"]!=state["current_state"] or b["role"]!=state["active_agent"]
                or b.get("owner_epoch")!=len(k.get("owner_transfers",[]))):
            reject("Outstanding boundary differs from current owner epoch/stage")
        chain=inspect_lifecycle(root,workflow,active,b,claim,owner=old)
        if chain["status"] not in UNKNOWN:
            reject("Use ordinary native veto recovery for known no-start")
        if a["contract"]==LOCAL_AUTHORITY and chain.get("terminal") and any(
                optional_regular_path(root,ROOT+workflow+"-evidence/"+name) is not None
                for name in ("core-parent-live.json","core-delegated-writer-live.json")):
            reject("Native-terminal parent/writer marker requires core-recover-parent or core-recover-writer")
        outputs=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs")
        if not isinstance(outputs,list) or any(isinstance(x,dict) and x.get("dispatch_id")==b["dispatch_id"] for x in outputs):
            reject("indexed_return_requires_ordinary_reconciliation: Indexed ordinary return requires ordinary reconciliation")
        from knowledge_core import trusted_controls
        controls=trusted_controls(root,intent)
        strict_v6_git_boundary(root,controls)
        if b["contract"]==MUTATION:
            snapshot=capture_v2_baseline(root,controls=controls,frontier=b["baseline"])
            if snapshot["head"]!=pointer(root,workflow,b["baseline"])["head"]:
                reject("Original Git HEAD changed")
        elif b["contract"]==REVIEW:
            if b["cycle"]!=state["execution"]["review_cycle"] or not same_reconciliation(reconcile(root,workflow,k,intent,"review",state=state),pointer(root,workflow,b["readiness"])):
                reject("Original review readiness changed")
        else:
            reject("Unknown boundary type")
    else:
        if claim:
            reject("Orphan claim")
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
    if e.get("external_cessation") is not None and e.get("operator_cessation") is not None:
        reject("Mixed cessation authority")
    field="operator_cessation" if e.get("operator_cessation") is not None else "external_cessation"
    ref=e[field]
    a=lineage_authority(root,workflow,k,historical=historical)
    if (field=="operator_cessation")!=(a["contract"]==LOCAL_AUTHORITY):
        reject("Cessation authority mode differs")
    v=retirement(root,workflow,k,ref,historical=historical)
    if (ref not in k.get("owner_transfers",[]) or v["boundary"]!=e["boundary"] or v["claim"]!=e["claim"]
            or v["old_owner"]!=b.get("native_owner") or v["native_lifecycle"]!=e["native_lifecycle"]
            or e["native_lifecycle"]["status"] not in UNKNOWN):
        reject("External cessation differs from exact abandoned boundary")
    if v["intent"] is None or v["intent"]["sha256"]!=b["intent_digest"] or v["history_count"]<b["entry_sequence"]:
        reject("Signed retirement differs from original intent or stage")
    pointer(root,workflow,v["intent"],historical=historical)
    if v.get("lease") is not None and v["lease"]!={"ref":worktree.REF,"sha256":digest_bytes(canonical_bytes(worktree.identity(workflow,e["boundary"])))}:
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
    # Only controls retained by the committed state pointer may be removed.
    # Cleanup is replayable after a crash; orphan records grant no authority.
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
        (root/worktree.REF).unlink()
        _sync_dir((root/worktree.REF).parent)


@observe_state_commit
def publish(root,state_ref,expected,operation,request,*,_operator=None):
    raw=read_expected_state(root,state_ref,expected)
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
        a=lineage_authority(root,workflow,k)
        local=a["contract"]==LOCAL_AUTHORITY
        if local and _operator is not _OPERATOR_COMMIT:
            reject("Local mode requires the operator console command")
        v=retirement(root,workflow,k,request["retirement"])
        field="operator_cessation" if local else "external_cessation"
        observation=observe(root,state,{"new_owner":v["new_owner"]},_locked=True)
        # Retain the observed delta, but require the exact original baseline now.
        if v["boundary"] is not None:
            b=pointer(root,workflow,v["boundary"])
            if b["contract"]==MUTATION:
                if observation["observed_snapshot"]!=pointer(root,workflow,b["baseline"]):
                    reject("Owner retirement requires exact original baseline restoration")
                observation["observed_snapshot"]=v["observed_snapshot"]
        if any(v[key]!=(DECLARATION if local and key=="contract" else value) for key,value in observation.items()):
            reject("Retirement differs from actual state, owner, lease or lifecycle")
        updated=copy.deepcopy(k)
        updated.setdefault("owner_transfers",[]).append(request["retirement"])
        if v["boundary"] is not None:
            b=pointer(root,workflow,v["boundary"])
            diag={"contract":"knowledge-core-interrupted/v1","workflow_id":workflow,"boundary":v["boundary"],
                  "dispatch_id":b["dispatch_id"],"outcome":"interrupted","native_lifecycle":v["native_lifecycle"],
                  field:request["retirement"]}
            from knowledge_delivery_revision import current_revision
            revision=current_revision(root,state,v["boundary"],b)
            if revision:
                diag.update(delivery_revision=revision,restored_baseline=b["baseline"],
                            return_unavailable_reason=("Local operator" if local else "Signed owner")+" cessation without indexed ordinary return: "+v["reason"])
            d=store(root,workflow,"owner-interrupted",diag)
            resolution={"contract":RESOLUTION,"workflow_id":workflow,"dispatch_id":b["dispatch_id"],
                        "boundary":v["boundary"],"outcome":"interrupted","diagnostic":d,
                        "receipt":None,"return":None,"acceptance":None,"claim":v["claim"],
                        "native_lifecycle":v["native_lifecycle"],field:request["retirement"]}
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
        committed_bytes=canonical_bytes(state)
        temp=_temporary(target.parent,committed_bytes)
        try:
            replace_locked(temp,target,expected)
            _sync_dir(target.parent)
        finally:
            temp.unlink(missing_ok=True)
        try:
            cleanup(root,state,updated,v)
            pending=False
        except (CheckError,OSError):
            pending=True
        return {"outcome":"owner_recovered","new_owner":v["new_owner"],"state_sha256":digest_bytes(committed_bytes),
                "publication_status":"committed","cleanup_pending":pending,
                "transition_authorized":False,"ordinary_success":False}
