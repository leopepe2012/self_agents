"""Append-only publication log of `execution.project_knowledge` and its pure fold (design §4.5).

Each CAS that changes knowledge state appends one atomic publication group; facts keep
their request order. The fold is the single reader of that log: it never mutates its
input and fails closed on a sequence gap or a malformed group.
"""
from __future__ import annotations

import copy
import re

from check_knowledge_targets import CheckError, canonical_digest, evidence_bytes, strict_json

PROJECTION_VERSION = 1
CONFIG_REF = ".agents/orchestration/orchestration.config.json"
# Budget of a workflow whose envelope is not installed yet; equals the shipped configuration.
DEFAULT_SLOT_ATTEMPTS = 5
ENVELOPE_FIELDS = ("projection_version", "slot_attempts", "publication_seq", "publications")
PUBLICATION_FIELDS = frozenset({"publication_seq", "operation_id", "request_digest", "phase", "facts"})
_DIGEST = re.compile(r"[0-9a-f]{64}")
_KIND = re.compile(r"[a-z][a-z0-9_-]*")
GRANT_KIND = "grant"
GRANT_CONTRACT = "knowledge-attempt-grant/v1"
# Integration receipt, its settlement and the replayable equal-tree proof of an `empty` settlement (§4.4).
RECEIPT_CONTRACT = "knowledge-integration-receipt/v1"
SETTLEMENT_CONTRACT = "knowledge-integration-settlement/v1"
EMPTY_PROOF_CONTRACT = "knowledge-empty-delta-proof/v1"
# Record of one `successor` correction (design §5.1).
SUCCESSOR_CONTRACT = "knowledge-successor/v1"
# Fact kinds the fold interprets, and the only record contract that makes such a fact one.
_CONTRACT_KINDS = {"receipt": RECEIPT_CONTRACT, "settlement": SETTLEMENT_CONTRACT, "successor": SUCCESSOR_CONTRACT}
# Settlements that hold only while the delivery they name does (§4.4).
_DELIVERY_SETTLEMENTS = frozenset({"delivered", "remediated"})
# Kinds of effective head a successor may correct (§5.1), keyed by root identity (`head_key`).
HEAD_KINDS = ("receipt", "evidence", "delivery")
# Authority-bearing kinds only the host links explicitly (CR-001). A request field of the same
# name is caller data: it is published as `request_<kind>`, which the fold never interprets.
HOST_KINDS = frozenset({"grant", "settlement", "successor", "receipt", "attempt", "control", "user_decision"})
REQUEST_KIND_PREFIX = "request_"
# Fact kinds that are never a business use (§5.4): they neither seal a correctable evidence head
# nor turn stale behind a correction. `native_*` lifecycle facts are controls too, and so are
# the renamed request kinds, exactly as before their rename.
UNSTALED_KINDS = frozenset({"control", "provenance", "grant", "user_decision", "decision", "budget", "successor",
                            "settlement", "attempt", "receipt", "proof", "consent", "claim", "lifecycle",
                            "operation"} | {REQUEST_KIND_PREFIX + kind for kind in HOST_KINDS})
# Store name of a grant record; only a consistency check against the verified record, never authority.
_GRANT_REF = re.compile(r"/core-grant-([0-9a-f]{64})-[0-9a-f]{64}\.json")


class ProjectionError(ValueError):
    pass


def configured_slot_attempts(root):
    """Read the only orchestration setting; callers pin it once at workflow creation."""
    config = strict_json(evidence_bytes(root, CONFIG_REF), CONFIG_REF, "orchestration_config_invalid")
    if not isinstance(config, dict) or set(config) != {"slot_attempts"}:
        raise CheckError("orchestration_config_invalid", "Configuration declares only slot_attempts")
    value = config["slot_attempts"]
    if not _positive(value):
        raise CheckError("orchestration_config_invalid", "slot_attempts must be a positive integer")
    return value


def envelope(slot_attempts):
    """Initial projection fields of a fresh workflow: pinned budget, no publication yet."""
    if not _positive(slot_attempts):
        raise ProjectionError("slot_attempts must be a positive integer")
    return {"projection_version": PROJECTION_VERSION, "slot_attempts": slot_attempts,
            "publication_seq": 0, "publications": []}


def has_envelope(k):
    return any(field in k for field in ENVELOPE_FIELDS)


def attempt_budget(k, work_id, before_seq=None, read=None):
    """Attempts one work may spend (design §4.2): pinned `slot_attempts` plus its grants.

    Allocation, live admission and historical replay all read this one value, so an
    occurrence change or intent revision never resets it. `before_seq` judges a recorded
    attempt at its publication frontier: only grants published before that sequence
    count, so a later grant never makes earlier over-budget history valid. `read(pointer)`
    returns verified retained JSON; a grant counts only once its record verifies (`_budget`).
    """
    if not has_envelope(k):
        return DEFAULT_SLOT_ATTEMPTS
    issues = envelope_errors(k)
    if issues:
        raise ProjectionError("; ".join(issues))
    budget = _budget(k, before_seq, read)
    return budget["slot_attempts"] + budget["grants"].get(work_id, 0)


