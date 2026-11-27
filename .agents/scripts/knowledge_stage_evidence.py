"""Mechanically verifiable stage evidence for staged core v6.

PRE remains the canonical Markdown report. Read only its constrained scalar
and flat-observation projection; unsupported YAML fails closed. No semantic
test execution or independent approval attestation is inferred.
"""
import re
from collections import Counter

from check_knowledge_targets import CheckError, digest_bytes, evidence_bytes, ignored_runtime_ref, strict_json, fenced_parts, scalar, parse_fields


def reject(message):
    raise CheckError("candidate_stage_evidence_invalid", message)


def artifact_pointer(root,state,slot):
    ref=state["artifacts"].get(slot)
    if not isinstance(ref,str) or not ref.startswith(f".agents/orchestration/runtime/{state['workflow_id']}-evidence/"):
        reject("Expected canonical workflow evidence: "+slot)
    ignored_runtime_ref(root,state["workflow_id"],ref)
    return {"ref":ref,"sha256":digest_bytes(evidence_bytes(root,ref))}


def tester_plan(root,state):
    phase=state["current_state"]
    slot={"PRE_IMPLEMENT_TESTING":"pre_test_execution_plan","TESTING":"test_execution_plan"}.get(phase)
    if not slot:
        reject("Expected current tester phase")
    ref=artifact_pointer(root,state,slot)
    if state["execution"].get("dispatch_return",{}).get("plan")!=ref:
        reject("Current tester execution plan differs from open cycle")
    if state["execution"].get("dispatch_return",{}).get("inputs")!=tester_inputs(root,state):
        reject("Tester input evidence changed after open")
    return ref


def string_ids(values,label):
    if not isinstance(values,list) or any(not isinstance(v,str) or not v.strip() for v in values) or len(set(values))!=len(values):
        reject("Expected distinct IDs: "+label)
    return values


def verify_final_report(root,state,plan,report):
    slots=state["artifacts"]
    if (report.get("status")!="passed" or report.get("verification_plan_ref")!=slots.get("verification_plan")
            or report.get("test_execution_plan_ref")!=slots.get("test_execution_plan")
            or report.get("source_change_ref")!=plan.get("source_change_ref")
            or not report.get("source_change_ref")
            or report.get("testing_source_state")!=state["testing"].get("source_state")):
        reject("Final report plan/source identity mismatch")
    evidence_bytes(root,report["source_change_ref"])
    if plan.get("draft") is True or plan.get("unresolved_cases"):
        reject("Final execution plan is unresolved")
    selected=plan.get("selected_cases")
    if not isinstance(selected,dict) or not selected:
        reject("Final execution plan lacks selected case set")
    cases=[case for key,values in selected.items() for case in string_ids(values,key)]
    if len(cases)!=len(set(cases)):
        reject("Duplicate selected case identity")
    rows=report.get("case_results")
    if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
        reject("Missing actual final case evidence")
    ids=string_ids([row.get("case_id") for row in rows],"case_results")
    if set(ids)!=set(cases) or any(row.get("result")!="passed" for row in rows):
        reject("Selected verification is not satisfied")
    conclusion=report.get("conclusion")
    if not isinstance(conclusion,dict) or conclusion.get("result")!="passed" or conclusion.get("blocking_failures")!=[] or report.get("failures"):
        reject("Final report has unresolved failures")
    for row in rows:
        mode=row.get("evidence_mode")
        if mode not in ("executed","reused"):
            reject("Missing current evidence mode")
        refs=row.get("evidence_refs")
        if not isinstance(refs,list) or not refs:
            reject("Case evidence references required")
        for ref in refs:
            evidence_bytes(root,ref)
        if mode=="reused":
            if not row.get("validity_rationale") or not row.get("origin_evidence_ref"):
                reject("Reused case lacks origin and validity assessment")
            evidence_bytes(root,row["origin_evidence_ref"])


def yaml_scalar(value):
    parsed, rest=scalar(value)
    if rest.strip() and not rest.lstrip().startswith("#"):
        reject("Unexpected YAML scalar suffix")
    return parsed


