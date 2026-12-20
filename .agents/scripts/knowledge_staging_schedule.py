"""Exact-approved append-only PRE reservations, independent of retry budgets."""
from copy import deepcopy
import json
import re

from check_knowledge_targets import (CheckError, canonical_digest,
                                     UNIT_SCHEDULE_CONTRACT, unit_schedule)

CONTRACT="knowledge-staging-amendment/v1"
APPROVAL="knowledge-staging-amendment-approval/v1"
FIELDS={"contract","workflow_id","intent","prior_schedule_digest","new_schedule",
        "previous_amendment","after_boundary_count","boundary_prefix_digest",
        "entry_sequence","history_digest","intent_provenance","authorization","reason","approval"}


def reject(message):
    raise CheckError("staging_amendment_invalid",message)


UNIT_SCHEDULE_FIELDS = {"contract", "writer_unit_id", "allowed_before_writer_units",
                        "allowed_before_writer_checkpoints", "must_reconcile_by"}
UNIT_DEADLINE = "IMPLEMENTATION_EXIT"
EARLY_CHECKPOINTS = ("PREPARE_CODEBASE", "PRE_IMPLEMENT_TESTING")


def unit_schedule_error(message):
    raise CheckError("unit_staging_invalid", message)


def validate_unit_schedule(value):
    """Versioned planning format, never reinterpret a legacy dispatch ID."""
    from knowledge_execution_units import IDENTIFIER
    if not unit_schedule(value) or set(value) != UNIT_SCHEDULE_FIELDS:
        unit_schedule_error("Expected exact logical unit schedule v2 fields")
    writer = value["writer_unit_id"]
    earlier = value["allowed_before_writer_units"]
    checkpoints = value["allowed_before_writer_checkpoints"]
    if (not isinstance(writer, str) or not IDENTIFIER.fullmatch(writer)
            or writer.upper() in EARLY_CHECKPOINTS
            or not isinstance(earlier, list)
            or any(not isinstance(uid, str) or not IDENTIFIER.fullmatch(uid)
                   or uid.upper() in EARLY_CHECKPOINTS for uid in earlier)
            or len({uid.casefold() for uid in earlier}) != len(earlier)
            or writer.casefold() in {uid.casefold() for uid in earlier}
            or not isinstance(checkpoints, list)
            or any(not isinstance(cp, str) or cp not in EARLY_CHECKPOINTS for cp in checkpoints)
            or checkpoints != [cp for cp in EARLY_CHECKPOINTS if cp in checkpoints]
            or value["must_reconcile_by"] != UNIT_DEADLINE):
        unit_schedule_error("Invalid writer, earlier units, checkpoints or supported deadline")
    return value


def unit_plan_feasibility(schedule, projection, targets, changes, *, preparation_required):
    """Check necessary fresh-plan deferral feasibility before any approval.

    This MVP retains the existing aggregate single-writer reconciliation gate.
    The schedule references only checked units and fixed earlier stage
    checkpoints; it does not reserve attempts, grant dispatch, or migrate debt.
    """
    from check_knowledge_targets import INDEX
    validate_unit_schedule(schedule)
    if not isinstance(projection, dict) or not projection.get("units"):
        unit_schedule_error("Logical schedule requires an explicit checked execution-unit projection")
    if not (targets or changes):
        unit_schedule_error("Logical schedule requires declared knowledge obligations")
    units = {row["unit_id"]: row for row in projection["units"]}
    writer_id = schedule["writer_unit_id"]
    writer = units.get(writer_id)
    earlier = set(schedule["allowed_before_writer_units"])
    if (writer is None or not writer["required"]
            or (writer["state"], writer["role"]) != ("IMPLEMENTATION", "implementer")):
        unit_schedule_error("Designated writer must be a mandatory approved implementation unit")
    if not earlier <= units.keys():
        unit_schedule_error("Earlier unit is not present in the checked projection")
    expected_checkpoints = list(EARLY_CHECKPOINTS if preparation_required else EARLY_CHECKPOINTS[1:])
    if schedule["allowed_before_writer_checkpoints"] != expected_checkpoints:
        unit_schedule_error("Schedule must cover the actual required PRE checkpoints")
    def ancestors(uid):
        result = set()
        remaining = list(units[uid]["dependencies"])
        while remaining:
            dep = remaining.pop()
            if dep not in units or dep == uid:
                unit_schedule_error("Invalid dependency graph for logical schedule")
            if dep not in result:
                result.add(dep)
                remaining.extend(units[dep]["dependencies"])
        return result
    if not ancestors(writer_id) <= earlier:
        unit_schedule_error("Every writer dependency must have approved pre-writer deferral")
    for uid in sorted(earlier):
        if not ancestors(uid) <= earlier:
            unit_schedule_error("Earlier unit dependency would cross the writer deadline: " + uid)
    required_paths = {target["doc"] for target in targets.values()}
    if changes:
        required_paths.add(INDEX)
    if not required_paths <= set(writer["paths"]):
        unit_schedule_error("Writer scope misses declared obligation paths: "
                            + ", ".join(sorted(required_paths - set(writer["paths"]))))
    return {"contract": UNIT_SCHEDULE_CONTRACT,
            "schedule_digest": canonical_digest(schedule),
            "projection_digest": projection["units_digest"],
            "writer_unit_id": writer_id,
            "required_writer_paths": sorted(required_paths),
            "must_reconcile_by": UNIT_DEADLINE,
            "activation_authorized": False}