def publication_frontier(k, ref):
    """Sequence of the first publication carrying the exact evidence pointer `ref`; None without a log.

    0 means no publication carries it, so it predates the log and every grant in it.
    """
    if not has_envelope(k):
        return None
    issues = envelope_errors(k)
    if issues:
        raise ProjectionError("; ".join(issues))
    for group in k["publications"]:
        if any(fact["ref"] == ref for fact in group["facts"]):
            return group["publication_seq"]
    return 0


def grant_store_kind(work_id):
    """Evidence kind of a grant record for one work digest (see `_GRANT_REF`)."""
    return GRANT_KIND + "-" + work_id


def _budget(k, before_seq=None, read=None):
    """Pinned budget plus one per verified `grant` fact; grants only ever add from their publication on.

    The log holds committed groups only. A grant counts once, after its record is read and
    proven to be the host's grant publication (`_grant_work`); without a reader any grant
    fact fails closed instead of being trusted by its file name.
    """
    grants, seen = {}, set()
    for group in k["publications"]:
        if before_seq is not None and group["publication_seq"] >= before_seq:
            break
        for fact in group["facts"]:
            if fact["kind"] != GRANT_KIND:
                continue
            if read is None:
                raise ProjectionError(f"Publication {group['publication_seq']} grant needs its verified record")
            work = _grant_work(group, fact, read)
            if (fact["ref"]["ref"], fact["ref"]["sha256"]) in seen:
                continue
            seen.add((fact["ref"]["ref"], fact["ref"]["sha256"]))
            grants[work] = grants.get(work, 0) + 1
    return {"slot_attempts": k["slot_attempts"], "grants": grants}


def _grant_work(group, fact, read):
    """Work digest of one verified host grant; refuses any grant fact the host did not publish.

    The record must be a grant of a work of its workflow, published by the operation that
    created it, in the exact host group `[grant, user_decision]` that binds its decision.
    """
    record = read(fact["ref"])
    work = record.get("work_id") if isinstance(record, dict) else None
    match = _GRANT_REF.search(fact["ref"]["ref"])
    valid = (isinstance(record, dict) and record.get("contract") == GRANT_CONTRACT
             and isinstance(work, list) and len(work) == 5 and isinstance(record.get("workflow_id"), str)
             and work[0] == record["workflow_id"] and record.get("slot_id") == canonical_digest(work)
             and match is not None and match[1] == record["slot_id"]
             and record.get("operation_id") == group["operation_id"]
             and group["operation_id"].startswith(record["workflow_id"] + ":")
             and group["facts"] == [{"kind": GRANT_KIND, "ref": fact["ref"]},
                                    {"kind": "user_decision", "ref": record.get("user_decision_ref")}])
    if not valid:
        raise ProjectionError(f"Publication {group['publication_seq']} grant is not a verified host grant")
    return record["slot_id"]


def spent(records):
    """Attempts of one work that consumed its budget (design §4.2).

    An attempt whose lifecycle reached open, terminal or interrupted is charged once.
    A proven `not_started` (native veto or unclaimed no-start) keeps its ordinal and
    costs nothing, so live admission and historical replay derive the same ordinal.
    """
    return sum(1 for _, resolution in records if resolution["outcome"] != "not_started")


def is_pristine(k):
    return not envelope_errors(k) and k["publication_seq"] == 0


def envelope_errors(k):
    """Structural issues of the log; an empty list means `fold` can read it."""
    missing = [field for field in ENVELOPE_FIELDS if field not in k]
    if missing:
        return ["Missing projection fields: " + ", ".join(missing)]
    issues = []
    if k["projection_version"] != PROJECTION_VERSION or isinstance(k["projection_version"], bool):
        issues.append(f"Unsupported projection_version {k['projection_version']!r}")
    if not _positive(k["slot_attempts"]):
        issues.append("slot_attempts must be a positive integer")
    publications = k["publications"]
    if not isinstance(publications, list):
        return issues + ["publications must be a list"]
    seen = set()
    for position, group in enumerate(publications, start=1):
        issue = _group_error(group, position)
        if issue:
            issues.append(issue)
            continue
        if group["operation_id"] in seen:
            issues.append(f"Publication {position} repeats operation {group['operation_id']!r}")
        seen.add(group["operation_id"])
    seq = k["publication_seq"]
    if not _count(seq) or seq != len(publications):
        issues.append(f"publication_seq {seq!r} differs from {len(publications)} publications")
    return issues


