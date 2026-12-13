"""S (`knowledge-core/flex-v2`) correction lineage: one pure, ordered fold.

The fold derives root spend, open roots, slot/workflow spend, observation
window and stop reasons from verified evidence only; it never trusts supplied
totals and never dispatches, grants or writes state. Boundary reservations and
settlements are derived from the already verified closed records, so every
settlement path (including recovery) is counted exactly once. Operator
decisions, grants and replacements come from an immutable hash-linked chain of
`knowledge-core-correction-event/v1` evidence headed by `correction_head`.
Nested correction children (`correction_lineage` rows) fold at their pinned
head position under the same rules, so every physical correction is charged
once; a replacement is one logical correction in either settled disposition.
"""
from copy import deepcopy
import json
import re

from check_knowledge_targets import CheckError, canonical_digest, digest_bytes, strict_json

EVENT_CONTRACT = "knowledge-core-correction-event/v1"
DECISION_CONTRACT = "knowledge-core-correction-decision/v1"
REPLACEMENT_CONTRACT = "knowledge-core-decision-replacement/v1"
SETTLEMENT_CONTRACT = "knowledge-core-replacement-settlement/v1"
DISPOSITIONS = ("applied", "validated_failed")
CHILD_BOUNDARY = "knowledge-core-correction-boundary/v1"
CHILD_RESOLUTION = "knowledge-core-correction/v1"
CHILD_OUTCOMES = ("corrected", "correction_failed", "correction_not_started")
CAUSAL_EVIDENCE = ("delta", "rule_region", "before_check", "after_check")
WORKFLOW_KEY = "max_recovery_dispatches_per_workflow"
DECISION_KINDS = ("classification", "continuation", "defer", "redirect")
KINDS = DECISION_KINDS + ("extension", "replacement", "reserve", "settle")
RELATIONS = ("independent", "fallout", "uncertain", "recurrence", "split", "merge")
SUBJECT_KINDS = ("obligation", "artifact")
CATEGORIES = ("initial", "task_retry", "correction", "infrastructure", "no_start")
SLOT_COUNTER = {"task_retry": "task_retries", "correction": "corrections",
                "infrastructure": "infrastructure", "no_start": "no_start"}
# Frame fields shared by every event, decision, grant and replacement receipt.
FRAME = ("workflow_id", "request_id", "policy_digest", "prior_head", "after", "history_digest",
         "state", "stage_entry", "intent_digest", "slot_id", "role", "dispatch_id",
         "root_ids", "stop_reasons")
EVENT_FIELDS = frozenset((("contract", "sequence", "previous_digest", "event_id", "parent_dispatch_id",
                           "kind", "payload", "payload_digest", "evidence") + FRAME))
MAX_CHAIN = 4096
HEX = re.compile(r"[0-9a-f]{64}")


def invalid(message):
    raise CheckError("correction_lineage_invalid", message)