def yaml_ids(value):
    # Existing report shape uses inline ID lists. Support quoted/plain scalars.
    value=value.strip()
    if not value.startswith("["):
        reject("Expected inline requirement/case ID list")
    rest=value[1:].strip()
    ids=[]
    while rest and not rest.startswith("]"):
        parsed,rest=scalar(rest,flow=True)
        ids.append(parsed)
        rest=rest.lstrip()
        if rest.startswith(","):
            rest=rest[1:].lstrip()
        else:
            break
    if not rest.startswith("]") or rest[1:].strip():
        reject("Malformed requirement/case ID list")
    return string_ids(ids,"PRE observation")


def pre_projection(raw):
    blocks=[]
    for lines, closed in fenced_parts(raw.decode("utf-8-sig")):
        if closed and any(re.match(r"^pre_test_report:\s*$",line) for line in lines):
            blocks.append(lines)
    if len(blocks)!=1:
        reject("Expected one fenced canonical PRE report")
    lines=blocks[0]
    start=next(i for i,line in enumerate(lines) if re.match(r"^pre_test_report:\s*$",line))
    values={}
    sections={}
    current=None
    for line in lines[start+1:]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            break
        match=re.fullmatch(r"  ([a-z_]+):\s*(.*)",line)
        if match:
            key,value=match.groups()
            if key in values or key in sections:
                reject("Duplicate PRE field: "+key)
            if key in ("observations","blockers","artifact_changes"):
                sections[key]=[key+": "+value]
                current=key
            else:
                values[key]=yaml_scalar(value)
                current=None
        elif current:
            sections[current].append(line[2:])
        else:
            reject("Unsupported PRE report shape")
    for key in ("observations","blockers"):
        if key not in sections:
            values[key]=[]
        else:
            values[key]=parse_fields(sections[key],(key,))[key]
    return values


def verify_pre_report(root,state,plan,raw,result):
    report=pre_projection(raw)
    slots=state["artifacts"]
    if (report.get("status")!="ready" or report.get("cycle_token")!=result["cycle_token"]
            or report.get("pre_test_execution_plan_ref")!=slots.get("pre_test_execution_plan")
            or report.get("manifest_ref")!=result["manifest_ref"]
            or report.get("source_snapshot_ref")!=plan.get("source_snapshot_ref")
            or report.get("blockers")):
        reject("PRE report status, current references or blockers disagree")
    manifest_ref=artifact_pointer(root,state,"base_spec_test_manifest")
    from knowledge_core import pointer
    manifest=pointer(root,state["workflow_id"],manifest_ref)
    if (manifest.get("workflow_id")!=state["workflow_id"] or manifest.get("verification_plan_ref")!=slots.get("verification_plan")
            or plan.get("verification_plan_ref")!=slots.get("verification_plan")
            or manifest.get("source_snapshot_ref")!=plan.get("source_snapshot_ref") or not plan.get("source_snapshot_ref")):
        reject("PRE manifest/plan snapshot identity mismatch")
    evidence_bytes(root,plan["source_snapshot_ref"])
    obligations=plan.get("obligations")
    entries=manifest.get("entries")
    if not isinstance(obligations,list) or not isinstance(entries,list) or any(not isinstance(x,dict) for x in obligations+entries):
        reject("PRE obligations and entries required")
    if not obligations and (entries or not plan.get("zero_obligation_rationale")
                            or manifest.get("zero_obligation_rationale")!=plan["zero_obligation_rationale"]):
        reject("Zero-obligation PRE requires matching rationale")
    expected=Counter(tuple(sorted(string_ids(x.get("requirement_or_case_ids"),"obligation"))) for x in obligations)
    recorded=Counter(tuple(sorted(string_ids(x.get("requirement_or_case_ids"),"manifest"))) for x in entries)
    if expected!=recorded:
        reject("PRE manifest does not cover each planned obligation")
    by_id={x["artifact_id"]:x for x in entries}
    if len(by_id)!=len(entries):
        reject("Duplicate PRE artifact ID")
    observed=[]
    for row in report["observations"]:
        aid=yaml_scalar(row.get("artifact_id",""))
        if aid not in by_id or sorted(yaml_ids(row.get("requirement_or_case_ids","")))!=sorted(by_id[aid]["requirement_or_case_ids"]):
            reject("PRE observation does not match manifest")
        observation=yaml_scalar(row.get("observation",""))
        if observation not in ("expected_red","passed","not_executed"):
            reject("PRE contains blocked observation")
        if observation=="not_executed" and not yaml_scalar(row.get("reason","")):
            reject("PRE not_executed requires a stated readiness exception reason")
        observed.append(aid)
    if len(observed)!=len(set(observed)) or set(observed)!=set(by_id):
        reject("PRE observations do not cover each manifest entry")