def fold(k, read=None):
    """Project the effective state in CAS order; the input is never modified.

    Kind-specific rules (heads, spend, debt, fences, ...) attach to this one fold; until a
    publisher records such facts the views stay at their initial value. Evidence is sealed
    by the first publication that references it and every later reference is a use. A
    `successor` invalidation withdraws its head (and a receipt's settlement) from then on.
    `read(pointer)` returns the verified JSON of retained evidence; without it the
    attempt-derived views (spend, occurrences) stay empty.
    """
    issues = envelope_errors(k)
    if issues:
        raise ProjectionError("; ".join(issues))
    facts, evidence, attempts, receipts, settlements = [], {}, {}, {}, {}
    receipt_refs, invalidated, stale, claimed = {}, {}, [], {}
    for group in k["publications"]:
        seq = group["publication_seq"]
        for position, fact in enumerate(group["facts"]):
            facts.append({"publication_seq": seq, "position": position,
                          "kind": fact["kind"], "ref": copy.deepcopy(fact["ref"])})
            key = (fact["ref"]["ref"], fact["ref"]["sha256"])
            seen = evidence.setdefault(key, {"ref": copy.deepcopy(fact["ref"]), "sealed_by": seq, "uses": []})
            if not seen["uses"] or seen["uses"][-1] != seq:
                seen["uses"].append(seq)
            if read is not None and fact["kind"] == "attempt":
                # Later lifecycle updates of one attempt replace its record but keep its claim order.
                record = read(fact["ref"])
                attempts[record["attempt_id"]] = record
                claimed.setdefault(record["attempt_id"], seq)
            elif read is not None and fact["kind"] in _CONTRACT_KINDS:
                # A fact kind only names the field that held the pointer: writer, lifecycle and
                # start receipts are `receipt` facts too. The record contract alone identifies
                # integration receipts, their settlements and successor records.
                record = read(fact["ref"])
                if not isinstance(record, dict) or record.get("contract") != _CONTRACT_KINDS[fact["kind"]]:
                    continue
                if fact["kind"] == "receipt":
                    if record["receipt_id"] not in receipts:
                        receipt_refs[record["receipt_id"]] = (copy.deepcopy(fact["ref"]), seq)
                    receipts[record["receipt_id"]] = record
                    continue
                if fact["kind"] == "settlement":
                    settlements[record["receipt_ref"]] = record
                    continue
                stale.extend(record.get("stale", []))
                if record["kind"] not in ("invalidate", "revert"):
                    continue
                # An invalidation withdraws the head from the effective set; physical history stays.
                target = record["target"]
                invalidated.setdefault(head_key(target), seq)
                if target["kind"] == "receipt":
                    # The receipt keeps its Git effect: only its settlement (and a linked delivery) goes.
                    withdrawn = settlements.pop(target["ref"], None)
                    if withdrawn is not None and isinstance(withdrawn.get("delivery_ref"), dict):
                        invalidated.setdefault(head_key({"kind": "delivery", "ref": withdrawn["delivery_ref"]}), seq)
    deliveries = {(item["ref"], item["sha256"]) for item in k.get("boundary_history", [])
                  if head_key({"kind": "delivery", "ref": item}) not in invalidated}
    outcomes = resolution_outcomes(k, read) if read is not None else {}
    spend, occurrences = _attempt_views(k, attempts.values(), read, claimed, outcomes)
    # Keyed by `receipt_id`: the last settlement of a receipt, only while it is effective.
    settlements = {rid: record for rid, record in settlements.items()
                   if effective_settlement(record, deliveries, read)}
    settled_ids = {receipts[rid]["attempt_id"] for rid in settlements if rid in receipts}
    heads = _heads(k, evidence, receipts, receipt_refs, settlements, invalidated, read)
    return {"projection_version": PROJECTION_VERSION, "publication_seq": k["publication_seq"],
            "budget": _budget(k, read=read),
            "heads": heads, "occurrences": occurrences, "spend": spend,
            "debt": open_debt(attempts.values(), outcomes, settled_ids), "fences": [],
            "receipts": receipts, "settlements": settlements, "settled": sorted(settled_ids),
            "invalidated": invalidated,
            "conflicts": [], "stale": stale, "cancel_plan": None, "maintenance": [],
            "facts": facts, "evidence": list(evidence.values())}


def head_key(target):
    """Root identity of a successor target: a receipt by its ID, evidence or a delivery by its exact pointer."""
    ref = target["ref"]
    if isinstance(ref, dict):
        return f"{target['kind']}:{ref['ref']}#{ref['sha256']}"
    return f"{target['kind']}:{ref}"


def business(kind):
    """Whether a fact of `kind` is a business use that a correction can stale (§5.4)."""
    return kind not in UNSTALED_KINDS and not kind.startswith("native_")


