#!/usr/bin/env python3
"""Pure offline validator/reducer for the Jev optional-dispatch shadow pilot.

``evaluate`` and ``summarize`` only inspect the JSON values they are given: no
filesystem/ref resolution, network, provider call, writes, or workflow state
changes. The CLI ``--input`` read is the single explicit I/O interface. Results
never authorize dispatch or activation and never verify savings; they only show
that supplied data is internally consistent. Canonical contract:
.agents/orchestration/contracts/JEV_OPTIONAL_DISPATCH_PILOT.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ACTIONS = ("context_sufficient", "exploration_required")
CHOICES = ("proceed", "additional_exploration_useful", "abstain")
SERVICE_STATUSES = ("timeout", "cancelled", "auth_error", "unavailable")
RESPONSE_STATUSES = ("success", *SERVICE_STATUSES, "malformed")
LABELS = ("needed", "optional_useful", "unnecessary", "unknown")
PILOT_WORKFLOW = "wf_quick_update"
# Reasons showing a call was made despite a failed guard/opt-in/scope check.
BYPASS_REASONS = ("ineligible_attempt", "eligibility_contradiction", "opt_in_missing", "workflow_out_of_scope")
KNOWN_LABELS = ("needed", "optional_useful", "unnecessary")
SPLITS = ("calibration", "holdout")
REQUEST_TIMEOUT_MS = 3000
ELIGIBILITY_KEYS = {"eligible", "reasons", "mandatory_gap", "risk", "ambiguous", "direct_check_trivial"}
PAYLOAD_REQUIRED = {"state", "type", "instructions", "criteria", "request_timeout_ms"}
METRIC_KEYS = ("request_ms", "preparation_ms", "handling_ms", "total_workflow_ms", "jev_cost")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
UTC_TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|\+00:00)$")


# --- primitives -------------------------------------------------------------

def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha(value: Any) -> bool:
    return isinstance(value, str) and HEX64.match(value) is not None


def _num(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _unit(value: Any) -> bool:
    return _num(value) and 0 <= value <= 1


def _ts(value: Any) -> datetime | None:
    if not isinstance(value, str) or UTC_TS.match(value) is None:
        return None
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        return None


def _bad_preimage(value: Any) -> bool:
    """Preimage numbers must be integers and object keys strings (spec C(x))."""
    if isinstance(value, float):
        return True
    if isinstance(value, dict):
        return any(not isinstance(k, str) or _bad_preimage(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_bad_preimage(v) for v in value)
    return False


def _json_object(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = json.loads(value)
    except (ValueError, RecursionError):
        return None
    return parsed if isinstance(parsed, dict) else None


class _Findings:
    """Ordered reason codes; ``base`` makes the baseline itself untrustworthy."""

    def __init__(self) -> None:
        self.base: list[str] = []
        self.trace: list[str] = []

    def add_base(self, code: str) -> None:
        if code not in self.base:
            self.base.append(code)

    def add_trace(self, code: str) -> None:
        if code not in self.trace:
            self.trace.append(code)

    @property
    def reasons(self) -> list[str]:
        return [*self.base, *self.trace]


# --- baseline integrity -----------------------------------------------------

def _check_anchors(current: Any, f: _Findings) -> str | None:
    if not isinstance(current, dict):
        f.add_base("anchors_missing")
        return None
    pinned = current.get("pinned_baseline_sha256")
    recomputed = current.get("recomputed_baseline_sha256")
    snapshot = current.get("snapshot_sha256")
    if not (_sha(pinned) and _sha(recomputed) and _sha(snapshot)):
        f.add_base("anchors_invalid")
        return None
    if pinned != recomputed:
        f.add_base("baseline_pin_mismatch")
    return snapshot


def _check_eligibility(value: Any, f: _Findings) -> dict[str, Any] | None:
    if (
        not isinstance(value, dict)
        or set(value) != ELIGIBILITY_KEYS
        or not isinstance(value["reasons"], list)
        or not all(_text(r) for r in value["reasons"])
        or any(type(value[k]) is not bool for k in ELIGIBILITY_KEYS - {"reasons"})
    ):
        f.add_base("eligibility_malformed")
        return None
    return value


def _check_baseline_fields(baseline: dict[str, Any], f: _Findings) -> None:
    if baseline.get("action") not in ACTIONS:
        f.add_base("baseline_action_invalid")
    if not _text(baseline.get("reason")):
        f.add_base("baseline_reason_invalid")
    if _ts(baseline.get("recorded_at")) is None:
        f.add_base("baseline_recorded_at_invalid")
    if type(baseline.get("rubric_version")) is not int or baseline["rubric_version"] != 1:
        f.add_base("rubric_version_invalid")
    model = baseline.get("model_requested")
    if model is not None and not _text(model):
        f.add_base("model_requested_invalid")
    checks = baseline.get("checks")
    if not isinstance(checks, list) or not all(_text(c) for c in checks):
        f.add_base("checks_invalid")
    candidates = baseline.get("candidate_actions")
    if not isinstance(candidates, list) or sorted(map(str, candidates)) != sorted(ACTIONS):
        f.add_base("candidate_actions_invalid")


def _safe_relative(path: Any) -> bool:
    return (
        _text(path)
        and not path.startswith(("/", "\\"))
        and not re.match(r"^[A-Za-z]:", path)
        and ".." not in re.split(r"[\\/]", path)
    )


def _check_manifest_and_evidence(baseline: dict[str, Any], attempted: bool | None, f: _Findings) -> None:
    manifest = baseline.get("source_manifest")
    evidence = baseline.get("evidence")
    by_source: dict[str, str] = {}
    if not isinstance(manifest, list):
        f.add_trace("source_manifest_invalid")
    else:
        sources: list[str] = []
        for entry in manifest:
            if (
                not isinstance(entry, dict)
                or set(entry) != {"source", "path", "raw_sha256"}
                or not _text(entry["source"])
                or not (entry["path"] is None or _safe_relative(entry["path"]))
                or not _sha(entry["raw_sha256"])
            ):
                f.add_trace("source_manifest_invalid")
                continue
            sources.append(entry["source"])
            by_source[entry["source"]] = entry["raw_sha256"]
        if len(set(sources)) != len(sources) or sources != sorted(sources):
            f.add_trace("source_manifest_unsorted_or_duplicate")
        if attempted and not manifest:
            f.add_trace("source_manifest_empty")
    if not isinstance(evidence, list):
        f.add_trace("evidence_invalid")
        return
    if attempted and not evidence:
        f.add_trace("evidence_missing")
    for item in evidence:
        if (
            not isinstance(item, dict)
            or set(item) != {"summary", "source", "sha256"}
            or not _text(item["summary"])
            or not _text(item["source"])
            or not _sha(item["sha256"])
        ):
            f.add_trace("evidence_invalid")
        elif by_source.get(item["source"]) != item["sha256"]:
            f.add_trace("evidence_manifest_mismatch")


def _check_payload(record: dict[str, Any], baseline: dict[str, Any], attempted: bool | None, f: _Findings) -> None:
    if "request_payload" not in baseline or "payload_sha256" not in baseline:
        f.add_trace("payload_fields_missing")
        return
    payload, payload_digest = baseline["request_payload"], baseline["payload_sha256"]
    if payload is None:
        if attempted:
            f.add_trace("payload_missing")
        if payload_digest is not None:
            f.add_trace("payload_digest_without_payload")
        return
    if (
        not isinstance(payload, dict)
        or not PAYLOAD_REQUIRED <= set(payload)
        or not set(payload) <= PAYLOAD_REQUIRED | {"model"}
    ):
        f.add_trace("payload_shape_invalid")
        return
    if payload["type"] != "choice":
        f.add_trace("payload_type_invalid")
    if type(payload["request_timeout_ms"]) is not int or payload["request_timeout_ms"] != REQUEST_TIMEOUT_MS:
        f.add_trace("payload_budget_invalid")
    requested = baseline.get("model_requested")
    if requested is None and "model" in payload or requested is not None and payload.get("model") != requested:
        f.add_trace("payload_model_mismatch")
    if not all(_text(payload[k]) for k in ("state", "instructions", "criteria")):
        f.add_trace("payload_text_invalid")
        return
    try:
        if not _sha(payload_digest) or _digest(payload) != payload_digest:
            f.add_trace("payload_digest_mismatch")
    except (TypeError, ValueError, RecursionError):
        f.add_trace("payload_not_canonical")
    criteria = _json_object(payload["criteria"])
    if criteria is None or set(criteria) != set(CHOICES) or not all(_text(v) for v in criteria.values()):
        f.add_trace("payload_criteria_invalid")
    state = _json_object(payload["state"])
    if state is None:
        f.add_trace("payload_state_invalid")
        return
    _check_payload_state(record, baseline, state, f)


def _check_payload_state(record: dict[str, Any], baseline: dict[str, Any], state: dict[str, Any], f: _Findings) -> None:
    frozen_baseline = state.get("baseline")
    facts = state.get("verified_facts")
    fact_sources: set[str] = set()
    if isinstance(facts, list) and all(
        isinstance(x, dict) and _text(x.get("summary")) and _text(x.get("source")) for x in facts
    ):
        fact_sources = {x["source"] for x in facts}
    evidence_sources = {
        e["source"]
        for e in (baseline.get("evidence") if isinstance(baseline.get("evidence"), list) else [])
        if isinstance(e, dict) and isinstance(e.get("source"), str)
    }
    manifest_sources = {
        e["source"]
        for e in (baseline.get("source_manifest") if isinstance(baseline.get("source_manifest"), list) else [])
        if isinstance(e, dict) and isinstance(e.get("source"), str)
    }
    consistent = (
        _text(state.get("objective"))
        and isinstance(state.get("gaps"), list)
        and all(state.get(k) == record.get(k) for k in ("workflow_id", "workflow_name", "state"))
        and state.get("rubric_version") == baseline.get("rubric_version")
        and state.get("checks") == baseline.get("checks")
        and state.get("candidate_actions") == baseline.get("candidate_actions")
        and isinstance(frozen_baseline, dict)
        and frozen_baseline.get("action") == baseline.get("action")
        and frozen_baseline.get("reason") == baseline.get("reason")
        and bool(fact_sources)
        and fact_sources <= manifest_sources
        and evidence_sources <= fact_sources
    )
    if not consistent:
        f.add_trace("payload_state_mismatch")


def _check_digests(record: dict[str, Any], baseline: dict[str, Any], f: _Findings) -> None:
    context = {
        k: baseline.get(k)
        for k in (
            "action", "reason", "recorded_at", "rubric_version", "model_requested",
            "evidence", "checks", "candidate_actions", "eligibility",
        )
    }
    preimage = {
        "protocol_version": record.get("protocol_version"),
        "decision_id": record.get("decision_id"),
        "workflow_id": record.get("workflow_id"),
        "workflow_name": record.get("workflow_name"),
        "state": record.get("state"),
        "mode": record.get("mode"),
        "opt_in_ref": record.get("opt_in_ref"),
        "baseline_context": context,
        "request_payload": baseline.get("request_payload"),
        "source_manifest": baseline.get("source_manifest"),
    }
    try:
        non_canonical = _bad_preimage(preimage)
    except RecursionError:
        non_canonical = True
    if non_canonical:
        f.add_trace("preimage_not_canonical")
        return
    try:
        computed = _digest(preimage)
    except (TypeError, ValueError, RecursionError):
        f.add_trace("preimage_not_canonical")
        return
    if not _sha(baseline.get("snapshot_sha256")) or baseline["snapshot_sha256"] != computed:
        f.add_trace("snapshot_digest_mismatch")


# --- trace sections ---------------------------------------------------------

def _choice_of(raw: Any) -> str | None:
    """Return the choice only when raw is a fully valid successful Choice envelope."""
    if not isinstance(raw, dict) or raw.get("ok") is not True or not _text(raw.get("model")):
        return None
    judgment = raw.get("judgment")
    if not isinstance(judgment, dict) or judgment.get("type") != "choice" or judgment.get("choice") not in CHOICES:
        return None
    probabilities = judgment.get("probabilities")
    if (
        not isinstance(probabilities, dict)
        or set(probabilities) != set(CHOICES)
        or not all(_unit(v) for v in probabilities.values())
        or abs(sum(probabilities.values()) - 1) > 1e-6
        or not _unit(judgment.get("confidence"))
    ):
        return None
    return judgment["choice"]


def _check_request(record: dict[str, Any], baseline: dict[str, Any], f: _Findings) -> bool | None:
    request = record.get("request")
    if not isinstance(request, dict) or type(request.get("attempted")) is not bool:
        f.add_trace("request_invalid")
        return None
    attempted, count = request["attempted"], request.get("attempt_count")
    if type(count) is not int or count < 0:
        f.add_trace("attempt_count_invalid")
    elif count > 1:
        f.add_trace("extra_attempt")
    elif count != (1 if attempted else 0):
        f.add_trace("attempt_count_mismatch")
    if attempted:
        started, recorded = _ts(request.get("started_at")), _ts(baseline.get("recorded_at"))
        if started is None:
            f.add_trace("started_at_invalid")
        elif recorded is not None and started < recorded:
            f.add_trace("baseline_not_frozen_before_call")
        budget = request.get("request_timeout_ms")
        if type(budget) is not int or budget != REQUEST_TIMEOUT_MS:
            f.add_trace("request_budget_invalid")
    elif request.get("started_at") is not None or request.get("request_timeout_ms") is not None:
        f.add_trace("request_metadata_without_attempt")
    return attempted


def _check_response(record: dict[str, Any], attempted: bool, f: _Findings) -> tuple[str | None, Any]:
    response = record.get("response")
    if not attempted:
        if response is not None:
            f.add_trace("response_without_attempt")
        return None, None
    if not isinstance(response, dict):
        f.add_trace("response_missing")
        return None, None
    status, raw = response.get("status"), response.get("raw")
    if status not in RESPONSE_STATUSES:
        f.add_trace("response_status_invalid")
        return None, None
    if raw is not None and not isinstance(raw, dict):
        f.add_trace("response_raw_invalid")
        return None, None
    ok = raw.get("ok") if isinstance(raw, dict) else None
    if status == "success" and isinstance(raw, dict) and ok is False:
        f.add_trace("status_raw_contradiction")
    elif status in SERVICE_STATUSES and ok is True:
        f.add_trace("status_raw_contradiction")
    elif status == "malformed" and _choice_of(raw) is not None:
        f.add_trace("malformed_masks_valid_judgment")
    if response.get("model") is not None and not _text(response["model"]):
        f.add_trace("response_model_invalid")
    return status, raw


def _proposal_scoped(result: dict[str, Any]) -> bool:
    """useful needs an orchestrator-authored question AND concrete source targets."""
    targets = result.get("proposal_targets")
    return (
        _text(result.get("proposal_question"))
        and isinstance(targets, list)
        and bool(targets)
        and all(_text(t) for t in targets)
    )


def _check_result(record: dict[str, Any], f: _Findings) -> dict[str, Any] | None:
    result = record.get("result")
    if not isinstance(result, dict):
        f.add_trace("result_invalid")
        return None
    question, targets = result.get("proposal_question"), result.get("proposal_targets")
    if question is not None and not isinstance(question, str):
        f.add_trace("proposal_invalid")
    if targets is not None and (not isinstance(targets, list) or not all(_text(t) for t in targets)):
        f.add_trace("proposal_invalid")
    metrics = result.get("metrics")
    if not isinstance(metrics, dict) or any(
        k in metrics and metrics[k] is not None and not (_num(metrics[k]) and metrics[k] >= 0)
        for k in METRIC_KEYS
    ) or set(metrics) - set(METRIC_KEYS):
        f.add_trace("metrics_invalid")
    return result


def _check_outcome(record: dict[str, Any], f: _Findings) -> None:
    outcome = record.get("outcome")
    if outcome is None:
        return
    if (
        not isinstance(outcome, dict)
        or outcome.get("label") not in LABELS
        or not isinstance(outcome.get("evidence_refs"), list)
        or not all(_text(r) for r in outcome["evidence_refs"])
        or not isinstance(outcome.get("annotator_refs"), list)
        or not all(_text(r) for r in outcome["annotator_refs"])
        or not (outcome.get("rationale") is None or isinstance(outcome["rationale"], str))
    ):
        f.add_trace("outcome_invalid")
    elif outcome["label"] in KNOWN_LABELS and not outcome["evidence_refs"]:
        f.add_trace("label_without_evidence")


def _frozen_result(
    attempted: bool, status: str | None, raw: Any, result: dict[str, Any]
) -> tuple[str, str | None, str | None, str | None]:
    """Frozen (status, fallback_reason, hypothetical_action, choice); ignores current freshness."""
    if not attempted:
        return "skipped", None, None, None
    if status in SERVICE_STATUSES or status == "malformed":
        return "fallback", status, None, None
    choice = _choice_of(raw)
    if choice is None:
        return "fallback", "malformed", None, None
    if choice == "abstain":
        return "fallback", "abstain", None, choice
    if choice == "proceed":
        return "valid", None, "context_sufficient", choice
    if not _proposal_scoped(result):
        return "fallback", "unscoped_proposal", None, choice
    return "valid", None, "exploration_required", choice


def _check_retained(result: dict[str, Any], baseline: dict[str, Any], frozen: tuple, f: _Findings) -> None:
    keys = ("effective_action", "hypothetical_action", "fallback_reason")
    present = [k for k in keys if k in result]
    if not present:
        return
    if len(present) != len(keys):
        f.add_trace("retained_fields_incomplete")
        return
    _, fallback, hypothetical, _ = frozen
    if (
        result["effective_action"] != baseline.get("action")
        or result["hypothetical_action"] != hypothetical
        or result["fallback_reason"] != fallback
    ):
        f.add_trace("trace_result_mismatch")


# --- public API -------------------------------------------------------------

def _output(record: Any) -> dict[str, Any]:
    return {
        "decision_id": record.get("decision_id") if isinstance(record, dict) and _text(record.get("decision_id")) else None,
        "status": "invalid",
        "reasons": [],
        "effective_action": None,
        "hypothetical_action": None,
        "fallback_reason": None,
        "judgment": None,
        "eligible_attempt": False,
        "dispatch_authorized": False,
        "activation_allowed": False,
        "savings_verified": False,
    }


def evaluate(record: Any, current: Any) -> dict[str, Any]:
    """Validate one frozen trace against independently supplied anchors.

    Order: schema/baseline/hash integrity -> scope/eligibility -> freshness -> response.
    """
    out = _output(record)
    f = _Findings()
    current_snapshot = _check_anchors(current, f)
    if not isinstance(record, dict) or not isinstance(record.get("baseline"), dict):
        f.add_base("record_or_baseline_malformed")
        out["reasons"] = f.reasons
        return out
    baseline = record["baseline"]

    if type(record.get("protocol_version")) is not int or record["protocol_version"] != 1:
        f.add_base("protocol_version_invalid")
    if not all(_text(record.get(k)) for k in ("decision_id", "workflow_id", "workflow_name", "state")):
        f.add_base("identity_invalid")
    if record.get("mode") != "shadow_v1":
        f.add_base("mode_invalid")
    opt_in = record.get("opt_in_ref")
    if opt_in is not None and not _text(opt_in):
        f.add_base("opt_in_ref_invalid")
    _check_baseline_fields(baseline, f)
    eligibility = _check_eligibility(baseline.get("eligibility"), f)

    attempted = _check_request(record, baseline, f)
    _check_manifest_and_evidence(baseline, attempted, f)
    _check_payload(record, baseline, attempted, f)
    _check_digests(record, baseline, f)
    before_response = len(f.trace)
    status, raw = (None, None) if attempted is None else _check_response(record, attempted, f)
    result = _check_result(record, f)
    _check_outcome(record, f)

    if eligibility is not None:
        if eligibility["eligible"] and (
            eligibility["mandatory_gap"]
            or eligibility["risk"]
            or eligibility["direct_check_trivial"]
            or not eligibility["ambiguous"]
            or record.get("state") != "CONTEXT_ASSESSMENT"
        ):
            f.add_trace("eligibility_contradiction")
        if attempted and not eligibility["eligible"]:
            f.add_trace("ineligible_attempt")
    if attempted and record.get("workflow_name") != PILOT_WORKFLOW:
        f.add_trace("workflow_out_of_scope")
    if attempted and opt_in is None:
        f.add_trace("opt_in_missing")

    frozen = None
    if attempted is not None and result is not None and len(f.trace) == before_response:
        frozen = _frozen_result(attempted, status, raw, result)
        _check_retained(result, baseline, frozen, f)

    if not f.base:
        out["effective_action"] = baseline["action"]
    if f.base or f.trace or frozen is None:
        out["reasons"] = f.reasons
        return out

    state, fallback, hypothetical, choice = frozen
    assert eligibility is not None
    if state == "skipped":
        out.update(status="skipped", reasons=["not_attempted", *eligibility["reasons"]])
        return out
    out["eligible_attempt"] = True
    out["judgment"] = choice
    if current_snapshot != baseline["snapshot_sha256"]:
        out.update(status="fallback", fallback_reason="stale_snapshot", reasons=["stale_snapshot"])
        return out
    out.update(
        status=state,
        fallback_reason=fallback,
        hypothetical_action=hypothetical,
        reasons=[fallback] if fallback else [],
    )
    return out


def _ratio(numerator: int, denominator: int) -> dict[str, int] | None:
    return None if denominator == 0 else {"numerator": numerator, "denominator": denominator}


def _sum_or_none(values: list[Any], expected: int) -> float | int | None:
    if expected == 0 or len(values) != expected or any(v is None for v in values):
        return None
    return sum(values)


def _aggregate(items: list[tuple[dict[str, Any], dict[str, Any]]], invalid: int) -> dict[str, Any]:
    """Reduce valid-integrity evaluations of one split; denominators follow spec DEC-004."""
    attempts = [(w, r) for w, r in items if r["eligible_attempt"]]
    valid = [(w, r) for w, r in attempts if r["status"] == "valid"]
    fallbacks = [(w, r) for w, r in attempts if r["status"] == "fallback"]

    def label(wrapper: dict[str, Any]) -> str:
        outcome = wrapper["record"].get("outcome")
        return outcome["label"] if isinstance(outcome, dict) else "unknown"

    def reason_count(reasons: tuple[str, ...]) -> int:
        return sum(1 for _, r in fallbacks if r["fallback_reason"] in reasons)

    needed = [(w, r) for w, r in valid if label(w) == "needed"]
    unnecessary = [(w, r) for w, r in valid if label(w) == "unnecessary"]
    n = len(attempts)
    metrics = {
        "missed_needed": _ratio(sum(r["judgment"] == "proceed" for _, r in needed), len(needed)),
        "unnecessary_exploration": _ratio(
            sum(r["judgment"] == "additional_exploration_useful" for _, r in unnecessary), len(unnecessary)
        ),
        "coverage": _ratio(len(valid), n),
        "known_label_coverage": _ratio(sum(label(w) in KNOWN_LABELS for w, _ in valid), n),
        "abstention": _ratio(reason_count(("abstain",)), n),
        "service_fallback": _ratio(reason_count(SERVICE_STATUSES), n),
        "total_fallback": _ratio(len(fallbacks), n),
    }
    unknown_in_valid = sum(label(w) == "unknown" for w, _ in valid)
    counts = {
        "evaluated": len(items),
        "eligible_attempts": n,
        "valid_decisions": len(valid),
        "fallback": len(fallbacks),
        "skipped": sum(r["status"] == "skipped" for _, r in items),
        "invalid": invalid,
        "unknown": sum(label(w) == "unknown" for w, _ in attempts),
        "outcome_missing": sum(not isinstance(w["record"].get("outcome"), dict) for w, _ in attempts),
        "quality_excluded": {
            "invalid": invalid,
            "unattempted": sum(r["status"] == "skipped" for _, r in items),
            "service_failure": reason_count(SERVICE_STATUSES),
            "stale_snapshot": reason_count(("stale_snapshot",)),
            "malformed": reason_count(("malformed",)),
            "abstain": reason_count(("abstain",)),
            "unscoped_proposal": reason_count(("unscoped_proposal",)),
            "unknown_label": unknown_in_valid,
        },
    }
    confusion: dict[str, dict[str, int]] = {}
    distribution: dict[str, int] = {}
    for w, r in attempts:
        column = r["judgment"] if r["status"] == "valid" else f"fallback:{r['fallback_reason']}"
        row = confusion.setdefault(label(w), {})
        row[column] = row.get(column, 0) + 1
        distribution[column] = distribution.get(column, 0) + 1
    components = {
        k: [w["record"]["result"]["metrics"].get(k) for w, _ in attempts] for k in METRIC_KEYS
    }
    measured = sum(
        all(w["record"]["result"]["metrics"].get(k) is not None for k in ("preparation_ms", "request_ms", "handling_ms"))
        for w, _ in attempts
    )
    overhead = {
        "preparation_ms": _sum_or_none([v for v in components["preparation_ms"] if v is not None], n),
        "request_ms": _sum_or_none([v for v in components["request_ms"] if v is not None], n),
        "handling_ms": _sum_or_none([v for v in components["handling_ms"] if v is not None], n),
        "total_overhead_ms": None,
        "total_workflow_ms": _sum_or_none([v for v in components["total_workflow_ms"] if v is not None], n),
        "jev_cost": _sum_or_none([v for v in components["jev_cost"] if v is not None], n),
        "measured_count": measured,
        "eligible_attempts": n,
    }
    if n and measured == n:
        overhead["total_overhead_ms"] = (
            overhead["preparation_ms"] + overhead["request_ms"] + overhead["handling_ms"]
        )
    return {
        "counts": counts,
        "metrics": metrics,
        "confusion": confusion,
        "distribution": distribution,
        "overhead": overhead,
    }


def _invalid_summary(reasons: list[str], total: int) -> dict[str, Any]:
    return {
        "status": "invalid",
        "reasons": reasons,
        "invalid_count": total,
        "split": None,
        "counts": None,
        "metrics": None,
        "confusion": None,
        "distribution": None,
        "overhead": None,
        "by_split": {},
        "records": [],
        "dispatch_authorized": False,
        "activation_allowed": False,
        "savings_verified": False,
    }


def _check_manifest(manifest: Any, anchor: Any) -> tuple[dict[str, dict[str, Any]] | None, list[str]]:
    reasons: list[str] = []
    if not isinstance(manifest, dict) or not _text(manifest.get("split_manifest_ref")) or not isinstance(
        manifest.get("entries"), list
    ):
        return None, ["split_manifest_invalid"]
    entries = manifest["entries"]
    by_id: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or set(entry) != {"decision_id", "source_group_id", "snapshot_sha256", "split"}
            or not _text(entry["decision_id"])
            or not _text(entry["source_group_id"])
            or not _sha(entry["snapshot_sha256"])
            or entry["split"] not in SPLITS
        ):
            return None, ["split_manifest_entry_invalid"]
        if entry["decision_id"] in by_id:
            return None, ["split_manifest_duplicate_decision_id"]
        by_id[entry["decision_id"]] = entry
    if [e["decision_id"] for e in entries] != sorted(by_id):
        return None, ["split_manifest_unsorted"]
    if not isinstance(anchor, dict) or not (_sha(anchor.get("pinned_sha256")) and _sha(anchor.get("recomputed_sha256"))):
        return None, ["split_manifest_anchor_invalid"]
    try:
        computed = _digest(manifest)
    except (TypeError, ValueError, RecursionError):
        return None, ["split_manifest_not_canonical"]
    if not (computed == anchor["pinned_sha256"] == anchor["recomputed_sha256"]):
        return None, ["split_manifest_anchor_mismatch"]
    return by_id, reasons


def summarize(records: Any, split_manifest: Any, split_manifest_anchor: Any) -> dict[str, Any]:
    """Reduce evaluation wrappers {record,current,split,source_group_id} against a frozen split manifest."""
    if not isinstance(records, list):
        return _invalid_summary(["records_invalid"], 0)
    entries, manifest_reasons = _check_manifest(split_manifest, split_manifest_anchor)
    if entries is None:
        return _invalid_summary(manifest_reasons, len(records))

    group_splits: dict[str, set[str]] = {}
    for entry in entries.values():
        group_splits.setdefault(entry["source_group_id"], set()).add(entry["split"])
    wrapper_ids: dict[str, int] = {}
    wrapper_groups: dict[str, set[str]] = {}
    for w in records:
        if isinstance(w, dict) and w.get("split") in SPLITS and _text(w.get("source_group_id")):
            wrapper_groups.setdefault(w["source_group_id"], set()).add(w["split"])
        if isinstance(w, dict) and isinstance(w.get("record"), dict) and _text(w["record"].get("decision_id")):
            did = w["record"]["decision_id"]
            wrapper_ids[did] = wrapper_ids.get(did, 0) + 1

    per_record: list[dict[str, Any]] = []
    included: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {s: [] for s in SPLITS}
    invalid_by_split = {s: 0 for s in SPLITS}
    invalid_total = bypass_violations = 0
    for w in records:
        reasons: list[str] = []
        result: dict[str, Any] | None = None
        if not isinstance(w, dict) or w.get("split") not in SPLITS or not _text(w.get("source_group_id")):
            reasons.append("wrapper_invalid")
        else:
            result = evaluate(w.get("record"), w.get("current"))
            if result["status"] == "invalid":
                reasons.extend(result["reasons"])
            else:
                entry = entries.get(w["record"]["decision_id"])
                if entry is None:
                    reasons.append("manifest_entry_missing")
                elif (
                    entry["split"] != w["split"]
                    or entry["source_group_id"] != w["source_group_id"]
                    or entry["snapshot_sha256"] != w["record"]["baseline"]["snapshot_sha256"]
                ):
                    reasons.append("manifest_binding_mismatch")
                if wrapper_ids.get(w["record"]["decision_id"], 0) > 1:
                    reasons.append("duplicate_decision_id")
                if len(wrapper_groups.get(w["source_group_id"], ())) > 1 or len(group_splits.get(w["source_group_id"], ())) > 1:
                    reasons.append("source_group_crosses_splits")
        decision = result["decision_id"] if result else None
        if reasons:
            invalid_total += 1
            if isinstance(w, dict) and w.get("split") in SPLITS:
                invalid_by_split[w["split"]] += 1
            attempted_call = (
                isinstance(w, dict)
                and isinstance(w.get("record"), dict)
                and isinstance(w["record"].get("request"), dict)
                and w["record"]["request"].get("attempted") is True
            )
            bypass_violations += attempted_call and any(r in BYPASS_REASONS for r in reasons)
            per_record.append({"decision_id": decision, "split": w.get("split") if isinstance(w, dict) else None,
                               "status": "invalid", "reasons": reasons})
        else:
            assert result is not None
            included[w["split"]].append((w, result))
            per_record.append({"decision_id": decision, "split": w["split"], "status": result["status"],
                               "reasons": result["reasons"]})

    by_split = {s: _aggregate(included[s], invalid_by_split[s]) for s in SPLITS if included[s] or invalid_by_split[s]}
    populated = [s for s in SPLITS if included[s]]
    # Calibration and holdout are never pooled: top-level mirrors a single split only.
    single = populated[0] if len(populated) == 1 else None
    mirror = by_split.get(single) if single else (_aggregate([], invalid_total) if not populated else None)
    summary = {
        "status": "invalid" if invalid_total else "valid",
        "reasons": ["mixed_splits_not_aggregated"] if len(populated) > 1 else [],
        "invalid_count": invalid_total,
        "bypass_violation_count": bypass_violations,
        "split": single,
        "counts": mirror["counts"] if mirror else None,
        "metrics": mirror["metrics"] if mirror else None,
        "confusion": mirror["confusion"] if mirror else None,
        "distribution": mirror["distribution"] if mirror else None,
        "overhead": mirror["overhead"] if mirror else None,
        "by_split": by_split,
        "records": per_record,
        "dispatch_authorized": False,
        "activation_allowed": False,
        "savings_verified": False,
    }
    return summary


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-finite JSON constant {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, required=True,
        help="normalized JSON {records:[{record,current,split,source_group_id}],split_manifest,split_manifest_anchor}",
    )
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"), parse_constant=_reject_constant)
    except (OSError, ValueError, UnicodeError, RecursionError):
        summary = _invalid_summary(["input_unreadable"], 0)
    else:
        if isinstance(data, dict):
            summary = summarize(data.get("records"), data.get("split_manifest"), data.get("split_manifest_anchor"))
        else:
            summary = _invalid_summary(["input_not_object"], 0)
    print(json.dumps(summary, indent=2))
    return 2 if summary["status"] == "invalid" else 0


if __name__ == "__main__":
    sys.exit(main())
