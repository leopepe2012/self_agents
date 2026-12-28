"""Explicit planning trace, derived from the four authoritative owner artifacts.

Legacy packages without the version marker keep their original contract. This
checks structural coverage, not the truth or adequacy of the proposed behavior.
No approval, new dispatch permission or mutable registry is created here.
"""
import re

from check_knowledge_targets import (
    CheckError, DOMAIN, canonical_digest, digest_bytes, evidence_bytes, fenced_parts,
    read_optional_bytes, strict_json, relative_posix,
)

SLOTS = ("spec", "implementation_plan", "tasks", "verification_plan")
MARKER = re.compile(r'(?<![\w])["\']?planning_trace_version["\']?\s*:')
CONTRACT = "knowledge-planning-trace/v1"


def reject(detail):
    raise CheckError("planning_trace_invalid", detail)


def declaration(raw, slot):
    if raw is None:
        return None
    found = None
    for lines, closed in fenced_parts(raw.decode("utf-8-sig")):
        body = "\n".join(lines)
        if not MARKER.search(body):
            continue
        if closed is not True or found is not None:
            reject(slot + ": expected one closed planning trace JSON declaration")
        value = strict_json(body.encode("utf-8"), slot, "planning_trace_invalid")
        if (not isinstance(value, dict) or type(value.get("planning_trace_version")) is not int
                or value["planning_trace_version"] != 1):
            reject(slot + ": unsupported planning trace declaration")
        found = value
    return found


def rows(value, key, kind):
    items = value.get(key)
    if not isinstance(items, list):
        reject(key + ": explicit list required")
    result = {}
    for row in items:
        identifier = row.get("id") if isinstance(row, dict) else None
        if (not isinstance(identifier, str)
                or not re.fullmatch(kind + r"-(?!000)[0-9]{3}", identifier)
                or identifier in result):
            reject(key + ": invalid or duplicate " + kind + " ID")
        result[identifier] = row
    return result


def refs(row, key, known, *, empty=False):
    values = row.get(key)
    if (not isinstance(values, list) or (not empty and not values)
            or any(not isinstance(v, str) or v not in known for v in values)
            or len(set(values)) != len(values)):
        reject(row["id"] + ": missing, duplicate or unresolved " + key)
    return set(values)


PHASE_ROLES = {"PREPARE_CODEBASE":"implementer", "IMPLEMENTATION":"implementer",
               "REMEDIATION":"implementer", "PRE_IMPLEMENT_TESTING":"tester", "TESTING":"tester"}


def exact_paths(row):
    paths = row.get("paths")
    if (not isinstance(paths,list) or any(not isinstance(p,str) or not relative_posix(p)
            or re.search(r"[?*\[\]]",p) or p.casefold().split("/")[0]==".git"
            or p.casefold().startswith(".agents/orchestration/runtime/") for p in paths)
            or len({p.casefold() for p in paths})!=len(paths)):
        reject(row["id"]+": expected distinct exact writable paths")
    return set(paths)


