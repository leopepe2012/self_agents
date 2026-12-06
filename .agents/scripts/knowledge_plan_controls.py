"""H6 staged planning controls and approved revision lineage.

The existing CAS publisher pins a pre-write declaration. The cooperating
native hook correlates planner admission/start/terminal; registration and
binding retain exact evidence. This is not an OS sandbox or user approval.
The B4 profile remains staged; versioned readers retain original evidence.
"""
from __future__ import annotations

import re
from check_knowledge_targets import (
    CheckError, CONTROL_SLOTS, DOMAIN, POLICY_PATH, RUNTIME_PREFIX,
    canonical_digest, baseline_entry, capture_v2_baseline, changed_paths_v2,
    evidence_bytes, git, git_paths, ignored_runtime_ref, optional_regular_path,
    relative_posix, strict_json, strict_v6_git_boundary, tracked_exact,
    tracked_index_entry, valid_workflow_id, digest_bytes,
)

DECLARATION = "knowledge-plan-controls-declaration/v1"
CONTENT_DECLARATION = "knowledge-plan-controls-declaration/v2"
REGISTRATION = "knowledge-plan-controls-registration/v1"
SNAPSHOT = "knowledge-plan-controls-snapshot/v1"
PLANNER_SLOTS = (*CONTROL_SLOTS, "verification_plan")
PLANNING_STATES = frozenset(("PLANNING","QUICK_PLANNING","QUICK_FIX_PLANNING","FIX_PLANNING"))
PROTECTED_ROOTS = frozenset((".git",".github",".omp",".claude",".codex"))


def reject(message, path=None):
    raise CheckError("plan_controls_invalid",message,path)


def validate_path_name(path):
    """Check persisted path eligibility without consulting today's Git tree."""
    if (not isinstance(path,str) or not relative_posix(path)
            or not path.endswith(".md") or re.search(r"[?*\[\]]",path)):
        reject("Expected exact canonical planning Markdown path",path)
    key=path.casefold()
    if (key.split("/")[0] in PROTECTED_ROOTS or key.startswith(DOMAIN.casefold())
            or key.rsplit("/",1)[-1] in ("agents.md","claude.md","gemini.md","watchdog.md")
            or key==POLICY_PATH.casefold() or key.startswith(RUNTIME_PREFIX)
            or (key.startswith(".agents/") and not key.startswith(".agents/plans/"))):
        reject("Protected harness or policy path cannot be a plan control",path)
    return path


def path_identity(root,path):
    validate_path_name(path)
    key=path.casefold()
    # Git exact spelling and on-disk spelling are independent checks. Refuse
    # case aliases on Windows too, including an alias of a deleted tracked path.
    current=root
    for part in path.split("/"):
        if current.is_dir():
            aliases=[entry.name for entry in current.iterdir() if entry.name.casefold()==part.casefold()]
            if aliases and aliases!=[part]:
                reject("Case-alias planning path",path)
        current=current/part
    for entry in git_paths(git(root,"ls-files","-z").stdout):
        if entry.casefold()==key and entry!=path:
            reject("Case-alias tracked planning path",path)
    optional_regular_path(root,path)
    return path


def identity(root,path):
    path_identity(root,path)
    entry=baseline_entry(root,path)
    index=tracked_index_entry(root,path) if tracked_exact(root,path) else None
    return {"entry":entry,"index_entry":index}

def index_digest(root,controls=()):
    """Index changes are excluded only for exact predeclared controls."""
    excluded=set(controls)
    entries=git(root,"ls-files","--stage","-z").stdout.split(b"\0")
    return digest_bytes(b"\0".join(entry for entry in entries if entry and
                        entry.partition(b"\t")[2].decode("utf-8","surrogateescape") not in excluded)+b"\0")


def declaration_index_digest(root,decl):
    return (index_digest(root,decl["control_paths"]) if decl["contract"]==CONTENT_DECLARATION
            else digest_bytes(git(root,"ls-files","--stage","-z").stdout))


def same_frontier(root,decl):
    """V1 windows retain full-index provenance; V2 checks control content."""
    from check_knowledge_targets import baseline_matches
    from knowledge_core import pointer
    content=decl["contract"]==CONTENT_DECLARATION
    pins={p:{"kind":"worktree_plan","entry":v["entry"],"index_entry":None}
          for p,v in decl["before"].items() if content and p in decl["control_paths"] and v["entry"] is not None}
    baseline=pointer(root,decl["workflow_id"],decl["baseline"])
    return (baseline_matches(root,baseline,pins) and
            declaration_index_digest(root,decl)==decl.get("index_digest") and
            all(identity(root,p)["entry"]==v["entry"] if content and p in decl["control_paths"]
                else identity(root,p)==v for p,v in decl["before"].items()))



def planner_slots(root,artifacts,paths):
    if not isinstance(artifacts,dict) or not isinstance(paths,(list,tuple,set)):
        reject("Expected authoritative planning slots and proposed paths")
    slots={slot:path_identity(root,artifacts[slot]) for slot in PLANNER_SLOTS if slot in artifacts}
    if "implementation_plan" not in slots or len({p.casefold() for p in slots.values()})!=len(slots):
        reject("Missing implementation plan or duplicate planning slots")
    forbidden={p.casefold() for p in paths if isinstance(p,str)}
    forbidden.update(p.casefold() for slot,p in artifacts.items()
                     if slot not in PLANNER_SLOTS and isinstance(p,str)
                     and not (slot in ("quick_execution_brief","quick_fix_brief","fix_plan","remediation_plan")
                              and p==slots["implementation_plan"]))
    if any(p.casefold() in forbidden for slot,p in slots.items() if slot!="verification_plan"):
        reject("Planning slot overlaps delivery or nonplanning artifact")
    return slots


