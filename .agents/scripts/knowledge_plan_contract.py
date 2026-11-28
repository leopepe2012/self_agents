"""Profile-specific plan identity; replay uses retained receipts, not today's plan."""
from check_knowledge_targets import CheckError, canonical_digest, evidence_bytes
from workflow_definition import plan_check_contract


def reject(message):
    raise CheckError("plan_check_contract_invalid",message)


def preparation_identity(raw,planned_paths):
    from knowledge_stage_evidence import parse_preparation_declaration
    declaration=parse_preparation_declaration(raw,planned_paths,projection=True)
    return {"declaration":declaration,"declaration_digest":canonical_digest(declaration),
            "scope_digest":canonical_digest(sorted(planned_paths))}


def verify_plan_contract(knowledge,plan,scope):
    from workflow_definition import b4_profile
    expected_scope="knowledge-scope-check/v2" if b4_profile(knowledge) else "knowledge-scope-check/v1"
    if (b4_profile(knowledge) and scope.get("contract")!=expected_scope
            or not b4_profile(knowledge) and scope.get("contract")=="knowledge-scope-check/v2"):
        reject("Checked scope contract differs from pinned workflow profile")
    if plan.get("contract")!=plan_check_contract(knowledge):
        reject("Plan-check contract differs from pinned workflow profile")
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
    if plan["contract"]=="knowledge-plan-check/v3":
        raw=evidence_bytes(root,plan["plan_ref"],plan["plan_digest"])
        if plan["preparation"]!=preparation_identity(raw,plan["planned_paths"]):
            reject("Current preparation declaration differs from pinned plan check")