def projection(sources):
    docs = {slot: declaration(sources.get(slot), slot) for slot in SLOTS}
    if all(value is None for value in docs.values()):
        return None
    if any(value is None for value in docs.values()):
        reject("Versioned planning trace requires all four owner declarations")
    requirements = rows(docs["spec"], "requirements", "REQ")
    changes = rows(docs["implementation_plan"], "change_map", "CHG")
    tasks = rows(docs["tasks"], "tasks", "TASK")
    verification = docs["verification_plan"].get("verification_plan")
    if not isinstance(verification, dict):
        reject("verification_plan: explicit verification object required")
    cases = rows(verification, "cases", "VP")
    if not requirements:
        reject("No declared requirements")
    dispositions = {}
    for rid, row in requirements.items():
        disposition = row.get("disposition")
        if disposition not in ("change_required", "regression_only", "unchanged", "verification_only"):
            reject(rid + ": explicit supported disposition required")
        dispositions[rid] = disposition
    change_edges = {}
    mutated = set()
    for cid, row in changes.items():
        action = row.get("action")
        if action not in ("create", "modify", "remove", "inspect"):
            reject(cid + ": unsupported change action")
        targets = refs(row, "requirement_refs", requirements)
        paths=exact_paths(row)
        if (action=="inspect" and paths) or (action!="inspect" and not paths):
            reject(cid+": writable paths must match mutation action")
        change_edges[cid] = {"action": action, "requirement_refs": sorted(targets), "paths":sorted(paths)}
        if action != "inspect":
            if any(dispositions[rid] != "change_required" for rid in targets):
                reject(cid + ": mutation contradicts explicit non-mutation disposition")
            mutated.update(targets)
    mandatory = set()
    case_edges = {}
    covered = set()
    for vid, row in cases.items():
        if type(row.get("mandatory")) is not bool:
            reject(vid + ": mandatory must be boolean")
        targets = refs(row, "requirement_refs", requirements)
        case_edges[vid] = {"mandatory": row["mandatory"], "requirement_refs": sorted(targets)}
        if row["mandatory"]:
            mandatory.add(vid)
            covered.update(targets)
    # Existing PRE mapping stays distinct from final coverage. Where a
    # mapping is declared, its REQ/VP references must resolve to owner rows.
    mapping = verification.get("verification_mapping", [])
    if not isinstance(mapping, list):
        reject("verification_mapping: expected list")
    pre_edges={}
    pre_covered=set()
    for row in mapping:
        oid=row.get("pre_obligation_id") if isinstance(row,dict) else None
        if not isinstance(oid,str) or not re.fullmatch(r"PRE-O-(?!000)[0-9]{3}",oid) or oid in pre_edges:
            reject("verification_mapping: invalid or duplicate PRE obligation ID")
        targets=refs({**row,"id":oid},"requirement_or_case_ids",requirements.keys() | cases.keys())
        expected=row.get("expected_result")
        if not isinstance(expected,str) or not expected.strip():
            reject(oid+": deterministic expected_result required")
        pre_edges[oid]={"requirement_or_case_ids":sorted(targets),"expected_result":expected}
        for target in targets:
            pre_covered.update(case_edges[target]["requirement_refs"] if target in cases else [target])
    zero=verification.get("zero_obligation_rationale")
    if not pre_edges and (not isinstance(zero,str) or not zero.strip() or zero.strip().lower() in ("null","none","~")):
        reject("Empty PRE mapping requires explicit zero_obligation_rationale")
    if pre_edges and {rid for rid in mutated}-pre_covered:
        reject("Change requirements missing PRE mapping: "+", ".join(sorted(mutated-pre_covered)))
    task_edges = {}
    accountable_changes = {}
    accountable_cases = set()
    accountable_pre = set()
    for tid, row in tasks.items():
        phase,role=row.get("state"),row.get("role")
        if not isinstance(phase,str) or phase not in PHASE_ROLES or PHASE_ROLES[phase]!=role:
            reject(tid+": unsupported state/role mapping")
        paths=exact_paths(row)
        change_ids = refs(row, "change_refs", changes, empty=True)
        case_ids = refs(row, "verification_refs", cases, empty=True)
        pre_ids = refs(row, "pre_obligation_refs", pre_edges, empty=True)
        if not change_ids and not case_ids and not pre_ids:
            reject(tid + ": orphan task")
        if role=="implementer":
            if not change_ids or case_ids or pre_ids:
                reject(tid+": implementer task requires change ownership only")
            expected_paths={p for cid in change_ids for p in change_edges[cid]["paths"]}
            if phase=="PREPARE_CODEBASE":
                if not paths or not paths<=expected_paths:
                    reject(tid+": preparation task exceeds declared change paths")
            else:
                if paths!=expected_paths:
                    reject(tid+": task paths differ from declared change paths")
                for cid in change_ids:
                    if cid in accountable_changes:
                        reject(cid+": change requires exactly one accountable implementation/remediation task")
                    accountable_changes[cid]=tid
        elif phase=="PRE_IMPLEMENT_TESTING":
            if change_ids or case_ids or not pre_ids:
                reject(tid+": PRE task requires PRE obligation ownership only")
            if accountable_pre & pre_ids:
                reject(tid+": duplicate PRE obligation ownership")
            accountable_pre.update(pre_ids)
        else:
            if change_ids or pre_ids or not case_ids:
                reject(tid+": POST task requires verification case ownership only")
            if accountable_cases & case_ids:
                reject(tid+": duplicate verification case ownership")
            accountable_cases.update(case_ids)
        task_edges[tid] = {"state":phase,"role":role,"paths":sorted(paths),
                           "change_refs": sorted(change_ids), "verification_refs": sorted(case_ids),
                           "pre_obligation_refs":sorted(pre_ids)}
    for rid, disposition in dispositions.items():
        if disposition == "change_required" and rid not in mutated:
            reject(rid + ": missing mutation trace")
        if rid not in covered:
            reject(rid + ": missing mandatory verification coverage")
    if set(changes) - accountable_changes.keys():
        reject("Changes lack accountable task: " + ", ".join(sorted(set(changes) - accountable_changes.keys())))
    if set(cases) - accountable_cases:
        reject("Verification cases lack accountable task: " + ", ".join(sorted(set(cases) - accountable_cases)))
    if set(pre_edges)!=accountable_pre:
        reject("PRE obligations lack accountable task")
    return {"requirements": dispositions, "changes": change_edges,
            "tasks": task_edges, "cases": case_edges, "pre_obligations":pre_edges,
            "zero_obligation_rationale":zero if not pre_edges else None}