def declare(root,state,paths,controls,baseline,*,previous=None):
    """Read-only pre-write declaration from actual planner state.

    Pre-existing control bytes prove declaration-time possession, not authorship.
    Already bound controls may be edited only from their verified identity.
    The caller must publish this declaration before admitting the planner;
    retaining a retrospective declaration is not supported.
    """
    workflow=state["workflow_id"]
    valid_workflow_id(workflow)
    if state.get("current_state") not in PLANNING_STATES or state.get("active_agent")!="planner":
        reject("Declaration requires actual planner stage and role")
    from knowledge_core import pointer
    if pointer(root,workflow,baseline)!=capture_v2_baseline(root):
        reject("Declaration baseline must match pre-write workspace")
    slots=planner_slots(root,state["artifacts"],paths)
    eligible={slots[s] for s in CONTROL_SLOTS if s in slots}
    if (not isinstance(controls,list) or not controls or
            slots["implementation_plan"] not in controls or
            any(not isinstance(p,str) for p in controls) or
            len({p.casefold() for p in controls})!=len(controls)
            or not set(controls).issubset(eligible)):
        reject("Controls must be distinct exact eligible planning slots")
    strict_v6_git_boundary(root,declared_controls=controls)
    old=previous or {}
    before={p:identity(root,p) for p in slots.values()}
    for path in controls:
        item=before[path]
        if path in old:
            verify_control(root,path,old[path])
        elif item["index_entry"] is not None and item["entry"] is None:
            reject("Tracked planning artifact is missing",path)
    return {"contract":CONTENT_DECLARATION,"workflow_id":workflow,
            "owner":"planner","state":state["current_state"],
            "entry_sequence":len(state.get("history",[])),
            "history_digest":canonical_digest(state.get("history",[])),
            "slots":slots,"control_paths":sorted(controls),
            "baseline":baseline,"before":before,
            "index_digest":index_digest(root,controls)}


def register(root,state,decl,paths):
    """Check current bytes against a previously verified declaration.

    This function cannot authenticate the time of declaration or child
    completion. Its caller must supply the authoritative retained declaration
    and correlated planner return. No scope exemption is published here.
    """
    workflow=state["workflow_id"]
    if (decl.get("contract") not in (DECLARATION,CONTENT_DECLARATION) or decl.get("workflow_id")!=workflow
            or decl.get("owner")!="planner" or decl.get("state") not in PLANNING_STATES
            or type(decl.get("entry_sequence")) is not int
            or not 0<=decl["entry_sequence"]<=len(state.get("history",[]))
            or decl.get("history_digest")!=canonical_digest(state.get("history",[])[:decl["entry_sequence"]])):
        reject("Declaration does not match retained planning history")
    slots=planner_slots(root,state["artifacts"],paths)
    if slots!=decl["slots"] or set(decl["before"])!=set(slots.values()):
        reject("Planning slots changed after predeclaration")
    controls=decl["control_paths"]
    if (not isinstance(controls,list) or not controls or controls!=sorted(set(controls))
            or not set(controls).issubset({slots[s] for s in CONTROL_SLOTS if s in slots})):
        reject("Invalid exact declared control membership")
    strict_v6_git_boundary(root,declared_controls=controls if decl["contract"]==CONTENT_DECLARATION else ())
    from knowledge_core import pointer
    baseline=pointer(root,workflow,decl["baseline"])
    if capture_v2_baseline(root)["head"]!=baseline["head"]:
        reject("HEAD changed during planner mutation window")
    if decl.get("index_digest")!=declaration_index_digest(root,decl):
        reject("Planner window changed Git index/tracking identity")
    if changed_paths_v2(root,decl["baseline"]["ref"])-set(slots.values()):
        reject("Planner delta contains a nonplanning path; reconcile before registration")
    result={}
    for path in slots.values():
        current=identity(root,path)
        before=decl["before"][path]
        if decl["contract"]==DECLARATION and current["index_entry"]!=before["index_entry"]:
            reject("Planning index/tracking identity changed",path)
        if current["entry"] is None:
            reject("Declared planning artifact was deleted or not materialized",path)
        if path in controls:
            result[path]=({"kind":"worktree_plan","owner":"planner","entry":current["entry"],"index_entry":None}
                          if decl["contract"]==CONTENT_DECLARATION else
                          {"kind":"tracked_plan" if current["index_entry"] is not None else "untracked_plan",
                           "owner":"planner",**current})
    return {"contract":REGISTRATION,"workflow_id":workflow,
            "declaration_digest":canonical_digest(decl),"controls":result}


def validate_control(control):
    if not isinstance(control,dict) or set(control)!={"kind","owner","entry","index_entry"}:
        reject("Invalid H6 control shape")
    entry=control["entry"]
    index=control["index_entry"]
    if (control["owner"]!="planner" or not isinstance(entry,dict)
            or set(entry)!={"sha256","mode"} or not isinstance(entry["sha256"],str)
            or not re.fullmatch(r"[0-9a-f]{64}",entry["sha256"])
            or type(entry["mode"]) is not int or not 0<=entry["mode"]<=0o7777
            or control["kind"] not in ("tracked_plan","untracked_plan","worktree_plan")
            or (control["kind"] in ("untracked_plan","worktree_plan") and index is not None)
            or (control["kind"]=="tracked_plan" and (not isinstance(index,str)
                or not re.fullmatch(r"100(?:644|755) (?:[0-9a-f]{40}|[0-9a-f]{64}) 0",index)))):
        reject("Invalid H6 content, owner or index identity")


def verify_control(root,path,control):
    validate_control(control)
    path_identity(root,path)
    if (baseline_entry(root,path)!=control["entry"]
            or git(root,"check-ignore","-q","--",path,allowed=(0,1)).returncode==0):
        reject("Plan control content or mode changed",path)


def content_only(before,after):
    """Mechanical part of S03, never a semantic/approval decision."""
    validate_control(before)
    validate_control(after)
    return (before["owner"]==after["owner"]
            and before["entry"]["mode"]==after["entry"]["mode"])


def snapshot(root,workflow,registration,*,approval_ref,intent,previous=None):
    """Persist exact bound plan bytes using existing no-clobber store.

    Call under the binding CAS before committing the state that references
    this receipt. Orphan immutable blobs are harmless; never delete them to
    fabricate a successful bind.
    """
    from knowledge_artifact_history import retain_bytes
    from knowledge_core import pointer
    if (registration.get("contract")!=REGISTRATION or registration.get("workflow_id")!=workflow
            or not isinstance(approval_ref,str) or not approval_ref.strip() or approval_ref=="candidate-only"):
        reject("Snapshot requires exact registered controls and recorded approval")
    intent_value=pointer(root,workflow,intent)
    if intent_value.get("approval_ref")!=approval_ref:
        reject("Snapshot approval differs from bound intent")
    controls=registration["controls"]
    if not set(controls).issubset(intent_value["control_paths"]):
        reject("Snapshot controls differ from checked intent")
    pairs={}
    for path,control in sorted(controls.items()):
        verify_control(root,path,control)
        raw=evidence_bytes(root,path,control["entry"]["sha256"])
        pairs[path]={"control":control,"snapshot":retain_bytes(root,workflow,raw)}
    return {"contract":SNAPSHOT,"workflow_id":workflow,"intent":intent,
            "approval_ref":approval_ref,"registration_digest":canonical_digest(registration),
            "previous":previous,"artifacts":pairs}


