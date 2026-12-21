"""Committed ordinary result lineage and retained replay of v1 result candidates.

No result here authorizes a transition.
"""
from check_knowledge_targets import CheckError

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


def verified_record(root,workflow,boundary,record_ref,*,historical=False):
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
        return raw
    retained_field("return","raw_snapshot")
    strict_json(retained_field("ordinary_evidence","ordinary_snapshot"),"ordinary evidence","core_result_lineage_invalid")
    if "supersedes" in record or "correction_resolution" in record:
        reject("Retired correction supersession has no reader")
    report=strict_json(retained_field("acceptance","acceptance_snapshot"),"checker evidence","core_result_lineage_invalid")
    if (report.get("dispatch_id")!=boundary["dispatch_id"] or report.get("variant")!=dispatch["variant"]
            or report.get("schema",{}).get("outcome")!="valid"
            or report.get("dispatch_boundary",{}).get("outcome")!="verified"
            or report.get("transition",{}).get("in_allowed_events") is not True
            or report.get("transition_authorized") is not False):
        reject("Candidate checker does not establish provisional eligibility")
    return record


def verify_committed_candidate(root,workflow,boundary,resolution,*,historical):
    if resolution.get("return_disposition")!="accepted":
        reject("Actual return requires accepted delivery disposition")
    # Once committed, the candidate's immutable copies are authoritative.
    record=verified_record(root,workflow,boundary,resolution["result_candidate"],historical=historical)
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
    from knowledge_core import pointer
    from check_result_contract import extract_payload
    if "finalization_journal" in resolution:
        from knowledge_finalization import verify_committed, CONTRACT_V4
        journal=verify_committed(root,workflow,boundary,resolution,historical=historical)
        if journal["contract"]==CONTRACT_V4:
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