def validate_schedule(value):
    if (not isinstance(value,dict) or set(value)!={"writer_dispatch_id","before_writer_dispatch_ids"}
            or not isinstance(value["before_writer_dispatch_ids"],list)):
        reject("Expected exact staging schedule shape")
    ids=[value["writer_dispatch_id"],*value["before_writer_dispatch_ids"]]
    if (any(not isinstance(x,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",x) for x in ids)
            or len(ids)!=len(set(ids))):
        reject("Schedule IDs must be exact distinct dispatch identities")
    return value


def plan_reservation_issue(targets,changes,schedule,*,fresh,harness=False,before_writer_count=1):
    """Legacy dispatch-ID schedule feasibility, without inventing task identity.

    Every fresh v6 delivery crosses PRE before implementation. A nonempty
    declaration creates aggregate obligations; no capture/no debt is exempt.
    Revision debt cannot be inferred from declaration alone. Preserve the
    pinned harness rule for target-bearing revisions until unit-aware planning.
    """
    if fresh and (targets or changes):
        if not schedule or len(schedule["before_writer_dispatch_ids"])<before_writer_count:
            return ("Pending capture requires approved earlier PRE dispatch reservation and a designated writer before plan approval; "
                    f"required earlier reservations: {before_writer_count}")
        validate_schedule(schedule)
    elif harness and targets and not schedule:
        return "Harness capture targets require a staging schedule before PRE"
    return None


def revision_reservation_issue(schedule,pending,used_ids,*,before_writer_count):
    """Check necessary future capacity without guessing the legacy dispatch IDs.

    A revision may keep fulfilled declarations without reserving fictional
    work. If debt exists, a named writer must not already be consumed; PRE
    routes additionally require enough unused earlier IDs after the consumed
    ordered prefix. Immediate remediation can settle directly without staging.
    """
    if not pending:
        return None
    if not schedule:
        return ("Revision has outstanding knowledge and requires a future PRE reservation and writer"
                if before_writer_count else None)
    validate_schedule(schedule)
    used=set(used_ids)
    writer=schedule["writer_dispatch_id"]
    earlier=schedule["before_writer_dispatch_ids"]
    if writer in used:
        return "Revision has outstanding knowledge but the designated writer identity is already consumed"
    frontier=max((i for i,did in enumerate(earlier) if did in used),default=-1)
    if sum(did not in used for did in earlier[frontier+1:])<before_writer_count:
        return "Revision has outstanding knowledge but insufficient unused ordered PRE reservations"
    return None


def dispatch_authority(schedule, boundary):
    """Return (kind, identity) from checked boundary, not physical retry ID.

    Legacy membership retains its original physical-ID semantics.
    v2 callers must first verify the unit projection and derived slot.
    This selector is not permission to spawn or accept debt.
    """
    if not schedule:
        return None, None
    did = boundary.get("dispatch_id")
    if not unit_schedule(schedule):
        if did == schedule["writer_dispatch_id"]:
            return "writer", did
        if did in schedule["before_writer_dispatch_ids"]:
            return "earlier", did
        return None, None
    validate_unit_schedule(schedule)
    uid = boundary.get("execution_unit_id")
    stage, role = boundary.get("state"), boundary.get("role")
    if stage == "IMPLEMENTATION":
        from knowledge_execution_units import IDENTIFIER
        if (not isinstance(uid, str) or not IDENTIFIER.fullmatch(uid)
                or role != "implementer" or boundary.get("slot_version") != 2):
            unit_schedule_error("Logical staging requires verified implementation unit identity")
        repair=boundary.get("unit_post_repair")
        if repair is not None:
            if (not isinstance(repair,dict) or repair.get("contract")!="knowledge-unit-post-repair/v1"
                    or type(repair.get("entry_sequence")) is not int
                    or repair["entry_sequence"]<=0):
                unit_schedule_error("Malformed logical POST repair identity")
            return "repair", "repair:unit:" + uid
        if uid == schedule["writer_unit_id"]:
            return "writer", "unit:" + uid
        if uid in schedule["allowed_before_writer_units"]:
            return "earlier", "unit:" + uid
    elif uid is not None:
        unit_schedule_error("Unexpected implementation unit identity outside IMPLEMENTATION")
    elif stage in schedule["allowed_before_writer_checkpoints"]:
        expected = "implementer" if stage == "PREPARE_CODEBASE" else "tester"
        if role != expected:
            unit_schedule_error("Logical checkpoint role differs from approved stage")
        return "earlier", "checkpoint:" + stage
    return None, None


def staging_slot(schedule, boundary):
    return dispatch_authority(schedule, boundary)[1]


def deferral_allowed(schedule, boundary):
    return (boundary.get("state") != "TESTING"
            and dispatch_authority(schedule, boundary)[0] == "earlier")


def writer_accepted(schedule, records, intent_digest=None):
    if not schedule:
        return False
    return any(dispatch_authority(schedule, old)[0] == "writer"
               and result.get("outcome") == "accepted"
               and (not unit_schedule(schedule) or old.get("intent_digest") == intent_digest)
               for old, result in records)


LOGICAL_MIGRATION_CONTRACT = "knowledge-pre-unit-debt-migration/v1"


def logical_migration(plan):
    proof = (plan or {}).get("unit_revision")
    return proof if isinstance(proof,dict) and "logical_debt_migration" in proof else None


def validate_migration(intent, schedule, migration):
    """Validate the versioned anchor; callers independently rederive its provenance."""
    previous=intent.get("previous_intent_digest")
    if previous is None:
        if migration is not None:
            unit_schedule_error("Fresh logical intent cannot carry a migration proof")
        return None
    anchor=migration.get("logical_debt_migration") if isinstance(migration,dict) else None
    if (not isinstance(anchor,dict) or set(anchor)!={"contract","schedule_digest","declaration_digest",
                "planned_paths","pending","registry_identity","registry_digest","snapshot_digest","fulfilled_docs"}
            or anchor.get("contract")!=LOGICAL_MIGRATION_CONTRACT or not unit_schedule(schedule)
            or migration.get("contract")!="knowledge-pre-unit-revision/v1"
            or migration.get("previous_intent")!={"ref":intent.get("previous_intent_ref"),"sha256":previous}
            or migration.get("previous_result")!={"ref":intent.get("previous_result_ref"),
                                                  "sha256":intent.get("previous_result_digest")}
            or anchor.get("schedule_digest")!=canonical_digest(schedule)
            or anchor.get("declaration_digest")!=intent.get("declaration_digest")
            or anchor.get("registry_digest")!=intent.get("transition_registry_digest")
            or anchor.get("registry_identity")!=canonical_digest(intent.get("transition_registry"))
            or anchor.get("fulfilled_docs")!=intent.get("fulfilled_docs")
            or not isinstance(anchor.get("planned_paths"),list)
            or any(not isinstance(path,str) for path in anchor["planned_paths"])
            or not set(anchor["planned_paths"])<=set(intent["planned_paths"])
            or not isinstance(anchor.get("snapshot_digest"),str)
            or not re.fullmatch(r"[0-9a-f]{64}",anchor["snapshot_digest"])
            or not isinstance(anchor.get("pending"),list) or not anchor["pending"]
            or any(not isinstance(key,list) or len(key)!=3 or any(not isinstance(x,str) for x in key)
                   for key in anchor["pending"])):
        unit_schedule_error("Logical revision requires exact approved migration anchor")
    return anchor


def verify_migration_preflight(anchor, preflight, *, snapshot=None):
    """Before the first new-intent result, preserve the exact old checked frontier."""
    if anchor is None:
        return
    if ([list(key) for key in sorted(_debt_keys(preflight.get("pending"),set(anchor["planned_paths"])))]
            !=anchor["pending"]
            or canonical_digest(preflight.get("actual_registry"))!=anchor["registry_identity"]
            or preflight.get("registry_digest")!=anchor["registry_digest"]
            or (snapshot is not None and snapshot!=anchor["snapshot_digest"])):
        unit_schedule_error("Logical migration preflight differs from retained predecessor debt and workspace")


def verify_migration_baseline(anchor, preflight, baseline, intent):
    """Reconstruct the prior snapshot from the first new immutable dispatch baseline.

    A sparse baseline that cannot prove every changed file identity is refused.
    No current Git lookup is used to invent missing historical entries.
    """
    if anchor is None:
        return
    from knowledge_execution_units import _file_identity
    paths=preflight.get("changed_paths")
    entries=baseline.get("entries") if isinstance(baseline,dict) else None
    if (not isinstance(paths,list) or any(not isinstance(path,str) for path in paths)
            or len(set(paths))!=len(paths) or not set(paths)<=set(anchor["planned_paths"])
            or not isinstance(entries,dict)
            or any(path not in entries or (entries[path] is not None and not _file_identity(entries[path]))
                   for path in paths)):
        unit_schedule_error("Logical migration baseline lacks exact retained changed-path identities")
    snapshot=canonical_digest({"files":{path:entries[path] for path in sorted(paths)},
        "registry":preflight.get("registry_digest"),"accuracy_docs":intent["accuracy_docs"]})
    verify_migration_preflight(anchor,preflight,snapshot=snapshot)


def split_migration_prefix(migration, records, digest):
    """Retain an exact, contiguous PRE-only prefix across explicit approvals.

    The plan/provenance reader separately rederives each predecessor proof.
    A repeated migration pins the immediate previous proof digest, never
    accepts a new arbitrary historical prefix or an allocated unit.
    """
    count=migration.get("closed_count")
    previous=migration.get("previous_intent",{}).get("sha256")
    chain=migration.get("previous_migration_digest")
    if (type(count) is not int or not 0<count<=len(records)
            or not isinstance(previous,str) or not re.fullmatch(r"[0-9a-f]{64}",previous)
            or previous==digest or canonical_digest(records[:count])!=migration.get("closed_digest")
            or any(b.get("execution_unit_id") or b.get("state") not in EARLY_CHECKPOINTS
                   for b,_ in records[:count])):
        unit_schedule_error("Logical migration differs from exact pre-allocation predecessor frontier")
    intents=[]
    for b,_ in records[:count]:
        prior=b.get("intent_digest")
        if not isinstance(prior,str) or not re.fullmatch(r"[0-9a-f]{64}",prior) or prior==digest:
            unit_schedule_error("Logical migration contains an invalid predecessor identity")
        if not intents or intents[-1]!=prior:
            if prior in intents:
                unit_schedule_error("Logical migration revisits a superseded intent")
            intents.append(prior)
    if (intents[-1]!=previous
            or (len(intents)>1 and (not isinstance(chain,str) or not re.fullmatch(r"[0-9a-f]{64}",chain)))
            or (len(intents)==1 and "previous_migration_digest" in migration)
            or any(b.get("intent_digest")!=digest for b,_ in records[count:])):
        unit_schedule_error("Logical migration predecessor order or immediate lineage differs")
    return records[:count],records[count:]


def check_unit_frontier(schedule, boundary, records, *, migration=None, s=False):
    """Fresh-intent v2 order; a failed writer closes the earlier frontier.

    On S only, an earlier implementation unit stays eligible after the writer: it may
    carry no debt then (`post_writer_assessment` / `post_writer_stop`). Checkpoints keep their deadline.
    Retry limits and predecessor checks remain in the existing slot guard.
    Writer retries never have deferral authority. Records must be committed.
    """
    kind, identity = dispatch_authority(schedule, boundary)
    digest = boundary.get("intent_digest")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        unit_schedule_error("Logical staging requires exact intent identity")
    if migration is not None:
        _,records=split_migration_prefix(migration,records,digest)
    if any(old.get("intent_digest") != digest for old, _ in records):
        unit_schedule_error("Logical staging cannot cross intent revisions without retained lineage")
    writer_seen = any(dispatch_authority(schedule, old)[0] == "writer" for old, _ in records)
    if kind == "repair":
        repair=boundary["unit_post_repair"]
        if (not writer_accepted(schedule,records,digest)
                or type(boundary.get("entry_sequence")) is not int
                or boundary["entry_sequence"]<repair["entry_sequence"]
                or not any(b.get("state")=="TESTING" and b.get("entry_sequence",0)<repair["entry_sequence"]
                           and e.get("outcome")=="failed" and e.get("receipt")==repair.get("failure_receipt")
                           for b,e in records)):
            unit_schedule_error("Logical POST repair lacks accepted writer and exact failed test frontier")
        return
    if kind == "earlier" and writer_seen and not (s and identity.startswith("unit:")):
        raise CheckError("earlier_after_writer_deadline", "Earlier logical checkpoint after writer attempt")
    if kind == "earlier" and identity.startswith("checkpoint:"):
        stage = boundary["state"]
        for old, _ in records:
            other = old.get("state")
            if (other == "IMPLEMENTATION" or
                    other in EARLY_CHECKPOINTS and EARLY_CHECKPOINTS.index(other) > EARLY_CHECKPOINTS.index(stage)):
                raise CheckError("schedule_order_violation", "Earlier logical checkpoint is behind the stage frontier")
    if (kind is None and boundary["state"] in
            ("IMPLEMENTATION", "TESTING", "CODE_REVIEW", "REMEDIATION")
            and not writer_accepted(schedule, records, digest)):
        raise CheckError("staging_deadline_reached", "Successful designated writer required before later work")


def required_earlier_units(plan, schedule):
    """Include optional earlier units on a mandatory unit's dependency path."""
    from knowledge_execution_units import by_id
    validate_unit_schedule(schedule)
    units = by_id(plan)
    earlier = set(schedule["allowed_before_writer_units"])
    if not earlier <= units.keys() or schedule["writer_unit_id"] not in units:
        unit_schedule_error("Writer frontier requires approved unit projection")
    required = {uid for uid, unit in units.items() if unit["required"]}
    remaining = list(required)
    while remaining:
        for dep in units[remaining.pop()]["dependencies"]:
            if dep not in units:
                unit_schedule_error("Writer frontier has unknown dependency")
            if dep not in required:
                required.add(dep)
                remaining.append(dep)
    return sorted(required & earlier)


def require_writer_frontier(root, state, plan, schedule, boundary, records, *, historical=False,
                            settling=False):
    """A writer must not permanently strand required pre-writer work."""
    if not unit_schedule(schedule):
        return
    kind,_=dispatch_authority(schedule,boundary)
    if kind not in ("writer","repair"):
        return
    from knowledge_execution_units import satisfied_receipts, _s
    uid=boundary.get("execution_unit_id")
    required = required_earlier_units(plan, schedule)
    if kind=="writer" and _s(state):
        # S: the writer waits for its own dependencies; the aggregate still requires every mandatory unit.
        from knowledge_execution_units import by_id, dependency_closure
        units=by_id(plan)
        required=sorted(dependency_closure(units,units[uid]["dependencies"]))
        if not required:
            return
    if kind=="repair":
        if uid in schedule["allowed_before_writer_units"]:
            return
        if uid!=schedule["writer_unit_id"]:
            required=sorted(set(required)|{schedule["writer_unit_id"]})
    # Reuse the exact receipt/freshness checks, not an accepted outcome flag.
    satisfied_receipts(root, state, plan, records, boundary["intent_digest"],
                       required, historical=historical,
                       target_unit=boundary.get("execution_unit_id"),
                       active_boundary=boundary if settling or historical else None)


UNIT_DEBT_CONTRACT = "knowledge-unit-debt/v1"


def _debt_keys(value, paths):
    """Only recognized actual outstanding knowledge obligations are deferrable."""
    from check_knowledge_targets import INDEX, is_domain_doc, pending_keys
    if not isinstance(value, list):
        unit_schedule_error("Logical debt must be an explicit obligation list")
    for item in value:
        if (not isinstance(item, dict) or set(item) != {"code", "capability", "path", "detail"}
                or not isinstance(item["capability"], str) or not item["capability"]
                or not isinstance(item["path"], str) or item["path"] not in paths
                or not isinstance(item["detail"], str) or not item["detail"]
                or not ((item["code"] == "registry_operation_pending" and item["path"] == INDEX)
                        or (item["code"] == "target_doc_pending" and is_domain_doc(item["path"])))):
            unit_schedule_error("Logical debt contains a nondeferrable or unapproved obligation")
    keys = pending_keys(value)
    if len(keys) != len(value):
        unit_schedule_error("Logical debt contains repeated obligations")
    return keys


POST_WRITER_DEBT = "post_writer_knowledge_debt"


def post_writer_unit(schedule, boundary, records, *, s):
    """S only: an approved earlier IMPLEMENTATION unit, or its verified POST repair, after the intent's accepted writer.

    Membership comes from the approved schedule and the verified unit ID, never from ordinals or a claimed repair.
    """
    if not s or not unit_schedule(schedule) or boundary.get("state") != "IMPLEMENTATION":
        return False
    kind, _ = dispatch_authority(schedule, boundary)
    return (kind in ("earlier", "repair")
            and boundary.get("execution_unit_id") in schedule["allowed_before_writer_units"]
            and writer_accepted(schedule, records, boundary.get("intent_digest")))


def failed_observation(exc, phase):
    """The original failure as an assessment observation, or None for an error without an `observation` tag.

    Two origins tag it (never inferred from code, text or traceback): the engine returned findings, or a live S
    read failed. A live failure keeps the findings/pending rows collected before it, so status is `failed` for
    findings beyond pending, else `pending`, else `unavailable` (first read), never `clean`; `error` is the
    original code and detail. No row is synthesized for a check the failure prevented.
    """
    seen = getattr(exc, "observation", None)
    if seen is None:
        return None
    findings, pending = seen["findings"], seen["pending"]
    # Pending rows promoted to findings by a no-pending phase are not a failure of their own.
    extra = [item for item in findings if item not in pending]
    return {"phase": phase, "status": "failed" if extra else "pending" if pending else "unavailable",
            "pending": pending, "findings": findings, "error": {"code": exc.code, "detail": str(exc)}}


def post_writer_assessment(schedule, boundary, records, observation, *, boundary_ref=None, preflight_ref=None,
                           preflight_pending=()):
    """S G-1 stop for an earlier unit after the accepted writer: read-only, never BLOCKED, a grant or an unlock.

    `observation` is {phase, status: clean|pending|failed|unavailable, pending, findings, error}. Returns None
    when the unit is not applicable or nothing is outstanding; an unavailable observation is never clean.
    """
    if not post_writer_unit(schedule, boundary, records, s=True):
        return None
    obligations = []
    for item in [*observation["findings"], *preflight_pending, *observation["pending"]]:
        if item not in obligations:
            obligations.append(item)
    if not obligations and observation["status"] not in ("failed", "unavailable"):
        return None
    digest = boundary.get("intent_digest")
    writer = next(((old, result) for old, result in records if old.get("intent_digest") == digest
                   and dispatch_authority(schedule, old)[0] == "writer" and result.get("outcome") == "accepted"), None)
    named = ", ".join(sorted(f"{item['code']}:{item['path']}" for item in obligations)) or (
        "observation " + observation["status"] + (": " + observation["error"]["code"] if observation["error"] else ""))
    return {"code": POST_WRITER_DEBT, "unit": boundary.get("execution_unit_id"),
            "obligations": obligations,
            "evidence": {"writer": {"dispatch": writer[0]["dispatch_id"], "dispatch_ref": writer[0].get("dispatch"),
                                    "result_receipt": writer[1].get("receipt")},
                         "boundary": boundary_ref, "preflight": preflight_ref,
                         # A preflight-phase observation is the preflight itself (failed/unavailable never clean).
                         "preflight_status": ("pending" if preflight_pending else
                                              observation["status"] if observation["phase"] == "preflight" else "clean"),
                         "observation": observation},
            "safe_options": ["grant", "redirect", "replan", "cancel"],
            "diagnostic": (f"Unit {boundary.get('execution_unit_id')} leaves knowledge debt after the accepted writer ({named}). "
                           "Stop and ask: offer an applicable grant, redirect, replan or cancellation; none waives evidence, "
                           "reopens the accepted writer slot or authorizes a second writer. Owner recovery reconciles the boundary."),
            "blocked": False, "automatic_grant": False, "accepted_slot_unlocked": False}


def post_writer_stop(schedule, boundary, records, observation, *, s, **refs):
    """The refusal for `post_writer_assessment`, or None. The JSON assessment rides in the detail for string-only readers."""
    assessment = post_writer_assessment(schedule, boundary, records, observation, **refs) if s else None
    if assessment is None:
        return None
    exc = CheckError(POST_WRITER_DEBT, assessment["diagnostic"] + " Assessment: " + json.dumps(assessment, sort_keys=True))
    exc.assessment = assessment
    return exc


def unit_debt_checkpoint(intent, schedule, boundary, preflight, receipt, previous_ref, previous, *, ordinary_success,
                         migration=None, prior_records=(), s=False, boundary_ref=None):
    """Derive receipt-owned debt lineage from actual checked reconciliation.

    The existing reconciliation engine remains the source of obligation
    discovery, registry semantics and integrity checks. This proof does not
    authorize pending findings, failed-writer closure or activation. Callers
    must consume the pinned preflight and latest committed result, including
    unsuccessful ordinary results, not an agent-selected predecessor.
    """
    from check_knowledge_targets import RECONCILE_CONTRACT
    validate_unit_schedule(schedule)
    if intent.get("staging_schedule") != schedule or intent.get("enabled") is not True:
        unit_schedule_error("Logical debt requires approved enabled intent and exact schedule")
    anchor=validate_migration(intent,schedule,migration)
    kind, identity = dispatch_authority(schedule, boundary)
    digest = boundary.get("intent_digest")
    if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or type(ordinary_success) is not bool or receipt.get("ordinary_success") is not ordinary_success
            or boundary.get("staging_slot") != identity):
        unit_schedule_error("Logical debt boundary or ordinary outcome differs")
    paths = set(intent["planned_paths"])
    def checkpoint(value, phase):
        if (not isinstance(value, dict) or value.get("reconcile_contract") != RECONCILE_CONTRACT
                or value.get("runtime_gate") != "knowledge-runtime-gate/v1"
                or value.get("phase") != phase or value.get("workflow_id") != boundary["workflow_id"]
                or value.get("intent_digest") != digest or value.get("enabled") is not True
                or value.get("staging_schedule") != schedule or value.get("staging_amendment") is not None
                or value.get("transition_authorized") is not False or value.get("findings") != []):
            unit_schedule_error("Logical debt checkpoint identity or integrity differs")
        keys = _debt_keys(value.get("pending"), paths)
        expected = "ready" if phase == "preflight" else ("pending" if keys else "passed")
        if value.get("outcome") != expected:
            unit_schedule_error("Logical debt checkpoint outcome contradicts obligations")
        return keys
    before = checkpoint(preflight, "preflight")
    after = checkpoint(receipt, "result")
    if before or after:
        stop = post_writer_stop(schedule, boundary, prior_records,
                                {"phase": "result", "status": "pending", "pending": receipt.get("pending") or [],
                                 "findings": [], "error": None},
                                s=s, boundary_ref=boundary_ref, preflight_ref=boundary.get("preflight"),
                                preflight_pending=preflight.get("pending") or [])
        if stop:
            raise stop
    if receipt.get("dispatch_id") != boundary["dispatch_id"] or preflight.get("dispatch_id") is not None:
        unit_schedule_error("Logical debt checkpoint dispatch differs")
    if (previous_ref is None) != (previous is None):
        unit_schedule_error("Logical debt requires exact predecessor pointer and receipt")
    prior_sha = previous_ref["sha256"] if previous_ref else None
    if (preflight.get("latest_result_sha256") != prior_sha
            or receipt.get("latest_result_sha256") != prior_sha):
        unit_schedule_error("Logical debt predecessor differs from checked result lineage")
    if previous is None and anchor is not None:
        verify_migration_preflight(anchor,preflight)
    if previous is not None:
        prior = checkpoint(previous, "result")
        if before - prior or after - prior:
            raise CheckError("completed_obligation_rolled_back", "Fulfilled logical obligation is pending again")
        for current in (preflight,receipt):
            if ("actual_registry" in current and previous.get("actual_registry")==current["actual_registry"]
                    and previous.get("registry_digest")!=current.get("registry_digest")):
                raise CheckError("registry_conflict", "Registry bytes changed without semantic operation")
    if ("actual_registry" in receipt and preflight.get("actual_registry")==receipt["actual_registry"]
            and preflight.get("registry_digest")!=receipt.get("registry_digest")):
        raise CheckError("registry_conflict", "Registry bytes changed after preflight without semantic operation")
    if after - before:
        raise CheckError("completed_obligation_rolled_back", "Logical obligation reopened after preflight")
    if kind == "writer":
        issue = writer_scope_issue(schedule, preflight, boundary["dispatch_id"],
                                   boundary["state"], boundary["allowed_paths"], boundary=boundary)
        if issue:
            raise CheckError("pending_writer_scope_incomplete", issue)
    if after:
        if kind == "earlier":
            disposition = "deferred"
        elif kind == "writer" and not ordinary_success:
            # Unresolved writer debt is not deferral authority or unit success.
            disposition = "writer_failed_pending"
        else:
            raise CheckError("staging_deadline_reached", "Logical result cannot leave outstanding knowledge")
    else:
        disposition = "reconciled"
    if before and kind not in ("earlier", "writer"):
        raise CheckError("staging_deadline_reached", "Logical debt exceeds approved writer frontier")
    return {"contract": UNIT_DEBT_CONTRACT, "intent_digest": digest,
            "schedule_digest": canonical_digest(schedule), "staging_slot": identity,
            "slot_id": boundary["slot_id"], "attempt": boundary["attempt"],
            "dispatch_id": boundary["dispatch_id"], "preflight": deepcopy(boundary["preflight"]),
            "previous_result": deepcopy(previous_ref), "ordinary_success": ordinary_success,
            "pending_before": [list(key) for key in sorted(before)],
            "pending_after": [list(key) for key in sorted(after)],
            "disposition": disposition,
            **({"migration_digest":canonical_digest(migration)} if anchor is not None and previous is None else {})}


def pending_reservation_issue(schedule,preflight,did,stage,*,boundary=None):
    """Use actual preflight debt and the same deferral eligibility as result."""
    if not (preflight.get("pending") or preflight.get("outcome")=="pending"):
        return None
    if stage=="TESTING":
        return f"Pending preflight dispatch {did}: final TESTING cannot defer knowledge; reconcile the designated writer first"
    if unit_schedule(schedule):
        kind, _ = dispatch_authority(schedule, boundary or {"dispatch_id":did,"state":stage})
        if kind not in ("writer","earlier"):
            return f"Pending dispatch {did} lacks approved logical deferral or writer authority"
        return None
    if stage in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING"):
        if not schedule or did not in schedule["before_writer_dispatch_ids"]:
            return (f"Pending preflight dispatch {did} has no reservation; "
                    "reserve PRE retries before approval or publish an approved staging-schedule amendment")
    # IMPLEMENTATION/REMEDIATION can reconcile directly; scope feasibility
    # for a nondeferred writer is enforced by writer_scope_issue.
    return None


def writer_scope_issue(schedule,preflight,did,stage,scope,*,boundary=None):
    if stage not in ("IMPLEMENTATION","REMEDIATION"):
        return None
    pending=preflight.get("pending",[])
    if not pending:
        if preflight.get("outcome")=="pending":
            return "Pending writer preflight lacks explicit obligation paths"
        return None
    # Earlier IDs may leave debt only under the existing approved schedule.
    # The designated writer and any non-deferred implementer must settle it.
    if deferral_allowed(schedule, boundary or {"dispatch_id":did,"state":stage}):
        return None
    if unit_schedule(schedule) and dispatch_authority(schedule, boundary or {})[0] != "writer":
        return "Pending obligations require the approved logical writer"
    paths=set()
    for obligation in pending:
        if (not isinstance(obligation,dict)
                or obligation.get("code") not in ("registry_operation_pending","target_doc_pending")
                or not isinstance(obligation.get("path"),str) or not obligation["path"]):
            return "Pending writer preflight lacks explicit recognized obligation paths"
        paths.add(obligation["path"])
    missing=paths-set(scope)
    if missing:
        return "Pending writer scope does not cover required knowledge paths: "+", ".join(sorted(missing))
    return None


def additions(prior,new,boundaries):
    validate_schedule(prior)
    validate_schedule(new)
    if new["writer_dispatch_id"]!=prior["writer_dispatch_id"]:
        reject("Amendment cannot change designated writer")
    old=prior["before_writer_dispatch_ids"]
    future=new["before_writer_dispatch_ids"]
    if [did for did in future if did in old]!=old:
        reject("Amendment must preserve every old ID in original order")
    extra=[did for did in future if did not in old]
    if not extra:
        reject("Amendment requires nonempty unused PRE retry additions; existing IDs/no-op refused")
    used={b["dispatch_id"] for b in boundaries}
    if prior["writer_dispatch_id"] in used:
        reject("Writer deadline reached: "+prior["writer_dispatch_id"])
    if used.intersection(extra):
        reject("Added reservation already allocated: "+", ".join(sorted(used.intersection(extra))))
    consumed=[future.index(did) for did in used if did in old]
    if consumed and any(future.index(did)<=max(consumed) for did in extra):
        reject("New reservation cannot precede already-dispatched prefix")
    return extra


def read_chain(root,state,*,historical=False):
    """Replay immutable authority at exact boundary and ordinary-history frontiers."""
    from knowledge_core import pointer
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    refs=k.get("staging_amendments",[])
    if not isinstance(refs,list):
        reject("Invalid amendment pointer lineage")
    if not refs:
        return []
    boundary_refs=k.get("boundary_history",[])
    boundaries=[]
    for ref in boundary_refs:
        resolution=pointer(root,workflow,ref,historical=historical)
        boundaries.append(pointer(root,workflow,resolution["boundary"],historical=historical))
    history=state.get("history",[])
    result=[]
    schedules={}
    heads={}
    last_count=last_sequence=-1
    seen=set()
    intent_refs=[]
    active=k.get("intent")
    while active:
        if active in intent_refs:
            reject("Cyclic amendment intent lineage")
        intent_refs.append(active)
        value=pointer(root,workflow,active,historical=historical)
        active=({"ref":value["previous_intent_ref"],"sha256":value["previous_intent_digest"]}
                if value.get("previous_intent_ref") else None)
    for ref in refs:
        value=pointer(root,workflow,ref,historical=historical)
        legacy = (historical and state.get("current_state") in ("COMPLETED", "CANCELLED")
                  and "operation_head" not in state and "attempts" not in k
                  and isinstance(value, dict) and "owner" in value)
        fields = (FIELDS - {"intent_provenance", "authorization"}) | {"owner"} if legacy else FIELDS
        if (not isinstance(value,dict) or set(value)!=fields or value["contract"]!=CONTRACT
                or value["workflow_id"]!=workflow or ref["sha256"] in seen or value["intent"] not in intent_refs):
            reject("Invalid, foreign or repeated amendment record")
        seen.add(ref["sha256"])
        original=pointer(root,workflow,value["intent"],historical=historical)
        if original.get("workflow_id")!=workflow or original.get("contract")!="knowledge-intent/v2":
            reject("Amendment must bind an original workflow intent")
        digest=value["intent"]["sha256"]
        prior=schedules.get(digest,original.get("staging_schedule"))
        count=value["after_boundary_count"]
        sequence=value["entry_sequence"]
        if (type(count) is not int or not 0<=count<=len(boundaries) or count<last_count
                or type(sequence) is not int or not 0<=sequence<=len(history) or sequence<last_sequence
                or value["boundary_prefix_digest"]!=canonical_digest(boundary_refs[:count])
                or value["history_digest"]!=canonical_digest(history[:sequence])
                or value["previous_amendment"]!=heads.get(digest)
                or value["prior_schedule_digest"]!=canonical_digest(prior)):
            reject("Amendment prior schedule, pointer chain or chronology differs")
        if any(b.get("entry_sequence",0)>sequence for b in boundaries[:count]):
            reject("Amendment history prefix predates a consumed boundary")
        if count<len(boundaries) and boundaries[count].get("entry_sequence",0)<sequence:
            reject("Amendment cannot authorize a boundary in the past")
        if not isinstance(value["reason"],str) or not value["reason"].strip():
            reject("Explicit amendment reason required")
        if legacy:
            owner = value["owner"]
            if (not isinstance(owner, dict) or set(owner) != {"native_owner"}
                    or not isinstance(owner["native_owner"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", owner["native_owner"])
                    or not any(p.get("intent") == value["intent"] and p.get("native_owner") == owner["native_owner"]
                               for p in (pointer(root, workflow, ref, historical=True)
                                         for ref in k.get("intent_provenance", [])))):
                reject("Historical amendment differs from original owner and intent")
        else:
            from knowledge_operations import verify_authorization
            verify_authorization(workflow, value["authorization"])
            provenance=value["intent_provenance"]
            if (provenance not in k.get("intent_provenance",[])
                    or pointer(root,workflow,provenance,historical=historical).get("intent")!=value["intent"]):
                reject("Amendment differs from approved intent provenance")
        approval=pointer(root,workflow,value["approval"],historical=historical)
        body={key:item for key,item in value.items() if key!="approval"}
        if (not isinstance(approval,dict) or set(approval)!={"contract","confirmed","approval_ref","amendment"}
                or approval["contract"]!=APPROVAL or approval["confirmed"] is not True
                or not isinstance(approval["approval_ref"],str) or not approval["approval_ref"].startswith("user-approval:")
                or approval["amendment"]!=body):
            reject("Exact user approval of amendment body required; general plan approval is insufficient")
        additions(prior,value["new_schedule"],boundaries[:count])
        schedules[digest]=value["new_schedule"]
        heads[digest]=ref
        last_count,last_sequence=count,sequence
        result.append((ref,value))
    return result


def effective_schedule(root,state,intent,*,intent_ref=None,frontier=None,entry_sequence=None,historical=False):
    k=state["execution"]["project_knowledge"]
    target=intent_ref or k["intent"]
    count=len(k.get("boundary_history",[])) if frontier is None else frontier
    sequence=len(state.get("history",[])) if entry_sequence is None else entry_sequence
    schedule=intent.get("staging_schedule")
    head=None
    for ref,value in read_chain(root,state,historical=historical):
        if value["intent"]==target and value["after_boundary_count"]<=count and value["entry_sequence"]<=sequence:
            if unit_schedule(schedule) or unit_schedule(value["new_schedule"]):
                unit_schedule_error("Logical staging amendments require explicit debt revision lineage")
            schedule=value["new_schedule"]
            head=ref
    return deepcopy(schedule),head


def proposal(root,state,request):
    from knowledge_core import context,pointer
    from knowledge_operations import authorization
    from knowledge_provenance import check_live
    from knowledge_worktree import require_parent_idle
    from knowledge_request_validation import validate_request
    validate_request("amend-staging-schedule",request)
    k,intent,workflow=context(root,state)
    if unit_schedule(intent.get("staging_schedule")):
        unit_schedule_error("Logical staging amendments require explicit debt revision lineage")
    require_parent_idle(root,workflow)
    if any(k.get(key) for key in ("outstanding_boundary","expected_review","dispatch_claim","plan_control_window",
                                  "partial_recovery","correction_boundary","correction_claim")):
        reject("Amendment requires a settled idle pre-writer frontier")
    value=pointer(root,workflow,request["amendment"])
    if (value.get("intent")!=k["intent"] or value.get("intent_provenance")!=check_live(root,state,intent)
            or value.get("authorization")!=authorization(root,workflow,"amend-staging-schedule")
            or value.get("after_boundary_count")!=len(k.get("boundary_history",[]))
            or value.get("entry_sequence")!=len(state.get("history",[]))):
        reject("Amendment must bind current intent, operation and exact frontier")
    updated=deepcopy(k)
    updated.setdefault("staging_amendments",[]).append(request["amendment"])
    read_chain(root,{**state,"execution":{**state["execution"],"project_knowledge":updated}})
    return {"outcome":"staging_schedule_amended","project_knowledge":updated,"transition_authorized":False}
