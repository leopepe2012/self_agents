"""Profile-specific plan identity; replay uses retained receipts, not today's plan."""
import re

from check_knowledge_targets import CheckError, canonical_digest, digest_bytes, evidence_bytes
from workflow_definition import plan_check_contract


def reject(message):
    raise CheckError("plan_check_contract_invalid",message)

def successful_plan_receipt(plan):
    """Drafts and failures never grant approval or control authority."""
    if (not isinstance(plan,dict) or plan.get("contract") not in
            ("knowledge-plan-check/v2","knowledge-plan-check/v3","knowledge-plan-check/v4")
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



def preparation_identity(raw,planned_paths):
    from knowledge_stage_evidence import parse_preparation_declaration
    declaration=parse_preparation_declaration(raw,planned_paths,projection=True)
    return {"declaration":declaration,"declaration_digest":canonical_digest(declaration),
            "scope_digest":canonical_digest(sorted(planned_paths))}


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


def verify_verification_identity(plan):
    from knowledge_plan_controls import validate_path_name
    from knowledge_delivery_revision import snapshot_ref
    value=plan.get("verification_plan")
    if not isinstance(value,dict) or set(value)!={"original","snapshot"}:
        reject("V4 plan check requires verification-plan identity")
    original=value["original"]
    if (not isinstance(original,dict) or set(original)!={"ref","sha256"}
            or not isinstance(original["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",original["sha256"])):
        reject("Invalid verification-plan pointer")
    validate_path_name(original["ref"])
    if (not isinstance(plan.get("workflow_id"),str)
            or not isinstance(plan.get("plan_ref"),str)
            or original["ref"].casefold()==plan["plan_ref"].casefold()
            or value["snapshot"]!=snapshot_ref(plan["workflow_id"],original["sha256"])):
        reject("Verification-plan retained identity differs")
    return value


def verify_retained_verification(root,plan,*,historical=False):
    """Read original approved bytes, never the mutable planning slot."""
    extension=retained_revision_identity(root,plan["workflow_id"],plan,historical=historical)
    if extension is not None and plan.get("contract")!="knowledge-plan-check/v4":
        from knowledge_core import pointer
        return pointer(root,plan["workflow_id"],extension["snapshot"],json=False,historical=historical)
    if plan.get("contract")!="knowledge-plan-check/v4":
        return None
    from knowledge_core import pointer
    value=verify_verification_identity(plan)
    return pointer(root,plan["workflow_id"],value["snapshot"],json=False,historical=historical)


def verify_bound_verification(root,state,plan,*,retain=False):
    """New B4 writes require the reviewed identity and retained original bytes."""
    if plan.get("contract")!="knowledge-plan-check/v4":
        reject("B4 mutation requires V4 approved verification-plan identity")
    value=verify_verification_identity(plan)
    if plan["workflow_id"]!=state["workflow_id"] or verification_identity(root,state)!=value:
        reject("Current verification plan differs from approved revision")
    if retain:
        from knowledge_artifact_history import retain_bytes
        raw=evidence_bytes(root,value["original"]["ref"],value["original"]["sha256"])
        if retain_bytes(root,state["workflow_id"],raw)!=value["snapshot"]:
            reject("Verification-plan retention differs from reviewed bytes")
    verify_retained_verification(root,plan)
    return value["original"]


def verify_plan_contract(knowledge,plan,scope):
    from knowledge_execution_units import verify_identity
    verify_identity(plan, scope)
    from workflow_definition import b4_profile
    expected_scope="knowledge-scope-check/v2" if b4_profile(knowledge) else "knowledge-scope-check/v1"
    if (b4_profile(knowledge) and scope.get("contract")!=expected_scope
            or not b4_profile(knowledge) and scope.get("contract")=="knowledge-scope-check/v2"):
        reject("Checked scope contract differs from pinned workflow profile")
    expected=plan_check_contract(knowledge)
    contract=plan.get("contract")
    # H6 staged B4 v3 receipts remain readable, not new mutation authority.
    if contract!=expected and not (b4_profile(knowledge) and contract=="knowledge-plan-check/v3"):
        reject("Plan-check contract differs from pinned workflow profile")
    if contract=="knowledge-plan-check/v4":
        verify_verification_identity(plan)
    elif "verification_plan" in plan:
        reject("Legacy plan check cannot carry V4 verification identity")
    if plan["contract"]=="knowledge-plan-check/v2":
        if "preparation" in plan:
            reject("Legacy plan check cannot carry B1 preparation identity")
        return
    paths=plan.get("planned_paths")
    if (not isinstance(paths,list) or any(not isinstance(p,str) or not p for p in paths)
            or len(paths)!=len(set(paths))
            or scope.get("contract")!=expected_scope
            or scope.get("scope_digest")!=canonical_digest(sorted(paths))
            or any(scope.get(key)!=plan.get(key) for key in ("plan_ref","plan_digest","planned_paths","policy_digest","workflow_id"))):
        reject("B1 plan-check scope and plan identity differ")
    value=plan.get("preparation")
    if not isinstance(value,dict) or set(value)!={"declaration","declaration_digest","scope_digest"}:
        reject("B1 plan check requires normalized preparation identity")
    decl=value["declaration"]
    if not isinstance(decl,dict) or set(decl)!={"kind","targets","rationale"}:
        reject("Invalid normalized preparation declaration")
    rows=decl["targets"]
    kind=decl["kind"]
    rationale=decl["rationale"]
    if (not isinstance(rows,dict) or kind not in ("absent","empty","targets")
            or (kind=="targets")!=bool(rows)
            or (kind=="empty" and (not isinstance(rationale,str) or not rationale.strip()))
            or (kind!="empty" and rationale is not None)):
        reject("Invalid normalized preparation declaration kind")
    for sid,row in rows.items():
        if (not isinstance(row,dict) or not isinstance(sid,str) or not sid.strip()
                or row.get("surface_id")!=sid or row.get("path") not in paths):
            reject("Normalized preparation target identity differs from checked scope")
        for field,item in row.items():
            if not isinstance(field,str) or not field or not (
                isinstance(item,str) and bool(item.strip()) or
                isinstance(item,list) and all(isinstance(x,str) and x.strip() for x in item)
                and item==sorted(set(item))):
                reject("Invalid normalized preparation target field")
        if not row.get("task_ids") or not isinstance(row["task_ids"],list):
            reject("Normalized preparation target lacks task trace")
        if "disposition" in row:
            if not isinstance(row["disposition"],str) or not isinstance(row.get("report_ref") or row.get("reconciliation_report_ref"),str):
                reject("Normalized reconciliation target lacks report trace")
        elif (row.get("kind") not in ("file","class","method","dto","route","schema")
                or not isinstance(row.get("signature") or row.get("approved_shape"),str)
                or not isinstance(row.get("obligation_ids") or row.get("requirement_or_case_ids"),list)
                or not (row.get("obligation_ids") or row.get("requirement_or_case_ids"))):
            reject("Normalized preparation target lacks shape or obligation trace")
    if value["declaration_digest"]!=canonical_digest(decl) or value["scope_digest"]!=canonical_digest(sorted(paths)):
        reject("Normalized preparation declaration or scope digest differs")


def verify_live_plan(root,knowledge,plan,scope):
    verify_plan_contract(knowledge,plan,scope)
    from knowledge_execution_units import require_supported_execution
    require_supported_execution(knowledge, plan, scope)
    if plan.get("verification_revision_identity"):
        from check_knowledge_targets import baseline_entry
        identity=retained_revision_identity(root,plan["workflow_id"],plan)
        if baseline_entry(root,identity["original"]["ref"])!={"sha256":identity["original"]["sha256"],"mode":identity["mode"]}:
            reject("Approved verification bytes or mode changed")
    if plan["contract"]!=plan_check_contract(knowledge):
        reject("Unsupported plan-check version for live mutation")
    if plan["contract"] in ("knowledge-plan-check/v3","knowledge-plan-check/v4"):
        raw=evidence_bytes(root,plan["plan_ref"],plan["plan_digest"])
        if plan["preparation"]!=preparation_identity(raw,plan["planned_paths"]):
            reject("Current preparation declaration differs from pinned plan check")


def revision_identity(root,state):
    """Additive identity for new receipts; old profile receipt shapes stay intact."""
    from check_knowledge_targets import baseline_entry
    value=verification_identity(root,state)
    return {"contract":"knowledge-verification-identity/v1",**value,
            "mode":baseline_entry(root,value["original"]["ref"])["mode"]}


def retained_revision_identity(root,workflow,plan,*,historical=False):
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
    pointer(root,workflow,value["snapshot"],json=False,historical=historical)
    return value


def revision_projection(root,workflow,ref,raw,path,*,historical=False):
    """Producer owns semantic faithfulness; the guard binds exact source bytes."""
    from knowledge_core import pointer
    from build_test_execution_plan import load_projection,BuilderError
    pointer(root,workflow,ref,json=False,historical=historical)
    try:
        source,cases,mapping,digest,_=load_projection(root,root/ref["ref"],source_bytes=raw)
    except BuilderError as exc:
        reject("Verification revision projection invalid: "+str(exc))
    if source!=path or digest!=ref["sha256"]:
        reject("Verification revision projection source or digest differs")
    from check_knowledge_targets import strict_json
    value=strict_json(pointer(root,workflow,ref,json=False,historical=historical),ref["ref"],"plan_check_contract_invalid")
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


def successful_case_ids(root,state,before_cases,before_mapping,*,entry_limit=None):
    """Only indexed, resolved successful case observations protect a VP case."""
    from knowledge_core import closed,pointer
    from knowledge_artifact_history import verify as retained
    from knowledge_stage_evidence import pre_projection,yaml_scalar,yaml_ids
    from check_knowledge_targets import strict_json
    from knowledge_return_rejection import is_rejected
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    protected=set()
    records=closed(root,workflow,k,historical=True)
    from knowledge_result_lineage import committed_evidence_map,retained_evidence_pointer
    retained_inputs=committed_evidence_map(root,workflow,records,historical=True)
    for boundary,resolution in records:
        if entry_limit is not None and boundary.get("entry_sequence",0)>=entry_limit:
            continue
        if (boundary.get("role")!="tester" or resolution.get("outcome") not in ("accepted","failed")
                or is_rejected(resolution) or not resolution.get("receipt")):
            continue
        from workflow_definition import b2_profile
        if not b2_profile(k):
            indexed=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs",[])
            if not any(isinstance(row,dict) and row.get("dispatch_id")==boundary["dispatch_id"]
                       and row.get("result_ref")==resolution["return"]["ref"]
                       and row.get("acceptance_ref")==resolution["acceptance"]["ref"] for row in indexed):
                continue
        acceptance=pointer(root,workflow,retained_evidence_pointer(resolution["acceptance"],retained_inputs),historical=True)
        if (acceptance.get("schema",{}).get("outcome")!="valid"
                or acceptance.get("dispatch_boundary",{}).get("outcome")!="verified"):
            continue
        receipt=pointer(root,workflow,resolution["receipt"],historical=True)
        report=receipt.get("tester_delivery")
        if not report:
            continue
        snapshots=retained(root,workflow,boundary,resolution,receipt,historical=True)
        def dependency(original,*,json=False):
            if not isinstance(original,dict) or original["ref"] not in snapshots:
                reject("Accepted-success mapping lacks retained dependency")
            return pointer(root,workflow,snapshots[original["ref"]],json=json,historical=True)
        raw=dependency(report)
        if boundary["state"]=="PRE_IMPLEMENT_TESTING":
            data=pre_projection(raw)
            manifest=dependency(receipt.get("stage_dependencies",{}).get("manifest"),json=True)
            entries=manifest.get("entries",[])
            for observation in data["observations"]:
                if yaml_scalar(observation.get("observation",""))!="passed":
                    continue
                aid=yaml_scalar(observation.get("artifact_id",""))
                matches=[row for row in entries if row.get("artifact_id")==aid]
                if len(matches)!=1:
                    reject("Unresolvable accepted-success mapping: "+aid)
                refs=matches[0].get("requirement_or_case_ids",[])
                if any(isinstance(cid,str) and cid.startswith("VP-") and cid not in before_cases for cid in refs):
                    reject("Unresolvable accepted-success VP mapping: "+aid)
                if set(yaml_ids(observation.get("requirement_or_case_ids","")))!=set(refs):
                    reject("Unresolvable accepted-success mapping: "+aid)
                mapped={cid for cid in refs if cid in before_cases}
                if not mapped:
                    for row in before_mapping:
                        if row.get("pre_obligation_id")==aid or set(refs).intersection(row["requirement_or_case_ids"]):
                            mapped.update(cid for cid in row["requirement_or_case_ids"] if cid in before_cases)
                if not mapped:
                    reject("Unresolvable accepted-success VP mapping: "+aid)
                protected.update(mapped)
        elif boundary["state"]=="TESTING":
            data=strict_json(raw,report["ref"],"plan_check_contract_invalid")
            for row in data.get("case_results",[]):
                if row.get("result")!="passed" or row.get("evidence_mode") not in ("executed","reused"):
                    continue
                cid=row.get("case_id")
                if cid not in before_cases or not row.get("evidence_refs"):
                    reject("Unresolvable accepted-success VP mapping: "+str(cid))
                protected.add(cid)
    return protected


def protected_case_violations(root,state,before,after,*,entry_limit=None):
    """Compare full authoritative projections, never an expectation-field blacklist."""
    old_cases,old_mapping=before
    new_cases,new_mapping=after
    protected=successful_case_ids(root,state,old_cases,old_mapping,entry_limit=entry_limit)
    def mappings(rows,cid):
        return sorted(canonical_digest(row) for row in rows if cid in row["requirement_or_case_ids"])
    return sorted(cid for cid in protected if cid not in new_cases
                  or canonical_digest(old_cases[cid])!=canonical_digest(new_cases[cid])
                  or mappings(old_mapping,cid)!=mappings(new_mapping,cid))


REVISION_FIELDS={"contract","workflow_id","prior_intent","prior_plan_check","path","original",
                 "proposed","mode","diff_digest","approval","before_projection","after_projection"}


def read_verification_revision(root,workflow,ref,*,approved=True,historical=False):
    from knowledge_core import pointer
    value=pointer(root,workflow,ref,historical=historical)
    if (not isinstance(value,dict) or set(value)!=REVISION_FIELDS
            or value["contract"]!="knowledge-verification-revision/v1" or value["workflow_id"]!=workflow
            or type(value["mode"]) is not int or not 0<=value["mode"]<=0o7777):
        reject("Invalid verification revision evidence shape")
    from knowledge_plan_controls import validate_path_name
    validate_path_name(value["path"])
    before=pointer(root,workflow,value["original"],json=False,historical=historical)
    after=pointer(root,workflow,value["proposed"],json=False,historical=historical)
    import difflib
    diff="".join(difflib.unified_diff(before.decode("utf-8-sig").splitlines(keepends=True),
                                   after.decode("utf-8-sig").splitlines(keepends=True),
                                   fromfile=value["path"]+" (before)",tofile=value["path"]+" (after)"))
    if value["diff_digest"]!=digest_bytes(diff.encode("utf-8")):
        reject("Verification revision diff digest differs")
    if approved:
        approval=pointer(root,workflow,value["approval"],historical=historical)
        proposal={key:item for key,item in value.items() if key!="approval"}
        if (not isinstance(approval,dict) or set(approval)!={"contract","confirmed","approval_ref","proposal"}
                or approval["contract"]!="knowledge-verification-revision-approval/v1"
                or approval["confirmed"] is not True or not isinstance(approval["approval_ref"],str)
                or not approval["approval_ref"].startswith("user-approval:") or approval["proposal"]!=proposal):
            reject("Separate exact verification revision approval required")
    return value
def original_verification_identity(root,state,plan,intent_ref,path,*,historical=False):
    """Legacy revision admission needs retained approval bytes and proven mode."""
    from knowledge_core import pointer,closed
    from knowledge_artifact_history import verify as retained
    workflow=state["workflow_id"]
    original=retained_revision_identity(root,workflow,plan,historical=historical)
    if original is not None:
        return original
    intent=pointer(root,workflow,intent_ref,historical=historical)
    baseline=pointer(root,workflow,{"ref":intent["baseline_ref"],"sha256":intent["baseline_digest"]},historical=historical)
    entry=baseline.get("entries",{}).get(path)
    value=plan.get("verification_plan")
    if value is None:
        k=state["execution"]["project_knowledge"]
        for boundary,resolution in closed(root,workflow,k,historical=True):
            if boundary["intent_digest"]!=intent_ref["sha256"] or not resolution.get("receipt"):
                continue
            receipt=pointer(root,workflow,resolution["receipt"],historical=True)
            dependency=receipt.get("stage_dependencies",{}).get("verification_plan")
            if dependency and dependency.get("ref")==path:
                snapshots=retained(root,workflow,boundary,resolution,receipt,historical=True)
                if dependency["ref"] in snapshots:
                    value={"original":dependency,"snapshot":snapshots[dependency["ref"]]}
                    break
    if value is None or entry is None or entry["sha256"]!=value["original"]["sha256"]:
        reject("Verification revision missing original approved snapshot/mode identity")
    pointer(root,workflow,value["snapshot"],json=False,historical=historical)
    return {**value,"mode":entry["mode"]}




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
    original=original_verification_identity(root,state,prior,k["intent"],value["path"])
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


def verify_revision_history(root,state,plan,prior_plan,prior_intent,entry):
    """Replay the separate approval and protected projections at their old frontier."""
    from knowledge_core import pointer
    details=plan.get("verification_revision")
    if details is None:
        return
    workflow=state["workflow_id"]
    value=read_verification_revision(root,workflow,details["evidence"],historical=True)
    original=original_verification_identity(root,state,prior_plan,prior_intent,value["path"],historical=True)
    current=retained_revision_identity(root,workflow,plan,historical=True)
    if (value["prior_intent"]!=prior_intent or value["original"]!=original["snapshot"]
            or pointer(root,workflow,value["prior_plan_check"],historical=True)!=prior_plan
            or original["original"]["ref"]!=value["path"]
            or current is None or current["original"]["ref"]!=value["path"]
            or current["original"]["sha256"]!=value["proposed"]["sha256"] or current["mode"]!=value["mode"]):
        reject("Historical verification revision differs from original or proposed approval identity")
    before=pointer(root,workflow,value["original"],json=False,historical=True)
    after=pointer(root,workflow,value["proposed"],json=False,historical=True)
    old=revision_projection(root,workflow,value["before_projection"],before,value["path"],historical=True)
    new=revision_projection(root,workflow,value["after_projection"],after,value["path"],historical=True)
    violations=protected_case_violations(root,state,old,new,entry_limit=entry)
    if violations:
        reject("Historical protected verification cases changed: "+", ".join(violations))
    if details!=revision_summary(details["evidence"],value,original,before,after,old,new):
        reject("Historical verification revision summary differs from approved evidence")