def verify_preparation_trace(graph, raw, paths):
    """Cross-check actual preparation declarations, not a second surface list."""
    from knowledge_stage_evidence import parse_preparation_declaration
    targets=parse_preparation_declaration(raw,paths,projection=True)["targets"]
    prep={tid:task for tid,task in graph["tasks"].items() if task["state"]=="PREPARE_CODEBASE"}
    assigned={tid:set() for tid in prep}
    known=set(graph["requirements"]) | set(graph["cases"]) | set(graph["pre_obligations"])
    for sid,row in targets.items():
        ids=row["task_ids"]
        if any(tid not in prep or row["path"] not in prep[tid]["paths"] for tid in ids):
            reject(sid+": preparation target lacks exact preparation task/path ownership")
        obligations=row.get("obligation_ids") or row.get("requirement_or_case_ids") or []
        if any(oid not in known for oid in obligations):
            reject(sid+": preparation target references unknown approved obligation")
        for tid in ids:
            assigned[tid].add(row["path"])
    if any(assigned[tid]!=set(task["paths"]) for tid,task in prep.items()):
        reject("Preparation task paths differ from approved preparation targets")


def verify_context(graph, plan, *, approval=None, states=None):
    """Check ownership against existing checked scope and pinned W04 projection."""
    if graph is None:
        return
    protected={pair["original"]["ref"].casefold()
               for pair in plan["planning_trace"]["sources"].values()}
    approved=set(plan["planned_paths"])
    declared_paths={p for task in graph["tasks"].values() for p in task["paths"]}
    revision=plan.get("verification_revision")
    control_path=revision.get("path") if isinstance(revision,dict) else None
    if approved-declared_paths-({control_path} if control_path else set()):
        reject("Checked delivery paths lack task ownership: "+", ".join(sorted(approved-declared_paths-({control_path} if control_path else set()))))
    for tid,task in graph["tasks"].items():
        phase,role=task["state"],task["role"]
        paths=set(task["paths"])
        if states is not None and (phase not in states or states[phase][0]!=role):
            reject(tid+": task phase/role not in current workflow model")
        if not paths<=approved or any(p.casefold() in protected for p in paths):
            reject(tid+": task path outside checked delivery scope or protected planning input")
        if approval is not None:
            keys=("approved_verification_scope","approved_remediation_verification_scope") if role=="tester" else (
                "approved_scope","approved_remediation_scope")
            allowed=set().union(*(set(approval.get(key,[])) for key in keys))
            if not paths<=allowed:
                reject(tid+": task path outside role-specific approval")
    projection=plan.get("execution_unit_projection")
    if projection is not None:
        implementation={tid:t for tid,t in graph["tasks"].items() if t["state"]=="IMPLEMENTATION"}
        assigned=set()
        for unit in projection["units"]:
            ids=set(unit.get("task_ids",[unit["unit_id"]]))
            if not ids or assigned & ids or not ids<=implementation.keys():
                reject(unit["unit_id"]+": unit tasks differ from approved implementation trace")
            if (set(unit["change_ids"])!={cid for tid in ids for cid in implementation[tid]["change_refs"]}
                    or set(unit["paths"])!={p for tid in ids for p in implementation[tid]["paths"]}
                    or (any(implementation[tid]["paths"] for tid in ids) and not unit["required"])):
                reject(unit["unit_id"]+": unit change/path/mandatory ownership differs from task trace")
            assigned.update(ids)
        if assigned!=set(implementation):
            reject("Implementation tasks missing from execution-unit projection")