def _heads(k, evidence, receipts, receipt_refs, settlements, invalidated, read):
    """Effective heads by root identity (§5.1): integration receipts, accepted deliveries and sealed evidence.

    `seq` is the target cutoff: the earliest publication that creates, seals or accepts the head.
    `invalidated` holds the correction seq once a successor withdrew it; such a head is stale.
    """
    heads = {}
    sealed = {}
    for group in k["publications"]:
        for fact in group["facts"]:
            if business(fact["kind"]):
                sealed.setdefault((fact["ref"]["ref"], fact["ref"]["sha256"]), group["publication_seq"])
    for item in evidence.values():
        key = (item["ref"]["ref"], item["ref"]["sha256"])
        if key in sealed:
            target = {"kind": "evidence", "ref": copy.deepcopy(item["ref"])}
            heads[head_key(target)] = {**target, "seq": item["sealed_by"], "pointers": [copy.deepcopy(item["ref"])],
                                       "invalidated": invalidated.get(head_key(target))}
    if read is None:
        return heads
    for item in k.get("boundary_history", []):
        resolution = read(item)
        if resolution.get("outcome") != "accepted":
            continue
        target = {"kind": "delivery", "ref": {"ref": item["ref"], "sha256": item["sha256"]}}
        own, accepted = _delivery_seqs(k["publications"], target["ref"], resolution)
        # Cutoff 0 is a delivery older than the log: every logged use follows it. None is one the log
        # armed without its acceptance; `cutoff` refuses it instead of dating it by a later citation.
        heads[head_key(target)] = {**target, "seq": 0 if accepted is None and not own else accepted,
                                   "pointers": [copy.deepcopy(target["ref"])],
                                   "invalidated": invalidated.get(head_key(target))}
    for rid in receipts:
        pointer, seq = receipt_refs[rid]
        settlement = settlements.get(rid)
        pointers = [pointer]
        if settlement is not None and isinstance(settlement.get("delivery_ref"), dict):
            pointers.append(copy.deepcopy(settlement["delivery_ref"]))
        heads[head_key({"kind": "receipt", "ref": rid})] = {
            "kind": "receipt", "ref": rid, "seq": seq, "pointers": pointers,
            "settlement": None if settlement is None else settlement["kind"],
            # A receipt's Git effect stays; a correction only ever withdraws its settlement.
            "invalidated": None}
    return heads


def _delivery_seqs(groups, pointer, resolution):
    """Publications that carried one delivery, arm through acceptance, and the acceptance itself or None.

    A commit names the resolution; host finalization creates it and names only the boundary and the
    return it accepted. A decision cites either as evidence and never delivers it.
    """
    own = []
    boundary = {"kind": "boundary", "ref": resolution.get("boundary")}
    returned = {"kind": "return", "ref": resolution.get("return")}
    committed = {"kind": "resolution", "ref": {"ref": pointer["ref"], "sha256": pointer["sha256"]}}
    for group in groups:
        facts = group["facts"]
        if any(fact["kind"] == "decision" for fact in facts):
            continue
        accepted = committed in facts or (boundary in facts and returned in facts)
        if accepted or boundary in facts:
            own.append(group["publication_seq"])
        if accepted:
            return own, group["publication_seq"]
    return own, None


def cutoff(k, pointers, target_seq, correction_seq):
    """Stale uses and rewind phase of one correction (design §5.4).

    A use is stale when a publication strictly between the target cutoff and the correction
    references one of the target's `pointers` through a business fact, repeated loops included.
    Rewind goes to the earliest phase, in visiting order, of the creator and the stale uses.
    """
    if target_seq is None:
        raise CheckError("successor_target_undated", "The publication that accepted this delivery is missing")
    wanted = {(pointer["ref"], pointer["sha256"]) for pointer in pointers}
    stale, phases, first_seen = [], [], {}
    for group in k["publications"]:
        seq = group["publication_seq"]
        first_seen.setdefault(group["phase"], seq)
        if seq == target_seq:
            phases.append(group["phase"])
        elif target_seq < seq < correction_seq and any(
                business(fact["kind"]) and (fact["ref"]["ref"], fact["ref"]["sha256"]) in wanted
                for fact in group["facts"]):
            stale.append({"publication_seq": seq, "operation_id": group["operation_id"], "phase": group["phase"]})
            phases.append(group["phase"])
    rewind_to = min(phases, key=first_seen.__getitem__) if phases else None
    return stale, rewind_to


def recompute_correction(k, target, correction_seq, read):
    """What the publisher derived for one `invalidate`/`revert` of `target`, or None when it could not.

    Reads only the publication prefix and the resolutions that existed before `correction_seq`, through
    the publisher's own `fold` and `cutoff`. The target's own bytes are never opened: they may be quarantined.
    """
    groups = k["publications"]
    history = [item for item in k.get("boundary_history", [])
               if min(_delivery_seqs(groups, item, read(item))[0], default=0) < correction_seq]
    prefix = {**k, "publications": groups[:correction_seq - 1], "publication_seq": correction_seq - 1,
              "boundary_history": history}
    head = fold(prefix, read)["heads"].get(head_key(target))
    if head is None or head["invalidated"] is not None or head["seq"] is None:
        return None
    stale, rewind_to = cutoff(prefix, head["pointers"], head["seq"], correction_seq)
    return {"target": {"kind": head["kind"], "ref": head["ref"]}, "target_seq": head["seq"],
            "publication_seq": correction_seq, "stale": stale, "rewind_to": rewind_to,
            "invalidated": [target] + [{"kind": "delivery", "ref": pointer} for pointer in head["pointers"][1:]]}