def verify_review_report(raw,result):
    # Keep the canonical report slot. JSON, or exactly one fenced JSON
    # projection in its Markdown, must reproduce the accepted return.
    text=raw.decode("utf-8-sig")
    if text.lstrip().startswith("{"):
        projection=strict_json(raw,"review report","candidate_stage_evidence_invalid")
    else:
        blocks=re.findall(r"^```json\s*\n([\s\S]*?)^\s*```\s*$",text,re.M)
        if len(blocks)!=1:
            reject("Review report requires one exact structured return projection")
        projection=strict_json(blocks[0].encode(),"review report","candidate_stage_evidence_invalid")
    if projection!=result:
        reject("Persisted review report differs from actual structured return")


def parse_preparation_declaration(raw,allowed_paths=None,*,projection=False):
    """Validate the existing constrained grammar against an explicit scope."""
    text=raw.decode("utf-8-sig")
    declarations=[]
    for lines,closed in fenced_parts(text):
        if closed is None:
            continue
        indices=[i for i,line in enumerate(lines) if re.match(r"^\s*preparation_targets\s*:",line)]
        rationales=[i for i,line in enumerate(lines) if re.match(r"^\s*no_preparation_rationale\s*:",line)]
        if rationales and not indices:
            reject("no_preparation_rationale requires preparation_targets in the same declaration")
        if len(indices)>1 or len(rationales)>1:
            reject("Duplicate preparation declaration or no-preparation rationale")
        for start in indices:
            if not closed:
                reject("Unclosed preparation declaration")
            indent=len(lines[start])-len(lines[start].lstrip(" "))
            block=[lines[start][indent:]]
            rationale=None
            if rationales:
                index=rationales[0]
                if index<=start or len(lines[index])-len(lines[index].lstrip(" "))!=indent:
                    reject("no_preparation_rationale must follow preparation_targets at the same indentation")
                try:
                    rationale=yaml_scalar(lines[index].split(":",1)[1])
                except (CheckError,ValueError) as exc:
                    reject("no_preparation_rationale: "+str(exc))
            for line in lines[start+1:]:
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                spaces=len(line)-len(line.lstrip(" "))
                if spaces<=indent:
                    break
                block.append(line[indent:])
            declarations.append((block,rationale))
    if not declarations:
        return {"kind":"absent","targets":{},"rationale":None} if projection else {}
    if len(declarations)!=1:
        reject("Duplicate preparation declaration")
    block,rationale=declarations[0]
    try:
        rows=parse_fields(block,("preparation_targets",))["preparation_targets"]
    except ValueError as exc:
        reject("Invalid preparation_targets declaration: "+str(exc))
    errors=[]
    if rows and rationale:
        errors.append("Preparation targets contradict no-preparation rationale")
    if projection and not rows and not rationale:
        errors.append("Explicit empty preparation declaration requires no_preparation_rationale")
    targets={}
    normalized={}
    for index,row in enumerate(rows):
        def checked(field,fn,value):
            try:
                return fn(value)
            except (CheckError,ValueError,TypeError) as exc:
                errors.append(f"preparation_targets[{index}].{field}: {exc}")
                return None
        sid=checked("surface_id",yaml_scalar,row.get("surface_id",""))
        path=checked("path",yaml_scalar,row.get("path",""))
        if sid is not None and sid in targets:
            errors.append(f"preparation_targets[{index}].surface_id: duplicate {sid}")
        if path is not None and allowed_paths is not None and path not in allowed_paths:
            errors.append(f"preparation_targets[{index}].path: outside checked scope: {path}")
        # Reconciliation disposition remains governed by the existing
        # approved cleanup/replacement contract, not inferred by the parser.
        if "disposition" in row:
            checked("disposition",yaml_scalar,row["disposition"])
            if projection:
                ids=checked("task_ids",yaml_ids,row.get("task_ids",""))
                if ids==[]:
                    errors.append(f"preparation_targets[{index}].task_ids: nonempty trace required")
                checked("report_ref",yaml_scalar,row.get("report_ref") or row.get("reconciliation_report_ref",""))
        else:
            kind=checked("kind",yaml_scalar,row.get("kind",""))
            if kind is not None and kind not in ("file","class","method","dto","route","schema"):
                errors.append(f"preparation_targets[{index}].kind: invalid preparation target kind")
            checked("signature",yaml_scalar,row.get("signature") or row.get("approved_shape",""))
            for field,value in (("task_ids",row.get("task_ids","")),
                                ("obligation_ids",row.get("obligation_ids") or row.get("requirement_or_case_ids",""))):
                ids=checked(field,yaml_ids,value)
                if ids==[]:
                    errors.append(f"preparation_targets[{index}].{field}: nonempty trace required")
        if sid is not None:
            targets[sid]=row
        if projection and sid is not None:
            values={}
            for field,value in row.items():
                fn=yaml_ids if field in ("task_ids","obligation_ids","requirement_or_case_ids") or value.strip().startswith("[") else yaml_scalar
                parsed=checked(field,fn,value)
                if parsed is not None:
                    values[field]=sorted(parsed) if isinstance(parsed,list) else parsed
            normalized[sid]=values
    if errors:
        reject("; ".join(dict.fromkeys(errors)))
    if projection:
        return {"kind":"targets" if targets else "empty","targets":normalized,"rationale":rationale}
    return targets


