"""Staged D08/D09 explicit reuse: conservative exact-input static-check subset.

No new ledger, implicit source lookup, or semantic reuse decision. The caller
selects reuse; this reader proves only the supported, approved exact-input case.
"""
from check_knowledge_targets import (CheckError,canonical_digest,capture_v2_baseline,
    strict_v6_git_boundary,evidence_bytes,digest_bytes,strict_json)


def reject(message):
    raise CheckError("explicit_reuse_invalid","Explicit reuse: "+message+"; fresh execution required")


def strict_static_fingerprint(root):
    """Same legacy fingerprint domain/encoding; never accept unreadable or linked inputs."""
    import hashlib
    import os
    import stat
    from run_cached_check import FINGERPRINT_ROOTS,EXCLUDED_PARTS,EXCLUDED_SUFFIXES,iter_fingerprint_files
    from impact_handoff_normalization import path_identity,ImpactError
    def inspect(path,*,directory):
        info=path.lstat()
        if (stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400
                or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))):
            reject("Unsafe static input: "+path.relative_to(root).as_posix())
    def failed(error):
        raise error
    files=[]
    for relative in FINGERPRINT_ROOTS:
        base=root
        for part in relative.split("/"):
            base=base/part
            try:
                inspect(base,directory=True)
            except FileNotFoundError:
                break
        else:
            excluded=EXCLUDED_PARTS if relative==".agents/orchestration" else EXCLUDED_PARTS-{"runtime"}
            for directory,dirs,names in os.walk(base,followlinks=False,onerror=failed):
                from pathlib import Path
                current=Path(directory)
                dirs[:]=[name for name in dirs if name not in excluded]
                for name in dirs:
                    inspect(current/name,directory=True)
                for name in names:
                    file=current/name
                    if file.suffix.lower() in EXCLUDED_SUFFIXES:
                        continue
                    inspect(file,directory=False)
                    files.append(file)
    files.sort(key=lambda p:p.relative_to(root).as_posix())
    if files!=iter_fingerprint_files(root):
        reject("Static input coverage differs from validator fingerprint domain")
    digest=hashlib.sha256()
    for file in files:
        ref=file.relative_to(root).as_posix()
        try:
            path_identity(root,ref)
        except ImpactError as exc:
            reject(str(exc))
        digest.update(ref.encode("utf-8")+b"\n")
        digest.update(digest_bytes(evidence_bytes(root,ref)).encode("ascii")+b"\n")
    return digest.hexdigest(),len(files)


def static_snapshot(root,controls=None,*,frontier=None):
    strict_v6_git_boundary(root,controls)
    workspace=canonical_digest(capture_v2_baseline(root,controls=controls,frontier=frontier))
    fingerprint,count=strict_static_fingerprint(root)
    if (canonical_digest(capture_v2_baseline(root,controls=controls,frontier=frontier))!=workspace
            or strict_static_fingerprint(root)!=(fingerprint,count)):
        reject("Workspace changed during input capture")
    return {"workspace_digest":workspace,"fingerprint":fingerprint,"fingerprint_files":count}


def witness_ref(workflow,cycle,case,command):
    digest=canonical_digest([workflow,cycle,case,command])
    return f".agents/orchestration/runtime/{workflow}-evidence/cached-checks/executed-{digest}.json"


def no_change_lineage(root,workflow,records,workspace,*,controls=None,frontier=None):
    """Full ordered relevant lineage; exact whole-worktree policy, not net delta."""
    from knowledge_core import MUTATION,pointer
    from impact_handoff_normalization import committed_delta,ImpactError
    for b,e in records:
        if e.get("outcome")!="accepted" or e.get("return_disposition")!="accepted":
            reject("Unsuccessful or uncertain intervening resolution")
        if b["contract"]!=MUTATION:
            continue
        try:
            value=committed_delta(root,workflow,b,e,pointer(root,workflow,e["receipt"],historical=True),historical=True)
        except ImpactError as exc:
            reject(str(exc))
        pin=value["pin"] if value else None
        from check_knowledge_targets import normalize_control_frontier
        baseline=pointer(root,workflow,b["baseline"],historical=True)
        # Prove the retained zero-delta pin in its own wire shape before
        # comparing control membership at the origin witness's frontier.
        if (not pin or value["changed_paths"]
                or pin["post_workspace_digest"]!=canonical_digest(baseline)
                or canonical_digest(normalize_control_frontier(baseline,controls,frontier))!=workspace):
            reject("Intervening mutation or incomplete snapshot lineage")


def retained_dependency(root,workflow,revision,ref,*,json=False):
    from knowledge_core import pointer
    matches=[p["snapshot"] for p in revision["dependency_snapshots"] if p["original"]["ref"]==ref]
    if len(matches)!=1:
        reject("Original execution dependency was not uniquely retained")
    return matches[0],pointer(root,workflow,matches[0],json=json,historical=True)


