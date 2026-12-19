"""Explicit staged publication-lock, unpublished-arm and terminal-binding recovery.

OS guard exclusion proves that no cooperating state publisher holds the guard.
It does not prove that an agent stopped or allow release of an active claim.
"""
from __future__ import annotations

import re

from check_knowledge_targets import (CheckError,digest_bytes,evidence_bytes,strict_json,
    optional_regular_path,ignored_runtime_ref,tracked_exact,git,valid_workflow_id)
from knowledge_bootstrap import _sync_dir
from knowledge_core import pointer,context,prepare,REVIEW,same_reconciliation
from knowledge_lifecycle import binding_ref,current_binding,inspect_lifecycle
from knowledge_recovery import historical
from knowledge_request_validation import PUBLISH_OPERATIONS
from workflow_definition import requires_default,TERMINAL
from runtime_state_publication import (LOCK_CONTRACT,lock_path,guard_path,
    publication_guard,state_lock,check_expected,read_expected_state)
import knowledge_worktree as worktree

PREFIX=".agents/orchestration/runtime/"
OPERATIONS=(set(PUBLISH_OPERATIONS)-{"recover-lock"}) | {
    "bootstrap-publish","transition-publish","ordinary-publish","tester-stage","bind-takeover",
    "recover-occupant",  # Historical structured lock only; not a dispatchable operation.
}


def reject(message):
    raise CheckError("core_control_recovery_invalid",message)


def identity(root,state):
    workflow=state["workflow_id"]
    valid_workflow_id(workflow)
    if not requires_default(state):
        reject("Recovery requires staged v6 delivery")
    ref=PREFIX+workflow+".json"
    ignored_runtime_ref(root,workflow,ref)
    return workflow,ref,root/ref


def control_ref(root,target):
    ref=target.relative_to(root).as_posix()
    optional_regular_path(root,ref)
    if tracked_exact(root,ref) or git(root,"check-ignore","-q","--",ref,allowed=(0,1)).returncode:
        reject("Publication control must be ignored and untracked")
    return ref


def validate_lock_record(value,state_name,guard,*,bootstrap):
    if (not isinstance(value,dict) or set(value)!={"contract","state_name","expected_state_sha256",
            "operation","boundary","guard_token","token"}
            or value["contract"]!=LOCK_CONTRACT or value["state_name"]!=state_name
            or not isinstance(guard,str) or not re.fullmatch(r"[0-9a-f]{32}",guard)
            or not isinstance(value["operation"],str) or value["operation"] not in OPERATIONS
            or value["guard_token"]!=guard
            or (bootstrap and value["operation"]!="bootstrap-publish")
            or not isinstance(value["expected_state_sha256"],str)
            or not re.fullmatch(r"[0-9a-f]{64}",value["expected_state_sha256"])
            or not isinstance(value["token"],str) or not re.fullmatch(r"[0-9a-f]{32}",value["token"])):
        reject("Unattributable/legacy publication lock; retain for offline review")


def lock_observation(root,state,guard,*,bootstrap=False):
    workflow,ref,target=identity(root,state)
    raw=evidence_bytes(root,ref)
    if strict_json(raw,ref,"core_control_recovery_invalid")!=state:
        reject("Runtime state changed during lock recovery")
    lock_ref=control_ref(root,target.with_name(workflow+"-bootstrap.lock") if bootstrap else lock_path(target))
    lock_raw=evidence_bytes(root,lock_ref)
    value=strict_json(lock_raw,lock_ref,"core_control_recovery_invalid")
    validate_lock_record(value,target.name,guard,bootstrap=bootstrap)
    if "project_knowledge" not in state.get("execution", {}):
        if value["operation"] != "bootstrap-publish":
            reject("Unenrolled state permits only exact bootstrap publication lock recovery")
        from knowledge_bootstrap import verify_initial
        verify_initial(root, ref, state)
    return {"contract":"knowledge-core-lock-recovery/v1","workflow_id":workflow,
            "state_sha256":digest_bytes(raw),"lock":{"ref":lock_ref,"sha256":digest_bytes(lock_raw)},
            "record":value}