def is_knowledge_path(path):
    """The capability index or a document beside it; in a missing-knowledge repair anything else is code."""
    return path.casefold().startswith(DOMAIN)


def verify_implementer_ownership(graph, paths):
    """Every path belongs to some implementer task, whatever its phase."""
    if graph is None:
        return
    owned={p for task in graph["tasks"].values() if task["role"]=="implementer" for p in task["paths"]}
    if not set(paths)<=owned:
        reject("Knowledge paths lack an implementer task: "+", ".join(sorted(set(paths)-owned)))


def verify_dispatch(graph, plan, phase, role, scope, *, unit_id=None, repair=None, partial=False):
    """`repair` names the documents of a verified missing-knowledge repair: they are owned per file and
    only the code beside them, if any, follows this phase's tasks. `partial` marks a bound debt union,
    which may cover less than those tasks."""
    if graph is None or role=="code_reviewer":
        return
    if not isinstance(scope,list) or any(not isinstance(p,str) for p in scope):
        reject("Trace dispatch requires exact allowed_paths")
    tasks=[task for task in graph["tasks"].values() if task["state"]==phase and task["role"]==role]
    allowed={p for task in tasks for p in task["paths"]}
    if repair is not None:
        verify_implementer_ownership(graph,repair)
        scope=set(scope)-set(repair)
        if not scope:
            return
        allowed={p for p in allowed if not is_knowledge_path(p)}
    if not set(scope)<=allowed:
        reject(phase+": dispatch scope exceeds declared task ownership")
    if role=="implementer" and unit_id is None and not partial and set(scope)!=allowed:
        reject(phase+": dispatch omits declared implementer task paths")


def verify_tester_selection(graph, phase, plan, verification_ref):
    """Selection is an input check, not a fabricated successful observation."""
    if graph is None:
        return
    if plan.get("verification_plan_ref")!=verification_ref:
        reject(phase+": execution plan differs from approved verification reference")
    if phase=="PRE_IMPLEMENT_TESTING":
        expected=graph["pre_obligations"]
        actual={}
        obligations=plan.get("obligations")
        if not isinstance(obligations,list):
            reject("PRE execution plan requires explicit obligations")
        for row in obligations:
            oid=row.get("pre_obligation_id",row.get("obligation_id")) if isinstance(row,dict) else None
            if not isinstance(oid,str) or oid not in expected or oid in actual:
                reject("PRE execution plan has unknown, missing or duplicate obligation ID")
            if "obligation_id" in row and row["obligation_id"]!=oid:
                reject("PRE execution obligation aliases disagree")
            ids=refs({**row,"id":oid},"requirement_or_case_ids",set(expected[oid]["requirement_or_case_ids"]))
            actual[oid]={"requirement_or_case_ids":sorted(ids),"expected_result":row.get("expected_result")}
        if actual!=expected:
            reject("PRE execution plan omits or changes approved obligations")
        if not expected and plan.get("zero_obligation_rationale")!=graph["zero_obligation_rationale"]:
            reject("PRE zero-obligation rationale differs from approved trace")
    elif phase=="TESTING":
        selected=plan.get("selected_cases")
        if (not isinstance(selected,dict) or set(selected)-{"direct","impacted_regression","conditional"}
                or any(not isinstance(values,list) for values in selected.values())):
            reject("POST execution plan requires selected case sets")
        ids=[cid for values in selected.values() for cid in values]
        if any(not isinstance(cid,str) or cid not in graph["cases"] for cid in ids) or len(ids)!=len(set(ids)):
            reject("POST execution plan has unknown or duplicate verification case")
        mandatory={cid for cid,case in graph["cases"].items() if case["mandatory"]}
        if not mandatory<=set(ids):
            reject("POST execution plan omits mandatory verification: "+", ".join(sorted(mandatory-set(ids))))
        for field in ("excluded_cases","unresolved_cases"):
            rows=plan.get(field,[])
            if not isinstance(rows,list):
                reject("POST execution plan has invalid "+field)
            for row in rows:
                cid=row.get("case_id") if isinstance(row,dict) else row
                if not isinstance(cid,str) or cid not in graph["cases"] or cid in ids:
                    reject("POST selected/excluded/unresolved case identity contradicts approved trace")
    else:
        reject("Unsupported tester trace phase")


