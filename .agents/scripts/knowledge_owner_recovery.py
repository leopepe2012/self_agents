"""Signed external, enrolled console and confirmed main-session owner recovery.

Local operator assertions are unauthenticated, not independent attestation or
host fencing. Same-OS processes can forge declarations or bypass cooperating
guards. Interactive takeover can pin the original binding at first transfer.
The signed authority accessor remains exclusive to external evidence.
"""
from __future__ import annotations
import base64
import copy
import json
import os
import re
import subprocess
from datetime import datetime, timezone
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
BIND_AUTHORITY="knowledge-core-recovery-authority/bind-v1"
TAKEOVER="knowledge-core-bind-takeover/v1"
BIND_MODE="local_bind_confirmation"
CESSATION=("operator_cessation","external_cessation","takeover_cessation")


def takeover_prompt(workflow):
    return f"Take over workflow {workflow}? Confirm the old session and all its children have stopped. Partial edits will be kept."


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
    if value.get("contract")==BIND_AUTHORITY:
        record=read_snapshot(root,workflow,"binding",value["binding_sha256"],historical=historical)
        if (not k.get("owner_transfers") or value!={"contract":BIND_AUTHORITY,"workflow_id":workflow,
                "initial_owner":record.get("session_sha256"),"binding_sha256":value["binding_sha256"],
                "mode":BIND_MODE,"prompt":takeover_prompt(workflow)}
                or record.get("contract")!="knowledge-core-session-binding/v1"
                or record.get("workflow_id")!=workflow or record.get("state_ref")!=ROOT+workflow+".json"
                or not SHA.fullmatch(value["initial_owner"])):
            reject("Invalid late binding authority")
        return value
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
    record=pointer(root,workflow,ref,historical=historical)
    # A bind declaration can follow signed or console transfers. It is never
    # independent attestation and cannot authorize either of those protocols.
    if record.get("contract")==TAKEOVER:
        keys={"contract","workflow_id","authority","binding_sha256","previous_transfer","old_owner","new_owner",
              "state_sha256","history_digest","history_count","boundary_count","intent","boundary","claim",
              "native_lifecycle","markers","observed_snapshot","assurance","independently_attested","prompt",
              "confirmed","confirmed_at","lock_diagnostics"}
        if (set(record)!=keys or record["workflow_id"]!=workflow or record["authority"]!=k["recovery_authority"]
                or record["binding_sha256"]!=a["binding_sha256"] or record["assurance"]!=BIND_MODE
                or record["independently_attested"] is not False or record["confirmed"] is not True
                or record["prompt"]!=takeover_prompt(workflow)
                or not isinstance(record["confirmed_at"],str) or not record["confirmed_at"].strip()
                or any(type(record[n]) is not int or record[n]<0 for n in ("history_count","boundary_count"))
                or any(not SHA.fullmatch(record[n]) for n in ("old_owner","new_owner","state_sha256","history_digest"))
                or not isinstance(record["markers"],list) or not isinstance(record["lock_diagnostics"],list)):
            reject("Invalid interactive owner retirement")
        from knowledge_recovery_control import validate_lock_record
        locks=set()
        guard=None
        for diagnostic in record["lock_diagnostics"]:
            d=pointer(root,workflow,diagnostic,historical=historical)
            if (not isinstance(d,dict) or d.get("contract")!="knowledge-core-lock-recovery/v1"
                    or not isinstance(d.get("record"),dict) or not isinstance(d.get("lock"),dict)
                    or not isinstance(d["lock"].get("ref"),str)
                    or not isinstance(d["lock"].get("sha256"),str)):
                reject("Malformed takeover lock evidence")
            name=d["lock"]["ref"]
            if guard is None:
                guard=d["record"].get("guard_token")
            validate_lock_record(d["record"],workflow+".json",guard,bootstrap=name.endswith("-bootstrap.lock"))
            if (d.get("workflow_id")!=workflow
                    or d.get("state_sha256")!=record["state_sha256"] or name in locks
                    or name not in (ROOT+workflow+"-core-update.lock",ROOT+workflow+"-bootstrap.lock")
                    or not SHA.fullmatch(d["lock"]["sha256"])
                    or d["record"]["expected_state_sha256"]!=record["state_sha256"]):
                reject("Foreign or repeated takeover lock evidence")
            locks.add(name)
        return record
    if a["contract"]!=LOCAL_AUTHORITY:
        return signed(root,workflow,k,ref,historical=historical)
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
        late=not prefix and a["contract"]==BIND_AUTHORITY
        if ((late and ("recovery_authority" in prior_k or v["contract"]!=TAKEOVER))
                or (not late and prior_k.get("recovery_authority")!=k["recovery_authority"])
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
            field=cessation_field(v)
            if (e.get(field)!=ref or any(e.get(n) is not None for n in CESSATION if n!=field) or e.get("boundary")!=v["boundary"]
                    or e.get("claim")!=v["claim"] or e.get("outcome")!="interrupted"):
                reject("Owner retirement does not close its exact claim")
            from knowledge_delivery_revision import current_revision
            b=pointer(root,workflow,v["boundary"],historical=historical)
            verify_abandoned(root,workflow,k,b,e,historical=historical,retained=v)
            if prior_k.get("partial_recovery"):
                from knowledge_recovery import validate_partial
                validate_partial(root,workflow,b,e,prior_k["partial_recovery"],historical=historical)
            if current_revision(root,prior_state,v["boundary"],b,historical=historical)!=e.get("delivery_revision"):
                reject("Retirement resolution differs from signed pre-retirement delivery revision")
            end=count+1
        else:
            if any(v.get(n) is not None for n in ("claim","native_lifecycle","lease","observed_snapshot")) or v["markers"]:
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
    if (a["initial_owner"]!=record["session_sha256"] or a["binding_sha256"]!=digest_bytes(evidence_bytes(root,binding_ref(root,workflow)))):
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
    return {"mode": a.get("mode","signed"),
            "owner_epoch": len(chain), "binding_owner": owner,
            "retired_owners": [v["old_owner"] for _, v, _ in chain],
            "latest_retirement": chain[-1][0] if chain else None,
            "external_recovery_available": a["contract"]=="knowledge-core-recovery-authority/v1",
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


def pre_pin_owner(root,workflow,k,collection,ref,*,historical=False):
    """Epoch-less records are valid only inside the immutable pre-pin prefix."""
    a=lineage_authority(root,workflow,k,historical=historical)
    if a["contract"]!=BIND_AUTHORITY:
        reject("Missing ownership epoch outside late pin")
    first=retirement(root,workflow,k,k["owner_transfers"][0],historical=historical)
    prior=read_snapshot(root,workflow,"state",first["state_sha256"],historical=historical)
    prefix=prior["execution"]["project_knowledge"].get(collection,[])
    if ref not in prefix or k.get(collection,[])[:len(prefix)]!=prefix:
        reject("Epoch-less evidence is not in the original owner prefix")
    return a["initial_owner"]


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
        epoch=b.get("owner_epoch")
        if ("owner_epoch" not in b and authority_value["contract"]==BIND_AUTHORITY
                and chain and ordinal<chain[0][2]):
            # transfers() proved both the closed prefix and any interrupted arm.
            epoch=0
        expected=_owner_at_verified_epoch(chain,authority_value["initial_owner"],epoch,ordinal)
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


def observe(root,state,request,*,_locked=False,_bind=False):
    workflow=state["workflow_id"]
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Owner recovery requires live staged v6")
    verify_default_policy(root,state)
    k=state["execution"]["project_knowledge"]
    a=None if _bind and "recovery_authority" not in k else lineage_authority(root,workflow,k)
    raw=raw_binding(root,workflow)
    if raw is None:
        reject("Original binding missing")
    old=effective_owner(root,workflow,k,raw)
    new=request["new_owner"]
    if not isinstance(new,str) or not SHA.fullmatch(new) or new==old or new in {v["old_owner"] for _,v,_ in transfers(root,workflow,k)}:
        reject("Expected distinct actual new main session path digest")
    if state["execution"].get("advisor_reconciliation",{}).get("mode") in ("checkpoint","enforce"):
        reject("Independent advisor session recovery must be resolved separately")
    if _bind:
        from knowledge_recovery import require_unfenced
        require_unfenced(root,workflow)
        if state.get("status")!="running":
            reject("Takeover requires a running workflow")
    if (not _bind or _locked) and optional_regular_path(root,ROOT+workflow+"-bootstrap.lock") is not None:
        reject("Retained bootstrap lock requires separate recovery")
    if not _bind and not _locked and optional_regular_path(root,ROOT+workflow+"-core-update.lock") is not None:
        reject("Retained publication lock requires core-recover-lock")
    closed(root,workflow,k)
    from knowledge_finalization import require_unprepared
    require_unprepared(root,state,"owner retirement")
    if k.get("plan_control_window"):
        reject("Resolve exact planner window before owner transfer")
    if k.get("partial_recovery") and not (_bind and k.get("outstanding_boundary")):
        reject("Resolve previously recorded partial recovery before owner transfer")
    if k.get("correction_boundary") or k.get("correction_claim"):
        reject("Resolve exact outstanding correction before owner transfer")
    if k.get("outstanding_boundary") and k.get("expected_review"):
        reject("Ambiguous outstanding owner boundaries")
    active=k.get("outstanding_boundary") or k.get("expected_review")
    claim=k.get("dispatch_claim")
    chain=None
    snapshot=None
    if active:
        k,intent,workflow=context(root,state)
        b=pointer(root,workflow,active)
        from knowledge_delivery_revision import current_revision
        current_revision(root,state,active,b)
        if not _bind or claim is not None:
            require_claim(root,workflow,k,active,b)
        if _bind:
            from knowledge_indexed_hold import load_hold
            if load_hold(root,workflow,active) or b["intent_digest"]!=k["intent"]["sha256"]:
                reject("Outstanding indexed hold or changed intent blocks takeover")
        epoch=len(k.get("owner_transfers",[])) if a else None
        if (b["native_owner"]!=old or b["state"]!=state["current_state"] or b["role"]!=state["active_agent"]
                or b.get("owner_epoch")!=epoch):
            reject("Outstanding boundary differs from current owner epoch/stage")
        chain=inspect_lifecycle(root,workflow,active,b,claim,owner=old)
        if chain["status"] not in UNKNOWN and not (_bind and claim is None and chain["status"]=="unclaimed"):
            reject("Use ordinary native veto recovery for known no-start")
        if not _bind and a["contract"]==LOCAL_AUTHORITY and chain.get("terminal") and any(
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
            "authority":k.get("recovery_authority"),"binding_sha256":digest_bytes(evidence_bytes(root,binding_ref(root,workflow))),
            "previous_transfer":(k.get("owner_transfers") or [None])[-1],
            "old_owner":old,"new_owner":new,"state_sha256":digest_bytes(raw_state),
            "history_digest":canonical_digest(history),"history_count":len(history),
            "boundary_count":len(k.get("boundary_history",[])),"intent":k.get("intent"),
            "boundary":active,"claim":claim,"native_lifecycle":chain,"markers":markers,
            "lease":None,"observed_snapshot":snapshot}


def cessation_field(v):
    if v["contract"]==TAKEOVER:
        return "takeover_cessation"
    return "operator_cessation" if v["contract"]==DECLARATION else "external_cessation"


def verify_abandoned(root,workflow,k,b,e,*,historical=False,retained=None):
    fields=[key for key in CESSATION if e.get(key) is not None]
    if len(fields)!=1:
        reject("Mixed cessation authority")
    ref=e[fields[0]]
    v=retained or retirement(root,workflow,k,ref,historical=historical)
    takeover=v["contract"]==TAKEOVER
    if fields[0]!=cessation_field(v):
        reject("Cessation authority mode differs")
    if (ref not in k.get("owner_transfers",[]) or v["boundary"]!=e["boundary"] or v["claim"]!=e["claim"]
            or v["old_owner"]!=b.get("native_owner") or v["native_lifecycle"]!=e["native_lifecycle"]
            or (e["native_lifecycle"]["status"] not in UNKNOWN
                and not (takeover and e["claim"] is None and e["native_lifecycle"]=={"status":"unclaimed"}))):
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
        if takeover and snapshot!=before:
            from knowledge_recovery import validate_partial
            partial=validate_partial(root,workflow,b,e,e["partial_mutation"],historical=historical)
            if partial["observed_snapshot"]!=snapshot:
                reject("Takeover delta does not match retirement")
        elif "partial_mutation" in e:
            reject("Unexpected takeover delta")
    elif v["observed_snapshot"] is not None or "partial_mutation" in e:
        reject("Reviewer retirement cannot claim mutation snapshot")


def cleanup(root,state,k,v):
    # Only controls retained by the committed state pointer may be removed.
    # Cleanup is replayable after a crash; orphan records grant no authority.
    workflow=state["workflow_id"]
    allowed={ROOT+workflow+"-evidence/"+n for n in ("core-parent-live.json","core-delegated-writer-live.json")}
    if any(m.get("ref") not in allowed for m in v["markers"]):
        reject("Signed cleanup contains foreign marker path")
    observed={m["ref"]:m for m in v["markers"]}
    for ref in allowed:
        if optional_regular_path(root,ref) is not None:
            if ref not in observed:
                reject("Unobserved live marker blocks owner cleanup")
            evidence_bytes(root,ref,observed[ref]["sha256"])
    for marker in reversed(v["markers"]):
        ref=marker["ref"]
        if optional_regular_path(root,ref) is not None:
            raw=evidence_bytes(root,ref,marker["sha256"])
            if strict_json(raw,ref,"core_owner_recovery_invalid")!=marker["record"]:
                reject("Retired marker changed")
            (root/ref).unlink()
            _sync_dir((root/ref).parent)


def interactive_bind(root,workflow,session,expected,*,confirmation=None,resume=False):
    """Internal host bridge. Only a digest crosses the UI wait, never proposed state."""
    from knowledge_recovery_control import takeover_locks
    from check_knowledge_targets import evidence_membership_pass, valid_workflow_id
    valid_workflow_id(workflow)
    ref=ROOT+workflow+".json"
    ignored_runtime_ref(root,workflow,ref)
    state=strict_json(read_expected_state(root,ref,expected),ref,"core_owner_recovery_invalid")
    if state.get("workflow_id")!=workflow:
        reject("Foreign workflow state")
    k=state["execution"]["project_knowledge"]
    with evidence_membership_pass():
        if resume:
            chain=transfers(root,workflow,k)
            if not chain or chain[-1][1]["contract"]!=TAKEOVER:
                reject("No confirmed takeover to finish")
            latest,v,end=chain[-1]
            if (session!=v["new_owner"] or effective_owner(root,workflow,k,raw_binding(root,workflow))!=session
                    or len(k.get("boundary_history",[]))!=end or len(state["history"])!=v["history_count"]
                    or canonical_digest(state["history"])!=v["history_digest"]
                    or any(k.get(n) for n in ("outstanding_boundary","expected_review","dispatch_claim",
                                              "correction_boundary","correction_claim","partial_recovery"))):
                reject("Owner or frontier changed since takeover")
            takeover_locks(root,state,committed=v)
            return publish(root,ref,expected,"recover-owner-cleanup",{"retirement":latest})
        request={"new_owner":session}
        observation=observe(root,state,request,_bind=True)
        locks=takeover_locks(root,state)
        digest=canonical_digest([observation,locks])
        if confirmation is None:
            return {"prompt":takeover_prompt(workflow),"digest":digest}
        if confirmation!=digest:
            reject("Owner, lifecycle, workspace or controls changed during confirmation")
        diagnostics=takeover_locks(root,state,confirmed=locks)
        try:
            return publish(root,ref,expected,"bind-takeover",request,_bind=(observation,diagnostics))
        except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            committed=getattr(exc,"committed_state_sha256",None)
            if not committed:
                raise
            return {"publication_status":"committed","state_sha256":committed,
                    "new_owner":session,"cleanup_pending":True}


def confirmed_retirement(root,workflow,updated,observation,diagnostics):
    v=dict(observation)
    v.pop("lease")
    if not v["authority"]:
        binding=evidence_bytes(root,binding_ref(root,workflow),v["binding_sha256"])
        retain_snapshot(root,workflow,"binding",binding)
        authority_value={"contract":BIND_AUTHORITY,"workflow_id":workflow,"initial_owner":v["old_owner"],
                         "binding_sha256":v["binding_sha256"],"mode":BIND_MODE,"prompt":takeover_prompt(workflow)}
        v["authority"]=updated["recovery_authority"]=store(root,workflow,"recovery-authority",authority_value)
    v.update(contract=TAKEOVER,assurance=BIND_MODE,independently_attested=False,
             prompt=takeover_prompt(workflow),confirmed=True,confirmed_at=datetime.now(timezone.utc).isoformat(),
             lock_diagnostics=diagnostics)
    return v


@observe_state_commit
def publish(root,state_ref,expected,operation,request,*,_operator=None,_bind=None):
    raw=read_expected_state(root,state_ref,expected)
    state=strict_json(raw,state_ref,"core_owner_recovery_invalid")
    workflow=state["workflow_id"]
    if state_ref!=ROOT+workflow+".json":
        reject("Expected canonical state")
    ignored_runtime_ref(root,workflow,state_ref)
    target=root/state_ref
    if (operation=="bind-takeover")!=(_bind is not None):
        reject("Interactive takeover requires a fresh host observation")
    with state_lock(target,expected,operation=operation,boundary=_bind[0]["boundary"] if _bind else None):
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
        updated=copy.deepcopy(k)
        if _bind:
            observation=observe(root,state,request,_locked=True,_bind=True)
            if observation!=_bind[0]:
                reject("Takeover observation changed before publication")
            v=confirmed_retirement(root,workflow,updated,observation,_bind[1])
            retirement_ref=store(root,workflow,"owner-takeover",v)
        else:
            a=lineage_authority(root,workflow,k)
            local=a["contract"]==LOCAL_AUTHORITY
            if local and _operator is not _OPERATOR_COMMIT:
                reject("Local mode requires the operator console command")
            retirement_ref=request["retirement"]
            v=retirement(root,workflow,k,retirement_ref)
            if v["contract"]==TAKEOVER:
                reject("A retained bind confirmation cannot authorize recover-owner")
            observation=observe(root,state,{"new_owner":v["new_owner"]},_locked=True)
            if v["boundary"] is not None:
                b=pointer(root,workflow,v["boundary"])
                if b["contract"]==MUTATION:
                    if observation["observed_snapshot"]!=pointer(root,workflow,b["baseline"]):
                        reject("Owner retirement requires exact original baseline restoration")
                    observation["observed_snapshot"]=v["observed_snapshot"]
            if any(v[key]!=(DECLARATION if local and key=="contract" else value) for key,value in observation.items()):
                reject("Retirement differs from actual state, owner, lease or lifecycle")
        field=cessation_field(v)
        updated.setdefault("owner_transfers",[]).append(retirement_ref)
        if v["boundary"] is not None:
            b=pointer(root,workflow,v["boundary"])
            diag={"contract":"knowledge-core-interrupted/v1","workflow_id":workflow,"boundary":v["boundary"],
                  "dispatch_id":b["dispatch_id"],"outcome":"interrupted","native_lifecycle":v["native_lifecycle"],
                  field:retirement_ref}
            if _bind and b["contract"]==MUTATION:
                from knowledge_recovery import partial_observation, validate_partial
                from knowledge_core import trusted_controls
                controls=trusted_controls(root,pointer(root,workflow,v["intent"]))
                partial=partial_observation(root,workflow,b,v["boundary"],v["claim"],
                                            v["native_lifecycle"],v["observed_snapshot"],controls)
                previous=updated.pop("partial_recovery",None)
                saved=validate_partial(root,workflow,b,v,previous) if previous else None
                if partial:
                    diag["partial_mutation"]=previous if saved==partial else store(root,workflow,"owner-partial",partial)
            from knowledge_delivery_revision import current_revision
            revision=current_revision(root,state,v["boundary"],b)
            if revision:
                if _bind:
                    diag.update(delivery_revision=revision,return_unavailable_reason="Confirmed takeover without indexed ordinary return")
                else:
                    diag.update(delivery_revision=revision,restored_baseline=b["baseline"],
                                return_unavailable_reason=("Local operator" if local else "Signed owner")+" cessation without indexed ordinary return: "+v["reason"])
            d=store(root,workflow,"owner-interrupted",diag)
            resolution={"contract":RESOLUTION,"workflow_id":workflow,"dispatch_id":b["dispatch_id"],
                        "boundary":v["boundary"],"outcome":"interrupted","diagnostic":d,
                        "receipt":None,"return":None,"acceptance":None,"claim":v["claim"],
                        "native_lifecycle":v["native_lifecycle"],field:retirement_ref}
            if "partial_mutation" in diag:
                resolution["partial_mutation"]=diag["partial_mutation"]
            from workflow_definition import s_profile
            if s_profile(k):
                from knowledge_return_rejection import RESOLUTION_V2
                resolution.update(contract=RESOLUTION_V2,return_disposition="not_delivered")
                if revision:
                    resolution["delivery_revision"]=revision
            updated.setdefault("boundary_history",[]).append(store(root,workflow,"owner-resolution",resolution))
            if _bind:
                updated.pop("outstanding_boundary" if b["contract"]==MUTATION else "expected_review",None)
            else:
                updated["outstanding_boundary"]=updated["expected_review"]=None
            updated["review"]=updated["completion"]=None
            updated.pop("dispatch_claim",None)
        retain_snapshot(root,workflow,"state",raw)
        records=closed(root,workflow,updated)
        state["execution"]["project_knowledge"]=updated
        verify_historical_owner_epochs(root,state,records)
        if _bind:
            evidence_bytes(root,binding_ref(root,workflow),v["binding_sha256"])
            if marker_observation(root,workflow,v["boundary"],v["claim"],v["native_lifecycle"] or {},v["old_owner"])!=v["markers"]:
                reject("Live markers changed before takeover CAS")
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