def production_source(root,state,records,source_state,report_pointer,intent_digest,*,entry_limit=None,historical=False):
    from knowledge_core import pointer,MUTATION
    from knowledge_transition_history import verify_entry
    from knowledge_result_lineage import committed_evidence_map
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    history=state["history"]
    entries=[i for i,h in enumerate(history[:entry_limit]) if h["to_state"]=="TESTING"
             and h["from_state"] not in ("TESTING","BLOCKED")]
    if not entries or len(k.get("transition_provenance",[]))!=len(history):
        reject("No verified testing entry")
    i=entries[-1]
    _,proof=verify_entry(root,state,i,k["transition_provenance"][i],strict=True,historical=historical,
                        retained=committed_evidence_map(root,workflow,records,historical=historical))
    matches=[(b,e) for j,(b,e) in enumerate(records) if k["boundary_history"][j]==proof.get("resolution")]
    if history[i]["from_state"]!=source_state or source_state not in ("IMPLEMENTATION","REMEDIATION") or len(matches)!=1:
        reject("Source marker differs from actual production entry")
    b,e=matches[0]
    pin=pointer(root,workflow,e["receipt"],historical=historical).get("mutation_delta")
    if (b["contract"]!=MUTATION or b["role"]!="implementer" or b["state"]!=source_state
            or b["intent_digest"]!=intent_digest or e["outcome"]!="accepted"
            or not pin or pin["source_report"]!=report_pointer):
        reject("Source change is not the verified committed production source")
    return i


def first_post_base_case(root,state,records,case):
    """Do not let a caller reclassify PRE base obligations as regression."""
    from knowledge_core import pointer
    from knowledge_delivery_revision import chain
    if state.get("testing",{}).get("cycle",0)>1:
        return False
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    candidates=[(b,e) for b,e in records if b["state"]=="PRE_IMPLEMENT_TESTING"
                and b["intent_digest"]==k["intent"]["sha256"] and e["outcome"]=="accepted"]
    if len(candidates)!=1:
        reject("First post cycle lacks exact accepted PRE obligations")
    b,e=candidates[0]
    revision=chain(root,workflow,b,e["delivery_revision"],historical=True)[-1][1]
    _,plan=retained_dependency(root,workflow,revision,b["tester_plan"]["ref"],json=True)
    return any(case in row.get("requirement_or_case_ids",[]) for row in plan["obligations"])


def validate_explicit_reuse(root,state,plan,decision):
    """Read-only, re-derived at open, prepare, seal, resolve and completion."""
    try:
        return _validate(root,state,plan,decision)
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        reject("Unverifiable input: "+str(exc))