def live_projection(root, state, *, checked_plan=None):
    artifacts = state["artifacts"]
    raw = {}
    for slot in SLOTS:
        ref = artifacts.get(slot)
        raw[slot] = read_optional_bytes(root, ref) if isinstance(ref, str) and ref else None
    try:
        graph = projection(raw)
    except UnicodeError as exc:
        reject("Planning trace requires UTF-8 artifacts: " + str(exc))
    if graph is None:
        return None
    from knowledge_plan_controls import path_identity
    from knowledge_delivery_revision import snapshot_ref
    sources = {}
    seen = set()
    for slot in SLOTS:
        ref = path_identity(root, artifacts[slot])
        if ref.casefold() in seen:
            reject("Planning trace owner artifacts must be distinct")
        seen.add(ref.casefold())
        digest = digest_bytes(raw[slot])
        sources[slot] = {"original": {"ref": ref, "sha256": digest},
                         "snapshot": snapshot_ref(state["workflow_id"], digest)}
    receipt={"contract": CONTRACT, "sources": sources, "graph_digest": canonical_digest(graph)}
    if checked_plan is not None:
        from knowledge_transition import model
        states,_=model(root,state["workflow_name"])
        verify_context(graph,{**checked_plan,"planning_trace":receipt},states=states)
        verify_preparation_trace(graph,raw["implementation_plan"],checked_plan["planned_paths"])
    return receipt


def verify_same_approval_revision(prior, plan, *, direct=False):
    """An ordinary same-approval revision is not authority for a new trace.

    Both receipts are independently derived/verified by their callers. Only
    implementation-plan prose and task coordination prose may differ on the
    existing content-only direct route; the normalized graph cannot change.
    """
    old, new = prior.get("planning_trace"), plan.get("planning_trace")
    if old is None and new is None:
        return
    if (old is None or new is None
            or old["graph_digest"] != new["graph_digest"]
            or any(old["sources"][slot]["original"]["ref"] != new["sources"][slot]["original"]["ref"]
                   for slot in SLOTS)
            or any(old["sources"][slot] != new["sources"][slot]
                   for slot in ("spec","verification_plan"))
            or (not direct and old["sources"]["implementation_plan"] != new["sources"]["implementation_plan"])):
        reject("Same approval cannot change approved planning trace; new explicit approval required")


def verify_post_unit_trace_revision(root, prior, plan, *, preview=False, historical=False):
    """Completed implementation ownership is not rewritten by remediation approval.

    The first disjoint post-unit route may append new remediation CHG/TASK
    rows only. All prior graph rows and spec/verification authority stay exact.
    Preview reads the freshly checked original bytes; replay reads snapshots.
    """
    old,new=prior.get("planning_trace"),plan.get("planning_trace")
    if old is None and new is None:
        return
    if (old is None or new is None
            or any(old["sources"][slot]["original"]["ref"]!=new["sources"][slot]["original"]["ref"]
                   for slot in SLOTS)
            or any(old["sources"][slot]!=new["sources"][slot] for slot in ("spec","verification_plan"))):
        reject("Post-unit remediation must retain approved trace sources and spec/verification identity")
    before=verify_retained(root,prior,historical=True)
    if preview:
        after=projection({slot:evidence_bytes(root,pair["original"]["ref"],pair["original"]["sha256"])
                          for slot,pair in new["sources"].items()})
        if after is None or canonical_digest(after)!=new["graph_digest"]:
            reject("Post-unit remediation trace differs from checked projection")
    else:
        after=verify_retained(root,plan,historical=historical)
    if any(before[key]!=after[key] for key in ("requirements","cases","pre_obligations","zero_obligation_rationale")):
        reject("Post-unit remediation cannot revise retained requirement or verification authority")
    for key in ("changes","tasks"):
        if any(after[key].get(identifier)!=row for identifier,row in before[key].items()):
            reject("Post-unit remediation cannot rewrite completed trace ownership")
    added=set(plan["planned_paths"])-set(prior["planned_paths"])
    new_tasks=[row for tid,row in after["tasks"].items() if tid not in before["tasks"]]
    new_changes={cid for cid in after["changes"] if cid not in before["changes"]}
    if (not new_tasks or any(row["state"]!="REMEDIATION" or row["role"]!="implementer"
                             or not set(row["paths"])<=added for row in new_tasks)
            or {path for row in new_tasks for path in row["paths"]}!=added
            or {cid for row in new_tasks for cid in row["change_refs"]}!=new_changes):
        reject("Post-unit remediation trace must assign exactly the new production scope to new remediation tasks")


