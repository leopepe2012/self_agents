"""Optional local byte-assurance binding for persistent knowledge reads."""
from __future__ import annotations

from check_knowledge_targets import CheckError, evidence_bytes, evidence_json, strict_json, digest_bytes, canonical_digest
from dispatch_assurance import record_digest
from knowledge_native import journal
from workflow_definition import default_live_enabled, lifecycle_kind, definition_error, TERMINAL


def unavailable(message):
    raise CheckError("knowledge_delivery_unverified", message)


def runtime_epoch(root, ref, workflow):
    if not ref:
        return None, None
    state = strict_json(evidence_bytes(root, ref), ref, "knowledge_delivery_unverified")
    if (ref != f".agents/orchestration/runtime/{workflow}.json" or not isinstance(state, dict)
            or state.get("workflow_id") != workflow):
        unavailable("Runtime workflow identity mismatch")
    if default_live_enabled():
        terminal=state.get("current_state") in TERMINAL
        issue=definition_error(state,terminal)
        if issue:
            unavailable(issue)
        try:
            kind=lifecycle_kind(state)
        except ValueError as exc:
            unavailable(str(exc))
        if kind=="core" and not terminal:
            from knowledge_lifecycle import current_binding
            if current_binding(root,workflow) is None:
                unavailable("Unbound default core cannot certify context reuse")
        if kind=="native":
            unavailable("Native v6 is not certified")
    k = state.get("execution", {}).get("project_knowledge")
    if not isinstance(k, dict):
        unavailable("Runtime is not a knowledge pilot")
    entries = journal(root, state)
    if state.get("workflow_definition_version") == 6:
        from knowledge_bootstrap import verify_default_policy
        verify_default_policy(root, state)
        if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim"):
            return state, None
    results = k.get("results")
    if not isinstance(results, list):
        unavailable("Invalid mutation receipt history")
    accepted = []
    for item in results:
        pointer = item["evidence"]
        value = evidence_json(root, pointer["ref"], pointer["sha256"])
        if (value.get("workflow_id") != workflow or value.get("dispatch_id") != item["dispatch_id"]
                or value.get("phase") != "result" or value.get("findings") != []
                or value.get("outcome") not in ("passed", "pending", "enabled_no_capture_required", "not_enabled")):
            unavailable("Invalid mutation receipt")
        accepted.append((item["dispatch_id"], pointer["sha256"]))
    if entries is not None:
        completed_ids = {item[0] for item in accepted}
        if any(e["phase"] == "result" and e["dispatch_id"] not in completed_ids for e in entries):
            # Selection/record can still proceed, but no reuse is certified.
            return state, None
    # Conservative whole-workflow mutation epoch: any accepted mutation
    # invalidates reuse, even if the exact affected capability is unknown.
    epoch = {"intent": k.get("intent"), "results": accepted}
    if state.get("workflow_definition_version") == 6:
        from knowledge_core import closed
        closed(root, workflow, k)
        epoch.update(policy=k["policy"], history=k.get("boundary_history", []))
    return state, canonical_digest(epoch)


def bound_references(root, args, manifest, state):
    fields = (args.assurance_dir, args.assurance_input, args.binding_sha256)
    if not any(fields):
        return None, "unverified"
    if not all(fields):
        unavailable("Assurance directory, input and caller-held binding SHA are required together")
    directory = args.assurance_dir.rstrip("/")
    prefix = f".agents/orchestration/runtime/{args.workflow_id}-evidence/"
    if not directory.startswith(prefix):
        unavailable("Assurance evidence must belong to this workflow")
    bundle_ref, binding_ref = directory + "/bundle.json", directory + "/binding.json"
    bundle = strict_json(evidence_bytes(root, bundle_ref), bundle_ref, "knowledge_delivery_unverified")
    binding = strict_json(evidence_bytes(root, binding_ref), binding_ref, "knowledge_delivery_unverified")
    if (not isinstance(bundle, dict) or not isinstance(binding, dict)
            or bundle.get("bundle_sha256") != record_digest(bundle, "bundle_sha256")
            or binding.get("binding_sha256") != args.binding_sha256
            or binding.get("binding_sha256") != record_digest(binding, "binding_sha256")
            or binding.get("bundle_sha256") != bundle["bundle_sha256"]
            or binding.get("prompt_bytes_checked") is not True
            or bundle.get("dispatch_id") != args.dispatch_id
            or bundle.get("dispatch", {}).get("workflow_id") != args.workflow_id
            or bundle.get("agent") != args.role):
        unavailable("Assurance binding or dispatch identity mismatch")
    prompt = evidence_bytes(root, directory + "/prompt.txt", bundle["prompt_sha256"])
    if binding.get("prompt_sha256") != digest_bytes(prompt):
        unavailable("Bound prompt digest mismatch")
    frozen = bundle.get("frozen", {})
    if args.assurance_input not in frozen:
        unavailable("Input is not frozen by assurance")
    data = strict_json(evidence_bytes(root, args.assurance_input, frozen[args.assurance_input]),
                       args.assurance_input, "knowledge_delivery_unverified")
    if data.get("dispatch_id") != args.dispatch_id or data.get("dispatch") != bundle["dispatch"]:
        unavailable("Frozen input does not match dispatch")
    # Active refs in the exact prepared/bound input are the locally delivered set.
    active = {r["path"]: frozen.get(r["path"]) for r in data["references"]
              if r.get("active") is True and r.get("category") == "evidence"}
    provenance = "local_bound_prompt"
    if state is not None and state.get("execution", {}).get("project_knowledge", {}).get("native_guard"):
        entries = journal(root, state)
        match = [e for e in entries if e["dispatch_id"] == args.dispatch_id and e["role"] == args.role]
        if (len(match) != 1 or match[0]["status"] != "completed"
                or match[0]["prompt_sha256"] != binding["prompt_sha256"]):
            unavailable("Bound prompt does not match observed native task")
        provenance = "native_task_prompt_bound"
    return active, provenance
