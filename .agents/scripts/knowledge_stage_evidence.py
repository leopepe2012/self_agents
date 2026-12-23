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


# D08 logical identities are separate from the existing physical state slots.
# No filesystem lookup, approval or reuse authority is granted by this grammar.
LOGICAL_PLAN_SLOTS=frozenset(("implementation_plan","verification_plan"))
CYCLE_SLOTS={
    "PRE_IMPLEMENT_TESTING": ("pre_test_execution_plan","pre_test_report","pre-test-report.md"),
    "TESTING": ("test_execution_plan","test_report","test-report.json"),
}
LOGICAL_CYCLE_SLOTS=frozenset(slot for plan,report,_ in CYCLE_SLOTS.values() for slot in (plan,report))
LOGICAL_REPORT_SLOTS=frozenset(report for _,report,_ in CYCLE_SLOTS.values())


# Protect canonical stage evidence slots during an armed dispatch. This is
# publication authority, not a filesystem sandbox or an arbitrary report list.
STAGE_OUTPUT_SLOTS={
    "PREPARE_CODEBASE": frozenset(("codebase_preparation_manifest",)),
    "PRE_IMPLEMENT_TESTING": frozenset(("pre_test_report","base_spec_test_manifest")),
    "IMPLEMENTATION": frozenset(("implementation_report",)),
    "TESTING": frozenset(("test_report",)),
    "CODE_REVIEW": frozenset(("review_report",)),
    "REMEDIATION": frozenset(("remediation_report","implementation_report")),
}
PROTECTED_STAGE_SLOTS=(frozenset().union(*STAGE_OUTPUT_SLOTS.values()) |
                       LOGICAL_CYCLE_SLOTS | LOGICAL_PLAN_SLOTS | frozenset(("spec","tasks")))


def verify_stage_artifact_update(root,state,updated,boundary):
    """An outstanding boundary grants only its phase's output slot projection."""
    if boundary.get("state")!=state["current_state"] or boundary.get("role")!=state["active_agent"]:
        reject("Artifact allocation differs from outstanding dispatch identity")
    allowed=STAGE_OUTPUT_SLOTS.get(boundary["state"],frozenset())
    old=state["artifacts"]
    new=updated["artifacts"]
    for slot in sorted(PROTECTED_STAGE_SLOTS):
        if old.get(slot)==new.get(slot):
            continue
        if slot not in allowed:
            reject("Outstanding dispatch cannot change artifact slot: "+slot)
        ref=new.get(slot)
        if ref is None:
            reject("Outstanding dispatch cannot clear artifact slot: "+slot)
        # Implementation/remediation reports retain their legacy physical
        # contract; only the canonical evidence slots use runtime membership.
        if slot in ("implementation_report","remediation_report"):
            local_legacy_ref(state,ref)
            evidence_bytes(root,ref)
        elif slot=="review_report" and boundary["role"]=="code_reviewer" and host_review_digest(state["workflow_id"],ref):
            # Storage of the actual return, never its acceptance; only CODE_REVIEW allows this slot.
            ignored_runtime_ref(root,state["workflow_id"],ref)
            verify_host_review_input(evidence_bytes(root,ref),state["workflow_id"],ref)
        else:
            preparation_artifact_pointer(root,state,ref)
        if any(isinstance(v,str) and v.casefold()==ref.casefold()
               for other,v in new.items() if other!=slot and other in PROTECTED_STAGE_SLOTS
               and not ({slot,other}=={"implementation_report","remediation_report"})):
            reject("Artifact output aliases another protected slot: "+slot)