def settled_attempts(k, read):
    """Attempt IDs whose receipt the fold keeps effectively settled; None for a log-less workflow,
    whose attempt links alone decide (they never carry a withdrawal)."""
    if not has_envelope(k):
        return None
    return set(fold(k, read)["settled"])


def resolution_outcomes(k, read):
    """Physical boundary resolution outcome per dispatch, in boundary-history order."""
    outcomes = {}
    for item in k.get("boundary_history", []):
        entry = read(item)
        outcomes[entry["dispatch_id"]] = entry["outcome"]
    return outcomes


def withdrawn_deliveries(k, read):
    """(ref, sha256) of boundary resolutions whose delivery a successor withdrew (design §5.1).

    Such a resolution stays physically `accepted` but no longer counts as an accepted delivery
    for completion or forward progress. Empty for a log-less workflow, which carries no correction.
    """
    if not has_envelope(k):
        return set()
    history = k.get("boundary_history", [])
    records = [(read(resolution["boundary"]), resolution) for resolution in map(read, history)]
    return {(history[index]["ref"], history[index]["sha256"]) for index in corrected_records(k, records, read)}


def lifecycle(attempt):
    """Lifecycle axis of a claimed attempt record (design §4.1)."""
    status = attempt["status"]
    if status == "rejected" and (attempt.get("disposition") or {}).get("disposition") == "not_started":
        return "vetoed"
    if status in ("open", "interrupted"):
        return status
    if status in ("integrated", "rejected"):
        return "terminal"
    raise ProjectionError(f"Attempt {attempt['attempt_id']!r} has unknown status {status!r}")


def git_axis(attempt):
    """Git axis of a claimed attempt record (design §4.1); None while it has no Git disposition."""
    disposition = (attempt.get("disposition") or {}).get("disposition")
    if disposition == "no_delta":
        return "no_delta"
    if attempt["status"] == "integrated":
        return "integrated"
    if attempt["status"] == "rejected":
        return None if disposition == "not_started" else "rejected"
    return "retained" if attempt.get("snapshot") else None


# Resolution outcome -> delivery axis. Every retirement without delivery resolves as "interrupted".
_DELIVERY = {"accepted": "accepted", "failed": "failed", "not_started": "not_started",
             "interrupted": "not_delivered"}


def delivery_axis(attempt, outcome=None):
    """Delivery axis (design §4.1): the retirement stamp, else the boundary resolution `outcome`."""
    if attempt.get("delivery"):
        return attempt["delivery"]
    if lifecycle(attempt) == "vetoed":
        return "not_started"
    return _DELIVERY.get(outcome, "pending")


def effective_settlement(settlement, deliveries, read):
    """Whether a settlement still settles its receipt (design §4.4).

    `delivered` and `remediated` hold only while the delivery they name is an accepted
    resolution in the workflow's boundary history (`deliveries`: its (ref, sha256) keys);
    a withdrawn delivery takes its settlement with it and the debt reopens.
    """
    if settlement["kind"] not in _DELIVERY_SETTLEMENTS:
        return True
    ref = settlement.get("delivery_ref")
    return (isinstance(ref, dict) and (ref.get("ref"), ref.get("sha256")) in deliveries
            and read(ref).get("outcome") == "accepted")


def settled(attempt, effective=None):
    """An integrated effect needs no delivery once its receipt has an effective settlement (design §4.4).

    `effective` is the fold's set of attempt IDs with an effective settlement (`settled_attempts`).
    Without it the attempt's own link decides, which only a log-less workflow may rely on: a
    successor withdrawal or an invalidated delivery is visible to the fold alone.
    """
    return bool(attempt.get("settlement")) if effective is None else attempt["attempt_id"] in effective


def open_debt(attempts, outcomes, effective=None):
    """Integration debt (design §4.4): an integrated Git effect without an effective settlement
    whose delivery is no longer pending.

    Debt follows the effective state, not the retirement stamp: a not-delivered or failed
    return is debt, and so is an accepted delivery that a successor withdrew, because its
    `delivered` settlement then stops being effective. `integrated` while delivery is still
    pending is a waiting return, not debt. Callers pass attempt records (or views of them)
    in claim order; `outcomes` maps a dispatch to its boundary resolution outcome
    (`resolution_outcomes`); `effective` as in `settled`.
    """
    return [{"code": "integrated_debt", "attempt_id": attempt["attempt_id"], "work": attempt["slot_id"]}
            for attempt in attempts
            if git_axis(attempt) == "integrated" and not settled(attempt, effective)
            and delivery_axis(attempt, outcomes.get(attempt["dispatch_id"])) != "pending"]


