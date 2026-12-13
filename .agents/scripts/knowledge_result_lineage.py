"""B2 provisional index ownership. No result here authorizes a transition."""
import copy
from check_knowledge_targets import CheckError, evidence_bytes
from workflow_definition import b2_profile

CONTRACT="knowledge-result-candidate/v1"


def reject(message):
    raise CheckError("core_result_lineage_invalid",message)


def index(state):
    items=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs")
    if not isinstance(items,list):
        reject("Expected ordinary result index")
    return items


def matches(state,did):
    return [item for item in index(state) if isinstance(item,dict) and item.get("dispatch_id")==did]


def protect_index(root,state,updated):
    from knowledge_core import pointer
    k=state["execution"]["project_knowledge"]
    ids=set()
    for ref in (k.get("outstanding_boundary"),k.get("expected_review")):
        if ref:
            ids.add(pointer(root,state["workflow_id"],ref)["dispatch_id"])
    for ref in k.get("boundary_history",[]):
        ids.add(pointer(root,state["workflow_id"],ref)["dispatch_id"])
    def projection(value):
        return [x for x in index(value) if isinstance(x,dict) and
                ("candidate" in x or
                 (isinstance(x.get("dispatch_id"),str) and x["dispatch_id"] in ids) or
                 ("result_contract" in x and not (x.get("result_contract")=="result-contract/v1"
                    and x.get("agent")=="worker" and x.get("variant")=="implementer.change")))]
    if projection(state)!=projection(updated):
        reject("Ordinary publication cannot append, delete or replace protected core result index")


def verified_record(root,workflow,boundary,record_ref,*,historical=False,retained_only=False):
    from knowledge_core import pointer
    from check_knowledge_targets import digest_bytes
    from knowledge_delivery_revision import snapshot_ref
    record=pointer(root,workflow,record_ref,historical=historical)
    dispatch=pointer(root,workflow,boundary["dispatch"],historical=historical)
    if (record.get("contract")!=CONTRACT or record.get("workflow_id")!=workflow
            or record.get("dispatch")!=boundary["dispatch"] or record.get("dispatch_id")!=boundary["dispatch_id"]
            or record.get("intent_digest")!=boundary["intent_digest"]
            or record.get("variant")!=dispatch["variant"] or record.get("agent")!=dispatch["agent"]):
        reject("Result candidate identity differs from boundary")
    from check_knowledge_targets import strict_json, relative_posix
    if boundary["role"]=="code_reviewer":
        slot=record.get("review_report_ref")
        if slot is not None and (not isinstance(slot,str) or not relative_posix(slot)
                or not slot.startswith(f".agents/orchestration/runtime/{workflow}-evidence/")):
            reject("Invalid reviewer artifact slot in candidate")
    elif "review_report_ref" in record:
        reject("Non-review candidate cannot carry reviewer artifact identity")
    # Superseded candidates are historical evidence, not live aliases. Pin
    # all three input bytes so a later canonical result cannot erase them.
    def retained_field(field,snapshot_field):
        original=record[field]
        saved=record[snapshot_field]
        if (not isinstance(original,dict) or set(original)!={"ref","sha256"}
                or not isinstance(original["ref"],str)
                or not relative_posix(original["ref"])
                or not original["ref"].startswith(f".agents/orchestration/runtime/{workflow}-evidence/")
                or saved!=snapshot_ref(workflow,original["sha256"])):
            reject("Candidate snapshot identity differs")
        raw=pointer(root,workflow,saved,json=False,historical=historical)
        if digest_bytes(raw)!=original["sha256"]:
            reject("Candidate snapshot bytes differ")
        if not retained_only and pointer(root,workflow,original,json=False,historical=historical)!=raw:
            reject("Live candidate evidence differs")
        return raw
    retained_field("return","raw_snapshot")
    strict_json(retained_field("ordinary_evidence","ordinary_snapshot"),"ordinary evidence","core_result_lineage_invalid")
    if "supersedes" in record:
        verify_supersession(root,workflow,boundary,record,historical=historical)
    report=strict_json(retained_field("acceptance","acceptance_snapshot"),"checker evidence","core_result_lineage_invalid")
    if (report.get("dispatch_id")!=boundary["dispatch_id"] or report.get("variant")!=dispatch["variant"]
            or report.get("schema",{}).get("outcome")!="valid"
            or report.get("dispatch_boundary",{}).get("outcome")!="verified"
            or report.get("transition",{}).get("in_allowed_events") is not True
            or report.get("transition_authorized") is not False):
        reject("Candidate checker does not establish provisional eligibility")
    return record