def verify_snapshot(root,workflow,value,*,historical=False):
    """Verify retained bytes without following a mutable planning path."""
    from knowledge_core import pointer
    if (not isinstance(value,dict) or value.get("contract")!=SNAPSHOT
            or value.get("workflow_id")!=workflow or not isinstance(value.get("artifacts"),dict)):
        reject("Invalid plan snapshot receipt")
    intent=pointer(root,workflow,value["intent"],historical=historical)
    if intent.get("approval_ref")!=value["approval_ref"] or not set(value["artifacts"]).issubset(intent["control_paths"]):
        reject("Snapshot differs from bound approval or control membership")
    for path,pair in value["artifacts"].items():
        if not isinstance(path,str) or not relative_posix(path):
            reject("Invalid historical plan path",path)
        control=pair["control"]
        validate_control(control)
        digest=control["entry"]["sha256"]
        expected={"ref":f"{RUNTIME_PREFIX}{workflow}-evidence/core-artifact-{digest}.bin","sha256":digest}
        if pair["snapshot"]!=expected:
            reject("Plan snapshot differs from exact registered content",path)
        pointer(root,workflow,expected,json=False,historical=historical)
    return value


# B4 staged native planner publication. A missing terminal is uncertain,
# never a successful completion or a reason to silently clear the window.
NATIVE_ADMISSION="knowledge-plan-control-admission/v1"
NATIVE_START="knowledge-plan-control-start/v1"
NATIVE_TERMINAL="knowledge-plan-control-terminal/v1"
WINDOW="knowledge-plan-control-window/v1"
SUPPLIED_WINDOW="knowledge-plan-control-supplied/v1"
SUPPLIED_STATES=PLANNING_STATES|{"CODEBASE_EXPLORATION","COMPLEXITY_ASSESSMENT","DESIGN_REVIEW"}


def native_ref(workflow,window,phase):
    if phase not in ("admitted","started","terminal"):
        reject("Invalid native planning lifecycle phase")
    return f"{RUNTIME_PREFIX}{workflow}-evidence/core-plan-lifecycle-{window['sha256']}-{phase}.json"