def progress_blockers(attempts, outcomes, effective=None):
    """What blocks forward transition and completion (design §4.4): debt first, then pending.

    Open `integrated_debt`, plus `pending_integration`: an unsettled integrated Git effect whose
    delivery is still pending. Pending is not debt and stays finalizable, but it needs
    the same clean baseline. `outcomes` maps a dispatch to its boundary resolution outcome;
    `effective` as in `settled`.
    """
    attempts = list(attempts)
    pending = [{"code": "pending_integration", "attempt_id": attempt["attempt_id"], "work": attempt["slot_id"]}
               for attempt in attempts
               if git_axis(attempt) == "integrated" and not settled(attempt, effective)
               and delivery_axis(attempt, outcomes.get(attempt["dispatch_id"])) == "pending"]
    return open_debt(attempts, outcomes, effective) + pending


def opens_occurrence(phase, accepted, visited):
    """Whether the attempt after an earlier one of its work opens a new occurrence (contract effective-work).

    An attempt after an `accepted` one was only admitted because that head went stale. After an
    unsuccessful one the occurrence continues unless `visited`, the phases entered in between, shows
    that the stage was left and entered again; a self-loop is no re-entry.
    """
    return accepted or any(name != phase for name in visited)


def _attempt_views(k, records, read, claimed, outcomes):
    """Charged spend and occurrences per work; a vetoed attempt keeps its ordinal for free.

    Occurrences follow `opens_occurrence` and never reset the spend. `claimed` holds the publication
    that first carried each attempt; the log's phases between two of them are the visited ones.
    """
    spend, occurrences, last = {}, {}, {}
    for attempt in records:
        work, state = attempt["slot_id"], lifecycle(attempt)
        boundary = read(attempt["boundary"])
        spend[work] = spend.get(work, 0) + (state != "vetoed")
        rows = occurrences.setdefault(work, [])
        seq = claimed[attempt["attempt_id"]]
        if not rows or opens_occurrence(boundary["state"], last[work][1],
                                        [group["phase"] for group in k["publications"][last[work][0]:seq]]):
            rows.append({"occurrence": len(rows) + 1, "entry_sequence": boundary["entry_sequence"], "attempts": []})
        last[work] = (seq, outcomes.get(attempt["dispatch_id"]) == "accepted")
        rows[-1]["attempts"].append({"attempt_id": attempt["attempt_id"], "ordinal": boundary["attempt"],
                                     "lifecycle": state})
    return spend, occurrences


# Verified routes that change the basis of the phase they enter (contract effective-work).
OPENING_ROUTES = frozenset({("TESTING", "production_failure"), ("TESTING", "tests_passed"),
                            ("IMPLEMENTATION", "implementation_ready"), ("IMPLEMENTATION", "fix_ready"),
                            ("REMEDIATION", "remediation_ready"), ("CODE_REVIEW", "findings_found"),
                            ("REMEDIATION_APPROVAL", "approved")})


# Phases a role delivers, and the exits whose accepted result is the basis of the phase they enter.
_CORE_PHASES = frozenset({"PREPARE_CODEBASE", "PRE_IMPLEMENT_TESTING", "IMPLEMENTATION", "TESTING",
                          "CODE_REVIEW", "REMEDIATION"})
_BASIS_EXITS = {"PREPARE_CODEBASE": "codebase_prepared", "PRE_IMPLEMENT_TESTING": "baseline_ready"}


def transition_seqs(k, history):
    """Publication sequence of each ordinary or `successor-rewind` entry of `history`, by history sequence.

    A decision is matched to the transition publication that applied it, in order, so another
    use of the same evidence never dates it. An entry without one stays absent and opens nothing.
    """
    groups, start, found = k.get("publications") or [], 0, {}
    for entry in history:
        fact = ({"kind": "successor", "ref": entry["successor"]} if entry.get("successor")
                else {"kind": "decision", "ref": entry.get("ordinary_decision")})
        for position in range(start, len(groups)):
            if groups[position]["phase"] == entry["to_state"] and fact in groups[position]["facts"]:
                found[entry["sequence"]] = groups[position]["publication_seq"]
                start = position + 1
                break
    return found


