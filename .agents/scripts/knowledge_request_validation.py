"""Mechanical request shape checks; no dispatch/transition authority."""
import copy
import re
from check_knowledge_targets import CheckError, digest_bytes, evidence_bytes

# Public activation operations. Recovery removes the exact old lock under
# its OS guard before the operation receipt gets its own state CAS.
PUBLISH_OPERATIONS=(
    "amend-staging-schedule","finalize-return","record-indexed-hold","record-finalization-hold","request-stop",
    "bind","arm","commit","review-arm","review-commit","no-start","interrupted","record-partial",
    "recover-parent","recover-writer","recover-lease","recover-lock","recover-orphan-arm","claim","complete",
    "grant-attempt","non-delivery","successor",
)
# Every host submit action (CR-001): its request carries exactly the declared fields, so an
# unknown field is refused before any lookup or write and never reaches the publication log.
EXACT_OPERATIONS=frozenset(PUBLISH_OPERATIONS)|{"bootstrap-publish","ordinary-publish","transition-publish",
                                                "reconcile-snapshot","cancel","release-fence","settle-uncertain-effect"}
# Declared optional fields of those actions (keyed like `fields`); their shape is checked below.
_OPTIONAL={"core-arm":{"reason_ref","debt_refs","consent"},"core-review-arm":{"reason_ref"},
           "core-commit":{"context_observation"},"core-review-commit":{"context_observation","review_report"},
           "bind":{"revision_decision"},"transition-publish":{"completion"},"interrupted":{"consent"},
           "finalize-return":{"acceptance","review_report"}}
# Command (3), design §5.1: every correction kind shares one payload and one validation.
SUCCESSOR_KINDS=("invalidate","revert","accept-as-is")


def successor_target(value):
    """One internal target form `{kind, ref}` for a validated `successor` target.

    The bare string is shorthand for an integration receipt ID; the typed object names
    any other head kind explicitly, its `ref` an ID or an evidence pointer `{ref, sha256}`.
    Whether the kind may be corrected, and with which ref form, is the handler's check.
    """
    if isinstance(value,str):
        return {"kind":"receipt","ref":value}
    return {"kind":value["kind"],"ref":copy.deepcopy(value["ref"])}


def _is_pointer(value):
    return (isinstance(value,dict) and set(value)=={"ref","sha256"}
            and isinstance(value["ref"],str) and bool(value["ref"].strip())
            and isinstance(value["sha256"],str) and bool(re.fullmatch(r"[0-9a-f]{64}",value["sha256"])))