def takeover_locks(root,state,*,confirmed=None,committed=None):
    """Observe both names together; only a matching confirmation permits removal."""
    workflow,ref,target=identity(root,state)
    paths=(lock_path(target),target.with_name(workflow+"-bootstrap.lock"))
    if not any(optional_regular_path(root,p.relative_to(root).as_posix()) for p in paths):
        if confirmed:
            reject("Retained lock disappeared during confirmation")
        return []
    control_ref(root,guard_path(target))
    with publication_guard(target,create=False) as guard:
        observed=[]
        for bootstrap,path in enumerate(paths):
            if optional_regular_path(root,path.relative_to(root).as_posix()) is None:
                continue
            diagnostic=lock_observation(root,state,guard,bootstrap=bootstrap)
            record=diagnostic["record"]
            if committed is not None:
                # The original CAS used the preimage. A subsequent cleanup
                # locks the unchanged committed state without a boundary.
                original=(record["operation"]=="bind-takeover"
                          and record["expected_state_sha256"]==committed["state_sha256"]
                          and record["boundary"]==committed["boundary"])
                cleanup=(record["operation"]=="recover-owner-cleanup"
                         and record["expected_state_sha256"]==diagnostic["state_sha256"]
                         and record["boundary"] is None)
                if bootstrap or not (original or cleanup):
                    reject("Retained lock is not the committed takeover or its cleanup")
            elif record["expected_state_sha256"]!=diagnostic["state_sha256"]:
                reject("Retained publication lock differs from current state")
            observed.append(diagnostic)
        if confirmed is None and committed is None:
            return observed
        if committed is None and observed!=confirmed:
            reject("Retained publication controls changed during confirmation")
        from knowledge_provenance import store
        refs=[store(root,workflow,"owner-lock",d) for d in observed]
        for d in observed:
            check_expected(target,d["state_sha256"])
            lock=d["lock"]
            evidence_bytes(root,lock["ref"],lock["sha256"])
            (root/lock["ref"]).unlink()
            _sync_dir(target.parent)
        return refs


def retained_lock(root,state,request):
    workflow,ref,target=identity(root,state)
    control_ref(root,guard_path(target))
    with publication_guard(target,create=False) as guard:
        diagnostic=lock_observation(root,state,guard)
        if "diagnostic" in request and pointer(root,workflow,request["diagnostic"])!=diagnostic:
            reject("Lock recovery diagnostic differs from current state/lock")
        return {"diagnostic":diagnostic,"transition_authorized":False}


def recover_lock(root,state_ref,expected,request):
    state=strict_json(read_expected_state(root,state_ref,expected),state_ref,"core_control_recovery_invalid")
    workflow,ref,target=identity(root,state)
    if state_ref!=ref or "diagnostic" not in request:
        reject("Persist exact lock recovery diagnostic before cleanup")
    control_ref(root,guard_path(target))
    with publication_guard(target,create=False) as guard:
        check_expected(target,expected)
        diagnostic=lock_observation(root,state,guard)
        if pointer(root,workflow,request["diagnostic"])!=diagnostic:
            reject("Lock recovery diagnostic differs from current state/lock")
        lock=diagnostic["lock"]
        evidence_bytes(root,lock["ref"],lock["sha256"])
        (root/lock["ref"]).unlink()
        _sync_dir(target.parent)
        return {"outcome":"publication_lock_recovered","diagnostic":request["diagnostic"],
                "transition_authorized":False}