def corrected_records(k, records, read, before=None, *, returns=False):
    """Indexes of `records` whose accepted delivery a correction withdrew at the frontier `before`.

    That is the target or its linked delivery, a delivery one of whose own publications sealed the
    target or used it stale, one that pins the withdrawn evidence, and a later delivery of the
    corrected receipt's own work. Publication order alone never withdraws an independent delivery.
    `returns` also judges unsuccessful ordinary returns: they are no head, but they authorize exits.
    """
    groups = [group for group in k.get("publications") or []
              if before is None or group["publication_seq"] < before]
    corrections = [read(fact["ref"]) for group in groups for fact in group["facts"] if fact["kind"] == "successor"]
    corrections = [record for record in corrections if record["kind"] in ("invalidate", "revert")]
    if not corrections:
        return set()
    view = fold({**k, "publications": groups, "publication_seq": len(groups)}, read)
    works = {boundary.get("attempt_id"): boundary["slot_id"] for boundary, _ in records}
    result = set()
    for index, (boundary, resolution) in enumerate(records):
        if resolution["outcome"] != "accepted" and not (returns and resolution.get("return")):
            continue
        pointer = k["boundary_history"][index]
        own, accepted = _delivery_seqs(groups, pointer, resolution)
        last = max(own, default=0) if accepted is None else accepted

        def bound(record):
            """Whether the delivery rests on the corrected target; one accepted afterwards never does."""
            if last > record["publication_seq"]:
                return False
            target, sealed = record["target"], record["target_seq"]
            if any(row["publication_seq"] in own for row in record["stale"]):
                return True
            if target["kind"] == "evidence":
                return sealed in own or (sealed <= last and _pins(target["ref"], boundary, resolution, read))
            return (target["kind"] == "receipt" and sealed < last
                    and works.get(view["receipts"][target["ref"]]["attempt_id"]) == boundary["slot_id"])

        if head_key({"kind": "delivery", "ref": pointer}) in view["invalidated"] or any(map(bound, corrections)):
            result.add(index)
    return result


def _pins(ref, boundary, resolution, read):
    """Whether one closed dispatch or its result receipt pins `ref`; a pinned receipt is never opened,
    because a quarantined payload may not be read."""
    if any(fact["ref"] == ref for fact in request_facts([boundary, resolution])):
        return True
    receipt = resolution.get("receipt")
    return bool(receipt) and any(fact["ref"] == ref for fact in request_facts(read(receipt)))


def effective_works(records, history, seqs, corrected, verify):
    """One ordered fold of closed results and verified routes: the current accepted head per work.

    `records` are the closed `(boundary, resolution)` pairs of the frontier and `history` its entries.
    Any newer attempt shadows the older result, and a route withdraws only heads older than the
    result it cites, so success on the new basis is fresh again. `verify(entry)` returns
    `(cited record index or None, declared unit IDs or None)` of one route from retained evidence;
    it is asked only while a head could be withdrawn. For a `successor-rewind` it returns the record
    indexes that cannot be carried into the re-entered phase.

    A rewind withdraws the basis of its target phase only. The next accepted exit of that phase
    replaces the basis and so withdraws what was built on the old one, phase by phase.
    """
    works, findings, remaining = {}, None, list(history)
    # Re-entered phase (None: the approval) -> results closed before; its next exit must cite a later one.
    rebased = {}

    def rewind(entry, heads, count):
        nonlocal findings
        target = entry["to_state"]
        stranded = verify(entry)
        if target == "REMEDIATION_APPROVAL":
            findings = count
        elif target != "BLOCKED":
            rebased[target if target in _CORE_PHASES else None] = count
        for work in heads:
            if work["head"] in stranded:
                work["head"] = None
        # The phase exits on a current delivery only. When no result of it is tied to the correction,
        # its latest one is delivered again; otherwise it could neither dispatch nor exit.
        if heads and not any(work["phase"] == target and work["accepted"] and work["head"] is None
                             for work in works.values()):
            max(heads, key=lambda work: work["head"])["head"] = None

    def apply(entry, count):
        nonlocal findings
        if entry["sequence"] not in seqs:
            return
        source, target = entry["from_state"], entry["to_state"]
        heads = [work for work in works.values() if work["phase"] == target and work["head"] is not None]
        if entry.get("successor"):
            rewind(entry, heads, count)
            return
        exits = source in rebased and entry["event"] == _BASIS_EXITS.get(source)
        approves = (None in rebased and target in _BASIS_EXITS and source not in _CORE_PHASES
                    and source != "BLOCKED")
        if exits or approves:
            cited, _ = verify(entry)
            if exits and (cited is None or cited < rebased[source]):
                return
            del rebased[source if exits else None]
            rebased[target] = count
            for work in heads:
                work["head"] = None
            return
        if (source, entry["event"]) not in OPENING_ROUTES or (not heads and target != "REMEDIATION_APPROVAL"):
            return
        cited, units = verify(entry)
        if target == "REMEDIATION_APPROVAL":
            findings = cited
            return
        if source == "REMEDIATION_APPROVAL":
            cited, findings = findings, None
        for work in heads:
            if cited is not None and work["head"] < cited and work["unit"] in (units or (None,)):
                work["head"] = None

    for index, (boundary, resolution) in enumerate(records):
        while remaining and remaining[0]["sequence"] <= boundary["entry_sequence"]:
            apply(remaining.pop(0), index)
        accepted = resolution["outcome"] == "accepted"
        works[boundary["slot_id"]] = {
            "phase": boundary["state"], "head": index if accepted and index not in corrected else None,
            "accepted": accepted,
            "unit": boundary.get("execution_unit_id") or (boundary.get("pre_unit") or {}).get("unit_id")}
    for entry in remaining:
        apply(entry, len(records))
    return works


