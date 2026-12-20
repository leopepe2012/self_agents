"""Mechanical request shape checks; no dispatch/transition authority."""
import copy
import re
from check_knowledge_targets import CheckError, digest_bytes, evidence_bytes

# Public activation operations. Recovery removes the exact old lock under
# its OS guard before the operation receipt gets its own state CAS.
PUBLISH_OPERATIONS=(
    "amend-staging-schedule","correction-arm","correction-claim","correction-commit","uncorrectable",
    "extend-retry-budget","record-correction-decision","replace-decision","index-result","finalize-return",
    "record-indexed-hold","record-finalization-hold","request-stop","redeliver","reject-return",
    "bind","arm","commit","review-arm","review-commit","no-start","interrupted","record-partial",
    "recover-parent","recover-writer","recover-lease","recover-lock","recover-orphan-arm","claim","complete",
)


def validate_request(operation,request):
    """Check required fields before any keyed lookup or publication."""
    fields={
        "transition-publish":{"event":"nonblank string","target":"nonblank string",
                              "decision":"EvidencePointer"},
        "ordinary-publish":{"candidate":"EvidencePointer"},
        "activation-plan":{"scope_check":"EvidencePointer"},
        "activation-intent":{"plan_check":"EvidencePointer","baseline":"EvidencePointer"},
        "core-admission-refusal":{"dispatch":"EvidencePointer","allowed_paths":"path list"},
        "core-correction-prepare":{"context_observation":"EvidencePointer","dispatch":"EvidencePointer"},
        "core-correction-resolve":{},
        "core-uncorrectable":{"reason":"nonblank string"},
        "correction-arm":{"boundary":"EvidencePointer"},
        "correction-claim":{"boundary":"EvidencePointer","claim":"EvidencePointer"},
        "correction-commit":{"resolution":"EvidencePointer"},
        "uncorrectable":{"reason":"nonblank string","resolution":"EvidencePointer"},
        "core-reject-return":{"raw_return":"EvidencePointer","ordinary_evidence":"EvidencePointer","checker":"EvidencePointer",
                              "correction_unavailable_reason":"nonblank string"},
        "reject-return":{"raw_return":"EvidencePointer","ordinary_evidence":"EvidencePointer","checker":"EvidencePointer",
                         "correction_unavailable_reason":"nonblank string","diagnostic":"EvidencePointer","resolution":"EvidencePointer"},
        "extend-retry-budget":{"extension":"EvidencePointer"},
        "record-correction-decision":{"decision":"EvidencePointer"},
        "replace-decision":{"replacement":"EvidencePointer"},
        "amend-staging-schedule":{"amendment":"EvidencePointer"},
        "redeliver":{"report":"EvidencePointer","supersedes":"EvidencePointer","correction_reason":"nonblank string"},
        "index-result":{"return":"EvidencePointer","acceptance":"EvidencePointer","ordinary_evidence":"EvidencePointer"},
        "finalize-return":{"boundary":"EvidencePointer","return":"EvidencePointer","ordinary_evidence":"EvidencePointer"},
        "record-indexed-hold":{"boundary":"EvidencePointer","reason":"nonblank string"},
        "record-finalization-hold":{"boundary":"EvidencePointer","reason":"nonblank string"},
        "request-stop":{"boundary":"EvidencePointer","confirmation":"EvidencePointer"},
        "bind":{"plan_check":"EvidencePointer","baseline":"EvidencePointer","intent":"EvidencePointer"},
        "claim":{"boundary":"EvidencePointer","claim":"EvidencePointer"},
        "complete":{"completion":"EvidencePointer"},
        "core-prepare":{"dispatch":"EvidencePointer","allowed_paths":"path list"},
        "core-review-prepare":{"dispatch":"EvidencePointer"},
        "core-arm":{"dispatch":"EvidencePointer","allowed_paths":"path list","boundary":"EvidencePointer",
                    "baseline":"EvidencePointer","preflight":"EvidencePointer"},
        "core-review-arm":{"dispatch":"EvidencePointer","boundary":"EvidencePointer","readiness":"EvidencePointer"},
        "core-resolve":{"return":"EvidencePointer","acceptance":"EvidencePointer","ordinary_evidence":"EvidencePointer"},
        "core-review-resolve":{"return":"EvidencePointer","acceptance":"EvidencePointer","ordinary_evidence":"EvidencePointer"},
        "core-commit":{"return":"EvidencePointer","acceptance":"EvidencePointer","ordinary_evidence":"EvidencePointer",
                       "receipt":"EvidencePointer","resolution":"EvidencePointer"},
        "core-review-commit":{"return":"EvidencePointer","acceptance":"EvidencePointer","ordinary_evidence":"EvidencePointer",
                              "resolution":"EvidencePointer"},
        "no-start":{"diagnostic":"EvidencePointer","resolution":"EvidencePointer"},
        "interrupted":{"attempt_id":"nonblank string"},
        "reconcile-snapshot":{"attempt_id":"nonblank string","oid":"nonblank string",
                              "expected_old_oid":"nonblank string","decision":"nonblank string"},
        "record-partial":{"diagnostic":"EvidencePointer"},
        "recover-lease":{"boundary":"EvidencePointer"},
        "recover-parent":{"diagnostic":"EvidencePointer"},
        "recover-writer":{"diagnostic":"EvidencePointer"},
        "recover-lock":{"diagnostic":"EvidencePointer"},
        "recover-orphan-arm":{"diagnostic":"EvidencePointer"},
    }
    aliases={"arm":"core-arm","review-arm":"core-review-arm","commit":"core-commit",
             "review-commit":"core-review-commit"}
    # Read-only recovery proposals may generate rather than consume a
    # diagnostic; the existing guards retain conditional requirements.
    fields=fields.get(aliases.get(operation,operation),{})

    def reject(code,field,expected,hint):
        error=CheckError(code,f"{operation}: {field} requires {expected}","$."+field)
        error.request_operation=operation
        error.request_expected=expected
        error.recovery_action=hint
        raise error

    if not isinstance(request,dict):
        reject("request_field_invalid","request","object","inspect_operation_request")
    if operation in ("record-indexed-hold","record-finalization-hold") and set(request)!={"boundary","reason"}:
        reject("request_field_invalid","request","boundary and reason only","inspect_operation_request")
    if operation=="finalize-return":
        required={"boundary","return","ordinary_evidence"}
        optional={"acceptance","review_report","context_observation"}
        if not required<=set(request) or set(request)-required-optional:
            reject("request_field_invalid","request","boundary, return, ordinary_evidence and optional original acceptance/review report/context observation only","inspect_operation_request")
        fields={**fields,**{key:"EvidencePointer" for key in optional if key in request}}
    if operation=="interrupted":
        if set(request)!={"attempt_id","consent"}:
            reject("request_field_invalid","request","attempt_id and consent only","inspect_operation_request")
        if request["consent"] is not None:
            fields={**fields,"consent":"EvidencePointer"}
    if operation=="reconcile-snapshot" and request.get("decision")=="reject" and "return_unavailable_reason" in request:
        fields={**fields,"return_unavailable_reason":"nonblank string"}
    if operation=="reconcile-snapshot" and (set(request)!=set(fields) or request.get("decision") not in ("integrate","reject")):
        reject("request_field_invalid","request","exact snapshot and disposition","inspect_operation_request")
    if operation in ("claim","correction-claim","bootstrap-publish","ordinary-publish") and set(request)!=set(fields):
        reject("request_field_invalid","request","exact operation fields","inspect_operation_request")
    if operation=="transition-publish":
        if request.get("target")=="COMPLETED":
            fields={**fields,"completion":"EvidencePointer"}
        elif "completion" in request:
            reject("request_field_invalid","completion","absent outside COMPLETED","remove_misplaced_completion")
    if operation in ("reject-return","core-reject-return") and "candidate" in request:
        fields={**fields,"candidate":"EvidencePointer"}
    if operation=="core-interrupted" and "infrastructure_evidence" in request:
        fields={**fields,"infrastructure_evidence":"EvidencePointer"}
    if operation=="core-interrupted" and "retained_disposition" in request:
        fields={**fields,"retained_disposition":"EvidencePointer"}
    if operation=="core-interrupted" and "return_unavailable_reason" in request:
        fields={**fields,"return_unavailable_reason":"nonblank string"}
    if operation=="amend-staging-schedule" and set(request)-{"amendment"}:
        reject("request_field_invalid","request","amendment only","remove_extra_schedule_fields")
    if operation=="activation-plan" and "verification_revision" in request:
        fields={**fields,"verification_revision":"EvidencePointer"}
    if operation in ("core-prepare","core-review-prepare") and "targeted_roots" in request:
        fields={**fields,"targeted_roots":"root ID list"}
    for field,expected in fields.items():
        hint="generate_completion_receipt" if field=="completion" else "supply_required_request_field"
        if field not in request:
            reject("request_field_required",field,expected,hint)
        value=request[field]
        if expected=="EvidencePointer":
            valid=(isinstance(value,dict) and set(value)=={"ref","sha256"}
                   and isinstance(value["ref"],str) and bool(value["ref"].strip())
                   and isinstance(value["sha256"],str) and bool(re.fullmatch(r"[0-9a-f]{64}",value["sha256"])))
        elif expected=="path list":
            valid=isinstance(value,list) and all(isinstance(x,str) and x.strip() for x in value)
        elif expected=="root ID list":
            valid=(isinstance(value,list) and all(isinstance(x,str) and x.strip() for x in value)
                   and value==sorted(set(value)))
        else:
            valid=isinstance(value,str) and bool(value.strip())
        if not valid:
            reject("request_field_invalid",field,expected,hint)

