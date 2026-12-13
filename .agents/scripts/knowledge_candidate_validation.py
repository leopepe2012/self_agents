"""Shared default-v6 delivery evidence validation.

Use the existing structural validator and knowledge evidence readers, not a
second schema. Dispatch identity comes from the workflow and immutable boundary.
"""
from check_knowledge_targets import CheckError, evidence_membership_pass, ignored_runtime_ref
from knowledge_bootstrap import verify_default_policy
from knowledge_core import context, closed, pointer, require_claim, ROLES, REVIEW, MUTATION
from knowledge_recovery import historical
from workflow_definition import lifecycle_kind, TERMINAL


def reject(message):
    raise CheckError("candidate_validation_invalid", message)


def dormant_suffix(root, state, k, workflow, boundary):
    """Proof for an armed head older than the current one; never a substitute for a fresh claim.

    Candidate validity, not decision admission: one correctly bound pending child is allowed."""
    from knowledge_return_correction import candidate_parent
    from knowledge_correction_lineage import read_chain, event_digest
    proof = candidate_parent(root, state)
    if proof["boundary"] != boundary:
        reject("Outstanding boundary differs from the bound correction head")
    events, _ = read_chain(root, workflow, k)
    armed = boundary.get("correction_head")
    heads = [event_digest(event) for event in events]
    position = 0 if armed is None else (heads.index(armed["sha256"]) + 1 if armed["sha256"] in heads else None)
    if position is None:
        reject("Armed correction head is not part of the verified chain")
    suffix = events[position:]
    if not suffix or any(
            event["parent_dispatch_id"] != boundary["dispatch_id"] or event["dispatch_id"] != boundary["dispatch_id"]
            or event["intent_digest"] != boundary["intent_digest"] or event["state"] != boundary["state"]
            for event in suffix):
        reject("Decisions after the armed head are not the dormant parent's own contiguous suffix")


def candidate_errors(root, state):
    with evidence_membership_pass():
        return _candidate_errors(root, state)


def _candidate_errors(root, state):
    try:
        if lifecycle_kind(state)!="core":
            reject("Core validation requires default v6 delivery")
        workflow = state["workflow_id"]
        verify_default_policy(root, state)
        if ((state["execution"].get("advisor_reconciliation") or {}).get("completion_profile") == "advisor-completion/v1"
                and state["current_state"] == "COMPLETED"):
            from advisor_reconciliation_runtime import terminal_errors
            advisor_issues = terminal_errors(root, state)
            if advisor_issues:
                reject("; ".join(advisor_issues))
        from knowledge_native import journal
        journal(root,state)
        k = state["execution"]["project_knowledge"]
        if "native_guard" in k or "native_adoption_ref" in k:
            reject("Native candidate validation is separate")
        if state["current_state"] in TERMINAL:
            historical(root, state)
            return []
        from workflow_definition import b3_profile, require_profile_writer
        if b3_profile(k):
            require_profile_writer(k)
        ignored_runtime_ref(root, workflow, f".agents/orchestration/runtime/{workflow}.json")
        ignored_runtime_ref(root, workflow, k["policy"]["ref"])
        from workflow_definition import b4_profile
        if b4_profile(k):
            from knowledge_plan_controls import registration_history,recovery_observation
            registration_history(root,state)
            if k.get("plan_control_window"):
                if any(k.get(key) for key in ("outstanding_boundary","expected_review","dispatch_claim")):
                    reject("Planner window overlaps core dispatch")
                recovery_observation(root,state)
        records = closed(root, workflow, k)
        from tester_stage import validate_abandonments
        validate_abandonments(root,state,records)
        if b3_profile(k):
            from knowledge_retry_policy import verified_state_view
            verified_state_view(root,state,records=records)
        if k.get("plan_check"):
            # Planning may revise the mutable plan; verify only retained
            # receipt/profile consistency here, not today's plan bytes.
            from knowledge_plan_contract import verify_plan_contract
            plan=pointer(root,workflow,k["plan_check"])
            scope=pointer(root,workflow,plan["scope_check"])
            verify_plan_contract(k,plan,scope)
        if k.get("intent"):
            if state["current_state"] in ("PLANNING","QUICK_PLANNING","QUICK_FIX_PLANNING","FIX_PLANNING","PLAN_REVIEW","REMEDIATION_APPROVAL"):
                # A plan may change before explicit rebind. Preserve the old
                # immutable intent; the next core entry checks current context.
                pointer(root,workflow,k["intent"])
                pointer(root,workflow,k["plan_check"])
            else:
                context(root, state)
        elif state["current_state"] in set(ROLES) | {"CODE_REVIEW"} or records or any(k.get(key) for key in
                ("outstanding_boundary", "expected_review", "dispatch_claim", "plan_check", "review", "completion")):
            reject("Current checked intent required")
        active = [(key, k[key]) for key in ("outstanding_boundary", "expected_review") if k.get(key)]
        if len(active) > 1 or (not active and k.get("dispatch_claim")):
            reject("Ambiguous outstanding boundary or orphan claim")
        if active:
            key, ref = active[0]
            b = pointer(root, workflow, ref)
            if not b3_profile(k) and "retry_reservation" in b:
                reject("Retry reservation requires pinned B3 profile")
            from workflow_definition import s_profile
            if s_profile(k) and b.get("correction_head") != k.get("correction_head"):
                # An older armed head is valid only for the retained claim of a proven dormant parent
                # whose later heads are an exact contiguous suffix of decisions it owns.
                dormant_suffix(root, state, k, workflow, b)
            if (b.get("contract") != (REVIEW if key == "expected_review" else MUTATION)
                    or b.get("workflow_id") != workflow or b.get("state") != state["current_state"]
                    or b.get("role") != state["active_agent"] or b.get("intent_digest") != k["intent"]["sha256"]):
                reject("Outstanding boundary identity differs from state")
            if k.get("dispatch_claim"):
                require_claim(root, workflow, k, ref, b)
        return []
    except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return [str(exc)]
