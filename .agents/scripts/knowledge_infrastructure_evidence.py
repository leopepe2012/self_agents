"""S authenticated external infrastructure-only evidence adapter.

The existing independently provisioned recovery authority signs a distinct
statement type. It must observe the actual runner/provider event and establish
that task execution did not occur. This is an opt-in external assertion, not
automatic native error classification. No private key is handled by the core.
Local authority and operator cessation are never eligible.
A verified infrastructure
absence releases only E and its replacement uses the infrastructure allowance.
"""
from check_knowledge_targets import CheckError, baseline_matches

CONTRACT = "knowledge-core-infrastructure-failure/v1"
CAUSES = frozenset(("provider_unavailable", "provider_rate_limited",
                    "transport_unavailable", "runner_initialization_failed"))


def reject(message):
    raise CheckError("core_infrastructure_evidence_invalid", message)


def verify(root, workflow, k, boundary, resolution, *, historical=False, live=False, controls=None):
    from knowledge_core import pointer, MUTATION
    from knowledge_owner_recovery import authority, verify_signature
    from knowledge_lifecycle import verify_retained
    from workflow_definition import s_profile
    chain=resolution.get("native_lifecycle") or {}
    if (not s_profile(k) or boundary.get("contract")!=MUTATION
            or resolution.get("outcome")!="interrupted"
            or resolution.get("return_disposition")!="not_delivered"
            or not resolution.get("claim") or not boundary.get("native_owner")
            or chain.get("status") not in ("failed","aborted")
            or any(resolution.get(key) is not None for key in
                   ("return","receipt","acceptance","delivery_revision","partial_recovery","partial_mutation",
                    "external_cessation","operator_cessation","takeover_cessation"))):
        reject("Infrastructure exemption requires failed native execution without task result or mutation")
    verify_retained(root,workflow,resolution["boundary"],boundary,resolution["claim"],chain,historical=historical)
    owner=pointer(root,workflow,chain["admission"],historical=historical)
    if owner.get("owner")!=boundary["native_owner"]:
        reject("Infrastructure evidence differs from native owner")
    pinned=authority(root,workflow,k,historical=historical)
    envelope=pointer(root,workflow,resolution.get("infrastructure_evidence"),historical=historical)
    statement=verify_signature(pinned["public_key"],envelope)
    if not isinstance(statement,dict):
        reject("Invalid signed infrastructure statement")
    expected={"contract":CONTRACT,"workflow_id":workflow,"authority":k["recovery_authority"],
              "boundary":resolution["boundary"],"claim":resolution["claim"],
              "dispatch_id":boundary["dispatch_id"],"intent_digest":boundary["intent_digest"],
              "native_owner":boundary["native_owner"],"native_lifecycle":chain,
              "baseline":boundary["baseline"],"cause":statement.get("cause"),
              "source_evidence":statement.get("source_evidence"),
              "task_execution_absent":True,"workspace_unchanged":True,
              "transient":True}
    if (statement!=expected or any(statement.get(key) is not True for key in
            ("task_execution_absent","workspace_unchanged","transient"))
            or not isinstance(statement.get("cause"),str) or statement["cause"] not in CAUSES):
        reject("Signed infrastructure statement differs from exact invocation or classification")
    sources=statement["source_evidence"]
    if not isinstance(sources,list) or not sources or len(sources)>16:
        reject("Independent retained infrastructure source evidence required")
    seen=set()
    for source in sources:
        raw=pointer(root,workflow,source,json=False,historical=historical)
        if not raw or source["sha256"] in seen:
            reject("Empty or duplicate infrastructure source evidence")
        seen.add(source["sha256"])
    baseline=pointer(root,workflow,boundary["baseline"],historical=historical)
    if live and not baseline_matches(root,baseline,controls):
        reject("Infrastructure exemption requires exact unchanged workspace baseline")
    return statement