def validate_request(operation,request):
    """Check required fields before any keyed lookup or publication."""
    fields={
        "transition-publish":{"event":"nonblank string","target":"nonblank string",
                              "decision":"EvidencePointer"},
        "ordinary-publish":{"candidate":"EvidencePointer"},
        "activation-plan":{"scope_check":"EvidencePointer"},
        "activation-intent":{"plan_check":"EvidencePointer","baseline":"EvidencePointer"},
        "core-admission-refusal":{"dispatch":"EvidencePointer","allowed_paths":"path list"},
        "amend-staging-schedule":{"amendment":"EvidencePointer"},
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
        "grant-attempt":{"work_id":"work identity","user_decision_ref":"EvidencePointer"},
        "non-delivery":{"attempt_id":"nonblank string","reason_ref":"EvidencePointer"},
        "successor":{"kind":"successor kind","target":"successor target","reason":"nonblank string",
                     "user_decision_ref":"EvidencePointer"},
        "cancel":{"user_decision_ref":"EvidencePointer"},
        "release-fence":{"id":"nonblank string","proof_ref":"EvidencePointer"},
        "settle-uncertain-effect":{"reservation_ref":"EvidencePointer","user_decision_ref":"EvidencePointer"},
    }
    aliases={"arm":"core-arm","review-arm":"core-review-arm","commit":"core-commit",
             "review-commit":"core-review-commit"}
    # Read-only recovery proposals may generate rather than consume a
    # diagnostic; the existing guards retain conditional requirements.
    declared=aliases.get(operation,operation)
    fields=fields.get(declared,{})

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
        optional={"acceptance","review_report"}
        if not required<=set(request) or set(request)-required-optional:
            reject("request_field_invalid","request","boundary, return, ordinary_evidence and optional original acceptance/review report only","inspect_operation_request")
        fields={**fields,**{key:"EvidencePointer" for key in optional if key in request}}
    if operation=="interrupted":
        if set(request)!={"attempt_id","consent"}:
            reject("request_field_invalid","request","attempt_id and consent only","inspect_operation_request")
        if request["consent"] is not None:
            fields={**fields,"consent":"EvidencePointer"}
    if operation=="reconcile-snapshot" and (set(request)!=set(fields) or request.get("decision") not in ("integrate","reject")):
        reject("request_field_invalid","request","exact snapshot and disposition","inspect_operation_request")
    # Exact fields: an unknown key such as a `replace` request is refused, never ignored.
    if operation in ("claim","bootstrap-publish","ordinary-publish","grant-attempt","non-delivery","successor","cancel") and set(request)!=set(fields):
        reject("request_field_invalid","request","exact operation fields","inspect_operation_request")
    if operation=="transition-publish":
        # Only the user-consented host `cancel` action reaches CANCELLED.
        if request.get("target")=="CANCELLED":
            reject("request_field_invalid","target","a target other than CANCELLED; use the host cancel action",
                   "use_host_cancel_action")
        if request.get("target")=="COMPLETED":
            fields={**fields,"completion":"EvidencePointer"}
        elif "completion" in request:
            reject("request_field_invalid","completion","absent outside COMPLETED","remove_misplaced_completion")
    if operation in EXACT_OPERATIONS:
        unknown=sorted(set(request)-set(fields)-_OPTIONAL.get(declared,set()))
        if unknown:
            reject("request_field_invalid",unknown[0],"absent: not a declared "+operation+" field","remove_undeclared_request_field")
        if declared in ("core-commit","core-review-commit"):
            fields={**fields,**{key:"EvidencePointer" for key in ("context_observation","review_report") if key in request}}
        if operation=="bind" and "revision_decision" in request:
            fields={**fields,"revision_decision":"EvidencePointer"}
    if operation=="core-interrupted" and "retained_disposition" in request:
        fields={**fields,"retained_disposition":"EvidencePointer"}
    if operation=="amend-staging-schedule" and set(request)-{"amendment"}:
        reject("request_field_invalid","request","amendment only","remove_extra_schedule_fields")
    if operation=="activation-plan" and "verification_revision" in request:
        fields={**fields,"verification_revision":"EvidencePointer"}
    # Optional decision that a proven no-start cause was handled (design 4.2, pre-start).
    if aliases.get(operation,operation) in ("core-prepare","core-review-prepare","core-arm","core-review-arm") and "reason_ref" in request:
        fields={**fields,"reason_ref":"EvidencePointer"}
    # Remediation (design §4.4): open debt receipts and the user's fresh decision, always together.
    if aliases.get(operation,operation)=="core-arm" and ("debt_refs" in request or "consent" in request):
        fields={**fields,"debt_refs":"receipt ID list","consent":"EvidencePointer"}
    for field,expected in fields.items():
        hint="generate_completion_receipt" if field=="completion" else "supply_required_request_field"
        if field not in request:
            reject("request_field_required",field,expected,hint)
        value=request[field]
        if expected=="EvidencePointer":
            valid=_is_pointer(value)
        elif expected=="path list":
            valid=isinstance(value,list) and all(isinstance(x,str) and x.strip() for x in value)
        elif expected=="work identity":
            # [workflow_id, role, phase, unit_id|null, generation], as inspect exposes it.
            valid=(isinstance(value,list) and len(value)==5
                   and all(isinstance(x,str) and x.strip() for x in value[:3])
                   and (value[3] is None or (isinstance(value[3],str) and bool(value[3].strip())))
                   and type(value[4]) is int and value[4]>=1)
        elif expected=="receipt ID list":
            valid=(isinstance(value,list) and bool(value)
                   and all(isinstance(x,str) and x.strip() for x in value) and len(set(value))==len(value))
        elif expected=="successor kind":
            valid=value in SUCCESSOR_KINDS
        elif expected=="successor target":
            # A receipt ID, or the typed head `{kind, ref}` whose ref is an ID or an evidence pointer.
            valid=(isinstance(value,str) and bool(value.strip())) or (
                isinstance(value,dict) and set(value)=={"kind","ref"}
                and isinstance(value["kind"],str) and bool(value["kind"].strip())
                and ((isinstance(value["ref"],str) and bool(value["ref"].strip())) or _is_pointer(value["ref"])))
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