def canonical_bytes(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def event_digest(event):
    """Digest of the canonical immutable event bytes (the head pointer's SHA-256)."""
    return digest_bytes(canonical_bytes(event))


def is_pointer(value):
    return (isinstance(value, dict) and set(value) == {"ref", "sha256"}
            and isinstance(value["ref"], str) and bool(value["ref"].strip())
            and isinstance(value["sha256"], str) and bool(HEX.fullmatch(value["sha256"])))


def root_id(rule_code, subject_kind, subject_id):
    """Stable root identity from the normalized rule and original subject."""
    return canonical_digest([rule_code, subject_kind, subject_id])


def window_id(workflow, window):
    return canonical_digest([workflow, window])


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _sorted_ids(value):
    return (isinstance(value, list) and all(isinstance(v, str) and v for v in value)
            and value == sorted(set(value)))


def _require_s(policy):
    from knowledge_retry_policy import CONTRACT_V2
    if not isinstance(policy, dict) or policy.get("contract") != CONTRACT_V2:
        invalid("Correction lineage requires the S retry policy")


def _new(policy):
    _require_s(policy)
    return {"workflow_id": policy["workflow_id"], "roots": {}, "aliases": {}, "dispatches": {},
            "slot_spend": {}, "workflow_spend": 0, "window": 0, "streak": 0, "latched": False,
            "limits": {"root": {}, "workflow": {}, "slot": {}}, "last_extension": None,
            "deferred": [], "redirects": 0, "replacements": [], "sequence": 0, "head": None,
            "after": 0, "request_ids": set(), "event_ids": set()}


def _wf_limit(policy, st, key):
    return st["limits"]["workflow"].get(key, policy["effective"][key])


def _root_cap(policy, st, rid):
    return st["limits"]["root"].get(rid, _wf_limit(policy, st, "max_root_rounds"))


def slot_limits(policy, st_limits, slot, role):
    from knowledge_retry_policy import limits
    return {**limits(policy, role), **st_limits["slot"].get(slot, {})}


def _open_roots(st):
    return sorted(rid for rid, r in st["roots"].items() if r["status"] == "open")


def _pending_checkpoints(policy, st):
    checkpoint = _wf_limit(policy, st, "root_checkpoint")
    return sorted(rid for rid, r in st["roots"].items()
                  if r["status"] == "open" and not r["acked"]
                  # Equal checkpoint and cap coalesce into the exhaustion stop.
                  and checkpoint < _root_cap(policy, st, rid) and len(r["charged"]) >= checkpoint)


def _stops(policy, st):
    stops = set()
    if st["workflow_spend"] >= _wf_limit(policy, st, WORKFLOW_KEY):
        stops.add("workflow_exhausted")
    if any(r["status"] == "open" and len(r["charged"]) >= _root_cap(policy, st, rid)
           for rid, r in st["roots"].items()):
        stops.add("root_exhausted")
    if _pending_checkpoints(policy, st):
        stops.add("root_checkpoint")
    if st["latched"]:
        stops.add("no_progress")
    return sorted(stops)


def _view(policy, st):
    """JSON-safe projection; the only shape consumers and validators read."""
    return {
        "workflow_id": st["workflow_id"], "sequence": st["sequence"], "head_digest": st["head"],
        "after": st["after"],
        "roots": {rid: {"status": r["status"], "rounds": len(r["charged"]),
                        "cap": _root_cap(policy, st, rid), "acked": r["acked"],
                        "parents": list(r["parents"]), "aliases": sorted(r["aliases"]),
                        "charged": list(r["charged"])}
                  for rid, r in sorted(st["roots"].items())},
        "open_roots": _open_roots(st),
        "root_spend": {rid: len(r["charged"]) for rid, r in sorted(st["roots"].items())},
        "slot_spend": deepcopy(st["slot_spend"]),
        "workflow_spend": st["workflow_spend"],
        "pending": [d for d, v in st["dispatches"].items() if not v["settled"]],
        "dispatches": list(st["dispatches"]),
        "window": st["window"], "window_id": window_id(st["workflow_id"], st["window"]),
        "stop_reasons": _stops(policy, st),
        "pending_checkpoint_root_ids": _pending_checkpoints(policy, st),
        "streak": st["streak"], "latched": st["latched"],
        "limits": deepcopy(st["limits"]), "last_extension": st["last_extension"],
        "deferred": deepcopy(st["deferred"]), "deferred_keys": [i["key"] for i in st["deferred"]],
        "replacements": deepcopy(st["replacements"]), "actions": _actions(st),
    }


def _actions(st):
    """Purpose of the one charged action that may follow each reserved dispatch.

    A dormant (unsettled) parent is followed by its next nested correction child; a
    settled one by the typed retry its own verified resolution allows. An accepted
    predecessor can only be followed by targeted correction work.
    """
    from knowledge_retry_policy import allocation_category
    targeted = bool(_open_roots(st))
    result = {}
    for did, entry in st["dispatches"].items():
        if not entry["settled"]:
            category = "correction"
        else:
            previous = entry.get("resolution") or {}
            category = "correction" if previous.get("outcome") == "accepted" else allocation_category(previous, targeted)
        result[did] = {"slot_id": entry["slot"], "role": entry["role"], "category": category}
    return result


def decision_owner(records, pending):
    """Slot, role and dispatch a decision binds to: the claimed dormant parent, else the last settled one."""
    boundary = pending if pending is not None else (records[-1][0] if records else None)
    return {name: boundary.get(name) if boundary else None for name in ("slot_id", "role", "dispatch_id")}


def action_capacity(policy, view, owner):
    """Slot capacity of the one action following `owner`, or None when no verified dispatch binds it."""
    action = view["actions"].get(owner.get("dispatch_id"))
    if owner.get("slot_id") is None or action is None:
        return None
    if (action["slot_id"], action["role"]) != (owner["slot_id"], owner.get("role")):
        invalid("Decision owner differs from its verified dispatch")
    from knowledge_retry_policy import s_slot_capacity
    return s_slot_capacity(policy, {"slot_id": action["slot_id"], "role": action["role"],
                                    "category": action["category"], "targeted_roots": list(view["open_roots"])}, view)


def action_stops(policy, view, owner):
    """Sorted applicable root, window and total reasons plus that action's own slot stops."""
    capacity = action_capacity(policy, view, owner)
    return sorted(set(view["stop_reasons"]) | set(capacity["stops"] if capacity else ()))


def _canonical_roots(st, ids):
    """Resolve aliases to live canonical roots; unknown identity is a refusal."""
    result = set()
    def visit(rid, seen):
        if rid in seen:
            invalid("Cyclic root alias")
        if rid in st["aliases"]:
            for parent in st["aliases"][rid]:
                visit(parent, seen | {rid})
        elif rid in st["roots"]:
            result.add(rid)
        else:
            invalid("Unknown root identity")
    for rid in ids:
        visit(rid, frozenset())
    return sorted(result)


def blocking(policy, projection, category, roots):
    """Stops that forbid this charged action; empty when it may be admitted."""
    stops = set()
    if category != "initial" and projection["workflow_spend"] >= _limit_from(policy, projection, WORKFLOW_KEY):
        stops.add("workflow_exhausted")
    if category == "correction":
        if projection["latched"]:
            stops.add("no_progress")
        for rid in roots:
            root = projection["roots"].get(rid)
            if root is None or root["status"] != "open":
                invalid("Targeted root is not open")
            if root["rounds"] >= root["cap"]:
                stops.add("root_exhausted")
            if rid in projection["pending_checkpoint_root_ids"]:
                stops.add("root_checkpoint")
    return sorted(stops)


def _limit_from(policy, projection, key):
    return projection["limits"]["workflow"].get(key, policy["effective"][key])


def _reserve(policy, st, boundary):
    did, slot, role = boundary.get("dispatch_id"), boundary.get("slot_id"), boundary.get("role")
    reservation = boundary.get("retry_reservation")
    if not (_text(did) and _text(slot) and _text(role) and isinstance(reservation, dict)
            and reservation.get("category") in CATEGORIES):
        invalid("Reservation lacks verified dispatch identity or purpose")
    if did in st["dispatches"]:
        invalid("Repeated dispatch reservation")
    category = reservation["category"]
    targeted = boundary.get("targeted_roots", [])
    if not _sorted_ids(targeted) or (targeted and category not in ("correction", "infrastructure", "no_start")):
        invalid("Targeted roots must be sorted distinct IDs on a corrective or carried purpose")
    roots = _canonical_roots(st, targeted)
    if roots != list(targeted):
        invalid("Targeted roots must name live canonical roots")
    view = _view(policy, st)
    # Slot and workflow bounds belong to retry accounting; the fold enforces the
    # causal-root and observation stops it alone can derive.
    stops = [s for s in blocking(policy, view, category, roots) if s != "workflow_exhausted"]
    if stops:
        invalid("Dispatch reserved while blocked: " + ",".join(stops))
    counts = st["slot_spend"].setdefault(slot, {"dispatches": 0, "executions": 0, "reserved": 0, "corrections": 0,
                                                "task_retries": 0, "infrastructure": 0, "no_start": 0})
    counts["dispatches"] += 1
    counts["reserved"] += 1
    if category in SLOT_COUNTER:
        counts[SLOT_COUNTER[category]] += 1
    if category != "initial":
        st["workflow_spend"] += 1
    if category == "correction":
        for rid in roots:
            st["roots"][rid]["charged"].append(did)
    st["dispatches"][did] = {"slot": slot, "role": role, "category": category, "roots": roots,
                             "before_open": len(_open_roots(st)), "settled": False, "settlement": None}


def _progress(policy, st, before_open):
    """One progress observation: count distinct open roots after the settlement."""
    after_open = len(_open_roots(st))
    floor = policy["effective"]["min_open_roots"]
    if before_open >= floor and after_open >= floor and after_open >= before_open:
        st["streak"] += 1
    else:
        st["streak"] = 0
    if st["streak"] >= _wf_limit(policy, st, "max_no_progress_rounds"):
        st["latched"] = True


def _settle(policy, st, resolution, kind=None):
    from knowledge_retry_policy import settlement
    did = resolution.get("dispatch_id") if isinstance(resolution, dict) else None
    entry = st["dispatches"].get(did)
    if entry is None or entry["settled"]:
        invalid("Settlement lacks a unique outstanding reservation")
    kind = kind or settlement(resolution)
    counts = st["slot_spend"][entry["slot"]]
    counts["reserved"] -= 1
    if kind == "execution":
        counts["executions"] += 1
    entry["settled"], entry["settlement"], entry["resolution"] = True, kind, deepcopy(resolution)
    # Only a performed targeted repair is a progress observation; infrastructure,
    # veto and replay never advance the streak.
    if entry["category"] == "correction" and kind == "execution":
        # An accepted targeted result is the verified resolution of its roots.
        if resolution.get("outcome") == "accepted":
            for rid in entry["roots"]:
                if st["roots"][rid]["status"] == "open":
                    st["roots"][rid]["status"] = "closed"
        _progress(policy, st, entry["before_open"])


def _normalize_text(text):
    return " ".join(text.lower().split())


def _require_independent(st, data):
    """An independent root needs its own diagnosis and causal evidence against every live root.

    Evidence is compared by content digest, so a renamed reference never
    separates two roots; shared or missing support joins the prior root instead.
    """
    diagnosis = _normalize_text(data["diagnosis"])
    for rid, live in st["roots"].items():
        if live["status"] != "open":
            continue
        if live["diagnosis"] == diagnosis:
            invalid("Independent root shares the diagnosis of live root " + rid)
        shared = [name for name in CAUSAL_EVIDENCE if live["evidence"][name] == data[name]["sha256"]]
        if shared:
            invalid("Independent root shares causal evidence with live root " + rid + ": " + ",".join(shared))


def _check_pointers(value, names):
    for name in names:
        if not is_pointer(value.get(name)):
            invalid("Decision data requires evidence pointer " + name)


def verify_causal_evidence(resolve, data):
    """Every causal proof must resolve inside the workflow to bytes matching its pinned digest.

    Proof may be opaque, so the injected reader's `raw` byte reader is preferred;
    a pure-fold resolver without one still verifies the digest while parsing.
    Missing, foreign or altered proof refuses before it can separate any root.
    """
    if not isinstance(data, dict):
        invalid("Classification data fields differ")
    _check_pointers(data, CAUSAL_EVIDENCE)
    reader = getattr(resolve, "raw", None) or resolve
    for name in CAUSAL_EVIDENCE:
        try:
            reader(data[name])
        except CheckError:
            raise
        except (OSError, ValueError, TypeError) as error:
            invalid("Causal evidence " + name + " is unreadable: " + str(error))


def _classify(policy, st, data):
    keys = {"rule_code", "subject_kind", "subject_id", "diagnosis", "relation", "parent_root_ids",
            "delta", "rule_region", "before_check", "after_check"}
    if not isinstance(data, dict) or set(data) != keys:
        invalid("Classification data fields differ")
    rule = data["rule_code"]
    if not _text(rule) or rule != rule.strip().lower():
        invalid("Rule code must be nonblank and normalized")
    if (data["subject_kind"] not in SUBJECT_KINDS or not _text(data["subject_id"])
            or not _text(data["diagnosis"]) or data["relation"] not in RELATIONS
            or not _sorted_ids(data["parent_root_ids"])):
        invalid("Classification subject, diagnosis, relation or parents invalid")
    _check_pointers(data, ("delta", "rule_region", "before_check", "after_check"))
    rid = root_id(rule, data["subject_kind"], data["subject_id"])
    relation, parents = data["relation"], data["parent_root_ids"]
    if _canonical_roots(st, parents) != parents:
        invalid("Parent roots must be live canonical roots")
    def make(charged):
        st["roots"][rid] = {"rule_code": rule, "subject_kind": data["subject_kind"],
                            "subject_id": data["subject_id"], "status": "open", "parents": list(parents),
                            "aliases": set(), "charged": charged, "acked": False,
                            "diagnosis": _normalize_text(data["diagnosis"]),
                            "evidence": {name: data[name]["sha256"] for name in CAUSAL_EVIDENCE}}
    def union():
        merged = []
        for parent in parents:
            merged.extend(d for d in st["roots"][parent]["charged"] if d not in merged)
        return merged
    if relation == "independent":
        # Independence needs demonstrated evidence and no ancestry.
        if parents or rid in st["roots"] or rid in st["aliases"]:
            invalid("Independent root cannot name parents or an existing root")
        _require_independent(st, data)
        make([])
    elif relation in ("fallout", "uncertain"):
        if not parents or rid in st["roots"] or st["aliases"].get(rid, parents) != parents:
            invalid("Fallout or uncertainty must join prior roots")
        st["aliases"][rid] = list(parents)
        for parent in parents:
            st["roots"][parent]["aliases"].add(rid)
    elif relation == "recurrence":
        root = st["roots"].get(rid)
        if root is None or root["status"] not in ("closed", "deferred") or parents not in ([], [rid]):
            invalid("Recurrence requires a closed or deferred prior root")
        root["status"], root["acked"] = "open", False
    elif relation == "split":
        if not parents or rid in st["roots"] or rid in st["aliases"]:
            invalid("Split requires parents and a new subject")
        make(union())
    else:
        if len(parents) < 2 or rid in st["roots"] or rid in st["aliases"]:
            invalid("Merge requires two or more parents and a new subject")
        make(union())
        for parent in parents:
            st["roots"][parent]["status"] = "merged"
            st["aliases"][parent] = [rid]


def _acknowledge(policy, st, data_window, covered):
    if data_window != window_id(st["workflow_id"], st["window"]):
        invalid("Decision window differs from the current observation window")
    pending = _pending_checkpoints(policy, st)
    if not st["latched"] and not pending:
        invalid("No latched stop to acknowledge")
    if covered != pending:
        invalid("Decision must cover exactly the pending checkpoints")
    for rid in pending:
        st["roots"][rid]["acked"] = True
    st["latched"], st["streak"] = False, 0
    st["window"] += 1


def _defer(st, data):
    items = data.get("items") if isinstance(data, dict) and set(data) == {"items"} else None
    if not isinstance(items, list) or not items:
        invalid("Defer requires a nonempty item list")
    fields = {"gate", "cycle", "boundary", "obligation_id", "category", "impact", "owner",
              "revisit_condition", "proof"}
    for item in items:
        if (not isinstance(item, dict) or set(item) != fields or not _text(item["gate"])
                or type(item["cycle"]) is not int or item["cycle"] < 0
                or any(not _text(item[f]) for f in ("obligation_id", "category", "impact", "owner", "revisit_condition"))):
            invalid("Deferred item fields differ")
        _check_pointers(item, ("boundary", "proof"))
        key = canonical_digest([st["workflow_id"], item["gate"], item["cycle"], item["boundary"]["sha256"],
                                item["obligation_id"], item["proof"]["sha256"]])
        if all(old["key"] != key for old in st["deferred"]):
            st["deferred"].append({**deepcopy(item), "key": key})
        for root in st["roots"].values():
            if root["status"] == "open" and root["subject_kind"] == "obligation" and root["subject_id"] == item["obligation_id"]:
                root["status"] = "deferred"


def _redirect(data):
    if (not isinstance(data, dict) or set(data) != {"target_state", "target_role", "route_evidence"}
            or not _text(data["target_state"]) or not _text(data["target_role"])):
        invalid("Redirect data fields differ")
    _check_pointers(data, ("route_evidence",))


def _grant(policy, st, receipt, resolve):
    from knowledge_retry_extension import validate_s_extension
    confirmation = resolve(receipt.get("confirmation")) if is_pointer(receipt.get("confirmation")) else None
    changes = validate_s_extension(policy, _view(policy, st), receipt, confirmation)
    for change in changes:
        scope, ident, key, new = change["scope"], change["id"], change["key"], change["new"]
        if scope == "root":
            st["limits"]["root"][ident] = new
        elif scope == "workflow":
            st["limits"]["workflow"][key] = new
        else:
            st["limits"]["slot"].setdefault(ident, {})[key] = new
    for rid in receipt["checkpoint_root_ids"]:
        st["roots"][rid]["acked"] = True
    # A raised root cap uncovers a checkpoint that was coalesced into the exhaustion stop the
    # user just answered; that approval also acknowledges it, so exactly one action follows.
    raised = {c["id"] for c in changes if c["scope"] == "root"}
    for rid in _pending_checkpoints(policy, st):
        if rid in raised:
            st["roots"][rid]["acked"] = True
    st["latched"], st["streak"] = False, 0
    st["window"] += 1
    st["last_extension"] = canonical_digest(receipt)


def replacement_disposition(event, payload, resolve):
    """Settled disposition of a replacement event and its retained settlement receipt.

    `applied` events carry exactly the replacement and optional approval and
    notice as evidence; a `validated_failed` event adds one settlement receipt
    binding the request, the original and the validator's failure.
    """
    base = 1 + (payload.get("approval") is not None) + (payload.get("notification") is not None)
    evidence = event["evidence"]
    if len(evidence) == base:
        return "applied", None
    if len(evidence) != base + 1:
        invalid("Replacement evidence differs from its receipt")
    settlement = resolve(evidence[-1])
    failure = settlement.get("failure") if isinstance(settlement, dict) else None
    if (not isinstance(settlement, dict)
            or set(settlement) != {"contract", "workflow_id", "request_id", "original_digest", "disposition", "failure"}
            or settlement["contract"] != SETTLEMENT_CONTRACT or settlement["disposition"] != "validated_failed"
            or settlement["workflow_id"] != event["workflow_id"] or settlement["request_id"] != event["request_id"]
            or settlement["original_digest"] != payload.get("original_digest")
            or not isinstance(failure, dict) or set(failure) != {"code", "message"}
            or not _text(failure["code"]) or not _text(failure["message"])):
        invalid("Replacement settlement differs from its request")
    return "validated_failed", settlement


def replacement_blockers(policy, projection, slot, role, rid):
    """Stops that forbid charging one more logical correction for a replacement."""
    stops = set()
    if projection["workflow_spend"] >= _limit_from(policy, projection, WORKFLOW_KEY):
        stops.add("workflow_exhausted")
    if projection["latched"]:
        stops.add("no_progress")
    root = projection["roots"].get(rid)
    if root is not None:
        if root["rounds"] >= root["cap"]:
            stops.add("root_exhausted")
        if rid in projection["pending_checkpoint_root_ids"]:
            stops.add("root_checkpoint")
    if slot is not None:
        cap = slot_limits(policy, projection["limits"], slot, role)["max_delivery_corrections"]
        if (projection["slot_spend"].get(slot) or {}).get("corrections", 0) + 1 > cap:
            stops.add("slot_exhausted")
    return sorted(stops)


def _replace(policy, st, event, payload, resolve):
    """One logical orchestrator correction, charged once in either disposition: one workflow
    total, one round on its root, one correction on the original decision's slot, one progress
    observation; no role runs, so no dispatch or execution is reserved."""
    disposition, _ = replacement_disposition(event, payload, resolve)
    roots = _canonical_roots(st, [payload.get("root_id")]) if _text(payload.get("root_id")) else []
    if len(roots) != 1:
        invalid("Replacement names an unknown or ambiguous root")
    slot = event["slot_id"]
    blocked = replacement_blockers(policy, _view(policy, st), slot, event["role"], roots[0])
    if blocked:
        invalid("Replacement charged while blocked: " + ",".join(blocked))
    before = len(_open_roots(st))
    st["workflow_spend"] += 1
    st["roots"][roots[0]]["charged"].append(event["event_id"])
    if slot is not None:
        counts = st["slot_spend"].setdefault(slot, {
            "dispatches": 0, "executions": 0, "reserved": 0, "corrections": 0,
            "task_retries": 0, "infrastructure": 0, "no_start": 0})
        counts["corrections"] += 1
    _progress(policy, st, before)
    st["replacements"].append({"request_id": event["request_id"], "disposition": disposition})


def _child(policy, st, parent, row):
    """Reserve (and, once settled, settle) one nested correction child exactly once."""
    identity = ("slot_id", "role", "state", "intent_digest")
    if any(row[name] != parent.get(name) for name in identity):
        invalid("Correction child differs from its parent slot, role, state or intent")
    boundary = {"dispatch_id": row["dispatch_id"], "slot_id": row["slot_id"], "role": row["role"],
                "retry_reservation": {"category": "correction"}, "targeted_roots": row["roots"]}
    _reserve(policy, st, boundary)
    if row["outcome"] is not None:
        # A verified absence retains the dispatch charge but spends no execution.
        kind = "verified_no_start" if row["outcome"] == "correction_not_started" else "execution"
        _settle(policy, st, {"dispatch_id": row["dispatch_id"], "outcome": row["outcome"]}, kind)


def _frame_matches(event, receipt):
    return all(receipt.get(name) == event[name] for name in FRAME)


def _apply_event(policy, st, event, resolve, *, explicit_dispatch):
    kind = event["kind"]
    payload = resolve(event["payload"])
    if canonical_digest(payload) != event["payload_digest"]:
        invalid("Event payload digest differs from resolved evidence")
    if kind in DECISION_KINDS:
        if (not isinstance(payload, dict) or payload.get("contract") != DECISION_CONTRACT
                or payload.get("kind") != kind or not _frame_matches(event, payload)
                or payload.get("evidence") != event["evidence"]
                or not (payload.get("approval") is None or is_pointer(payload["approval"]))):
            invalid("Decision receipt differs from its event")
        data = payload.get("data")
        if kind == "classification":
            verify_causal_evidence(resolve, data)
            _classify(policy, st, data)
        elif kind == "continuation":
            if (not isinstance(data, dict) or set(data) != {"window_id", "checkpoint_root_ids"}
                    or not _sorted_ids(data["checkpoint_root_ids"])):
                invalid("Continuation data fields differ")
            _acknowledge(policy, st, data["window_id"], data["checkpoint_root_ids"])
            owner = {name: event[name] for name in ("slot_id", "role", "dispatch_id")}
            if {"root_exhausted", "workflow_exhausted", "slot_exhausted"} & set(action_stops(policy, _view(policy, st), owner)):
                raise CheckError("correction_grant_required", "Exhausted limits need an approved increase, not acknowledgment")
        elif kind == "defer":
            _defer(st, data)
        else:
            _redirect(data)
            st["redirects"] += 1
    elif kind == "extension":
        if not isinstance(payload, dict) or not _frame_matches(event, payload):
            invalid("Extension receipt differs from its event")
        _grant(policy, st, payload, resolve)
    elif kind == "replacement":
        if (not isinstance(payload, dict) or payload.get("contract") != REPLACEMENT_CONTRACT
                or not _frame_matches(event, payload)):
            invalid("Replacement receipt differs from its event")
        _replace(policy, st, event, payload, resolve)
    elif not explicit_dispatch:
        invalid("Reservations and settlements derive from verified boundary records")
    elif kind == "reserve":
        _reserve(policy, st, payload)
    else:
        _settle(policy, st, payload)


def _check_frame(policy, st, event, index, previous, records, explicit_dispatch):
    if not isinstance(event, dict) or set(event) != EVENT_FIELDS or event["contract"] != EVENT_CONTRACT:
        invalid("Correction event fields differ")
    if (event["workflow_id"] != st["workflow_id"] or event["policy_digest"] != canonical_digest(policy)
            or event["sequence"] != index or event["kind"] not in KINDS
            or not _text(event["event_id"]) or not _text(event["request_id"])
            or event["event_id"] in st["event_ids"] or event["request_id"] in st["request_ids"]):
        invalid("Correction event identity, sequence or policy differs")
    if index == 1:
        if event["prior_head"] is not None or event["previous_digest"] is not None:
            invalid("Genesis event cannot name a predecessor")
    elif (not is_pointer(event["prior_head"]) or event["prior_head"]["sha256"] != event["previous_digest"]
            or event["previous_digest"] != event_digest(previous)):
        invalid("Correction event is not linked to the prior head")
    after = event["after"]
    if (type(after) is not int or after < st["after"] or not isinstance(event["history_digest"], str)
            or not HEX.fullmatch(event["history_digest"]) or type(event["stage_entry"]) is not int
            or not all(_text(event[f]) for f in ("state", "intent_digest"))
            or any(event[f] is not None and not _text(event[f]) for f in ("slot_id", "role", "dispatch_id", "parent_dispatch_id"))
            or not _sorted_ids(event["root_ids"]) or not _sorted_ids(event["stop_reasons"])
            or not isinstance(event["evidence"], list) or not all(is_pointer(p) for p in event["evidence"])
            or not is_pointer(event["payload"])):
        invalid("Correction event frame is malformed")
    if records is not None:
        if after > len(records) or event["history_digest"] != canonical_digest(records[:after]):
            invalid("Correction event differs from the settled record prefix")
    owner = {name: event[name] for name in ("slot_id", "role", "dispatch_id")}
    entry = st["dispatches"].get(event["dispatch_id"])
    if not explicit_dispatch and (entry is not None and not entry["settled"]) != (event["parent_dispatch_id"] is not None):
        invalid("Correction event parent differs from the dormant owner it was decided for")
    if event["parent_dispatch_id"] is not None and event["parent_dispatch_id"] != event["dispatch_id"]:
        invalid("Correction event parent must be its own owner")
    # The frame states the action-specific frontier the decision was made against.
    if event["root_ids"] != _open_roots(st) or event["stop_reasons"] != action_stops(policy, _view(policy, st), owner):
        invalid("Correction event frontier differs from the verified fold")


def project(policy, records, events, resolve=None, *, pending=None, explicit_dispatch=False, children=None):
    """Fold verified boundary records and the decision chain into one projection.

    `records` are closed `(boundary, resolution)` pairs, `pending` the armed
    boundary (no resolution yet). Decision events sit between records at their
    recorded `after` position. `resolve(P)` returns verified immutable bytes
    parsed as JSON; it is required whenever events exist.

    `children` maps a parent dispatch to its verified nested correction rows
    (`read_children`). A child folds after its parent's reservation and before
    the parent's settlement, and before the first event appended after the head
    it was armed against, so no later row reaches an earlier frontier.
    """
    st = _new(policy)
    if events and resolve is None:
        invalid("Event payload resolution requires a verified reader")
    children = children or {}
    if children and records is None:
        invalid("Correction children require verified boundary records")
    if records is not None:
        known = {b["dispatch_id"] for b, _ in records} | ({pending["dispatch_id"]} if pending else set())
        if set(children) - known:
            invalid("Correction lineage names a parent that is not a reserved dispatch")
    heads = {event_digest(e): n for n, e in enumerate(events, 1) if isinstance(e, dict)}
    positions = {}
    for parent, rows in children.items():
        last = 0
        for row in rows:
            # A boundary without a head field is positioned after every event.
            position = len(events) if "head" not in row else 0 if row["head"] is None else heads.get(row["head"]["sha256"])
            if position is None or position < last:
                invalid("Correction child is pinned to an unknown or out-of-order head")
            positions[row["dispatch_id"]] = last = position
    applied = 0
    reserved = set()
    done = {}
    def boundary_at(i):
        return records[i][0] if i < len(records) else pending
    def reserve_parent(i):
        if i not in reserved:
            _reserve(policy, st, boundary_at(i))
            reserved.add(i)
    def run_children(i, before):
        parent = boundary_at(i)
        rows = children.get(parent["dispatch_id"], [])
        count = done.get(parent["dispatch_id"], 0)
        while count < len(rows) and (before is None or positions[rows[count]["dispatch_id"]] < before):
            _child(policy, st, parent, rows[count])
            count += 1
        done[parent["dispatch_id"]] = count
    def advance(to):
        nonlocal applied
        while applied < to:
            reserve_parent(applied)
            run_children(applied, None)
            _settle(policy, st, records[applied][1])
            applied += 1
    previous = None
    for index, event in enumerate(events, 1):
        if not isinstance(event, dict):
            invalid("Correction event fields differ")
        if records is not None:
            advance(event["after"] if type(event.get("after")) is int and event["after"] <= len(records) else len(records))
            # A dormant parent that already has children armed before this event is reserved first.
            if applied < len(records) or pending is not None:
                rows = children.get(boundary_at(applied)["dispatch_id"], [])
                if rows and positions[rows[0]["dispatch_id"]] < index:
                    reserve_parent(applied)
                    run_children(applied, index)
        parent_id = event.get("parent_dispatch_id")
        if parent_id is not None and records is not None:
            # A decision on a dormant parent binds to that parent's own record prefix, after it was armed.
            owners = [b for b, _ in records] + ([pending] if pending is not None else [])
            where = [i for i, b in enumerate(owners) if b["dispatch_id"] == parent_id]
            if len(where) != 1 or event.get("after") != where[0]:
                invalid("Decision parent is not the dormant boundary at its record prefix")
            armed = owners[where[0]].get("correction_head")
            position = 0 if armed is None else heads.get(armed.get("sha256") if isinstance(armed, dict) else None)
            if "correction_head" in owners[where[0]] and (position is None or position >= index):
                invalid("Decision precedes the armed head of its dormant parent")
        _check_frame(policy, st, event, index, previous, records if not explicit_dispatch else None, explicit_dispatch)
        _apply_event(policy, st, event, resolve, explicit_dispatch=explicit_dispatch)
        st["sequence"], st["head"], st["after"] = index, event_digest(event), event["after"]
        st["event_ids"].add(event["event_id"])
        st["request_ids"].add(event["request_id"])
        previous = event
    if records is not None:
        advance(len(records))
        if pending is not None:
            reserve_parent(len(records))
            run_children(len(records), None)
    return _view(policy, st)


def fold_events(policy, events, resolve=None):
    """Fold an explicit ordered event sequence, including reserve/settle kinds."""
    return project(policy, None, list(events), resolve, explicit_dispatch=True)


def record_event(policy, events, event, resolve=None):
    """Validate one append against the verified prefix; return the new projection.

    Equivalent to `fold_events` over the extended sequence. An exact duplicate
    is inert; reuse of an event identity with different bytes is a conflict.
    """
    events = list(events)
    for old in events:
        if old.get("event_id") == event.get("event_id") or old.get("request_id") == event.get("request_id"):
            if old != event:
                invalid("Event identity reused with different content")
            return fold_events(policy, events, resolve)
    return fold_events(policy, [*events, event], resolve)


def frontier(policy, records, events, resolve=None, *, pending=None, children=None):
    """Frame values for the next decision: head, root IDs and action-specific stop reasons."""
    view = project(policy, records, events, resolve, pending=pending, children=children)
    return {"sequence": view["sequence"] + 1, "previous_digest": view["head_digest"],
            "root_ids": view["open_roots"],
            "stop_reasons": action_stops(policy, view, decision_owner(records or [], pending)),
            "window_id": view["window_id"], "after": view["after"]}


def read_chain(root, workflow, k, *, historical=False):
    """Read the head-linked immutable event chain and its payload resolver."""
    from knowledge_core import pointer
    def resolve(value):
        if not is_pointer(value):
            invalid("Event evidence requires an immutable pointer")
        return pointer(root, workflow, value, historical=historical)
    def raw(value):
        if not is_pointer(value):
            invalid("Event evidence requires an immutable pointer")
        return pointer(root, workflow, value, json=False, historical=historical)
    resolve.raw = raw
    events, seen = [], set()
    head = k.get("correction_head")
    while head is not None:
        if not is_pointer(head) or head["sha256"] in seen or len(events) >= MAX_CHAIN:
            invalid("Correction head chain is malformed")
        seen.add(head["sha256"])
        raw = pointer(root, workflow, head, json=False, historical=historical)
        event = strict_json(raw, head["ref"], "correction_lineage_invalid")
        if raw != canonical_bytes(event):
            invalid("Correction event bytes are not canonical")
        events.append(event)
        head = event.get("prior_head") if isinstance(event, dict) else None
    events.reverse()
    return events, resolve


def read_children(root, workflow, k, *, historical=False):
    """Verified nested correction rows by parent dispatch, from the immutable child evidence.

    Each row must be the contiguous charged index of its parent, a child
    boundary of this workflow bound to that parent and slot, and, once
    settled, one resolution naming exactly that boundary and index.
    """
    from knowledge_core import pointer
    result = {}
    lineage = k.get("correction_lineage", {})
    if not isinstance(lineage, dict):
        invalid("Correction lineage rows are malformed")
    for parent, rows in lineage.items():
        if not isinstance(rows, list):
            invalid("Correction lineage rows are malformed")
        normalized = []
        for index, row in enumerate(rows, 1):
            if (not isinstance(row, dict) or not set(row) <= {"index", "boundary", "resolution"}
                    or row.get("index") != index or not is_pointer(row.get("boundary"))):
                invalid("Correction lineage row is not the contiguous charged index")
            boundary = pointer(root, workflow, row["boundary"], historical=historical)
            if (not isinstance(boundary, dict) or boundary.get("contract") != CHILD_BOUNDARY
                    or boundary.get("workflow_id") != workflow or boundary.get("parent_dispatch_id") != parent
                    or boundary.get("index") != index or boundary.get("dispatch_id") != f"{parent}-c{index}"
                    or not all(_text(boundary.get(name)) for name in ("slot_id", "role", "state", "intent_digest"))
                    or not _sorted_ids(boundary.get("root_ids"))):
                invalid("Correction child differs from its parent or charged index")
            outcome = None
            if row.get("resolution") is not None:
                if not is_pointer(row["resolution"]):
                    invalid("Correction settlement pointer is malformed")
                value = pointer(root, workflow, row["resolution"], historical=historical)
                if (not isinstance(value, dict) or value.get("contract") != CHILD_RESOLUTION
                        or value.get("workflow_id") != workflow or value.get("boundary") != row["boundary"]
                        or value.get("dispatch_id") != parent or value.get("index") != index
                        or value.get("outcome") not in CHILD_OUTCOMES):
                    invalid("Correction settlement differs from its child boundary")
                outcome = value["outcome"]
            entry = {"dispatch_id": boundary["dispatch_id"], "index": index, "slot_id": boundary["slot_id"],
                     "role": boundary["role"], "state": boundary["state"],
                     "intent_digest": boundary["intent_digest"], "roots": boundary["root_ids"], "outcome": outcome}
            if "correction_head" in boundary:
                entry["head"] = boundary["correction_head"]
                if entry["head"] is not None and not is_pointer(entry["head"]):
                    invalid("Correction child head is malformed")
            normalized.append(entry)
        if normalized:
            result[parent] = normalized
    return result


def pending_boundary(root, workflow, k, *, historical=False):
    """The one armed boundary (dispatch or review) whose reservation is unresolved, or None."""
    from knowledge_core import pointer
    active = [k[key] for key in ("outstanding_boundary", "expected_review") if k.get(key)]
    return pointer(root, workflow, active[0], historical=historical) if active else None


def verify_state(root, workflow, k, policy, records, *, pending=None, historical=False):
    """Live and historical reader: chain, records, grants and debt must agree."""
    events, resolve = read_chain(root, workflow, k, historical=historical)
    children = read_children(root, workflow, k, historical=historical)
    view = project(policy, records, events, resolve, pending=pending, children=children)
    extensions = [e["payload"] for e in events if e["kind"] == "extension"]
    if extensions != k.get("retry_extensions", []):
        invalid("Retry extension pointers differ from the correction chain")
    # The complete ordered, first-key-deduplicated rows must match; an implied projection may not be absent.
    cached = k.get("deferred_obligations", [])
    if not isinstance(cached, list) or canonical_digest(cached) != canonical_digest(view["deferred"]):
        invalid("Deferred obligation projection differs from the correction chain")
    if not events and ("deferred_obligations" in k or k.get("retry_extensions")):
        invalid("Implied correction head is missing")
    return view