BUILD_OPERATIONS=frozenset(("transition-publish","ordinary-publish","activation-plan",
                            "activation-intent","core-prepare","core-review-prepare","amend-staging-schedule","finalize-return"))


def build_request(root,state,operation,source):
    """Read-only constructor: only explicit values or exact named evidence bytes."""
    if operation not in BUILD_OPERATIONS or not isinstance(source,dict) or set(source)-{"fields","evidence_refs","decision_fields"}:
        raise CheckError("request_builder_invalid","Expected supported operation and explicit fields/evidence_refs/decision_fields")
    fields=source.get("fields",{})
    refs=source.get("evidence_refs",{})
    if not isinstance(fields,dict) or not isinstance(refs,dict) or set(fields)&set(refs):
        raise CheckError("request_builder_invalid","Request fields and evidence refs must be disjoint objects")
    request=copy.deepcopy(fields)
    if operation=="finalize-return" and "acceptance" in refs:
        raise CheckError("request_builder_invalid","Original indexed acceptance requires retained explicit pointer, not a rehashed alias")
    if operation=="finalize-return" and "acceptance" in fields and refs:
        raise CheckError("request_builder_invalid","Indexed reconciliation requires all original evidence pointers, not alias rehashing")
    from knowledge_core import pointer
    for key,ref in refs.items():
        if not isinstance(ref,str) or not ref:
            raise CheckError("request_builder_invalid","Expected explicit evidence file reference","$.evidence_refs."+key)
        # Check ownership/path before reading and verify the exact bytes.
        from check_knowledge_targets import ignored_runtime_ref
        ignored_runtime_ref(root,state["workflow_id"],ref)
        value={"ref":ref,"sha256":digest_bytes(evidence_bytes(root,ref))}
        pointer(root,state["workflow_id"],value,json=False)
        request[key]=value
    if "decision_fields" in source:
        if operation!="transition-publish" or "decision" in request:
            raise CheckError("request_builder_invalid","Decision draft is only for transition requests without an existing decision pointer")
        # A placeholder checks shape only, is never returned as evidence.
        validate_request(operation,{**request,"decision":{"ref":"draft","sha256":"0"*64}})
        from knowledge_transition import build_decision
        draft=build_decision(root,state,request["event"],request["target"],source["decision_fields"])
        return {"request":request,"decision_draft":draft,"requires":["decision"],"request_complete":False}
    validate_request(operation,request)
    return {"request":request,"request_complete":True}


def publication_observation(root,ref,before,*,confirmed_sha=None):
    """Observed runtime JSON bytes, not workspace mutation or proof of exclusive causation."""
    try:
        after=digest_bytes(evidence_bytes(root,ref))
    except (CheckError,OSError,ValueError,TypeError):
        after=None
    changed=None if after is None or before is None else after!=before
    # A changed digest after an exception might be another writer; never
    # claim that this operation changed state without a confirmed receipt.
    mutated=False if changed is False else True if changed and confirmed_sha==after else None
    return {"state_mutated":mutated,"observed_state_sha256":after,"state_bytes_changed":changed}