def verify_supersession(root,workflow,boundary,record,*,historical):
    """An S successor candidate must be the exact return a committed indexed correction selected."""
    from knowledge_core import pointer
    prior=verified_record(root,workflow,boundary,record["supersedes"],historical=historical,retained_only=True)
    res=pointer(root,workflow,record["correction_resolution"],historical=historical)
    child=pointer(root,workflow,res.get("boundary"),historical=historical)
    if (res.get("outcome")!="corrected" or res.get("successor")!=record["return"] or child.get("mode")!="indexed"
            or child.get("supersedes")!=record["supersedes"] or child.get("parent_boundary")!=record["boundary"]
            or prior["boundary"]!=record["boundary"]):
        reject("Result candidate supersession differs from its committed correction")


def s_supersession(root,workflow,k,boundary,previous,request):
    """S only: a committed indexed correction may replace the candidate it superseded."""
    from knowledge_core import pointer
    from workflow_definition import s_profile
    rows=k.get("correction_lineage",{}).get(boundary["dispatch_id"],[]) if s_profile(k) else []
    if len(previous)!=1 or not rows or rows[-1].get("resolution") is None:
        reject("Conflicting eligible result; controlled supersession required")
    child=pointer(root,workflow,rows[-1]["boundary"])
    res=pointer(root,workflow,rows[-1]["resolution"])
    if (child.get("mode")!="indexed" or res.get("outcome")!="corrected"
            or child.get("supersedes")!=previous[0].get("candidate") or res.get("successor")!=request["return"]):
        reject("Conflicting eligible result; controlled supersession required")
    return {"supersedes":previous[0]["candidate"],"correction_resolution":rows[-1]["resolution"]}


def selected_candidate(root,state,boundary,request):
    workflow=state["workflow_id"]
    rows=matches(state,boundary["dispatch_id"])
    if len(rows)!=1 or not rows[0].get("candidate"):
        reject("Expected one protected eligible result candidate")
    ref=rows[0]["candidate"]
    record=verified_record(root,workflow,boundary,ref)
    k=state["execution"]["project_knowledge"]
    if (record["boundary"]!=(k.get("outstanding_boundary") or k.get("expected_review"))
            or any(record[key]!=request[key] for key in ("return","acceptance","ordinary_evidence"))
            or record.get("delivery_revision")!=(state["execution"].get("dispatch_return",{}).get("delivery_revision") if boundary["role"]=="tester" else None)):
        reject("Current result candidate is stale or differs from requested evidence")
    if boundary["role"]=="code_reviewer" and record.get("review_report_ref")!=state["artifacts"].get("review_report"):
        reject("Reviewer report slot changed after provisional indexing")
    return ref


def verify_committed_candidate(root,workflow,boundary,resolution,*,historical):
    if resolution.get("return_disposition")!="accepted":
        reject("Actual return requires accepted delivery disposition")
    # Once committed, the candidate's immutable copies are authoritative.
    # Before commit selected_candidate() still checks the original live bytes.
    record=verified_record(root,workflow,boundary,resolution["result_candidate"],
                           historical=historical,retained_only=True)
    if (record["boundary"]!=resolution["boundary"] or record["return"]!=resolution["return"]
            or record["acceptance"]!=resolution["acceptance"] or record["ordinary_evidence"]!=resolution["diagnostic"]):
        reject("Committed resolution differs from selected result candidate")
    if resolution.get("review_report") and record.get("review_report_ref")!=resolution["review_report"]["ref"]:
        reject("Committed reviewer report differs from provisional slot")
    return record


COMMITTED_FIELDS={"return":("return","raw_snapshot"),
                  "acceptance":("acceptance","acceptance_snapshot"),
                  "diagnostic":("ordinary_evidence","ordinary_snapshot")}


def nonprotected_journal_projection(root,workflow,boundary,resolution,*,historical=False):
    from knowledge_core import pointer
    from knowledge_finalization import CONTRACT_V4, verify_committed
    if "finalization_journal" not in resolution or "result_candidate" in resolution:
        return None
    value=pointer(root,workflow,resolution["finalization_journal"],historical=historical)
    if value.get("contract")!=CONTRACT_V4:
        return None
    return verify_committed(root,workflow,boundary,resolution,historical=historical)["normalized_return"]