def native_chain(root,workflow,window,decl,*,historical=False):
    from knowledge_core import pointer
    from knowledge_lifecycle import read_record
    refs={}
    values={}
    for phase in ("admitted","started","terminal"):
        refs[phase],values[phase]=read_record(root,workflow,native_ref(workflow,window,phase),historical=historical)
        if refs[phase] is None or not isinstance(values[phase],dict):
            reject("Incomplete native planner lifecycle: "+phase)
    admission,start,terminal=(values[k] for k in ("admitted","started","terminal"))
    if (admission!={"contract":NATIVE_ADMISSION,"workflow_id":workflow,"window":window,
                    "dispatch_id":decl["dispatch_id"],"owner":decl["native_owner"],
                    "state":decl["declaration"]["state"],"role":"planner",
                    "tool_call_id":admission.get("tool_call_id"),"index":0}
            or not isinstance(admission["tool_call_id"],str) or not admission["tool_call_id"].strip()
            or start!={"contract":NATIVE_START,"admission":refs["admitted"],
                       "child_id":start.get("child_id"),"session_sha256":start.get("session_sha256")}
            or not isinstance(start["child_id"],str) or not start["child_id"].strip()
            or not isinstance(start["session_sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",start["session_sha256"])
            or terminal!={"contract":NATIVE_TERMINAL,"admission":refs["admitted"],"started":refs["started"],
                          "child_id":start["child_id"],"session_sha256":start["session_sha256"],"status":"completed"}):
        reject("Native planner completion differs from declared invocation")
    for ref in refs.values():
        pointer(root,workflow,ref,historical=historical)
    return refs


def require_window_context(root,state):
    from workflow_definition import b4_profile,require_profile_writer
    from check_knowledge_targets import canonical_digest
    from knowledge_lifecycle import current_binding
    k=state["execution"]["project_knowledge"]
    if not b4_profile(k):
        reject("H6 publication requires explicit B4 profile")
    require_profile_writer(k)
    if any(k.get(key) for key in ("outstanding_boundary","expected_review","dispatch_claim","partial_recovery")):
        reject("Reconcile active core allocation before planning")
    binding=current_binding(root,state["workflow_id"])
    owner=binding["session_sha256"] if binding else canonical_digest({"workflow_id":state["workflow_id"],"policy":k["policy"]})
    return k,owner


def publish_declaration(root,state,request):
    """Run only inside existing per-record state CAS."""
    from copy import deepcopy
    from knowledge_core import pointer
    from knowledge_provenance import store
    k,owner=require_window_context(root,state)
    workflow=state["workflow_id"]
    if k.get("plan_control_window"):
        reject("Outstanding planner window requires exact completion or reviewed recovery")
    did=request["dispatch_id"]
    if not isinstance(did,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",did):
        reject("Invalid planner dispatch identity")
    previous=None
    history=registration_history(root,state)
    if k.get("intent"):
        # Verify the old bound bytes before the planner may mutate them.
        from check_knowledge_targets import scope_matches_intent
        prior_intent=pointer(root,workflow,k["intent"])
        checked=scope_matches_intent(root,prior_intent,current=True)
        verify_current_bound(root,state,prior_intent,checked)
    recovered=recovery_history(root,state)
    if did in recovered:
        reject("Recovered planner dispatch identity cannot be reused")
    for recorded in history.values():
        prior=pointer(root,workflow,recorded["window"])
        if prior["dispatch_id"]==did:
            reject("Planner dispatch identity was already allocated")
    if k.get("plan_control_registration"):
        previous=history[k["plan_control_registration"]["sha256"]]["registration"]["controls"]
    paths=request["planned_paths"]
    if not isinstance(paths,list) or not paths or any(not isinstance(x,str) for x in paths):
        reject("Expected exact proposed delivery paths")
    from check_knowledge_targets import strict_scope_paths
    paths=sorted(strict_scope_paths(root,paths))
    declaration=declare(root,state,paths,request["control_paths"],request["baseline"],previous=previous)
    value={"contract":WINDOW,"workflow_id":workflow,"dispatch_id":did,"native_owner":owner,
           "policy":k["policy"],"previous_intent":k.get("intent"),"planned_paths":paths,
           "declaration":declaration}
    ref=store(root,workflow,"plan-window",value)
    updated=deepcopy(k)
    updated["plan_control_window"]=ref
    return {"outcome":"planner_window_declared","project_knowledge":updated,
            "window":ref,"task_marker":f"KNOWLEDGE_PLAN_CONTROL {did} {ref['sha256']}",
            "transition_authorized":False}


def publish_registration(root,state,request):
    """Register only the exact native completed window; no scope exemption yet."""
    from copy import deepcopy
    from knowledge_core import pointer
    from knowledge_provenance import store
    k,owner=require_window_context(root,state)
    workflow=state["workflow_id"]
    ref=k.get("plan_control_window")
    if not ref or request.get("window")!=ref:
        reject("Registration requires exact outstanding planner window")
    value=pointer(root,workflow,ref)
    decl=value["declaration"]
    if (value.get("contract")!=WINDOW or value.get("workflow_id")!=workflow
            or value.get("policy")!=k["policy"]
            or value.get("previous_intent")!=k.get("intent")
            or state.get("active_agent")!="planner" or state.get("current_state")!=decl["state"]
            or len(state.get("history",[]))!=decl["entry_sequence"]):
        reject("Planner window differs from current authoritative state")
    chain=native_chain(root,workflow,ref,value)
    registration=register(root,state,decl,value["planned_paths"])
    receipt={"contract":"knowledge-plan-control-publication/v1","workflow_id":workflow,
             "window":ref,"native_lifecycle":chain,"registration":registration,
             "previous":k.get("plan_control_registration")}
    ptr=store(root,workflow,"plan-registration",receipt)
    updated=deepcopy(k)
    updated.pop("plan_control_window",None)
    updated["plan_control_registration"]=ptr
    updated.setdefault("plan_control_history",[]).append(ptr)
    return {"outcome":"planner_controls_registered","project_knowledge":updated,
            "registration":ptr,"transition_authorized":False}


def read_registration(root,workflow,ref,*,historical=False):
    from knowledge_core import pointer
    record=pointer(root,workflow,ref,historical=historical)
    if (set(record)!={"contract","workflow_id","window","native_lifecycle","registration","previous"}
            or record["contract"]!="knowledge-plan-control-publication/v1" or record["workflow_id"]!=workflow):
        reject("Invalid retained planning registration")
    window=pointer(root,workflow,record["window"],historical=historical)
    decl=window.get("declaration",{})
    supplied=window.get("contract")==SUPPLIED_WINDOW
    if (window.get("contract") not in (WINDOW,SUPPLIED_WINDOW) or window.get("workflow_id")!=workflow
            or decl.get("contract") not in (DECLARATION,CONTENT_DECLARATION) or decl.get("workflow_id")!=workflow
            or decl.get("owner")!="planner" or decl.get("state") not in (SUPPLIED_STATES if supplied else PLANNING_STATES)
            or not isinstance(decl.get("slots"),dict) or not isinstance(decl.get("control_paths"),list)):
        reject("Invalid retained planner window")
    if supplied:
        if record["native_lifecycle"] is not None or record["previous"] is not None or window.get("previous_intent") is not None:
            reject("Supplied plan registration cannot masquerade as planner completion or revision")
        verify_supplied_review(root,workflow,window,historical=historical)
    elif record["native_lifecycle"]!=native_chain(root,workflow,record["window"],window,historical=historical):
        reject("Retained planner lifecycle differs")
    pointer(root,workflow,decl["baseline"],historical=historical)
    registration=record["registration"]
    if (not isinstance(registration,dict) or set(registration)!={"contract","workflow_id","declaration_digest","controls"}
            or registration["contract"]!=REGISTRATION or registration["workflow_id"]!=workflow
            or registration["declaration_digest"]!=canonical_digest(decl)
            or not isinstance(registration["controls"],dict)
            or set(registration["controls"])!=set(decl["control_paths"])
            or not set(decl["control_paths"]).issubset({decl["slots"].get(slot) for slot in CONTROL_SLOTS})):
        reject("Registration differs from declared exact controls")
    slots=decl["slots"]
    if (not set(slots).issubset(PLANNER_SLOTS) or "implementation_plan" not in slots
            or any(not isinstance(path,str) for path in slots.values())
            or len({path.casefold() for path in slots.values()})!=len(slots)
            or not isinstance(decl.get("before"),dict) or set(decl["before"])!=set(slots.values())
            or decl["control_paths"]!=sorted(set(decl["control_paths"]))
            or slots["implementation_plan"] not in registration["controls"]
            or any(path.casefold() in {p.casefold() for p in window["planned_paths"]}
                   for slot,path in slots.items() if slot!="verification_plan" or decl["contract"]==DECLARATION)):
        reject("Invalid retained planning slot membership")
    for path in slots.values():
        validate_path_name(path)
    for path,control in registration["controls"].items():
        validate_control(control)
        before=decl["before"][path]
        if decl["contract"]==DECLARATION and before["index_entry"]!=control["index_entry"]:
            reject("Registration changed index identity",path)
        if supplied and (before["entry"]!=control["entry"] or
                decl["contract"]==DECLARATION and (control["kind"]!="tracked_plan"
                    or before["index_entry"]!=control["index_entry"])):
            reject("Supplied no-write control differs from declared bytes",path)
    return record,window


def current_registration(root,state,*,verify_current=True):
    from workflow_definition import b4_profile
    k=state["execution"]["project_knowledge"]
    if not b4_profile(k):
        return None
    if k.get("plan_control_window"):
        reject("Unresolved planner window prevents checked scope")
    ref=k.get("plan_control_registration")
    if not ref or not k.get("plan_control_history") or k["plan_control_history"][-1]!=ref:
        reject("B4 scope requires retained planner registration")
    history=registration_history(root,state)
    record=history[ref["sha256"]]
    window=pointer_for_window(root,state["workflow_id"],record)
    decl=window["declaration"]
    if (window["policy"]!=k["policy"] or window.get("previous_intent")!=k.get("intent")
            or decl["history_digest"]!=canonical_digest(state.get("history",[])[:decl["entry_sequence"]])
            or any(state["artifacts"].get(slot)!=path for slot,path in decl["slots"].items())):
        reject("Planner registration differs from current scope frontier")
    if verify_current:
        for path,control in record["registration"]["controls"].items():
            verify_control(root,path,control)
    return ref


def pointer_for_window(root,workflow,record,*,historical=False):
    from knowledge_core import pointer
    return pointer(root,workflow,record["window"],historical=historical)


def registration_history(root,state,*,historical=False):
    """Rebuild the CAS-owned planner receipt chain, not a mutable counter."""
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    history=state.get("history",[])
    refs=k.get("plan_control_history",[])
    if not isinstance(refs,list) or k.get("plan_control_registration")!=(refs[-1] if refs else None):
        reject("Planner registration frontier differs from history")
    previous=None
    prior_controls={}
    result={}
    dispatches=set()
    last_entry=0
    for ref in refs:
        record,window=read_registration(root,workflow,ref,historical=historical)
        decl=window["declaration"]
        seq=decl.get("entry_sequence")
        did=window.get("dispatch_id")
        if (record["previous"]!=previous or ref["sha256"] in result
                or not isinstance(did,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",did)
                or did in dispatches or type(seq) is not int or not last_entry<=seq<=len(history)
                or canonical_digest(history[:seq])!=decl.get("history_digest")
                or (seq and history[seq-1].get("to_state")!=decl["state"])
                or window.get("policy")!=k["policy"]):
            reject("Planner registration history identity differs")
        controls=record["registration"]["controls"]
        if decl["slots"].get("implementation_plan") not in controls:
            reject("Planner registration must include implementation plan")
        for path,control in controls.items():
            before=decl["before"][path]
            if path in prior_controls:
                if (before["entry"]!=prior_controls[path]["entry"] or decl["contract"]==DECLARATION
                        and before["index_entry"]!=prior_controls[path]["index_entry"]):
                    reject("Pre-write control differs from previous registration",path)
            elif decl["contract"]==DECLARATION and control["kind"]=="untracked_plan" and before["entry"] is not None:
                reject("Retrospective untracked control registration",path)
        previous=ref
        prior_controls=controls
        dispatches.add(did)
        last_entry=seq
        result[ref["sha256"]]=record
    if dispatches.intersection(recovery_history(root,state,historical=historical)):
        reject("Planner dispatch cannot be both registered and recovered")
    return result


def changed_controls(before,after):
    return [{"path":path,"old":before.get(path),"new":after.get(path)}
            for path in sorted(set(before)|set(after)) if before.get(path)!=after.get(path)]


def snapshot_for_binding(root,state,request):
    """Retain exact approved bytes before publishing the new intent."""
    from knowledge_core import pointer
    from knowledge_provenance import store
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    reg_ref=current_registration(root,state)
    record,window=read_registration(root,workflow,reg_ref)
    plan=pointer(root,workflow,request["plan_check"])
    scope=pointer(root,workflow,plan["scope_check"])
    intent=pointer(root,workflow,request["intent"])
    registration=record["registration"]
    revision_path=plan.get("verification_revision",{}).get("path")
    expected={path:control for path,control in scope["controls"].items()
              if control["kind"]!="ignored_runtime" and path!=revision_path}
    if (scope.get("registration")!=reg_ref or expected!=registration["controls"]
            or expected.get(intent["plan_ref"],{}).get("entry",{}).get("sha256")!=intent["plan_digest"]):
        reject("Binding scope differs from registered plan bytes")
    refs=k.get("plan_control_snapshots",[])
    if bool(refs)!=bool(k.get("intent")):
        reject("Prior bound intent lacks exact approved snapshot")
    previous=refs[-1] if refs else None
    prior_controls={}
    if previous:
        old=pointer(root,workflow,previous)
        verify_snapshot(root,workflow,old)
        if old["intent"]!=k["intent"]:
            reject("Previous plan snapshot differs from prior intent")
        prior_controls={path:pair["control"] for path,pair in old["artifacts"].items()}
    value=snapshot(root,workflow,registration,approval_ref=intent["approval_ref"],
                   intent=request["intent"],previous=previous)
    value.update(registration=reg_ref,changes=changed_controls(prior_controls,expected))
    return store(root,workflow,"plan-snapshot",value)


def verify_bound_snapshot(root,state,ref,intent,scope,*,intent_ref,previous,historical=False,
                          registrations=None):
    from knowledge_core import pointer
    workflow=state["workflow_id"]
    value=pointer(root,workflow,ref,historical=historical)
    if (set(value)!={"contract","workflow_id","intent","approval_ref","registration_digest",
                     "previous","artifacts","registration","changes"}
            or value.get("intent")!=intent_ref or value.get("previous")!=previous
            or value.get("registration")!=scope.get("registration")):
        reject("Bound plan snapshot identity differs from intent or scope")
    verify_snapshot(root,workflow,value,historical=historical)
    registration,window=read_registration(root,workflow,value["registration"],historical=historical)
    if registrations is not None and registrations.get(value["registration"]["sha256"])!=registration:
        reject("Bound registration is outside retained planner history")
    controls={path:pair["control"] for path,pair in value["artifacts"].items()}
    revision_path=None
    if scope.get("verification_revision"):
        from knowledge_plan_contract import read_verification_revision
        revision_path=read_verification_revision(root,workflow,scope["verification_revision"],historical=historical)["path"]
    expected={path:control for path,control in scope["controls"].items()
              if control["kind"]!="ignored_runtime" and path!=revision_path}
    prior_ref=intent.get("previous_intent_ref")
    prior_hash=intent.get("previous_intent_digest")
    if (prior_ref is None)!=(prior_hash is None) or window.get("previous_intent")!=(
            {"ref":prior_ref,"sha256":prior_hash} if prior_ref is not None else None):
        reject("Bound registration was not declared against this intent predecessor")
    if (controls!=expected or controls!=registration["registration"]["controls"]
            or set(scope["controls"])!=set(intent["control_paths"])
            or controls.get(intent["plan_ref"],{}).get("entry",{}).get("sha256")!=intent["plan_digest"]
            or value["registration_digest"]!=canonical_digest(registration["registration"])):
        reject("Bound snapshot control membership/content differs from scope")
    prior={}
    if previous:
        old=pointer(root,workflow,previous,historical=historical)
        verify_snapshot(root,workflow,old,historical=historical)
        prior={path:pair["control"] for path,pair in old["artifacts"].items()}
        prior_intent=old["intent"]
        if prior_intent!={"ref":intent.get("previous_intent_ref"),"sha256":intent.get("previous_intent_digest")}:
            reject("Approved snapshot predecessor differs from intent lineage")
    elif intent.get("previous_intent_ref") is not None:
        reject("Approved snapshot lineage omitted prior intent")
    if value["changes"]!=changed_controls(prior,controls):
        reject("Approved snapshot changed-control lineage differs")
    return value


def verify_current_bound(root,state,intent,scope):
    k=state["execution"]["project_knowledge"]
    refs=k.get("plan_control_snapshots",[])
    provenance=k.get("intent_provenance",[])
    if not isinstance(refs,list) or not isinstance(provenance,list) or not refs or len(refs)!=len(provenance):
        reject("Missing approved plan snapshot lineage")
    from knowledge_core import pointer
    latest=pointer(root,state["workflow_id"],provenance[-1])
    if latest.get("intent")!=k["intent"] or latest.get("plan_snapshot")!=refs[-1]:
        reject("Current intent provenance differs from approved plan snapshot")
    registrations=registration_history(root,state)
    # Verify every approved predecessor, not just the latest two snapshots.
    chain=[]
    current=k["intent"]
    while current is not None:
        if any(item[0]==current for item in chain) or len(chain)>=len(refs):
            reject("Cyclic or excess approved plan lineage")
        item=pointer(root,state["workflow_id"],current)
        chain.append((current,item))
        prior=item.get("previous_intent_ref")
        prior_hash=item.get("previous_intent_digest")
        if (prior is None)!=(prior_hash is None):
            reject("Incomplete approved plan predecessor")
        current={"ref":prior,"sha256":prior_hash} if prior else None
    if len(chain)!=len(refs):
        reject("Approved snapshot coverage differs from intent chain")
    result=None
    for i,(intent_ref,item) in enumerate(reversed(chain)):
        prov=pointer(root,state["workflow_id"],provenance[i])
        if prov.get("intent")!=intent_ref or prov.get("plan_snapshot")!=refs[i]:
            reject("Approved plan predecessor provenance differs")
        prior_scope=scope if i==len(refs)-1 else pointer(root,state["workflow_id"],
            {"ref":item["scope_check_ref"],"sha256":item["scope_check_digest"]})
        from knowledge_plan_contract import verify_plan_contract,verify_retained_verification
        checked_plan=pointer(root,state["workflow_id"],prov["plan_check"])
        verify_plan_contract(k,checked_plan,prior_scope)
        if (checked_plan.get("plan_ref")!=item["plan_ref"] or checked_plan.get("plan_digest")!=item["plan_digest"]
                or checked_plan.get("scope_check")!={"ref":item["scope_check_ref"],"sha256":item["scope_check_digest"]}):
            reject("Approved plan predecessor differs from bound intent")
        verify_retained_verification(root,checked_plan)
        result=verify_bound_snapshot(root,state,refs[i],item,prior_scope,intent_ref=intent_ref,
            previous=refs[i-1] if i else None,registrations=registrations)
    return result


def verify_supplied_review(root,workflow,window,*,historical=False):
    from knowledge_core import pointer
    decision=pointer(root,workflow,window["review"],historical=historical)
    decl=window["declaration"]
    expected={"contract":"knowledge-plan-supplied-review/v1","workflow_id":workflow,
              "dispatch_id":window["dispatch_id"],"state":decl["state"],
              "history_digest":decl["history_digest"],"planned_paths":window["planned_paths"],
              "baseline":decl["baseline"],"controls":{path:decl["before"][path] for path in decl["control_paths"]},
              "no_write":True,"rationale":decision.get("rationale")}
    if decision!=expected or not isinstance(decision["rationale"],str) or not decision["rationale"].strip():
        reject("Supplied plan requires explicit exact no-write review")
    return decision


def publish_supplied(root,state,request):
    """First-intent no-write review pins supplied bytes, never past authorship."""
    from copy import deepcopy
    from knowledge_core import pointer
    from knowledge_provenance import store
    from check_knowledge_targets import strict_scope_paths
    k,owner=require_window_context(root,state)
    workflow=state["workflow_id"]
    if (state["current_state"] not in SUPPLIED_STATES or k.get("intent") or k.get("plan_control_window")
            or k.get("plan_control_registration") or k.get("plan_control_history")):
        reject("Supplied no-write registration requires initial eligible review state")
    did=request["dispatch_id"]
    if not isinstance(did,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",did):
        reject("Invalid supplied review identity")
    if did in recovery_history(root,state):
        reject("Recovered planner dispatch identity cannot be reused")
    baseline=request["baseline"]
    if pointer(root,workflow,baseline)!=capture_v2_baseline(root):
        reject("Supplied review baseline differs from current workspace")
    paths=sorted(strict_scope_paths(root,request["planned_paths"]))
    slots=planner_slots(root,state["artifacts"],paths)
    controls=request["control_paths"]
    if (not isinstance(controls,list) or not controls or slots["implementation_plan"] not in controls
            or len({path.casefold() for path in controls})!=len(controls)
            or not set(controls).issubset({slots[s] for s in CONTROL_SLOTS if s in slots})):
        reject("Supplied review requires exact eligible controls")
    strict_v6_git_boundary(root,declared_controls=controls)
    before={path:identity(root,path) for path in slots.values()}
    result={}
    for path in controls:
        item=before[path]
        if item["entry"] is None:
            reject("Supplied no-write control must exist at declaration",path)
        result[path]={"kind":"worktree_plan","owner":"planner","entry":item["entry"],"index_entry":None}
    decl={"contract":CONTENT_DECLARATION,"workflow_id":workflow,"owner":"planner","state":state["current_state"],
          "entry_sequence":len(state.get("history",[])),"history_digest":canonical_digest(state.get("history",[])),
          "slots":slots,"control_paths":sorted(controls),"baseline":baseline,"before":before}
    window={"contract":SUPPLIED_WINDOW,"workflow_id":workflow,"dispatch_id":did,"native_owner":owner,
            "policy":k["policy"],"previous_intent":None,"planned_paths":paths,"declaration":decl,
            "review":request["review"]}
    verify_supplied_review(root,workflow,window)
    registration={"contract":REGISTRATION,"workflow_id":workflow,
                  "declaration_digest":canonical_digest(decl),"controls":result}
    receipt={"contract":"knowledge-plan-control-publication/v1","workflow_id":workflow,
             "window":store(root,workflow,"plan-supplied",window),"native_lifecycle":None,
             "registration":registration,"previous":None}
    ref=store(root,workflow,"plan-registration",receipt)
    updated=deepcopy(k)
    updated["plan_control_registration"]=ref
    updated["plan_control_history"]=[ref]
    return {"outcome":"supplied_plan_registered","project_knowledge":updated,"registration":ref,
            "transition_authorized":False}


RECOVERY="knowledge-plan-control-recovery/v1"
CESSATION="knowledge-plan-control-cessation/v1"


def observed_lifecycle(root,workflow,ref,window):
    from knowledge_lifecycle import read_record
    observed={}
    for phase in ("admitted","started","terminal"):
        ptr,_=read_record(root,workflow,native_ref(workflow,ref,phase))
        observed[phase]=ptr
    verify_observed(root,workflow,ref,window,observed)
    return observed


def verify_observed(root,workflow,ref,window,observed,*,historical=False):
    from knowledge_core import pointer
    if not isinstance(observed,dict) or set(observed)!={"admitted","started","terminal"}:
        reject("Invalid recovery lifecycle observation")
    values={}
    for phase,ptr in observed.items():
        if ptr is not None:
            if ptr["ref"]!=native_ref(workflow,ref,phase):
                reject("Foreign planner recovery lifecycle pointer")
            values[phase]=pointer(root,workflow,ptr,historical=historical)
        else:
            values[phase]=None
    a,s,t=(values[key] for key in ("admitted","started","terminal"))
    if a is not None:
        if (a!={"contract":NATIVE_ADMISSION,"workflow_id":workflow,"window":ref,
                "dispatch_id":window["dispatch_id"],"owner":window["native_owner"],
                "state":window["declaration"]["state"],"role":"planner",
                "tool_call_id":a.get("tool_call_id"),"index":0}
                or not isinstance(a["tool_call_id"],str) or not a["tool_call_id"].strip()):
            reject("Invalid recovery planner admission")
    if s is not None:
        if (a is None or s!={"contract":NATIVE_START,"admission":observed["admitted"],
                             "child_id":s.get("child_id"),"session_sha256":s.get("session_sha256")}
                or not isinstance(s["child_id"],str) or not s["child_id"].strip()
                or not isinstance(s["session_sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",s["session_sha256"])):
            reject("Invalid recovery planner start")
    if t is not None:
        if (s is None or t!={"contract":NATIVE_TERMINAL,"admission":observed["admitted"],"started":observed["started"],
                           "child_id":s["child_id"],"session_sha256":s["session_sha256"],"status":t.get("status")}
                or t["status"] not in ("completed","failed","aborted")):
            reject("Invalid recovery planner terminal")
        return t["status"]
    return "started" if s is not None else "admitted" if a is not None else "unknown"


def verify_prewrite(root,state,window):
    """Recheck the declared frontier immediately before native admission.

    Recovery diagnostics remain usable for a dirty/started window; only
    admission readiness requires an exact pre-write workspace.
    """
    from knowledge_core import pointer
    from knowledge_worktree import require_parent_idle
    workflow=state["workflow_id"]
    require_parent_idle(root,workflow)
    decl=window["declaration"]
    strict_v6_git_boundary(root,declared_controls=decl["control_paths"] if decl["contract"]==CONTENT_DECLARATION else ())
    slots=planner_slots(root,state["artifacts"],window["planned_paths"])
    if slots!=decl["slots"] or not same_frontier(root,decl):
        reject("Planner pre-write frontier changed after declaration")
    return True


def recovery_observation(root,state):
    from knowledge_core import pointer
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    ref=k.get("plan_control_window")
    if not ref:
        reject("No outstanding planner window")
    window=pointer(root,workflow,ref)
    decl=window["declaration"]
    if (window.get("contract")!=WINDOW or window.get("workflow_id")!=workflow
            or window.get("policy")!=k["policy"] or window.get("previous_intent")!=k.get("intent")
            or decl.get("state")!=state["current_state"] or state.get("active_agent")!="planner"
            or decl.get("entry_sequence")!=len(state.get("history",[]))
            or decl.get("history_digest")!=canonical_digest(state.get("history",[]))):
        reject("Pending planner window differs from live state")
    observed=observed_lifecycle(root,workflow,ref,window)
    state_ref=RUNTIME_PREFIX+workflow+".json"
    raw=evidence_bytes(root,state_ref)
    if strict_json(raw,state_ref,"plan_controls_invalid")!=state:
        reject("Planner recovery observation state changed")
    return {"contract":CESSATION,"workflow_id":workflow,"authority":k.get("recovery_authority"),
            "window":ref,"state_sha256":digest_bytes(raw),"native_owner":window["native_owner"],
            "native_lifecycle":observed,"baseline":window["declaration"]["baseline"],
            "index_digest":window["declaration"]["index_digest"]}


def verify_cessation(root,workflow,k,ref,observation,*,historical=False):
    from knowledge_core import pointer
    from knowledge_owner_recovery import authority,verify_signature
    pinned=authority(root,workflow,k,historical=historical)
    statement=verify_signature(pinned["public_key"],pointer(root,workflow,ref,historical=historical))
    if (not isinstance(statement,dict) or statement!={**observation,"all_planner_execution_stopped":True,
            "restart_prevented":True,"source_evidence":statement.get("source_evidence")}
            or statement["authority"]!=k.get("recovery_authority")
            or not isinstance(statement["source_evidence"],list) or not 1<=len(statement["source_evidence"])<=16):
        reject("Signed planner cessation differs from exact window observation")
    seen=set()
    for item in statement["source_evidence"]:
        if not pointer(root,workflow,item,json=False,historical=historical) or item["sha256"] in seen:
            reject("Empty or duplicate planner cessation source")
        seen.add(item["sha256"])


def publish_recovery(root,state,request):
    """Close an abandoned window without registration or approval. CAS only."""
    from copy import deepcopy
    from knowledge_core import pointer
    from knowledge_provenance import store
    from knowledge_artifact_history import retain_bytes
    k,owner=require_window_context(root,state)
    workflow=state["workflow_id"]
    ref=k.get("plan_control_window")
    if ref is None or request.get("window")!=ref:
        reject("Recovery requires exact pending planner window")
    window=pointer(root,workflow,ref)
    decl=window["declaration"]
    if (window["policy"]!=k["policy"]
            or window["previous_intent"]!=k.get("intent") or decl["state"]!=state["current_state"]
            or decl["history_digest"]!=canonical_digest(state.get("history",[]))):
        reject("Planner recovery differs from pending window identity")
    reason=request.get("reason")
    if not isinstance(reason,str) or not reason.strip():
        reject("Explicit reviewed planner recovery reason required")
    observation=recovery_observation(root,state)
    status=verify_observed(root,workflow,ref,window,observation["native_lifecycle"])
    proof=request.get("cessation")
    if status=="completed":
        reject("Completed planner window requires ordinary registration")
    if status not in ("failed","aborted"):
        if not proof:
            reject("Unknown planner execution requires independent signed cessation")
        verify_cessation(root,workflow,k,proof,observation)
    elif proof:
        verify_cessation(root,workflow,k,proof,observation)
    strict_v6_git_boundary(root,declared_controls=decl["control_paths"] if decl["contract"]==CONTENT_DECLARATION else ())
    if not same_frontier(root,decl):
        reject("Restore exact pre-write workspace, index and planning slots before recovery")
    # Only the exact planner parent marker may be retired after positive
    # terminal/cessation evidence. Never clear a delegated writer reservation.
    from knowledge_worktree import require_parent_idle
    parent=f"{RUNTIME_PREFIX}{workflow}-evidence/core-parent-live.json"
    writer=f"{RUNTIME_PREFIX}{workflow}-evidence/core-delegated-writer-live.json"
    if optional_regular_path(root,writer) is not None:
        reject("Resolve delegated writer before planner recovery")
    # Deterministic no-clobber copy lets a retry recover marker identity
    # even if the process stopped after unlink but before state CAS.
    archive=f"{RUNTIME_PREFIX}{workflow}-evidence/core-plan-retired-parent-{ref['sha256']}.bin"
    ignored_runtime_ref(root,workflow,archive)
    marker=None
    live_parent=optional_regular_path(root,parent) is not None
    saved_parent=optional_regular_path(root,archive) is not None
    if live_parent or saved_parent:
        if live_parent:
            ignored_runtime_ref(root,workflow,parent)
        parent_raw=evidence_bytes(root,parent if live_parent else archive)
        if saved_parent and evidence_bytes(root,archive)!=parent_raw:
            reject("Retained planner retirement marker differs from live marker")
        v=strict_json(parent_raw,parent,"plan_controls_invalid")
        a=pointer(root,workflow,observation["native_lifecycle"]["admitted"])
        s=pointer(root,workflow,observation["native_lifecycle"]["started"])
        if (v.get("contract")!="knowledge-core-parent/v1" or v.get("workflow_id")!=workflow
                or v.get("owner")!=owner or v.get("state")!=decl["state"] or v.get("role")!="planner"
                or v.get("claim") is not None or v.get("boundary") is not None
                or v.get("call_id")!=a["tool_call_id"] or v.get("id")!=s["child_id"]
                or v.get("session_sha256")!=s["session_sha256"]):
            reject("Retained parent marker differs from exact planner invocation")
        from knowledge_bootstrap import _temporary,_sync_dir
        import os
        target=root/archive
        tmp=_temporary(target.parent,parent_raw)
        try:
            try:
                os.link(tmp,target)
            except FileExistsError:
                pass
            evidence_bytes(root,archive,digest_bytes(parent_raw))
            _sync_dir(target.parent)
        finally:
            tmp.unlink(missing_ok=True)
        marker={"ref":archive,"sha256":digest_bytes(parent_raw)}
        if live_parent:
            evidence_bytes(root,parent,marker["sha256"])
            target=root/parent
            target.unlink()
            _sync_dir(target.parent)
    require_parent_idle(root,workflow)
    raw=evidence_bytes(root,RUNTIME_PREFIX+workflow+".json",observation["state_sha256"])
    receipt={"contract":RECOVERY,"workflow_id":workflow,"observation":observation,
             "state_snapshot":retain_bytes(root,workflow,raw),"cessation":proof,
             "reason":reason,"status":status,"retired_parent":marker}
    ptr=store(root,workflow,"plan-recovery",receipt)
    updated=deepcopy(k)
    updated.pop("plan_control_window")
    updated.setdefault("plan_control_recoveries",[]).append(ptr)
    return {"outcome":"planner_window_recovered","project_knowledge":updated,"recovery":ptr,
            "transition_authorized":False}


def recovery_history(root,state,*,historical=False):
    from knowledge_core import pointer
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    refs=k.get("plan_control_recoveries",[])
    if not isinstance(refs,list):
        reject("Invalid planner recovery history")
    seen={}
    for i,ref in enumerate(refs):
        r=pointer(root,workflow,ref,historical=historical)
        if (set(r)!={"contract","workflow_id","observation","state_snapshot","cessation","reason","status","retired_parent"}
                or r["contract"]!=RECOVERY or r["workflow_id"]!=workflow
                or not isinstance(r["reason"],str) or not r["reason"].strip()):
            reject("Invalid retained planner recovery")
        obs=r["observation"]
        window=pointer(root,workflow,obs["window"],historical=historical)
        decl=window["declaration"]
        raw=pointer(root,workflow,r["state_snapshot"],json=False,historical=historical)
        original=strict_json(raw,r["state_snapshot"]["ref"],"plan_controls_invalid")
        old=original["execution"]["project_knowledge"]
        expected={"contract":CESSATION,"workflow_id":workflow,"authority":old.get("recovery_authority"),
                  "window":old.get("plan_control_window"),"state_sha256":digest_bytes(raw),
                  "native_owner":window["native_owner"],"native_lifecycle":obs["native_lifecycle"],
                  "baseline":decl["baseline"],"index_digest":decl["index_digest"]}
        if (obs!=expected or original["workflow_id"]!=workflow or old.get("contract_profile")!=k.get("contract_profile")
                or old["policy"]!=k["policy"] or window["policy"]!=k["policy"]
                or old.get("recovery_authority")!=k.get("recovery_authority")
                or old.get("plan_control_recoveries",[])!=refs[:i]
                or original.get("history",[])!=state.get("history",[])[:decl["entry_sequence"]]
                or window["dispatch_id"] in seen or obs["window"]==k.get("plan_control_window")):
            reject("Retained planner recovery differs from original state/window")
        status=verify_observed(root,workflow,obs["window"],window,obs["native_lifecycle"],historical=historical)
        if r["retired_parent"] is not None:
            if r["retired_parent"]["ref"]!=f"{RUNTIME_PREFIX}{workflow}-evidence/core-plan-retired-parent-{obs['window']['sha256']}.bin":
                reject("Retired planner marker differs from exact window archive")
            marker=strict_json(pointer(root,workflow,r["retired_parent"],json=False,historical=historical),
                               r["retired_parent"]["ref"],"plan_controls_invalid")
            a=pointer(root,workflow,obs["native_lifecycle"]["admitted"],historical=historical)
            s=pointer(root,workflow,obs["native_lifecycle"]["started"],historical=historical)
            if (marker.get("contract")!="knowledge-core-parent/v1" or marker.get("workflow_id")!=workflow
                    or marker.get("owner")!=window["native_owner"] or marker.get("state")!=decl["state"]
                    or marker.get("role")!="planner" or marker.get("claim") is not None or marker.get("boundary") is not None
                    or marker.get("call_id")!=a["tool_call_id"] or marker.get("id")!=s["child_id"]
                    or marker.get("session_sha256")!=s["session_sha256"]):
                reject("Recovered parent marker differs from retained lifecycle")
        pointer(root,workflow,decl["baseline"],historical=historical)
        if status!=r["status"] or status=="completed":
            reject("Invalid recovered planner status")
        if r["cessation"]:
            verify_cessation(root,workflow,k,r["cessation"],obs,historical=historical)
        elif status not in ("failed","aborted"):
            reject("Uncertain recovered planner lacks independent cessation")
        seen[window["dispatch_id"]]=r
    return seen
