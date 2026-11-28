"""Profile-specific plan identity; replay uses retained receipts, not today's plan."""
import re

from check_knowledge_targets import CheckError, canonical_digest, digest_bytes, evidence_bytes
from workflow_definition import plan_check_contract


def reject(message):
    raise CheckError("plan_check_contract_invalid",message)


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
    if plan["contract"]!=plan_check_contract(knowledge):
        reject("Unsupported plan-check version for live mutation")
    if plan["contract"] in ("knowledge-plan-check/v3","knowledge-plan-check/v4"):
        raw=evidence_bytes(root,plan["plan_ref"],plan["plan_digest"])
        if plan["preparation"]!=preparation_identity(raw,plan["planned_paths"]):
            reject("Current preparation declaration differs from pinned plan check")