def publish(k, operation_id, request_digest, phase, facts):
    """Return a new knowledge object with one more atomic group, or an unchanged copy on replay.

    Replay is identical only when it repeats the last group exactly; a reused operation with
    different content, or one already followed by other publications, is refused.
    """
    group = _next_group(k, operation_id, request_digest, phase, facts)
    updated = copy.deepcopy(k)
    if group is not None:
        updated["publications"].append(group)
        updated["publication_seq"] = group["publication_seq"]
    return updated


def append(root, k, operation_id, request_digest, phase, facts):
    """Publish one group into `k` in place, so every alias of it (a result fragment) sees the log.

    A workflow created through the template/fragment path carries no projection field: its
    first committed publication installs the pristine envelope, so the group is publication 1.
    Only real creation pins the configured budget; this lazy install pins the shipped
    `DEFAULT_SLOT_ATTEMPTS` and never reads configuration, so `root` is unused here.
    A partial envelope is malformed and refused; `k` changes only on success.
    """
    log = k if has_envelope(k) else envelope(DEFAULT_SLOT_ATTEMPTS)
    group = _next_group(log, operation_id, request_digest, phase, facts)
    if log is not k:
        k.update(log)
    if group is not None:
        k["publications"].append(group)
        k["publication_seq"] = group["publication_seq"]


def _next_group(k, operation_id, request_digest, phase, facts):
    """The group to append, or None for an exact replay of the last one."""
    issues = envelope_errors(k)
    if issues:
        raise ProjectionError("; ".join(issues))
    group = {"publication_seq": k["publication_seq"] + 1, "operation_id": operation_id,
             "request_digest": request_digest, "phase": phase, "facts": copy.deepcopy(facts)}
    issue = _group_error(group, group["publication_seq"])
    if issue:
        raise ProjectionError(issue)
    prior = [g for g in k["publications"] if g["operation_id"] == operation_id]
    if prior:
        last = k["publications"][-1]
        if prior[0] is last and {**group, "publication_seq": last["publication_seq"]} == last:
            return None
        raise ProjectionError(f"Operation {operation_id!r} already published different or earlier facts")
    return group


def request_facts(payload):
    """Evidence pointers a request already carries, in request order; kind names the holding field.

    A field named like a host kind yields the neutral `request_<kind>`: only the host's explicit
    facts (links) carry grant, settlement, successor, receipt, attempt, control or user_decision.
    """
    facts = []
    _collect(payload, None, facts)
    return facts


def _collect(value, key, facts):
    if isinstance(value, dict):
        if _is_pointer(value):
            kind = key if isinstance(key, str) and _KIND.fullmatch(key) else "evidence"
            if kind in HOST_KINDS:
                kind = REQUEST_KIND_PREFIX + kind
            facts.append({"kind": kind, "ref": {"ref": value["ref"], "sha256": value["sha256"]}})
            return
        for name, item in value.items():
            _collect(item, name, facts)
    elif isinstance(value, list):
        for item in value:
            _collect(item, key, facts)


def _is_pointer(value):
    return (set(value) == {"ref", "sha256"} and isinstance(value["ref"], str) and bool(value["ref"])
            and isinstance(value["sha256"], str) and _DIGEST.fullmatch(value["sha256"]) is not None)


def _group_error(group, position):
    label = f"Publication {position}"
    if not isinstance(group, dict) or set(group) != PUBLICATION_FIELDS:
        return f"{label} must declare exactly {sorted(PUBLICATION_FIELDS)}"
    if group["publication_seq"] != position or not _count(group["publication_seq"]):
        return f"{label} has publication_seq {group['publication_seq']!r}; sequence must be continuous from 1"
    if not isinstance(group["operation_id"], str) or not group["operation_id"]:
        return f"{label} needs an operation_id"
    if not isinstance(group["request_digest"], str) or not _DIGEST.fullmatch(group["request_digest"]):
        return f"{label} needs a sha256 request_digest"
    if not isinstance(group["phase"], str) or not group["phase"]:
        return f"{label} needs a phase"
    if not isinstance(group["facts"], list):
        return f"{label} facts must be a list"
    for index, fact in enumerate(group["facts"]):
        ref = fact.get("ref") if isinstance(fact, dict) else None
        if (not isinstance(fact, dict) or set(fact) != {"kind", "ref"}
                or not isinstance(fact["kind"], str) or not _KIND.fullmatch(fact["kind"])
                or not isinstance(ref, dict) or set(ref) != {"ref", "sha256"}
                or not isinstance(ref["ref"], str) or not ref["ref"]
                or not isinstance(ref["sha256"], str) or not _DIGEST.fullmatch(ref["sha256"])):
            return f"{label} fact {index} must be {{kind, ref: {{ref, sha256}}}}"
    return None


def _positive(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0