def logical_reference(value):
    """Validate the bounded D08 reference shape; not a historical resolver."""
    from check_knowledge_targets import relative_posix, valid_workflow_id
    if not isinstance(value,dict):
        reject("Logical artifact reference must be an object")
    slot=value.get("artifact_slot")
    binding=value.get("binding")
    if not isinstance(slot,str) or slot not in LOGICAL_PLAN_SLOTS|LOGICAL_CYCLE_SLOTS:
        reject("Unknown logical artifact slot")
    allowed={"artifact_slot","binding","case_id"}
    if "case_id" in value and (not isinstance(value["case_id"],str) or not value["case_id"].strip()):
        reject("Invalid logical artifact case identity")
    if binding=="approved_revision":
        if slot not in LOGICAL_PLAN_SLOTS:
            reject("Approved revision requires a planning artifact slot")
    elif binding=="current_cycle":
        if slot not in LOGICAL_CYCLE_SLOTS:
            reject("Current cycle requires a tester artifact slot")
    elif binding=="explicit_evidence":
        # The first staged transport supports report identities only. A valid
        # declaration is NOT permission to reuse a prior execution.
        if slot not in LOGICAL_REPORT_SLOTS:
            reject("Explicit evidence requires a supported report slot")
        allowed.add("source")
        source=value.get("source")
        if not isinstance(source,dict) or set(source)!={"workflow_id","dispatch_id","cycle_token","delivery_revision","pointer"}:
            reject("Explicit evidence requires exact source identity")
        for field in ("workflow_id","dispatch_id","cycle_token"):
            if not isinstance(source[field],str) or not source[field].strip() or source[field]!=source[field].strip():
                reject("Invalid explicit evidence "+field)
        valid_workflow_id(source["workflow_id"])
        if type(source["delivery_revision"]) is not int or source["delivery_revision"]<1:
            reject("Invalid explicit delivery revision")
        p=source["pointer"]
        if (not isinstance(p,dict) or set(p)!={"ref","sha256"}
                or not isinstance(p["ref"],str) or not relative_posix(p["ref"])
                or not isinstance(p["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",p["sha256"])
                or p["ref"]!=f".agents/orchestration/runtime/{source['workflow_id']}-evidence/core-artifact-{p['sha256']}.bin"):
            reject("Explicit evidence requires exact retained snapshot pointer")
    else:
        reject("Unknown logical artifact binding")
    if set(value)-allowed:
        reject("Unexpected logical artifact reference field")
    return slot,binding


def tester_output_target(root,state,reference):
    """Derive the tester's canonical destination; never read it as evidence."""
    slot,binding=logical_reference(reference)
    phase=state.get("current_state")
    slots=CYCLE_SLOTS.get(phase)
    if (binding!="current_cycle" or slots is None or slot!=slots[1]):
        reject("Logical output slot differs from current tester phase")
    workflow=state["workflow_id"]
    ref=f".agents/orchestration/runtime/{workflow}-evidence/{slots[2]}"
    declared=state["artifacts"].get(slot)
    if declared is not None and declared!=ref:
        reject("Logical output differs from canonical workflow target: "+slot)
    ignored_runtime_ref(root,workflow,ref)
    return ref


def local_legacy_ref(state,ref):
    """Keep valid physical references; never accept a foreign runtime alias."""
    from check_knowledge_targets import relative_posix
    if not isinstance(ref,str) or not relative_posix(ref):
        reject("Unsafe physical evidence reference")
    prefix=".agents/orchestration/runtime/"
    if ref.casefold().startswith(prefix) and not ref.startswith(prefix+state["workflow_id"]+"-evidence/"):
        reject("Foreign runtime evidence requires explicit immutable source identity")
    return ref


def approved_evidence_requirements(raw,*,reuse_policies=False):
    """Read one reserved, closed JSON declaration block from approved Markdown.

    No generic Markdown/YAML projection, URI syntax or interpolation. Legacy
    plans with no reserved declaration remain valid. Reject unsupported forms
    of the reserved keys rather than silently treating them as legacy.
    """
    declarations={}
    policies={}
    found=False
    marker=re.compile(r'(?<![\w])["\']?(?:evidence_requirements?|static_reuse)["\']?\s*:')
    try:
        text=raw.decode("utf-8-sig")
    except UnicodeError:
        reject("Approved evidence declaration requires UTF-8 verification bytes")
    for lines,closed in fenced_parts(text):
        body="\n".join(lines)
        if not marker.search(body):
            continue
        if closed is not True or found:
            reject("Expected one closed evidence_requirements JSON block")
        found=True
        value=strict_json(body.encode("utf-8"),"verification-plan declaration","candidate_stage_evidence_invalid")
        if (not isinstance(value,dict) or set(value)-{"evidence_requirements","static_reuse"}
                or not isinstance(value.get("evidence_requirements"),list)
                or not isinstance(value.get("static_reuse",[]),list)):
            reject("Invalid approved evidence_requirements declaration")
        from run_cached_check import ALLOWLIST
        for policy in value.get("static_reuse",[]):
            if (not isinstance(policy,dict) or set(policy)!={"case_id","freshness_policy","command","expectation"}
                    or not isinstance(policy["case_id"],str) or not policy["case_id"].strip()
                    or policy["case_id"]!=policy["case_id"].strip()
                    or policy["case_id"] in policies
                    or policy["freshness_policy"]!="reuse_if_valid"
                    or not isinstance(policy["command"],str) or policy["command"] not in ALLOWLIST
                    or not isinstance(policy["expectation"],str) or not policy["expectation"].strip()):
                reject("Invalid approved static reuse policy")
            policies[policy["case_id"]]=policy
        for row in value["evidence_requirements"]:
            if (not isinstance(row,dict) or set(row)!={"phase","evidence_requirement"}
                    or not isinstance(row["phase"],str) or row["phase"] not in CYCLE_SLOTS):
                reject("Invalid approved evidence requirement phase or shape")
            requirement=row["evidence_requirement"]
            slot,binding=logical_reference(requirement)
            case=requirement.get("case_id")
            phase=row["phase"]
            if not case or case!=case.strip() or (binding=="current_cycle" and slot not in CYCLE_SLOTS[phase][:2]):
                reject("Approved requirement needs exact case and phase-compatible slot")
            key=(phase,case)
            if key in declarations:
                reject("Duplicate approved evidence requirement for case/phase")
            declarations[key]=requirement
    if any(("TESTING",case) not in declarations for case in policies):
        reject("Static reuse policy requires a declared final case")
    return policies if reuse_policies else declarations


def tester_cycle_bindings(root,state,token):
    """Read-only dispatch projection; existing core plan/input pins remain authoritative."""
    phase=state.get("current_state")
    slots=CYCLE_SLOTS.get(phase)
    if slots is None or not isinstance(token,str) or not token.strip():
        reject("Current tester phase and cycle token required")
    plan_slot,report_slot,_=slots
    inputs={plan_slot:{"binding":"current_cycle","pointer":artifact_pointer(root,state,plan_slot)}}
    return {"contract":"artifact-bindings/v1","workflow_id":state["workflow_id"],"phase":phase,"cycle_token":token,
            "inputs":inputs,
            "outputs":{report_slot:{"binding":"current_cycle","cycle_token":token,
                "target":tester_output_target(root,state,{"artifact_slot":report_slot,"binding":"current_cycle"})}}}


def artifact_pointer(root,state,slot):
    ref=state["artifacts"].get(slot)
    if not isinstance(ref,str) or not ref.startswith(f".agents/orchestration/runtime/{state['workflow_id']}-evidence/"):
        error=CheckError("candidate_stage_evidence_invalid","Expected canonical workflow evidence: "+slot)
        error.diagnostic_details={"field":"$.artifacts."+slot,
            "expected":f"canonical workflow evidence under .agents/orchestration/runtime/{state['workflow_id']}-evidence/",
            "observed":ref}
        raise error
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


FAILURE_CLASSES={"production_code","test_artifact","environment_or_tooling","verification_plan_gap","unknown"}


def verify_final_report(root,state,plan,report,*,require_success=True):
    """Shared final delivery checks; only success requires all selected cases passed."""
    slots=state["artifacts"]
    status=report.get("status")
    if (status not in ("passed","failed","blocked") or (require_success and status!="passed")
            or report.get("verification_plan_ref")!=slots.get("verification_plan")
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
    if not set(ids)<=set(cases) or any(row.get("result") not in ("passed","failed","skipped","blocked") for row in rows):
        reject("Invalid or unselected final case result")
    conclusion=report.get("conclusion")
    failures=report.get("failures",[])
    if (not isinstance(conclusion,dict) or conclusion.get("result")!=status
            or not isinstance(conclusion.get("blocking_failures"),list)
            or not isinstance(failures,list) or any(not isinstance(row,dict) for row in failures)):
        reject("Final report status/conclusion or failure shape disagrees")
    if status=="passed":
        if set(ids)!=set(cases) or any(row.get("result")!="passed" for row in rows):
            reject("Selected verification is not satisfied")
        if conclusion["blocking_failures"] or failures:
            reject("Final report has unresolved failures")
    elif not failures:
        reject("Unsuccessful final report requires classified failure evidence")
    by_id={row["case_id"]:row for row in rows}
    classified_cases=set()
    for index, row in enumerate(failures):
        case=row.get("case_id")
        if row.get("classification") not in FAILURE_CLASSES:
            reject("Invalid final failure classification")
        if case is not None and (case not in cases or by_id.get(case,{}).get("result")=="passed"):
            reject("Failure contradicts selected case evidence")
        if case is not None:
            classified_cases.add(case)
        if not any(isinstance(row.get(key),str) and row[key].strip()
                   for key in ("probable_cause","log_excerpt","stack_trace_ref")):
            reject("Final failure lacks a concrete diagnostic")
        def verify_ref(ref, key, position):
            field = f"test_report.failures[{index}].{key}[{position}]"
            for char in ref:
                if ord(char) < 32 or ord(char) == 127:
                    reject(f"{field}: control character U+{ord(char):04X}")
            suffix = re.fullmatch(r"(.+?):\d+(?::\d+)?", ref)
            if suffix:
                from check_knowledge_targets import optional_regular_path
                try:
                    prefix = optional_regular_path(root, suffix[1])
                except CheckError:
                    prefix = None
                if prefix is not None and not (root / ref).is_file():
                    reject(f"{field}: line suffix is not a path; cite lines in probable_cause or log_excerpt")
            try:
                evidence_bytes(root, ref)
            except CheckError as exc:
                reject(f"{field}: {exc}")
        if row.get("stack_trace_ref"):
            verify_ref(row["stack_trace_ref"], "stack_trace_ref", 0)
        for key in ("file_refs","artifact_refs"):
            if key in row:
                for position, ref in enumerate(string_ids(row[key],key)):
                    verify_ref(ref, key, position)
    # A report-level diagnostic may explain a compile/runner failure before
    # case execution, but cannot stand in for observed failed cases.
    missing={row["case_id"] for row in rows if row["result"]=="failed"}-classified_cases
    if missing:
        reject("Failed cases lack classified diagnostics: "+", ".join(sorted(missing)))
    for row in rows:
        mode=row.get("evidence_mode")
        observed=row["result"] in ("passed","failed")
        if mode not in ("executed","reused") and (observed or mode is not None):
            reject("Missing current evidence mode")
        refs=row.get("evidence_refs",[])
        if not isinstance(refs,list) or (observed and not refs):
            reject("Case evidence references required")
        for ref in string_ids(refs,"case evidence"):
            evidence_bytes(root,ref)
        if mode=="reused":
            if row["result"]!="passed" or not row.get("validity_rationale") or not row.get("origin_evidence_ref"):
                reject("Reused case lacks valid passed origin and assessment")
            evidence_bytes(root,row["origin_evidence_ref"])
    return {row["classification"] for row in failures}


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
    from check_knowledge_targets import fenced_parts_with_offsets, mapping_field

    def fail(path,line,reason):
        reject(f"PRE report {path} at line {line}: {reason}")

    values={}
    found=False
    for lines,closed,offset in fenced_parts_with_offsets(raw.decode("utf-8-sig")):
        starts=[i for i,line in enumerate(lines) if re.match(r"^pre_test_report:\s*$",line)]
        if closed is None or not starts:
            continue
        if found:
            fail("pre_test_report",offset-1,"Expected one fenced canonical PRE report")
        if not closed:
            fail("pre_test_report",offset-1,"Unclosed PRE report fence")
        found=True
        start=starts[0]
        sections={}
        current=None
        section_lines=[]
        item_index=-1
        item_keys=set()
        last_path="pre_test_report"
        last_number=offset+start
        for index in range(start+1,len(lines)):
            line=lines[index]
            number=offset+index
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line.startswith(" "):
                if re.match(r"^pre_test_report:\s*$",line):
                    fail("pre_test_report",number,"Duplicate PRE report")
                break
            match=re.fullmatch(r"  ([a-z_]+):\s*(.*)",line)
            if match:
                if current and section_lines:
                    try:
                        parse_fields(section_lines,(current,))
                    except ValueError as exc:
                        fail(last_path,last_number,str(exc))
                key,value=match.groups()
                path="pre_test_report."+key
                if key in values or key in sections:
                    fail(path,number,"Duplicate PRE field: "+key)
                if key in ("observations","blockers","artifact_changes"):
                    sections[key]=[]
                    section_lines=[key+": "+value]
                    current=key
                    item_index=-1
                    item_keys=set()
                    try:
                        parse_fields(section_lines,(key,))
                    except ValueError as exc:
                        if str(exc)!="A bare declaration key needs block list entries":
                            fail(path,number,str(exc))
                else:
                    try:
                        values[key]=None if key=="manifest_ref" and value.strip() in ("null","~") else yaml_scalar(value)
                    except (ValueError,CheckError) as exc:
                        fail(path,number,str(exc))
                    current=None
                last_path,last_number=path,number
            elif current:
                body=line.lstrip(" ")
                entry=re.fullmatch(r"-(?:( +)(.*))?",body)
                if entry:
                    item_index+=1
                    item_keys=set()
                    field_text=entry[2] or ""
                else:
                    field_text=body
                path=f"pre_test_report.{current}[{max(item_index,0)}]"
                try:
                    if field_text and not field_text.startswith("#"):
                        key,value=mapping_field(field_text)
                        if not re.fullmatch(r"[a-z_]+",key):
                            raise ValueError("Expected a flat mapping field")
                        path+="."+key
                        if key in item_keys:
                            raise ValueError("Repeated mapping field: "+key)
                        if key in ("requirement_or_case_ids","evidence_refs"):
                            yaml_ids(value)
                        else:
                            yaml_scalar(value)
                        item_keys.add(key)
                    candidate=section_lines+[line[2:]]
                    parsed=parse_fields(candidate,(current,))[current]
                except (ValueError,CheckError) as exc:
                    fail(path,number,str(exc))
                section_lines=candidate
                sections[current]=parsed
                last_path,last_number=path,number
            else:
                fail("pre_test_report",number,"Unsupported PRE report shape")
        if current:
            try:
                sections[current]=parse_fields(section_lines,(current,))[current]
            except ValueError as exc:
                fail(last_path,last_number,str(exc))
        for key in ("observations","blockers"):
            values[key]=sections.get(key,[])
    if not found:
        fail("pre_test_report",1,"Expected one fenced canonical PRE report")
    return values


def verify_pre_report(root,state,plan,raw,result,*,require_success=True):
    report=pre_projection(raw)
    slots=state["artifacts"]
    status=report.get("status")
    if (status not in ("ready","failed","blocked") or (require_success and status!="ready")
            or report.get("cycle_token")!=result["cycle_token"]
            or report.get("pre_test_execution_plan_ref")!=slots.get("pre_test_execution_plan")
            or "manifest_ref" not in report or report["manifest_ref"]!=result["manifest_ref"]
            or report["manifest_ref"]!=slots.get("base_spec_test_manifest")
            or report.get("source_snapshot_ref")!=plan.get("source_snapshot_ref")
            or plan.get("verification_plan_ref")!=slots.get("verification_plan")
            or not plan.get("source_snapshot_ref")):
        reject("PRE report status or current references disagree")
    evidence_bytes(root,plan["source_snapshot_ref"])
    classes=set()
    for row in report["blockers"]:
        classification=yaml_scalar(row.get("classification",""))
        if classification not in FAILURE_CLASSES-{"production_code"}:
            reject("Invalid PRE blocker classification")
        classes.add(classification)
        yaml_scalar(row.get("detail",""))
        if row.get("evidence_ref") and row["evidence_ref"].strip() not in ("null","~"):
            evidence_bytes(root,yaml_scalar(row["evidence_ref"]))
    if status=="ready" and classes:
        reject("PRE ready report contains blockers")
    if status!="ready" and not classes:
        reject("Unsuccessful PRE report requires classified blockers")
    if report["manifest_ref"] is None:
        if status=="ready" or report["observations"]:
            reject("PRE observations or ready result require a manifest")
        return classes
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
    if status=="ready" and not obligations and (entries or not plan.get("zero_obligation_rationale")
                            or manifest.get("zero_obligation_rationale")!=plan["zero_obligation_rationale"]):
        reject("Zero-obligation PRE requires matching rationale")
    expected=Counter(tuple(sorted(string_ids(x.get("requirement_or_case_ids"),"obligation"))) for x in obligations)
    recorded=Counter(tuple(sorted(string_ids(x.get("requirement_or_case_ids"),"manifest"))) for x in entries)
    if (status=="ready" and expected!=recorded) or recorded-expected:
        reject("PRE manifest does not cover valid planned obligations")
    by_id={x["artifact_id"]:x for x in entries}
    if len(by_id)!=len(entries):
        reject("Duplicate PRE artifact ID")
    observed=[]
    for index, row in enumerate(report["observations"]):
        aid=yaml_scalar(row.get("artifact_id",""))
        if aid not in by_id or sorted(yaml_ids(row.get("requirement_or_case_ids","")))!=sorted(by_id[aid]["requirement_or_case_ids"]):
            reject("PRE observation does not match manifest")
        observation=yaml_scalar(row.get("observation",""))
        if observation not in ("expected_red","passed","not_executed","blocked") or (status=="ready" and observation=="blocked"):
            reject("PRE contains invalid or blocked observation")
        if observation=="not_executed":
            reason = row.get("reason", "")
            if not reason or not reason.strip() or not yaml_scalar(reason).strip():
                reject(f"PRE report pre_test_report.observations[{index}].reason: not_executed requires a stated readiness exception reason")
        observed.append(aid)
        if row.get("evidence_refs"):
            for ref in yaml_ids(row["evidence_refs"]):
                evidence_bytes(root,ref)
    if len(observed)!=len(set(observed)) or (status=="ready" and set(observed)!=set(by_id)):
        reject("PRE observations do not cover each manifest entry")
    return classes


def tester_allowed_events(phase,status,classes):
    """Mechanical routing compatibility, never ownership or remediation approval.

    A mutation route requires every classification to support that route.
    Mixed ownership or unresolved classifications require BLOCKED/clarification.
    """
    classes=set(classes)
    if phase=="PRE_IMPLEMENT_TESTING":
        success="ready"
        success_event="baseline_ready"
        blocked="pre_testing_blocked"
        routes={"test_artifact_failure":{"test_artifact"},
                "spec_or_scope_change_required":{"verification_plan_gap"},
                blocked:{"environment_or_tooling","unknown"}}
    elif phase=="TESTING":
        success="passed"
        success_event="tests_passed"
        blocked="testing_blocked"
        routes={"production_failure":{"production_code"},
                "test_artifact_failure":{"test_artifact"},
                blocked:{"environment_or_tooling","verification_plan_gap","unknown"}}
    else:
        reject("Expected current tester phase")
    if status==success:
        return {success_event} if not classes else set()
    if status not in ("failed","blocked") or not classes or not classes<=set().union(*routes.values()):
        return set()
    compatible={event for event,allowed in routes.items() if classes<=allowed}
    return compatible or {blocked}


def tester_report_evidence_paths(report,*,pre):
    """Raw evidence paths a tester report must resolve through dependency_pointer.

    Single source for the delivery validator and the correction policy, so
    "evidence the validator always requires" cannot diverge. `report` has the
    validator's own projection form (PRE: pre_projection rows, final: JSON).
    """
    paths=set()
    if pre:
        for row in report["observations"]:
            if row.get("evidence_refs"):
                paths.update(yaml_ids(row["evidence_refs"]))
        for row in report["blockers"]:
            if row.get("evidence_ref") and row["evidence_ref"].strip() not in ("null","~"):
                paths.add(yaml_scalar(row["evidence_ref"]))
    else:
        for row in report["case_results"]:
            paths.update(row.get("evidence_refs",[]))
            if row.get("origin_evidence_ref"):
                paths.add(row["origin_evidence_ref"])
        for row in report.get("failures",[]):
            if row.get("stack_trace_ref"):
                paths.add(row["stack_trace_ref"])
            for key in ("file_refs","artifact_refs"):
                paths.update(row.get(key,[]))
    return paths


def validate_tester_delivery(root,state,raw,*,result=None,event=None):
    """Validate the exact report bytes, independent of return transport or native success."""
    from knowledge_core import pointer
    phase=state["current_state"]
    block=state["execution"]["dispatch_return"]
    token=block.get("cycle_token")
    plan_ref=tester_plan(root,state)
    plan=pointer(root,state["workflow_id"],plan_ref)
    if phase=="PRE_IMPLEMENT_TESTING":
        report=pre_projection(raw)
        projection={"cycle_token":token,"manifest_ref":state["artifacts"].get("base_spec_test_manifest")}
        classes=verify_pre_report(root,state,plan,raw,projection,require_success=False)

    else:
        report=strict_json(raw,"test-report.json","candidate_stage_evidence_invalid")
        if not isinstance(report,dict):
            reject("Final report must be an object")
        classes=verify_final_report(root,state,plan,report,require_success=False)

    if not isinstance(token,str) or not token or report.get("cycle_token")!=token:
        reject("Tester report differs from current cycle token")
    if result is not None:
        keys=("status","cycle_token","manifest_ref") if phase=="PRE_IMPLEMENT_TESTING" else ("status","cycle_token")
        if any(report.get(key)!=result.get(key) for key in keys):
            reject("Tester report content differs from actual return")
    if event is not None and event not in tester_allowed_events(phase,report["status"],classes):
        reject("Tester report outcome or classification differs from proposed event")
    # Capture exact dependency pointers. Existing plan/input pins are checked
    # by tester_plan; output dependencies are rechecked before the seal CAS.
    refs={"plan":plan_ref,**tester_inputs(root,state)}
    if phase=="PRE_IMPLEMENT_TESTING" and report["manifest_ref"] is not None:
        refs["manifest"]=artifact_pointer(root,state,"base_spec_test_manifest")
    paths=tester_report_evidence_paths(report,pre=phase=="PRE_IMPLEMENT_TESTING")
    refs["report_evidence"]=[dependency_pointer(root,ref) for ref in sorted(paths)]
    # Closes pin the exact output dependencies as well as the report. An
    # absent pin on an already sealed legacy cycle retains its original semantics.
    if "delivery_dependencies" in block:
        if (block.get("last_verdict")!="delivered"
                or not isinstance(block.get("delivered_report"),dict)
                or block["delivered_report"].get("sha256")!=digest_bytes(raw)
                or block["delivery_dependencies"]!=refs):
            reject("Tester evidence differs: delivery dependencies changed after seal; retain exact report and claim")
    return refs


def host_review_digest(workflow,ref):
    """Digest named by a host-retained review input (`put_evidence` hint `review-report`), else None."""
    match=isinstance(ref,str) and re.fullmatch(re.escape(f".agents/orchestration/runtime/{workflow}-evidence/")
                                               +r"core-input-review-report-([0-9a-f]{64})\.json",ref)
    return match[1] if match else None


def verify_host_review_input(raw,workflow,ref):
    """The exact canonical JSON object the host named by its digest."""
    from knowledge_bootstrap import canonical_bytes
    value=strict_json(raw,"review report","candidate_stage_evidence_invalid")
    if (not isinstance(value,dict) or canonical_bytes(value)!=raw
            or digest_bytes(raw)!=host_review_digest(workflow,ref)):
        reject("Host review input must be the canonical object its name digests")


def verify_review_report(raw,result,workflow,report):
    """Hold the bytes `raw` of the review pointer `report` to the actual structured return."""
    ref=report["ref"]
    if host_review_digest(workflow,ref):
        from knowledge_bootstrap import canonical_bytes
        verify_host_review_input(raw,workflow,ref)
        # Bytes, not parsed values: 1, 1.0 and true compare equal once parsed.
        if report["sha256"]!=digest_bytes(raw) or raw!=canonical_bytes(result):
            reject("Persisted review report differs from actual structured return")
        return
    # The slot may have been set before the arm, where no output check runs.
    if ref.split("-evidence/",1)[-1].casefold().startswith("core-"):
        reject("Review report must be canonical workflow artifact evidence")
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
            signature=checked("signature",yaml_scalar,row["signature"] if "signature" in row else row.get("approved_shape",""))
            if "signature" in row and "approved_shape" in row:
                shape=checked("approved_shape",yaml_scalar,row["approved_shape"])
                if signature is not None and shape is not None and signature!=shape:
                    errors.append(f"preparation_targets[{index}].signature: conflicts with approved_shape")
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
    return parse_preparation_declaration(raw,state["approval"].get("approved_scope",[]))


def verify_preparation_accounting(root,targets,manifest,ids,*,profiled=False):
    """Only explicitly approved reconciliation targets may omit a live surface."""
    missing=set(targets)-set(ids)
    if not missing:
        return
    reconciliation=manifest.get("reconciliation_report_ref")
    if (not isinstance(reconciliation,dict) or not reconciliation.get("path")
            or not reconciliation.get("fragment")):
        reject("Preparation targets not fully accounted for: missing surface_id(s) "+", ".join(sorted(missing)))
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


def preparation_inputs(root,state):
    """Read exact live manifest and compile evidence, scoped to approved plan."""
    from knowledge_core import pointer, context
    _,intent,workflow=context(root,state)
    manifest_ref=artifact_pointer(root,state,"codebase_preparation_manifest")
    if preparation_artifact_pointer(root,state,manifest_ref["ref"])!=manifest_ref:
        reject("Preparation manifest changed while capturing its exact pointer")
    manifest=pointer(root,workflow,manifest_ref)
    plan_identity={"path":intent["plan_ref"],"sha256":intent["plan_digest"]}
    if (not isinstance(manifest,dict) or manifest.get("workflow_id")!=workflow
            or manifest.get("implementation_plan_ref")!=plan_identity):
        reject("Preparation manifest differs from approved plan identity: expected "+repr(plan_identity))
    compile_ref=manifest.get("compile_validation_ref")
    if not isinstance(compile_ref,dict) or compile_ref.get("plan_snapshot_ref")!=plan_identity:
        reject("Compile evidence differs from approved preparation plan: expected "+repr(plan_identity))
    compile_pointer=preparation_artifact_pointer(root,state,compile_ref.get("path"))
    actual=pointer(root,workflow,compile_pointer)
    verify_preparation_compile_value(compile_pointer,actual)
    return manifest_ref,manifest,compile_pointer,actual


def verify_preparation_compile_value(compile_pointer,actual):
    if (not isinstance(actual,dict) or actual.get("mode")!="executed"
            or actual.get("result")!="passed" or not isinstance(actual.get("commands"),list)
            or not actual["commands"] or any(not isinstance(command,str) or not command.strip() for command in actual["commands"])):
        reject("Preparation compile evidence requires executed passed compile with nonempty commands: "+compile_pointer["ref"])


def has_preparation_compile_reference(payload):
    return (isinstance(payload,dict) and isinstance(payload.get("result"),dict)
            and "compile_validation_ref" in payload["result"])


def project_preparation_compile(payload, compile_pointer, actual):
    """Resolve the explicitly reported compile fact reference, never invent facts.

    Pure projection shared with the versioned historical journal reader. Caller
    must first verify the exact manifest/receipt and the pinned compile bytes.
    """
    if (payload.get("variant")!="implementer.prepare" or payload.get("proposed_event")!="codebase_prepared"
            or not has_preparation_compile_reference(payload)):
        reject("Compile reference transport is only supported for successful preparation")
    result=payload["result"]
    if "compile_validation" in result:
        reject("Preparation return must supply either compile_validation_ref or inline compile_validation, not both")
    if result["compile_validation_ref"]!=compile_pointer:
        reject("Preparation compile_validation_ref differs from canonical manifest evidence: expected "+repr(compile_pointer))
    verify_preparation_compile_value(compile_pointer,actual)
    return {**payload,"result":{**{k:v for k,v in result.items() if k!="compile_validation_ref"},
                                "compile_validation":actual}}


def live_preparation_compile(root,state,payload):
    if not has_preparation_compile_reference(payload):
        return payload
    if state["current_state"]!="PREPARE_CODEBASE" or payload.get("variant")!="implementer.prepare":
        reject("Compile reference transport requires current preparation boundary")
    manifest_ref,_,compile_pointer,actual=preparation_inputs(root,state)
    if payload["result"].get("codebase_preparation_manifest_ref")!=manifest_ref["ref"]:
        reject("Preparation return differs from canonical manifest slot: expected "+manifest_ref["ref"])
    return project_preparation_compile(payload,compile_pointer,actual)


def verify_preparation(root,state,payload):
    targets=preparation_targets(root,state)
    if not targets:
        reject("Prepared result requires approved preparation targets")
    manifest_ref,manifest,compile_pointer,actual=preparation_inputs(root,state)
    entries=manifest.get("entries")
    gaps=manifest.get("gaps")
    if not isinstance(entries,list) or not isinstance(gaps,list) or any(not isinstance(x,dict) for x in entries+gaps):
        reject("Preparation manifest requires entries and gaps")
    ids=[]
    positions={}
    for section,rows in (("entries",entries),("gaps",gaps)):
        for index,row in enumerate(rows):
            sid=row.get("surface_id")
            location=f"{section}[{index}].surface_id"
            if not isinstance(sid,str) or not sid.strip():
                reject("Preparation manifest "+location+": expected nonempty approved surface_id")
            if sid in positions:
                reject(f"Preparation manifest duplicate surface_id {sid!r}: {positions[sid]} and {location}; exactly one entry or gap required")
            positions[sid]=location
            ids.append(sid)
    unknown=set(ids)-set(targets)
    if unknown:
        reject("Preparation manifest contains unapproved target: "+", ".join(sorted(unknown)))
    for row in entries:
        sid=row["surface_id"]
        target=targets[sid]
        expected_path=yaml_scalar(target["path"])
        if row.get("path")!=expected_path or not isinstance(row.get("signature"),str) or not row["signature"].strip():
            reject(f"Prepared surface differs from approved target {sid!r}: expected path {expected_path!r} and nonempty signature")
        expected_signature=target.get("signature") or target.get("approved_shape")
        if expected_signature is not None and row["signature"]!=yaml_scalar(expected_signature):
            reject(f"Prepared signature differs from approved target {sid!r}: expected {yaml_scalar(expected_signature)!r}, observed {row['signature']!r}")
        evidence_bytes(root,row["path"])
    for row in gaps:
        if not isinstance(row.get("reason"),str) or not row["reason"].strip():
            reject("Preparation gap lacks reason: "+row["surface_id"])
        if "blocking" in row and row["blocking"] is not False:
            reject("Prepared success cannot carry a blocking or invalid gap: "+row["surface_id"])
    verify_preparation_accounting(root,targets,manifest,ids)
    declared=payload["result"]["compile_validation"]
    if actual!=declared:
        fields=sorted(set(actual)|set(declared)) if isinstance(declared,dict) else []
        differing=[key for key in fields if key not in actual or key not in declared or actual[key]!=declared[key]]
        reject("Preparation compile evidence differs from actual passed return: "+compile_pointer["ref"]+
               ("; differing fields "+", ".join(differing) if differing else ""))
    refs={"manifest":manifest_ref,"compile":compile_pointer}
    if manifest.get("reconciliation_report_ref"):
        reconciliation=manifest["reconciliation_report_ref"]
        if not isinstance(reconciliation,dict):
            reject("Preparation reconciliation_report_ref requires a canonical reference object")
        refs["reconciliation"]=preparation_artifact_pointer(root,state,reconciliation.get("path"))
    # Use the exact validated pointers, not a second unbound capture.
    return refs


def preparation_artifact_pointer(root,state,ref):
    """Preparation outputs are evidence, never delivery or core-control paths."""
    workflow=state["workflow_id"]
    prefix=f".agents/orchestration/runtime/{workflow}-evidence/"
    if (not isinstance(ref,str) or not ref.startswith(prefix)
            or ref[len(prefix):].split("/")[0].casefold().startswith("core-")):
        reject("Preparation output must be canonical workflow artifact evidence")
    ignored_runtime_ref(root,workflow,ref)
    return dependency_pointer(root,ref)


def dependency_pointer(root,ref):
    if not isinstance(ref,str) or not ref.strip():
        error=CheckError("candidate_stage_evidence_invalid","Missing critical stage evidence reference")
        error.diagnostic_details={"field":"stage evidence reference","expected":"nonempty canonical evidence reference","observed":ref}
        raise error
    try:
        return {"ref":ref,"sha256":digest_bytes(evidence_bytes(root,ref))}
    except CheckError as error:
        error.diagnostic_details={"field":ref,"expected":"readable exact permitted evidence bytes",
                                  "observed":str(error)}
        raise


def tester_inputs(root,state,phase=None):
    phase=phase or state["current_state"]
    slot="pre_test_execution_plan" if phase=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
    from knowledge_core import pointer
    plan=pointer(root,state["workflow_id"],artifact_pointer(root,state,slot))
    key="source_snapshot_ref" if phase=="PRE_IMPLEMENT_TESTING" else "source_change_ref"
    verification=dependency_pointer(root,state["artifacts"]["verification_plan"])
    k=state.get("execution",{}).get("project_knowledge",{})
    if k.get("plan_check"):
        checked=pointer(root,state["workflow_id"],k["plan_check"])
        if checked.get("planning_trace"):
            from knowledge_plan_trace import verify_retained,verify_tester_selection
            graph=verify_retained(root,checked,state=state)
            if verification!=checked["planning_trace"]["sources"]["verification_plan"]["original"]:
                reject("Tester verification input differs from approved planning trace")
            verify_tester_selection(graph,phase,plan,verification["ref"])
    return {"verification_plan":verification,key:dependency_pointer(root,plan.get(key))}


def dependent_evidence(root,state,payload,phase=None):
    phase=phase or state["current_state"]
    slots=state["artifacts"]
    from knowledge_core import pointer
    if phase=="PREPARE_CODEBASE":
        manifest=artifact_pointer(root,state,"codebase_preparation_manifest")
        data=pointer(root,state["workflow_id"],manifest)
        refs={"manifest":preparation_artifact_pointer(root,state,manifest["ref"]),
              "compile":preparation_artifact_pointer(root,state,data["compile_validation_ref"]["path"])}
        if data.get("reconciliation_report_ref"):
            refs["reconciliation"]=preparation_artifact_pointer(root,state,data["reconciliation_report_ref"]["path"])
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


# --- Gate shortfall projection ------------------------------------------------
# Raw results stay raw. A shortfall is deferrable only when it is a concrete,
# nonblocking, actually observed gap; nothing here manufactures a passing result.
BLOCKING_TEST_CLASSES={"production_code","unknown"}
BLOCKING_LEVELS={"Critical","High"}


def _shortfall(items,obligation_id,category,blocking):
    prior=items.get(obligation_id)
    if prior is not None:
        blocking=blocking or prior["blocking"]
    items[obligation_id]={"category":category,"allowed":() if blocking else (category,),"blocking":blocking}


def shortfalls(root,workflow,boundary,resolution,payload,*,historical=False):
    """Individual shortfalls of one closed gate result, from retained evidence only.

    Unprovable or unsafe facts become blocking items; a missing receipt alone
    proves nothing. `actual_execution` is a real final run or completed review.
    """
    from knowledge_core import pointer
    items={}
    actual=False
    gate=boundary["state"]
    raw_event=payload.get("proposed_event")
    if gate=="TESTING":
        receipt=pointer(root,workflow,resolution["receipt"],historical=historical) if resolution.get("receipt") else {}
        if receipt.get("tester_delivery") is None or receipt.get("tester_plan") is None:
            _shortfall(items,"missing_test_report","unmet_test",True)
        else:
            report=pointer(root,workflow,receipt["tester_delivery"],historical=historical)
            plan=pointer(root,workflow,receipt["tester_plan"],historical=historical)
            selected=[case for values in (plan.get("selected_cases") or {}).values()
                      if isinstance(values,list) for case in values]
            rows={row.get("case_id"):row for row in report.get("case_results",[]) if isinstance(row,dict)}
            failures=[row for row in report.get("failures",[]) if isinstance(row,dict)]
            classes={row["case_id"]:row.get("classification") for row in failures if row.get("case_id")}
            actual=any(row.get("evidence_mode")=="executed" and row.get("result") in ("passed","failed")
                       for row in rows.values())
            for case in selected:
                row=rows.get(case)
                if row is not None and row.get("result")=="passed":
                    continue
                observed=row is not None and row.get("result") in ("failed","blocked")
                klass=classes.get(case)
                blocking=klass in BLOCKING_TEST_CLASSES or (observed and klass is None)
                _shortfall(items,case,"environment_check" if klass=="environment_or_tooling" else "unmet_test",blocking)
            for index,row in enumerate(failures):
                if not row.get("case_id"):
                    _shortfall(items,f"report_failure_{index}","unmet_test",True)
    elif gate=="CODE_REVIEW":
        result=payload.get("result") if isinstance(payload.get("result"),dict) else {}
        summary=result.get("review_summary") if isinstance(result.get("review_summary"),dict) else {}
        actual=resolution.get("completed_review_cycle") is not None and raw_event in ("review_accepted","findings_found")
        if summary.get("assessment")=="block":
            _shortfall(items,"review_blocked","review_finding",True)
        for field,category in (("review_findings","review_finding"),("documentation_comment_findings","documentation")):
            for finding in result.get(field) or []:
                if not isinstance(finding,dict) or not isinstance(finding.get("id"),str) or not finding["id"].strip():
                    _shortfall(items,f"malformed_{field}","review_finding",True)
                    continue
                blocking=finding.get("level") in BLOCKING_LEVELS or finding.get("blocking") is True
                _shortfall(items,finding["id"],category,blocking)
                if category=="documentation" and not blocking:
                    items[finding["id"]]["allowed"]=("documentation","comment")
    else:
        _shortfall(items,"gate_never_deferrable","unmet_test",True)
    if not items:
        # A non-success raw result with no recognizable shortfall is unexplained.
        _shortfall(items,"unexplained_result","unmet_test",True)
    return {"items":items,"actual_execution":actual,"raw_event":raw_event}