def verify_retained(root, plan, *, historical=False, state=None, retain=False, approval=None):
    trace = plan.get("planning_trace")
    if trace is None:
        return
    from knowledge_core import pointer
    from knowledge_delivery_revision import snapshot_ref
    from knowledge_plan_controls import validate_path_name
    from knowledge_artifact_history import retain_bytes
    if (not isinstance(trace, dict) or set(trace) != {"contract", "sources", "graph_digest"}
            or trace["contract"] != CONTRACT or not isinstance(trace["sources"], dict)
            or set(trace["sources"]) != set(SLOTS)):
        reject("Invalid retained planning trace shape")
    if retain and (state is None or live_projection(root, state) != trace):
        reject("Planning trace differs from reviewed source")
    raw = {}
    seen = set()
    workflow = plan["workflow_id"]
    for slot, pair in trace["sources"].items():
        if not isinstance(pair, dict) or set(pair) != {"original", "snapshot"}:
            reject("Invalid planning trace source pair")
        original = pair["original"]
        if (not isinstance(original, dict) or set(original) != {"ref", "sha256"}
                or not isinstance(original["sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", original["sha256"])):
            reject("Invalid planning trace original pointer")
        ref = validate_path_name(original["ref"])
        if ref.casefold() in seen or pair["snapshot"] != snapshot_ref(workflow, original["sha256"]):
            reject("Invalid planning trace source identity")
        seen.add(ref.casefold())
        if state is not None and state["artifacts"].get(slot) != ref:
            reject("Planning trace differs from authoritative " + slot + " slot")
        if retain:
            if retain_bytes(root, workflow, evidence_bytes(root, ref, original["sha256"])) != pair["snapshot"]:
                reject("Planning trace retention differs")
        raw[slot] = pointer(root, workflow, pair["snapshot"], json=False, historical=historical)
    if trace["sources"]["implementation_plan"]["original"] != {"ref": plan["plan_ref"], "sha256": plan["plan_digest"]}:
        reject("Planning trace differs from checked implementation plan")
    verification = plan.get("verification_revision_identity")
    if verification and verification["original"] != trace["sources"]["verification_plan"]["original"]:
        reject("Planning trace differs from checked verification plan")
    graph = projection(raw)
    if graph is None or canonical_digest(graph) != trace["graph_digest"]:
        reject("Retained planning trace graph differs")
    verify_context(graph,plan,approval=state["approval"] if state is not None else approval)
    verify_preparation_trace(graph,raw["implementation_plan"],plan["planned_paths"])
    if state is not None and not retain:
        # Spec, solution and verification are approved content, not status
        # sheets. Task coordination prose can change only under the existing
        # controls and delta rules, never change the machine-readable graph.
        live = {slot: evidence_bytes(root, pair["original"]["ref"])
                for slot, pair in trace["sources"].items()}
        if projection(live) != graph or any(live[s]!=raw[s] for s in SLOTS if s!="tasks"):
            reject("Live planning trace differs from approved graph or source bytes")
    return graph

def approved_verification_projection(raw, cases, mapping):
    """Bind builder projection to owner rows, not an agent-supplied ID list."""
    doc=declaration(raw,"verification_plan")
    if doc is None:
        return set()
    plan=doc.get("verification_plan")
    if not isinstance(plan,dict):
        reject("Versioned verification plan requires owner declaration")
    owner=rows(plan,"cases","VP")
    projected={case["id"]:case for case in cases}
    if set(owner)!=set(projected):
        reject("Verification projection omits or invents approved case IDs")
    if mapping!=plan.get("verification_mapping",[]):
        reject("Verification projection differs from approved PRE mapping")
    mandatory=set()
    for cid,row in owner.items():
        if type(row.get("mandatory")) is not bool:
            reject(cid+": mandatory must be boolean")
        if any(key not in projected[cid] or projected[cid][key]!=value for key,value in row.items()):
            reject(cid+": projection changes approved case fields")
        if row["mandatory"]:
            mandatory.add(cid)
    return mandatory
