"""Plan-check receipts, verification plan identity and checked verification revisions."""
import re

from check_knowledge_targets import CheckError, canonical_digest, digest_bytes, evidence_bytes
from workflow_definition import plan_check_contract


def reject(message):
    raise CheckError("plan_check_contract_invalid",message)

def successful_plan_receipt(plan):
    """Drafts and failures never grant approval or control authority."""
    if (not isinstance(plan,dict) or plan.get("contract")!="knowledge-plan-check/v2"
            or "verification_plan" in plan or "preparation" in plan
            or plan.get("outcome") not in ("passed","not_enabled","enabled_no_capture_required")
            or plan.get("findings")!=[] or type(plan.get("opt_in_proposal")) is not bool
            or not isinstance(plan.get("superseded_rationales"),list)
            or any(not isinstance(x,str) or not re.fullmatch(r"[0-9a-f]{64}",x)
                   for x in plan.get("superseded_rationales",[]))
            or not isinstance(plan.get("scope_check"),dict)
            or set(plan["scope_check"])!={"ref","sha256"}
            or not isinstance(plan["scope_check"]["ref"],str) or not plan["scope_check"]["ref"].strip()
            or not isinstance(plan["scope_check"]["sha256"],str)
            or not re.fullmatch(r"[0-9a-f]{64}",plan["scope_check"]["sha256"])):
        reject("Not a successful plan-check receipt")
    if "verification_revision" in plan:
        details=plan["verification_revision"]
        ref=details.get("evidence") if isinstance(details,dict) else None
        if (not isinstance(ref,dict) or set(ref)!={"ref","sha256"}
                or not isinstance(ref["ref"],str) or not ref["ref"].strip()
                or not isinstance(ref["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",ref["sha256"])):
            reject("Not a successful plan-check receipt: invalid verification revision")
    return plan


def plan_request(plan):
    successful_plan_receipt(plan)
    return {"scope_check":plan["scope_check"],"propose_opt_in_bootstrap":plan["opt_in_proposal"],
            "supersede_rationale":plan["superseded_rationales"],
            **({"verification_revision":plan["verification_revision"]["evidence"]}
               if "verification_revision" in plan else {})}


def verification_identity(root,state):
    """Prospective exact bytes, not a control exemption or approval."""
    from knowledge_plan_controls import path_identity
    from knowledge_delivery_revision import snapshot_ref
    artifacts=state["artifacts"]
    ref=artifacts.get("verification_plan")
    path_identity(root,ref)
    if any(isinstance(artifacts.get(slot),str) and artifacts[slot].casefold()==ref.casefold()
           for slot in ("implementation_plan","spec","tasks")):
        reject("Verification plan aliases another planning slot")
    raw=evidence_bytes(root,ref)
    if not raw.strip():
        reject("Verification plan is empty")
    from knowledge_stage_evidence import approved_evidence_requirements
    approved_evidence_requirements(raw)
    digest=digest_bytes(raw)
    return {"original":{"ref":ref,"sha256":digest},"snapshot":snapshot_ref(state["workflow_id"],digest)}


def verify_plan_contract(knowledge,plan,scope):
    from knowledge_execution_units import verify_identity
    from check_knowledge_targets import SCOPE_CHECK
    if plan.get("contract")!=plan_check_contract(knowledge):
        reject("Plan-check contract differs from pinned workflow profile")
    if scope.get("contract")!=SCOPE_CHECK or "registration" in scope:
        reject("Checked scope contract differs from pinned workflow profile")
    if "verification_plan" in plan or "preparation" in plan:
        reject("Unsupported verification or preparation identity in plan check")
    verify_identity(plan, scope)


def verify_live_plan(root,knowledge,plan,scope):
    verify_plan_contract(knowledge,plan,scope)
    from knowledge_execution_units import require_supported_execution
    require_supported_execution(plan)
    if plan.get("verification_revision_identity"):
        from check_knowledge_targets import baseline_entry
        identity=retained_revision_identity(root,plan["workflow_id"],plan)
        if baseline_entry(root,identity["original"]["ref"])!={"sha256":identity["original"]["sha256"],"mode":identity["mode"]}:
            reject("Approved verification bytes or mode changed")


def revision_identity(root,state):
    """Additive identity for new receipts; old profile receipt shapes stay intact."""
    from check_knowledge_targets import baseline_entry
    value=verification_identity(root,state)
    return {"contract":"knowledge-verification-identity/v1",**value,
            "mode":baseline_entry(root,value["original"]["ref"])["mode"]}


def retained_revision_identity(root,workflow,plan):
    from knowledge_core import pointer
    from knowledge_delivery_revision import snapshot_ref
    value=plan.get("verification_revision_identity")
    if value is None:
        return None
    if (not isinstance(value,dict) or set(value)!={"contract","original","snapshot","mode"}
            or value["contract"]!="knowledge-verification-identity/v1"
            or type(value["mode"]) is not int or not 0<=value["mode"]<=0o7777
            or not isinstance(value["original"],dict) or set(value["original"])!={"ref","sha256"}
            or not isinstance(value["original"]["sha256"],str)
            or not re.fullmatch(r"[0-9a-f]{64}",value["original"]["sha256"])
            or value["snapshot"]!=snapshot_ref(workflow,value["original"]["sha256"])):
        reject("Invalid verification revision identity")
    from knowledge_plan_controls import validate_path_name
    validate_path_name(value["original"]["ref"])
    pointer(root,workflow,value["snapshot"],json=False)
    return value


def revision_projection(root,workflow,ref,raw,path):
    """Producer owns semantic faithfulness; the guard binds exact source bytes."""
    from knowledge_core import pointer
    from build_test_execution_plan import load_projection,BuilderError
    pointer(root,workflow,ref,json=False)
    try:
        source,cases,mapping,digest,_=load_projection(root,root/ref["ref"],source_bytes=raw)
    except BuilderError as exc:
        reject("Verification revision projection invalid: "+str(exc))
    if source!=path or digest!=ref["sha256"]:
        reject("Verification revision projection source or digest differs")
    from check_knowledge_targets import strict_json
    value=strict_json(pointer(root,workflow,ref,json=False),ref["ref"],"plan_check_contract_invalid")
    if not isinstance(value["verification_plan"].get("verification_mapping"),list):
        reject("Verification revision projection requires complete verification_mapping")
    ids={case["id"]:case for case in cases}
    if any(not cid.strip() or cid!=cid.strip() for cid in ids):
        reject("Verification revision projection requires exact case IDs")
    seen=set()
    for row in mapping:
        if not isinstance(row,dict):
            reject("Verification revision mapping requires objects")
        refs=row.get("requirement_or_case_ids")
        if (not isinstance(refs,list) or not refs or any(not isinstance(x,str) or not x.strip() for x in refs)
                or len(refs)!=len(set(refs))):
            reject("Verification revision mapping requires distinct requirement/case IDs")
        mid=row.get("pre_obligation_id")
        if mid is not None:
            if not isinstance(mid,str) or not mid.strip() or mid in seen:
                reject("Verification revision projection has duplicate or invalid mapping ID")
            seen.add(mid)
        if any(x.startswith("VP-") and x not in ids for x in refs):
            reject("Verification revision mapping references missing VP ID")
    # Versioned owners declare the authoritative machine-readable rows.
    # A caller-supplied projection with the right source hash but fabricated
    # case/mapping contents must not evade protected-success comparisons.
    from knowledge_plan_trace import declaration, rows
    declared=declaration(raw,"verification_plan")
    if declared is not None:
        owner=declared.get("verification_plan")
        if not isinstance(owner,dict):
            reject("Versioned verification revision requires an owner verification object")
        owner_cases=rows(owner,"cases","VP")
        owner_mapping=owner.get("verification_mapping",[])
        if (ids!=owner_cases or not isinstance(owner_mapping,list)
                or sorted(canonical_digest(row) for row in mapping)
                   !=sorted(canonical_digest(row) for row in owner_mapping)):
            reject("Verification revision projection differs from authoritative versioned verification rows")
    return ids,mapping


def successful_case_ids(root,state,before_cases,before_mapping):
    """Cases that any received tester report, a failed one included, once showed passing; never a current pass."""
    from knowledge_core import closed,pointer
    workflow=state["workflow_id"]
    protected=set()
    for boundary,resolution in closed(root,workflow,state["execution"]["project_knowledge"]):
        if boundary["role"]!="tester" or not resolution.get("receipt"):
            continue
        receipt=pointer(root,workflow,resolution["receipt"],historical=True)
        for cid in receipt.get("passed_cases",[]):
            if cid not in before_cases:
                reject("Unresolvable accepted-success VP mapping: "+cid)
            protected.add(cid)
        for row in receipt.get("passed_observations",[]):
            aid=row["artifact_id"]
            if len(row["manifest_refs"])!=1:
                reject("Unresolvable accepted-success mapping: "+aid)
            refs=row["manifest_refs"][0]
            if any(cid.startswith("VP-") and cid not in before_cases for cid in refs):
                reject("Unresolvable accepted-success VP mapping: "+aid)
            if set(row["observed_refs"])!=set(refs):
                reject("Unresolvable accepted-success mapping: "+aid)
            mapped={cid for cid in refs if cid in before_cases}
            if not mapped:
                for item in before_mapping:
                    if item.get("pre_obligation_id")==aid or set(refs).intersection(item["requirement_or_case_ids"]):
                        mapped.update(cid for cid in item["requirement_or_case_ids"] if cid in before_cases)
            if not mapped:
                reject("Unresolvable accepted-success VP mapping: "+aid)
            protected.update(mapped)
    return protected


def protected_case_violations(root,state,before,after):
    """Compare full authoritative projections, never an expectation-field blacklist."""
    old_cases,old_mapping=before
    new_cases,new_mapping=after
    protected=successful_case_ids(root,state,old_cases,old_mapping)
    def mappings(rows,cid):
        return sorted(canonical_digest(row) for row in rows if cid in row["requirement_or_case_ids"])
    return sorted(cid for cid in protected if cid not in new_cases
                  or canonical_digest(old_cases[cid])!=canonical_digest(new_cases[cid])
                  or mappings(old_mapping,cid)!=mappings(new_mapping,cid))


REVISION_FIELDS={"contract","workflow_id","prior_intent","prior_plan_check","path","original",
                 "proposed","mode","diff_digest","approval","before_projection","after_projection"}


def read_verification_revision(root,workflow,ref,*,approved=True):
    from knowledge_core import pointer
    value=pointer(root,workflow,ref)
    if (not isinstance(value,dict) or set(value)!=REVISION_FIELDS
            or value["contract"]!="knowledge-verification-revision/v1" or value["workflow_id"]!=workflow
            or type(value["mode"]) is not int or not 0<=value["mode"]<=0o7777):
        reject("Invalid verification revision evidence shape")
    from knowledge_plan_controls import validate_path_name
    validate_path_name(value["path"])
    before=pointer(root,workflow,value["original"],json=False)
    after=pointer(root,workflow,value["proposed"],json=False)
    import difflib
    diff="".join(difflib.unified_diff(before.decode("utf-8-sig").splitlines(keepends=True),
                                   after.decode("utf-8-sig").splitlines(keepends=True),
                                   fromfile=value["path"]+" (before)",tofile=value["path"]+" (after)"))
    if value["diff_digest"]!=digest_bytes(diff.encode("utf-8")):
        reject("Verification revision diff digest differs")
    if approved:
        approval=pointer(root,workflow,value["approval"])
        proposal={key:item for key,item in value.items() if key!="approval"}
        if (not isinstance(approval,dict) or set(approval)!={"contract","confirmed","approval_ref","proposal"}
                or approval["contract"]!="knowledge-verification-revision-approval/v1"
                or approval["confirmed"] is not True or not isinstance(approval["approval_ref"],str)
                or not approval["approval_ref"].startswith("user-approval:") or approval["proposal"]!=proposal):
            reject("Separate exact verification revision approval required")
    return value


def verification_revision_details(root,state,ref,*,draft=False):
    from knowledge_core import pointer
    from check_knowledge_targets import baseline_entry
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    if not k.get("intent") or not k.get("plan_check"):
        reject("Verification revision requires a prior approved intent")
    value=read_verification_revision(root,workflow,ref,approved=not draft)
    if (value["prior_intent"]!=k["intent"] or value["prior_plan_check"]!=k["plan_check"]
            or value["path"]!=state["artifacts"].get("verification_plan")):
        reject("Verification revision differs from authoritative artifact or prior approval")
    prior=pointer(root,workflow,k["plan_check"])
    original=retained_revision_identity(root,workflow,prior)
    if original is None:
        reject("Verification revision missing original approved snapshot/mode identity")
    if value["original"]!=original["snapshot"] or original["original"]["ref"]!=value["path"]:
        reject("Verification revision original differs from retained approved bytes")
    before=pointer(root,workflow,value["original"],json=False)
    after=pointer(root,workflow,value["proposed"],json=False)
    if baseline_entry(root,value["path"])!={"sha256":digest_bytes(after),"mode":value["mode"]}:
        reject("Verification revision proposed bytes/mode differ from current artifact")
    before_projection=revision_projection(root,workflow,value["before_projection"],before,value["path"])
    after_projection=revision_projection(root,workflow,value["after_projection"],after,value["path"])
    violations=protected_case_violations(root,state,before_projection,after_projection)
    if violations:
        reject("Protected verification cases cannot change: "+", ".join(violations))
    return revision_summary(ref,value,original,before,after,before_projection,after_projection)


def revision_summary(ref,value,original,before,after,before_projection,after_projection):
    import difflib
    old_cases,_=before_projection
    new_cases,_=after_projection
    return {"evidence":ref,"path":value["path"],
            "before":{"sha256":digest_bytes(before),"mode":original["mode"]},
            "after":{"sha256":digest_bytes(after),"mode":value["mode"]},
            "diff":"".join(difflib.unified_diff(before.decode("utf-8-sig").splitlines(keepends=True),
                            after.decode("utf-8-sig").splitlines(keepends=True),
                            fromfile=value["path"]+" (before)",tofile=value["path"]+" (after)")),
            "added":sorted(set(new_cases)-set(old_cases)),"removed":sorted(set(old_cases)-set(new_cases)),
            "changed":sorted(cid for cid in set(old_cases)&set(new_cases)
                             if canonical_digest(old_cases[cid])!=canonical_digest(new_cases[cid]))}
