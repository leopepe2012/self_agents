"""Exact-approved append-only PRE reservations, independent of retry budgets."""
from copy import deepcopy
import re

from check_knowledge_targets import CheckError, canonical_digest

CONTRACT="knowledge-staging-amendment/v1"
APPROVAL="knowledge-staging-amendment-approval/v1"
FIELDS={"contract","workflow_id","intent","prior_schedule_digest","new_schedule",
        "previous_amendment","after_boundary_count","boundary_prefix_digest",
        "entry_sequence","history_digest","owner","reason","approval"}


def reject(message):
    raise CheckError("staging_amendment_invalid",message)


def validate_schedule(value):
    if (not isinstance(value,dict) or set(value)!={"writer_dispatch_id","before_writer_dispatch_ids"}
            or not isinstance(value["before_writer_dispatch_ids"],list)):
        reject("Expected exact staging schedule shape")
    ids=[value["writer_dispatch_id"],*value["before_writer_dispatch_ids"]]
    if (any(not isinstance(x,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",x) for x in ids)
            or len(ids)!=len(set(ids))):
        reject("Schedule IDs must be exact distinct dispatch identities")
    return value


def additions(prior,new,boundaries):
    validate_schedule(prior)
    validate_schedule(new)
    if new["writer_dispatch_id"]!=prior["writer_dispatch_id"]:
        reject("Amendment cannot change designated writer")
    old=prior["before_writer_dispatch_ids"]
    future=new["before_writer_dispatch_ids"]
    if [did for did in future if did in old]!=old:
        reject("Amendment must preserve every old ID in original order")
    extra=[did for did in future if did not in old]
    if not extra:
        reject("Amendment requires nonempty unused PRE retry additions; existing IDs/no-op refused")
    used={b["dispatch_id"] for b in boundaries}
    if prior["writer_dispatch_id"] in used:
        reject("Writer deadline reached: "+prior["writer_dispatch_id"])
    if used.intersection(extra):
        reject("Added reservation already allocated: "+", ".join(sorted(used.intersection(extra))))
    consumed=[future.index(did) for did in used if did in old]
    if consumed and any(future.index(did)<=max(consumed) for did in extra):
        reject("New reservation cannot precede already-dispatched prefix")
    return extra


def read_chain(root,state,*,historical=False):
    """Replay immutable authority at exact boundary and ordinary-history frontiers."""
    from knowledge_core import pointer
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    refs=k.get("staging_amendments",[])
    if not isinstance(refs,list):
        reject("Invalid amendment pointer lineage")
    if not refs:
        return []
    boundary_refs=k.get("boundary_history",[])
    boundaries=[]
    for ref in boundary_refs:
        resolution=pointer(root,workflow,ref,historical=historical)
        boundaries.append(pointer(root,workflow,resolution["boundary"],historical=historical))
    history=state.get("history",[])
    result=[]
    schedules={}
    heads={}
    last_count=last_sequence=-1
    seen=set()
    intent_refs=[]
    active=k.get("intent")
    while active:
        if active in intent_refs:
            reject("Cyclic amendment intent lineage")
        intent_refs.append(active)
        value=pointer(root,workflow,active,historical=historical)
        active=({"ref":value["previous_intent_ref"],"sha256":value["previous_intent_digest"]}
                if value.get("previous_intent_ref") else None)
    for ref in refs:
        value=pointer(root,workflow,ref,historical=historical)
        if (not isinstance(value,dict) or set(value)!=FIELDS or value["contract"]!=CONTRACT
                or value["workflow_id"]!=workflow or ref["sha256"] in seen or value["intent"] not in intent_refs):
            reject("Invalid, foreign or repeated amendment record")
        seen.add(ref["sha256"])
        original=pointer(root,workflow,value["intent"],historical=historical)
        if original.get("workflow_id")!=workflow or original.get("contract")!="knowledge-intent/v2":
            reject("Amendment must bind an original workflow intent")
        digest=value["intent"]["sha256"]
        prior=schedules.get(digest,original.get("staging_schedule"))
        count=value["after_boundary_count"]
        sequence=value["entry_sequence"]
        if (type(count) is not int or not 0<=count<=len(boundaries) or count<last_count
                or type(sequence) is not int or not 0<=sequence<=len(history) or sequence<last_sequence
                or value["boundary_prefix_digest"]!=canonical_digest(boundary_refs[:count])
                or value["history_digest"]!=canonical_digest(history[:sequence])
                or value["previous_amendment"]!=heads.get(digest)
                or value["prior_schedule_digest"]!=canonical_digest(prior)):
            reject("Amendment prior schedule, pointer chain or chronology differs")
        if any(b.get("entry_sequence",0)>sequence for b in boundaries[:count]):
            reject("Amendment history prefix predates a consumed boundary")
        if count<len(boundaries) and boundaries[count].get("entry_sequence",0)<sequence:
            reject("Amendment cannot authorize a boundary in the past")
        if not isinstance(value["reason"],str) or not value["reason"].strip():
            reject("Explicit amendment reason required")
        owner=value["owner"]
        if (not isinstance(owner,dict) or set(owner) not in ({"native_owner"},{"native_owner","owner_epoch"})
                or not isinstance(owner.get("native_owner"),str) or not re.fullmatch(r"[0-9a-f]{64}",owner["native_owner"])):
            reject("Amendment requires recorded cooperating native owner")
        if k.get("recovery_authority"):
            from knowledge_owner_recovery import owner_for_boundary
            epoch=owner.get("owner_epoch")
            if type(epoch) is not int or owner_for_boundary(root,workflow,k,epoch,count)!=owner["native_owner"]:
                reject("Amendment owner epoch differs from retained authority")
        else:
            provenances=[pointer(root,workflow,p,historical=historical) for p in k.get("intent_provenance",[])]
            if not any(p.get("intent")==value["intent"] and p.get("native_owner")==owner["native_owner"] for p in provenances):
                reject("Amendment owner differs from intent provenance")
        approval=pointer(root,workflow,value["approval"],historical=historical)
        body={key:item for key,item in value.items() if key!="approval"}
        if (not isinstance(approval,dict) or set(approval)!={"contract","confirmed","approval_ref","amendment"}
                or approval["contract"]!=APPROVAL or approval["confirmed"] is not True
                or not isinstance(approval["approval_ref"],str) or not approval["approval_ref"].startswith("user-approval:")
                or approval["amendment"]!=body):
            reject("Exact user approval of amendment body required; general plan approval is insufficient")
        additions(prior,value["new_schedule"],boundaries[:count])
        schedules[digest]=value["new_schedule"]
        heads[digest]=ref
        last_count,last_sequence=count,sequence
        result.append((ref,value))
    return result


def effective_schedule(root,state,intent,*,intent_ref=None,frontier=None,entry_sequence=None,historical=False):
    k=state["execution"]["project_knowledge"]
    target=intent_ref or k["intent"]
    count=len(k.get("boundary_history",[])) if frontier is None else frontier
    sequence=len(state.get("history",[])) if entry_sequence is None else entry_sequence
    schedule=intent.get("staging_schedule")
    head=None
    for ref,value in read_chain(root,state,historical=historical):
        if value["intent"]==target and value["after_boundary_count"]<=count and value["entry_sequence"]<=sequence:
            schedule=value["new_schedule"]
            head=ref
    return deepcopy(schedule),head


def proposal(root,state,request):
    from knowledge_core import context,pointer
    from knowledge_lifecycle import current_binding
    from knowledge_worktree import require_parent_idle
    from knowledge_request_validation import validate_request
    validate_request("amend-staging-schedule",request)
    k,intent,workflow=context(root,state)
    require_parent_idle(root,workflow)
    if any(k.get(key) for key in ("outstanding_boundary","expected_review","dispatch_claim","plan_control_window",
                                  "partial_recovery","correction_boundary","correction_claim")):
        reject("Amendment requires a settled idle pre-writer frontier")
    binding=current_binding(root,workflow)
    if binding is None:
        reject("Amendment requires current cooperating native owner")
    value=pointer(root,workflow,request["amendment"])
    owner={"native_owner":binding["session_sha256"]}
    if k.get("recovery_authority"):
        owner["owner_epoch"]=len(k.get("owner_transfers",[]))
    if (value.get("intent")!=k["intent"] or value.get("owner")!=owner
            or value.get("after_boundary_count")!=len(k.get("boundary_history",[]))
            or value.get("entry_sequence")!=len(state.get("history",[]))):
        reject("Amendment must bind current intent, native owner and exact frontier")
    updated=deepcopy(k)
    updated.setdefault("staging_amendments",[]).append(request["amendment"])
    read_chain(root,{**state,"execution":{**state["execution"],"project_knowledge":updated}})
    return {"outcome":"staging_schedule_amended","project_knowledge":updated,"transition_authorized":False}