def committed_pointer(root,workflow,boundary,resolution,field,*,historical=False):
    """Resolve only an exact committed ordinary-evidence pointer, never an arbitrary alias."""
    if "result_candidate" not in resolution:
        projection=nonprotected_journal_projection(root,workflow,boundary,resolution,historical=historical)
        return projection[COMMITTED_FIELDS[field][1]] if projection is not None else resolution[field]
    record=verify_committed_candidate(root,workflow,boundary,resolution,historical=historical)
    original,snapshot=COMMITTED_FIELDS[field]
    if record[original]!=resolution[field]:
        reject("Committed evidence pointer differs from candidate")
    return record[snapshot]


def committed_payload(root,workflow,boundary,resolution,*,historical=False):
    """Versioned committed payload; never reinterpret a legacy raw return."""
    from knowledge_core import pointer, normalized_variant
    from check_result_contract import extract_payload
    from workflow_definition import B2_CONTRACT_PROFILE, B3_CONTRACT_PROFILE, B4_CONTRACT_PROFILE
    if "finalization_journal" in resolution:
        from knowledge_finalization import verify_committed, CONTRACT_V2, CONTRACT_V3, CONTRACT_V4
        journal=verify_committed(root,workflow,boundary,resolution,historical=historical)
        if journal["contract"]==CONTRACT_V4:
            return journal["normalized_return"]["envelope"], []
        if (journal["contract"] in (CONTRACT_V2, CONTRACT_V3)
                and journal.get("contract_profile") in (B2_CONTRACT_PROFILE,B3_CONTRACT_PROFILE,B4_CONTRACT_PROFILE)
                and normalized_variant(boundary,journal["normalized_return"]["envelope"])):
            return journal["normalized_return"]["envelope"], []
    raw=pointer(root,workflow,committed_pointer(root,workflow,boundary,resolution,"return",historical=historical),
                json=False,historical=historical)
    return extract_payload(raw.decode("utf-8-sig"))


def committed_evidence_map(root,workflow,records,*,historical):
    """Exact (path, digest) map for already verified ordinary decision evidence."""
    from knowledge_core import pointer
    from check_knowledge_targets import digest_bytes, relative_posix
    from knowledge_delivery_revision import snapshot_ref
    retained={}
    for boundary,resolution in records:
        # Each stage-artifact pair is self-verifying: the snapshot is the
        # content-addressed copy of exactly the original digest. A later
        # overwrite of the canonical path cannot change what was accepted.
        for pair in resolution.get("artifact_snapshots",[]):
            original=pair.get("original") if isinstance(pair,dict) else None
            saved=pair.get("snapshot") if isinstance(pair,dict) else None
            if (not isinstance(original,dict) or set(original)!={"ref","sha256"}
                    or not isinstance(original["ref"],str) or not isinstance(original["sha256"],str)
                    or not relative_posix(original["ref"])
                    or saved!=snapshot_ref(workflow,original["sha256"])):
                reject("Stage artifact snapshot identity differs")
            if digest_bytes(pointer(root,workflow,saved,json=False,historical=historical))!=original["sha256"]:
                reject("Stage artifact snapshot bytes differ")
            retained[(original["ref"],original["sha256"])]=saved
        if "result_candidate" not in resolution:
            projection=nonprotected_journal_projection(root,workflow,boundary,resolution,historical=historical)
            if projection is not None:
                for field,(_,snapshot) in COMMITTED_FIELDS.items():
                    p=resolution[field]
                    retained[(p["ref"],p["sha256"])]=projection[snapshot]
            continue
        record=verify_committed_candidate(root,workflow,boundary,resolution,historical=historical)
        for original,snapshot in COMMITTED_FIELDS.values():
            p=record[original]
            retained[(p["ref"],p["sha256"])]=record[snapshot]
    return retained


def retained_evidence_pointer(ref,retained):
    # Only exact pointers are mapped; unrelated, foreign or modified digests
    # still use ordinary pointer validation and cannot fall back by pathname.
    if isinstance(ref,dict) and set(ref)=={"ref","sha256"} and all(isinstance(x,str) for x in ref.values()):
        return retained.get((ref["ref"],ref["sha256"]),ref)
    return ref