def preparation_targets(root,state):
    """Read approved preparation using the same prospective parser."""
    ref=state["artifacts"].get("implementation_plan")
    raw=evidence_bytes(root,ref)
    from workflow_definition import core_contract_profile
    k=state.get("execution",{}).get("project_knowledge",{})
    if core_contract_profile(k):
        parse_preparation_declaration(raw,state["approval"].get("approved_scope",[]),projection=True)
    return parse_preparation_declaration(raw,state["approval"].get("approved_scope",[]))


def verify_preparation_accounting(root,targets,manifest,ids,*,profiled=False):
    """Only explicitly approved reconciliation targets may omit a live surface."""
    missing=set(targets)-set(ids)
    if not missing:
        return
    reconciliation=manifest.get("reconciliation_report_ref")
    if (not isinstance(reconciliation,dict) or not reconciliation.get("path")
            or not reconciliation.get("fragment")):
        reject("Preparation targets not fully accounted for")
    for sid in sorted(missing):
        target=targets[sid]
        if "disposition" not in target:
            reject("New preparation target cannot be covered by a generic reconciliation report: "+sid)
        yaml_scalar(target["disposition"])
        declared=target.get("report_ref") or target.get("reconciliation_report_ref")
        if (profiled or declared) and (not declared or yaml_scalar(declared)!=reconciliation["path"]):
            reject("Preparation reconciliation report differs from approved target: "+sid)
        if target.get("report_fragment") and yaml_scalar(target["report_fragment"])!=reconciliation["fragment"]:
            reject("Preparation reconciliation fragment differs from approved target: "+sid)
    evidence_bytes(root,reconciliation["path"])