def _validate(root,state,plan,decision):
    from knowledge_stage_evidence import (approved_evidence_requirements,approved_plan_pointer,
        row_requirements)
    from knowledge_artifact_history import resolve_explicit_report
    from knowledge_core import closed,pointer,MUTATION
    from knowledge_plan_contract import verify_retained_verification
    from knowledge_transition_history import verify_entry
    from knowledge_result_lineage import committed_evidence_map
    from run_cached_check import ALLOWLIST,cache_key
    from workflow_definition import b4_profile
    case=decision["case_id"]
    refs=[r for r,slot,binding in row_requirements(decision) if binding=="explicit_evidence"]
    if len(refs)!=1 or refs[0]["artifact_slot"]!="test_report" or decision.get("mode")!="reuse":
        reject("Exactly one explicit final executed source is required")
    if not isinstance(decision.get("validity_assessment"),str) or not decision["validity_assessment"].strip():
        reject("Missing orchestrator validity assessment")
    if state.get("current_state") not in ("TESTING","CODE_REVIEW"):
        reject("Only final testing reuse is supported")
    if state.get("testing",{}).get("source_state")=="TEST_REMEDIATION":
        reject("Test remediation must execute fresh")
    if case in plan.get("selected_cases",{}).get("direct",[]) and state.get("testing",{}).get("cycle",0)<=1:
        reject("First post-implementation direct obligation must execute")
    if case not in [c for ids in plan.get("selected_cases",{}).values() for c in ids]:
        reject("Unselected reuse case")
    k=state["execution"]["project_knowledge"]
    if not b4_profile(k):
        reject("Staged B4 approval required")
    workflow=state["workflow_id"]
    verification=approved_plan_pointer(root,state,"verification_plan")
    policy=approved_evidence_requirements(evidence_bytes(root,verification["ref"],verification["sha256"]),reuse_policies=True).get(case)
    if not policy:
        reject("No approved static reuse policy")
    command=policy["command"]
    source=resolve_explicit_report(root,state,{**refs[0],"case_id":case},include_lineage=True)
    old=source["source_state"]
    origin_workflow=old["workflow_id"]
    revision=source["revision"]
    b,e=source["boundary"],source["resolution"]
    if revision!=source["selected_revision"]:
        reject("Reuse requires exact selected committed revision")
    old_k=old["execution"]["project_knowledge"]
    if not b4_profile(old_k):
        reject("Origin lacks staged B4 approval and mutation pins")
    provenance=pointer(root,origin_workflow,b["intent_provenance"],historical=True)
    checked=pointer(root,origin_workflow,provenance["plan_check"],historical=True)
    raw=verify_retained_verification(root,checked,historical=True)
    if (raw is None or checked["verification_plan"]["original"]!=revision["dependencies"]["verification_plan"]
            or checked["verification_plan"]["original"]["sha256"]!=verification["sha256"]
            or approved_evidence_requirements(raw,reuse_policies=True).get(case)!=policy
            or provenance["intent"]["sha256"]!=b["intent_digest"]
            or provenance["approval"].get("knowledge_approval_ref")!=b["approval_ref"]):
        reject("Origin approved expectation or approval identity differs")
    _,old_plan=retained_dependency(root,origin_workflow,revision,b["tester_plan"]["ref"],json=True)
    old_decisions=[d for d in old_plan.get("decisions",[]) if d.get("case_id")==case]
    if len(old_decisions)!=1 or old_decisions[0].get("mode")!="execute":
        reject("Origin was not a selected fresh execution")
    rows=[r for r in source["report"]["case_results"] if r["case_id"]==case]
    if len(rows)!=1 or rows[0].get("evidence_mode")!="executed" or rows[0].get("origin_evidence_ref"):
        reject("Reuse cannot chain through prior reused evidence")
    ref=witness_ref(origin_workflow,revision["cycle_token"],case,command)
    if ref not in rows[0].get("evidence_refs",[]):
        reject("No retained original executed witness")
    wp,w=retained_dependency(root,origin_workflow,revision,ref,json=True)
    if (not isinstance(w,dict) or set(w)!={"contract","workflow_id","cycle_token","case_id","command","status","exit_code","snapshot","log","key","ran_at"}
            or w["contract"]!="static-execution-witness/v1" or w["workflow_id"]!=origin_workflow
            or w["cycle_token"]!=revision["cycle_token"] or w["case_id"]!=case or w["command"]!=command
            or w["status"]!="executed" or type(w["exit_code"]) is not int or w["exit_code"]!=0):
        reject("Original static witness identity or result differs")
    from knowledge_core import controls_for_state
    from check_knowledge_targets import normalize_control_frontier
    controls=controls_for_state(root,state)
    frontier=pointer(root,origin_workflow,b["baseline"],historical=True)
    snapshot=static_snapshot(root,controls,frontier=frontier)
    workspace=snapshot["workspace_digest"]
    if w["snapshot"]!=snapshot or revision["workspace_digest"]!=workspace:
        reject("Original input snapshot differs from current workspace")
    key=cache_key(command,root,snapshot["fingerprint"])
    log_ref=f".agents/orchestration/runtime/{origin_workflow}-evidence/cached-checks/{ALLOWLIST[command][1]}-{key[:12]}.log"
    if w["key"]!=key or w["log"].get("ref")!=log_ref or log_ref not in rows[0]["evidence_refs"]:
        reject("Origin log differs from original execution identity")
    lp,log=retained_dependency(root,origin_workflow,revision,log_ref)
    header=f"# command: {command}\n# ran_at: {w['ran_at']}\n# exit_code: 0\n".encode("utf-8")
    if lp["sha256"]!=w["log"].get("sha256") or not log.replace(b"\r\n",b"\n").startswith(header):
        reject("Original log hash or execution result differs")
    records=closed(root,workflow,k,historical=True)
    if first_post_base_case(root,state,records,case):
        reject("First post-implementation base obligation must execute")
    origins=source["records"]
    production_source(root,old,origins,source["report"].get("testing_source_state"),
                      revision["dependencies"]["source_change_ref"],b["intent_digest"],
                      entry_limit=b["entry_sequence"],historical=True)
    index=next(i for i,(ob,oe) in enumerate(origins) if ob["dispatch_id"]==b["dispatch_id"])
    no_change_lineage(root,origin_workflow,origins[index:],workspace,controls=controls,frontier=frontier)
    if origin_workflow!=workflow:
        no_change_lineage(root,workflow,records,workspace,controls=controls,frontier=frontier)
    # Current source is bound to the actual production entry, not a caller
    # supplied delta or a previous workflow's current alias.
    report_ref=plan.get("source_change_ref")
    if report_ref!=state["artifacts"].get("implementation_report"):
        reject("Current source report differs from runtime slot")
    production_source(root,state,records,state["testing"]["source_state"],
                      {"ref":report_ref,"sha256":digest_bytes(evidence_bytes(root,report_ref))},
                      k["intent"]["sha256"])
    # Active tester changes also invalidate reuse, even if the current
    # production delta or selected matching frontier is empty.
    active=k.get("outstanding_boundary")
    if active:
        ab=pointer(root,workflow,active)
        if (ab["role"]!="tester" or ab["state"]!="TESTING"
                or canonical_digest(normalize_control_frontier(
                    pointer(root,workflow,ab["baseline"]),controls,frontier))!=workspace):
            reject("Active mutation differs from reuse input snapshot")
    if static_snapshot(root,controls,frontier=frontier)!=snapshot:
        reject("Workspace changed during reuse validation")
    return {"report":source["pointer"],"origin":lp,"inputs":[source["pointer"],wp,lp]}