def ingest(root,state,request,*,normalize=False):
    from knowledge_core import context, pointer, require_claim, actual_return, closed
    from knowledge_lifecycle import for_resolution
    from knowledge_provenance import store
    from knowledge_artifact_history import retain_bytes
    import knowledge_worktree as worktree
    k,_,workflow=context(root,state)
    if not b2_profile(k):
        reject("Protected indexing requires pinned B2 profile")
    closed(root,workflow,k)
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if not active or k.get("partial_recovery"):
        reject("Protected indexing requires unreconciled current boundary without partial recovery")
    worktree.require_parent_idle(root,workflow)
    boundary=pointer(root,workflow,active)
    if boundary["state"]!=state["current_state"] or boundary["role"]!=state["active_agent"] or boundary["intent_digest"]!=k["intent"]["sha256"]:
        reject("Result indexing boundary differs from current stage")
    claim=require_claim(root,workflow,k,active,boundary)
    lifecycle=for_resolution(root,workflow,active,boundary,claim)
    if not lifecycle:
        reject("Protected indexing requires actual terminal lifecycle")
    payload,_,report=actual_return(root,state,workflow,boundary,request,require_index=False,normalize=normalize)
    if (report["dispatch_boundary"]["outcome"]!="verified" or report["transition"]["in_allowed_events"] is not True
            or pointer(root,workflow,request["acceptance"])!=report):
        reject("Invalid checker result cannot enter protected index")
    revision=None
    if boundary["role"]=="tester":
        from knowledge_transition import delivered_report
        projection=payload["result"]["pre_test_report" if boundary["state"]=="PRE_IMPLEMENT_TESTING" else "test_report"]
        revision=state["execution"].get("dispatch_return",{}).get("delivery_revision")
        if projection.get("report_ref") or revision:
            delivered_report(root,state,payload)
    raw=pointer(root,workflow,request["return"],json=False)
    previous=matches(state,boundary["dispatch_id"])
    supersession=None
    if previous and not (len(previous)==1 and previous[0].get("result_ref")==request["return"]["ref"]
                         and previous[0].get("acceptance_ref")==request["acceptance"]["ref"]
                         and verified_record(root,workflow,boundary,previous[0]["candidate"],retained_only=True)["return"]==request["return"]):
        supersession=s_supersession(root,workflow,k,boundary,previous,request)
    record={"contract":CONTRACT,"workflow_id":workflow,"dispatch_id":boundary["dispatch_id"],
            "dispatch":boundary["dispatch"],"boundary":active,"intent_digest":boundary["intent_digest"],
            "agent":payload["agent"],"variant":payload["variant"],"return":request["return"],
            "acceptance":request["acceptance"],"ordinary_evidence":request["ordinary_evidence"],
            "raw_snapshot":retain_bytes(root,workflow,raw),
            "ordinary_snapshot":retain_bytes(root,workflow,pointer(root,workflow,request["ordinary_evidence"],json=False)),
            "acceptance_snapshot":retain_bytes(root,workflow,pointer(root,workflow,request["acceptance"],json=False)),
            "delivery_revision":revision}
    if boundary["role"]=="code_reviewer":
        record["review_report_ref"]=state["artifacts"].get("review_report")
    if supersession:
        record.update(supersession)
    ref=store(root,workflow,"result-candidate",record)
    entry={"result_contract":"result-contract/v1","dispatch_id":boundary["dispatch_id"],
           "agent":payload["agent"],"variant":payload["variant"],"result_ref":request["return"]["ref"],
           "acceptance_ref":request["acceptance"]["ref"],"candidate":ref}
    outputs=copy.deepcopy(index(state))
    if supersession:
        outputs.remove(previous[0])
        outputs.append(entry)
        return {"outcome":"result_superseded","project_knowledge":copy.deepcopy(k),"agent_outputs":outputs,"candidate":ref}
    if previous and previous!=[entry]:
        reject("Conflicting eligible result; controlled supersession required")
    if not previous:
        outputs.append(entry)
    return {"outcome":"result_indexed" if not previous else "result_already_indexed",
            "project_knowledge":copy.deepcopy(k),"agent_outputs":outputs,"candidate":ref}