def orphan_arm(root,state,request,*,guard=None):
    """A lease acquired before arm CAS granted no cooperating dispatch authority."""
    k,_,workflow=context(root,state)
    if any(k.get(key) for key in ("outstanding_boundary","expected_review","dispatch_claim","partial_recovery")):
        reject("Unpublished arm recovery cannot close an active dispatch")
    worktree.require_parent_idle(root,workflow)
    diagnostic=pointer(root,workflow,request["diagnostic"])
    _,ref,target=identity(root,state)
    record=diagnostic.get("record",{})
    if guard is None:
        control_ref(root,guard_path(target))
        with publication_guard(target,create=False) as token:
            guard=token
    if record.get("guard_token")!=guard:
        reject("Unpublished arm recovery differs from original publication guard")
    active=record.get("boundary")
    if (diagnostic.get("contract")!="knowledge-core-lock-recovery/v1" or diagnostic.get("workflow_id")!=workflow
            or diagnostic.get("state_sha256")!=digest_bytes(evidence_bytes(root,ref))
            or record.get("expected_state_sha256")!=diagnostic["state_sha256"]
            or record.get("contract")!=LOCK_CONTRACT or record.get("operation") not in ("arm","review-arm")
            or record.get("state_name")!=target.name):
        reject("Unpublished arm requires exact recovered pre-CAS arm lock evidence")
    boundary=pointer(root,workflow,active)
    chain=inspect_lifecycle(root,workflow,active,boundary,None)
    if chain["status"]!="unclaimed":
        reject("Unpublished arm has actual lifecycle evidence")
    outputs=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs")
    if not isinstance(outputs,list) or any(isinstance(e,dict) and e.get("dispatch_id")==boundary["dispatch_id"] for e in outputs):
        reject("Unpublished arm has indexed return or unknown result index")
    review=record["operation"]=="review-arm"
    proposed=prepare(root,state,{"dispatch":boundary["dispatch"],"allowed_paths":boundary.get("allowed_paths",[])},review=review)
    candidate=dict(proposed["boundary"])
    for name in (("readiness",) if review else ("preflight","baseline")):
        retained=pointer(root,workflow,boundary[name])
        matches=(retained==proposed[name] if name=="baseline"
                 else same_reconciliation(proposed[name],retained))
        if not matches:
            reject("Unpublished arm baseline/readiness changed")
        candidate[name]=boundary[name]
    if boundary!=candidate:
        reject("Unpublished arm no longer matches prepared boundary")
    return {"boundary":active,"diagnostic":request["diagnostic"],"transition_authorized":False}


def recover_orphan_arm(root,state,request,*,guard):
    result=orphan_arm(root,state,request,guard=guard)
    return {"outcome":"unpublished_arm_lease_recovered",**result}


def retained_binding(root,state,request,*,under_lock=False):
    workflow,ref,target=identity(root,state)
    if state.get("current_state") not in TERMINAL:
        reject("Live binding cannot be transferred or cleared")
    if strict_json(evidence_bytes(root,ref),ref,"core_control_recovery_invalid")!=state:
        reject("Runtime state changed during binding recovery")
    historical(root,state)
    from knowledge_recovery import verify_retained_workspace
    verify_retained_workspace(root,state)
    worktree.require_parent_idle(root,workflow)
    if (optional_regular_path(root,PREFIX+workflow+"-bootstrap.lock") is not None
            or (not under_lock and optional_regular_path(root,PREFIX+workflow+"-core-update.lock") is not None)):
        reject("Binding recovery requires no retained publication lock")
    binding=current_binding(root,workflow)
    if binding is None:
        reject("No exact retained terminal binding")
    diagnostic={"contract":"knowledge-core-binding-recovery/v1","workflow_id":workflow,
                "state_sha256":digest_bytes(evidence_bytes(root,ref)),
                "binding":{"ref":binding_ref(root,workflow),"sha256":digest_bytes(evidence_bytes(root,binding_ref(root,workflow)))},
                "owner":binding["session_sha256"]}
    if "diagnostic" in request and pointer(root,workflow,request["diagnostic"]) != diagnostic:
        reject("Binding recovery diagnostic differs from exact terminal binding")
    return {"diagnostic":diagnostic,"transition_authorized":False}


def recover_binding(root,state_ref,expected,request):
    state=strict_json(read_expected_state(root,state_ref,expected),state_ref,"core_control_recovery_invalid")
    workflow,ref,target=identity(root,state)
    if ref!=state_ref or "diagnostic" not in request:
        reject("Persist exact terminal binding recovery diagnostic before cleanup")
    with state_lock(target,expected,operation="recover-binding"):
        persisted = pointer(root,workflow,request["diagnostic"])
        if current_binding(root,workflow) is None:
            historical(root,state)
            if (state["current_state"] not in TERMINAL or persisted.get("contract")!="knowledge-core-binding-recovery/v1"
                    or persisted.get("workflow_id")!=workflow or persisted.get("state_sha256")!=expected):
                reject("Binding recovery diagnostic differs from terminal state")
            return {"outcome":"binding_already_recovered","diagnostic":request["diagnostic"],"transition_authorized":False}
        result=retained_binding(root,state,request,under_lock=True)
        binding=result["diagnostic"]["binding"]
        evidence_bytes(root,binding["ref"],binding["sha256"])
        (root/binding["ref"]).unlink()
        _sync_dir(target.parent)
        return {"outcome":"binding_recovered","diagnostic":request["diagnostic"],
                "transition_authorized":False}