def verify_preparation(root,state,payload):
    from knowledge_core import pointer, context
    targets=preparation_targets(root,state)
    if not targets:
        reject("Prepared result requires approved preparation targets")
    _,intent,workflow=context(root,state)
    manifest_ref=artifact_pointer(root,state,"codebase_preparation_manifest")
    manifest=pointer(root,workflow,manifest_ref)
    plan_identity={"path":intent["plan_ref"],"sha256":intent["plan_digest"]}
    if manifest.get("workflow_id")!=workflow or manifest.get("implementation_plan_ref")!=plan_identity:
        reject("Preparation manifest differs from approved plan identity")
    entries=manifest.get("entries")
    gaps=manifest.get("gaps")
    if not isinstance(entries,list) or not isinstance(gaps,list) or any(not isinstance(x,dict) for x in entries+gaps):
        reject("Preparation manifest requires entries and gaps")
    ids=string_ids([x.get("surface_id") for x in entries+gaps],"preparation manifest")
    if set(ids)-set(targets):
        reject("Preparation manifest contains unapproved target")
    for row in entries:
        target=targets[row["surface_id"]]
        if row.get("path")!=yaml_scalar(target["path"]) or not row.get("signature"):
            reject("Prepared surface differs from approved target")
        if "signature" in target and row["signature"]!=yaml_scalar(target["signature"]):
            reject("Prepared signature differs from approved target")
        evidence_bytes(root,row["path"])
    for row in gaps:
        if not row.get("reason"):
            reject("Preparation gap lacks reason")
    from workflow_definition import core_contract_profile
    verify_preparation_accounting(root,targets,manifest,ids,
        profiled=bool(core_contract_profile(state["execution"]["project_knowledge"])))
    compile_ref=manifest.get("compile_validation_ref")
    if not isinstance(compile_ref,dict) or compile_ref.get("plan_snapshot_ref")!=plan_identity:
        reject("Compile evidence differs from approved preparation plan")
    ref=compile_ref.get("path")
    actual=strict_json(evidence_bytes(root,ref),ref,"candidate_stage_evidence_invalid")
    declared=payload["result"]["compile_validation"]
    if actual!=declared or actual.get("mode")!="executed" or actual.get("result")!="passed" or not actual.get("commands"):
        reject("Preparation compile evidence differs from actual passed return")


def dependency_pointer(root,ref):
    if not isinstance(ref,str) or not ref.strip():
        reject("Missing critical stage evidence reference")
    return {"ref":ref,"sha256":digest_bytes(evidence_bytes(root,ref))}


def tester_inputs(root,state,phase=None):
    phase=phase or state["current_state"]
    slot="pre_test_execution_plan" if phase=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
    from knowledge_core import pointer
    plan=pointer(root,state["workflow_id"],artifact_pointer(root,state,slot))
    key="source_snapshot_ref" if phase=="PRE_IMPLEMENT_TESTING" else "source_change_ref"
    return {"verification_plan":dependency_pointer(root,state["artifacts"]["verification_plan"]),
            key:dependency_pointer(root,plan.get(key))}


def dependent_evidence(root,state,payload,phase=None):
    phase=phase or state["current_state"]
    slots=state["artifacts"]
    from knowledge_core import pointer
    if phase=="PREPARE_CODEBASE":
        manifest=artifact_pointer(root,state,"codebase_preparation_manifest")
        data=pointer(root,state["workflow_id"],manifest)
        refs={"manifest":manifest,"compile":dependency_pointer(root,data["compile_validation_ref"]["path"])}
        if data.get("reconciliation_report_ref"):
            refs["reconciliation"]=dependency_pointer(root,data["reconciliation_report_ref"]["path"])
        return refs
    refs=tester_inputs(root,state,phase)
    if state["execution"].get("dispatch_return",{}).get("inputs")!=refs:
        reject("Tester input evidence changed after open")
    if phase=="PRE_IMPLEMENT_TESTING":
        refs["manifest"]=artifact_pointer(root,state,"base_spec_test_manifest")
    elif phase=="TESTING":
        report=pointer(root,state["workflow_id"],artifact_pointer(root,state,"test_report"))
        paths=set()
        for row in report["case_results"]:
            paths.update(row["evidence_refs"])
            if row.get("origin_evidence_ref"):
                paths.add(row["origin_evidence_ref"])
        refs["case_evidence"]=[dependency_pointer(root,ref) for ref in sorted(paths)]
    return refs
