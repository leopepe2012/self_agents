#!/usr/bin/env python3
"""Open, close, and summarize tester-owned workflow stages.

Replaces the manual per-dispatch bookkeeping for ``PRE_IMPLEMENT_TESTING`` and
``TESTING``. The script never authorizes a dispatch, asserts a test pass,
accepts a report, or performs a transition; those stay orchestrator decisions.

Runtime-state writes are limited to ``execution.stage_clock``,
``execution.dispatch_return``, and ``metadata.updated_at``. Every write builds
a candidate state, checks it with ``validate_runtime_state.py --state``, and
replaces the file atomically, so a run that fails before that replace leaves
the state byte-identical. One failure comes after it: when ``open`` cannot
move the dispatch envelope into place once the state is committed, it exits 1
with the state already holding the new ``cycle_token``; run ``open`` again.
``open`` starts both blocks fresh for the new attempt (``status: waiting``, empty
``triage`` and ``escalations``) and does not carry the prior attempt's entries
over, so a user re-dispatch decision must already be in ``history`` or
``metadata``. Apart from that reset the script never records
``status: handle_lost | dispatch_lost``, a ``triage`` or ``escalations`` entry,
a blocker, an artifact, or history.

``open``     Runs the tester dispatch preflight (``validate_subagent_dispatch.validate``),
             refuses a draft or unresolved ``TESTING`` plan, checks a PRE
             ``tier: micro`` claim, then records a fresh ``cycle_token``, the
             stage clock, and the stage-return block and persists the dispatch
             envelope. The state replace is the commit point: when it fails,
             no new envelope and no telemetry line remain. Output always has
             ``dispatch_authorized: false``.
``close``    Obtains both verdicts by running ``check_dispatch_return.py`` and
             ``check_stage_clock.py``, records them, and on delivery appends one
             telemetry record to ``<workflow_id>-evidence/dispatch-metrics.jsonl``.
             A delivered return is recorded once: a repeated ``close`` for the
             same token updates only ``checked_at`` and ``last_verdict``.
``summary``  Aggregates telemetry records; read-only.

Telemetry is measurement only: no guard, verdict, or exit code reads it, and a
telemetry failure never changes an exit code. A value the runtime cannot
supply is recorded as ``null``, never ``0``.

Exit codes
  open     0 stage opened; 1 preflight, plan, PRE micro, or candidate-state
           check failed, or a write failed (only an envelope replace that fails
           after the state commit leaves the state changed; run ``open`` again);
           2 refusal before any evaluation (unsafe workflow id, missing or
           unparseable state, invalid ``--now``, state is not a tester state,
           invalid SLO arguments).
  close    0 delivered and recorded; 3 not delivered (verdict recorded);
           1 a checker reported data errors or the state write failed;
           2 refusal (unsafe workflow id, missing or unparseable state, invalid
           ``--now``, state is not a tester state, no
           ``dispatch_return.cycle_token``, invalid or conflicting interruption
           flags).
  summary  0 always, including zero records; 2 unsafe workflow id.

Every run prints exactly one JSON object on stdout; only an ``argparse`` usage
error exits 2 with usage text on stderr instead.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

sys.dont_write_bytecode = True
from runtime_state_publication import state_lock, replace_locked
from workflow_definition import requires_default, lifecycle_kind, default_live_enabled, definition_error, TERMINAL, b3_profile

# Sibling imports resolve because the script directory is sys.path[0] for standalone execution.
from check_stage_clock import DEFAULT_SLO_MINUTES  # noqa: E402
from validate_subagent_dispatch import FOUR, validate  # noqa: E402

SCRIPTS_DIR = Path(__file__).resolve().parent
RUNTIME_REL = ".agents/orchestration/runtime"
PRE_STATE = "PRE_IMPLEMENT_TESTING"
FINAL_STATE = "TESTING"
PLAN_SLOT = {PRE_STATE: "pre_test_execution_plan", FINAL_STATE: "test_execution_plan"}
TOKEN_PREFIX = {PRE_STATE: "pre", FINAL_STATE: "test"}
TESTER_INSTRUCTION = ".agents/agent_instructions/tester.md"
PHASE_PLAYBOOK = {
    PRE_STATE: ".agents/agent_instructions/playbooks/tester/pre_implementation.md",
    FINAL_STATE: ".agents/agent_instructions/playbooks/tester/final_testing.md",
}
ENVELOPE_NAME = "tester-dispatch-envelope.json"
METRICS_NAME = "dispatch-metrics.jsonl"
PROJECTION_NAME = "verification-plan.normalized.json"
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens", "total_tokens", "cost")
INTERRUPTION_KINDS = {"quota", "provider", "user_wait", "tool", "unknown"}
DEFAULT_SLO_REASON = "phase default SLO; no scope adjustment"


class Refusal(Exception):
    """Safety refusal before any evaluation (exit 2)."""


def emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2))


def is_workspace_path(value: Any) -> bool:
    """Workspace-relative POSIX path: no backslash, not absolute, no empty, ``.`` or ``..`` segment."""
    if not isinstance(value, str) or not value or "\\" in value or PurePosixPath(value).is_absolute():
        return False
    return all(segment not in {"", ".", ".."} for segment in value.split("/"))


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def require_safe_id(workflow_id: str) -> None:
    if not workflow_id or "/" in workflow_id or "\\" in workflow_id or ".." in workflow_id:
        raise Refusal("--workflow-id must be a single safe path segment")


def resolve_now(value: str | None) -> str:
    """``--now`` is passed unchanged to the checkers, so it must carry its own offset."""
    if value is None:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        raise Refusal(f"--now: malformed ISO-8601 timestamp {value!r}") from exc
    if parsed.tzinfo is None:
        raise Refusal(f"--now: timestamp {value!r} needs a timezone offset")
    return value


def load_state(root: Path, workflow_id: str) -> tuple[Path, dict[str, Any], str]:
    state_path = root / RUNTIME_REL / f"{workflow_id}.json"
    if not state_path.is_file():
        raise Refusal(f"runtime state not found: {state_path}")
    try:
        raw = state_path.read_bytes()
        state = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise Refusal(f"cannot parse runtime state: {exc}") from exc
    if not isinstance(state, dict):
        raise Refusal("runtime state must be a JSON object")
    return state_path, state, hashlib.sha256(raw).hexdigest()


def tester_phase(state: dict[str, Any]) -> str:
    phase = str(state.get("current_state", "")).upper()
    if phase not in PLAN_SLOT:
        raise Refusal(f"current_state {state.get('current_state')!r} is not a tester-owned state")
    return phase


def load_json_object(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def block(state: dict[str, Any], name: str) -> dict[str, Any]:
    execution = state.get("execution")
    value = execution.get(name) if isinstance(execution, dict) else None
    return value if isinstance(value, dict) else {}


# Runtime-state persistence.


def stage_candidate(root: Path, state_path: Path, candidate: dict[str, Any], *, candidate_v6=False) -> tuple[Path | None, list[str]]:
    """Write the candidate beside the state and validate it; the caller commits or discards it."""
    staged = state_path.with_name(f"{state_path.name}.{os.getpid()}.tmp")
    try:
        staged.write_text(json.dumps(candidate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "validate_runtime_state.py"), "--root", str(root), "--state", str(staged)]
            + (["--candidate-v6"] if candidate_v6 else []),
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
    except OSError as exc:
        staged.unlink(missing_ok=True)
        return None, [f"candidate runtime state could not be staged: {exc}"]
    if result.returncode != 0:
        staged.unlink(missing_ok=True)
        details = [line.strip(" -") for line in result.stderr.splitlines() if line.startswith("  - ")]
        return None, [f"candidate runtime state rejected: {detail}" for detail in details] or [
            f"candidate runtime state rejected: {result.stderr.strip() or result.stdout.strip()}"
        ]
    return staged, []


def commit_candidate(staged: Path, state_path: Path, expected_sha: str, *, before_replace=None) -> list[str]:
    from check_knowledge_targets import CheckError
    operation=None
    try:
        candidate=json.loads(staged.read_text(encoding="utf-8"))
        operation="tester-stage" if requires_default(candidate) else None
        with state_lock(state_path, expected_sha,operation=operation):
            if operation:
                from knowledge_finalization import require_unprepared
                current=json.loads(state_path.read_text(encoding="utf-8"))
                require_unprepared(state_path.parents[3],current,"tester stage publication")
            if before_replace is not None:
                before_replace()
            replace_locked(staged, state_path, expected_sha)
    except (OSError,CheckError,ValueError,TypeError,KeyError) as exc:
        staged.unlink(missing_ok=True)
        detail=f"runtime state write failed: {exc}"
        if operation:
            from knowledge_recovery import attach_publication_failure
            root=state_path.parents[3]
            attach_publication_failure(root,state_path.relative_to(root).as_posix(),expected_sha,operation,exc)
            if getattr(exc,"publication_diagnostic",None):
                detail+="; diagnostic: "+exc.publication_diagnostic["ref"]
            elif getattr(exc,"publication_diagnostic_error",None):
                detail+="; diagnostic unavailable: "+exc.publication_diagnostic_error
        return [detail]
    return []


# Telemetry.


def read_records(path: Path) -> tuple[list[dict[str, Any]], int]:
    """Return the JSON-object lines and the count of other nonblank lines."""
    if not path.exists():
        return [], 0
    records: list[dict[str, Any]] = []
    invalid = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            value = None
        if isinstance(value, dict):
            records.append(value)
        else:
            invalid += 1
    return records, invalid


def append_record(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def cycle_of(state: dict[str, Any], phase: str) -> int:
    history = state.get("history")
    entries = history if isinstance(history, list) else []
    count = sum(
        1 for entry in entries
        if isinstance(entry, dict) and str(entry.get("to") or entry.get("to_state") or "").upper() == phase
    )
    return max(count, 1)


def intake_of(root: Path, envelope: dict[str, Any] | None, phase: str) -> dict[str, Any]:
    """Declared tester intake size: a runtime-independent proxy, not a token count."""
    artifacts = envelope.get("artifacts") if isinstance(envelope, dict) else None
    if not isinstance(artifacts, dict):
        return {"files": None, "bytes": None, "planning_bytes": None}
    planning = {artifacts.get(key) for key in FOUR}
    paths = list(dict.fromkeys([*artifacts.values(), TESTER_INSTRUCTION, PHASE_PLAYBOOK[phase]]))
    files = total = planning_bytes = 0
    for path in paths:
        if not is_workspace_path(path) or not (root / path).is_file():
            continue
        size = (root / path).stat().st_size
        files += 1
        total += size
        if path in planning:
            planning_bytes += size
    return {"files": files, "bytes": total, "planning_bytes": planning_bytes}


def recorded_interruptions(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Interruptions already visible in the persisted stage blocks."""
    found: list[dict[str, Any]] = []
    for kind, entries in (("slo_escalation", block(state, "stage_clock").get("escalations")),
                          ("triage", block(state, "dispatch_return").get("triage"))):
        for entry in entries if isinstance(entries, list) else []:
            if isinstance(entry, dict):
                found.append({"kind": kind, "at": entry.get("at"), "action": entry.get("action")})
    status = block(state, "dispatch_return").get("status")
    if status in {"handle_lost", "dispatch_lost"}:
        found.append({"kind": status, "at": None, "action": None})
    return found


def parse_usage(raw: str | None) -> dict[str, Any]:
    usage: dict[str, Any] = dict.fromkeys(USAGE_KEYS)
    usage["source"] = "unavailable"
    if raw is None:
        return usage
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        value = None
    if not isinstance(value, dict):
        usage["source"] = "invalid_input"
        return usage
    for key in USAGE_KEYS:
        if is_number(value.get(key)) and value[key] >= 0:
            usage[key] = value[key]
    if any(usage[key] is not None for key in USAGE_KEYS):
        usage["source"] = "orchestrator_reported"
    return usage


def parse_interruptions(values: list[str]) -> list[dict[str, Any]]:
    reported: list[dict[str, Any]] = []
    for value in values:
        kind, separator, text = value.partition("=")
        if kind not in INTERRUPTION_KINDS:
            raise Refusal(f"--interruption: unknown kind {kind!r}")
        minutes: int | float | None = None
        if separator:
            try:
                minutes = int(text)
            except ValueError:
                try:
                    minutes = float(text)
                except ValueError as exc:
                    raise Refusal(f"--interruption: invalid minutes {text!r}") from exc
            if not is_number(minutes) or minutes < 0:
                raise Refusal(f"--interruption: invalid minutes {text!r}")
        reported.append({"kind": kind, "minutes": minutes})
    return reported


def attempt_record(
    root: Path,
    workflow_id: str,
    state: dict[str, Any],
    phase: str,
    existing: list[dict[str, Any]],
    envelope: dict[str, Any] | None,
    now: str,
    outcome: str,
) -> dict[str, Any]:
    """Fields shared by delivered and superseded records; delivery-only values start as ``null``."""
    stage_clock, dispatch_return = block(state, "stage_clock"), block(state, "dispatch_return")
    token = dispatch_return.get("cycle_token")
    cycle = cycle_of(state, phase)
    attempt = 1 + sum(
        1 for record in existing
        if record.get("workflow_id") == workflow_id and record.get("phase") == phase and record.get("cycle") == cycle
    )
    artifacts = state.get("artifacts")
    plan_ref = artifacts.get(PLAN_SLOT[phase]) if isinstance(artifacts, dict) else None
    plan = load_json_object(root / plan_ref) if is_workspace_path(plan_ref) else None
    recorded_slo = stage_clock.get("slo_minutes")
    default_slo = DEFAULT_SLO_MINUTES[phase]
    # Intake is known only while the persisted envelope still belongs to this attempt.
    owned = envelope if isinstance(envelope, dict) and envelope.get("cycle_token") == token else None
    usage = parse_usage(None)
    retry_fields={}
    from knowledge_retry_policy import tester_telemetry
    from check_knowledge_targets import CheckError
    try:
        knowledge=state.get("execution",{}).get("project_knowledge")
        if b3_profile({} if knowledge is None else knowledge):
            projection=tester_telemetry(root,state)
            matched=[item for item in projection["attempts"] if item["cycle_token"]==token and item["phase"]==phase]
            if len(matched)>1:
                raise ValueError("Ambiguous B3 tester telemetry")
            retry_fields["retry_accounting"]=matched[0] if matched else None
            attempt=matched[0]["dispatch_ordinal"] if matched else None
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        # Telemetry is advisory: an invalid profile is not a verified legacy attempt.
        retry_fields.update(retry_accounting=None,retry_accounting_error=str(exc))
        attempt=None
    return {
        **retry_fields,
        "schema": 1,
        "workflow_id": workflow_id,
        "workflow_name": state.get("workflow_name"),
        "phase": phase,
        "cycle": cycle,
        "attempt": attempt,
        "cycle_token": token,
        "handle": dispatch_return.get("handle"),
        "tier": plan.get("tier") if plan and isinstance(plan.get("tier"), str) else None,
        "zero_obligation": bool(phase == PRE_STATE and plan is not None and plan.get("obligations") == []),
        "retest": phase == FINAL_STATE and (cycle > 1 or (attempt is not None and attempt > 1)),
        "dispatched_at": stage_clock.get("dispatched_at"),
        "returned_at": None,
        "elapsed_minutes": None,
        "effective_slo_minutes": recorded_slo if is_number(recorded_slo) and recorded_slo >= default_slo else default_slo,
        "outcome": outcome,
        "intake": intake_of(root, owned, phase),
        "usage": usage,
        "runner_seconds": None,
        "interruptions": {"recorded": recorded_interruptions(state), "reported": None},
        "runtime": None,
        "resolved_model": None,
        "recorded_at": now,
    }


# open


def pre_micro_reasons(root: Path, state: dict[str, Any], plan: dict[str, Any], evidence_dir: Path) -> list[str]:
    """Failed DEC-005 conditions for a PRE plan that claims ``tier: micro``, in contract order."""
    reasons: list[str] = []
    rationale = plan.get("tier_rationale")
    if not isinstance(rationale, str) or not rationale.strip():
        reasons.append("missing_tier_rationale")

    artifacts = state.get("artifacts") if isinstance(state.get("artifacts"), dict) else {}
    if artifacts.get("codebase_preparation_manifest") is not None:
        reasons.append("preparation_present")

    approval = state.get("approval") if isinstance(state.get("approval"), dict) else {}
    scope = approval.get("approved_scope")
    # Only hash-pinned, explicitly declared knowledge write paths are excluded;
    # never exclude arbitrary Markdown or verification files by suffix.
    if isinstance(scope, list) and state.get("execution", {}).get("project_knowledge"):
        try:
            from knowledge_runtime import inspect, approved_paths
            context = inspect(root, state)
            intent = context["intent"] if context else None
            if (intent and approved_paths(state) == set(intent["planned_paths"]) and context["plan"]
                    and context["plan"]["plan_digest"] == intent["plan_digest"]
                    and approval.get("knowledge_approval_ref") == intent["approval_ref"]):
                from check_knowledge_targets import INDEX, evidence_bytes
                evidence_bytes(root, intent["plan_ref"], intent["plan_digest"])
                declaration = intent["declaration"] or {}
                docs = {item["doc"] for item in declaration.get("targets", {}).values()}
                if declaration.get("changes"):
                    docs.add(INDEX)
                scope = [entry for entry in scope if entry not in docs]
            else:
                reasons.append("knowledge_scope_unverified")
        except Exception:  # Unverified knowledge must not reduce the testing tier.
            reasons.append("knowledge_scope_unverified")
    if not isinstance(scope, list) or not 1 <= len(scope) <= 2:
        reasons.append("approved_scope_size")
    if isinstance(scope, list) and any(
        not is_workspace_path(entry) or any(char in entry for char in "*?[") or (root / entry).is_dir()
        for entry in scope
    ):
        reasons.append("approved_scope_not_file")

    obligations = plan.get("obligations")
    if not isinstance(obligations, list):
        obligations = []
        reasons.append("obligation_count")
    elif not obligations:
        reasons.append("zero_obligation")
    elif len(obligations) > 4:
        reasons.append("obligation_count")
    if any(not isinstance(item, dict) or item.get("artifact_action") not in {"reuse", "extend"} for item in obligations):
        reasons.append("artifact_action_create")

    # Risk tags come only from a projection proven to describe the approved plan file.
    projection = load_json_object(evidence_dir / PROJECTION_NAME) or {}
    source = projection.get("source") if isinstance(projection.get("source"), dict) else {}
    body = projection.get("verification_plan") if isinstance(projection.get("verification_plan"), dict) else {}
    cases = body.get("cases") if isinstance(body.get("cases"), list) else None
    plan_ref = artifacts.get("verification_plan")
    current = False
    if cases is not None and is_workspace_path(plan_ref) and source.get("path") == plan_ref:
        try:
            current = hashlib.sha256((root / plan_ref).read_bytes()).hexdigest() == source.get("sha256")
        except OSError:
            current = False
    tags_by_case = {
        case["id"]: case.get("risk_tags") if isinstance(case.get("risk_tags"), list) else []
        for case in cases or [] if isinstance(case, dict) and isinstance(case.get("id"), str)
    }
    covered = True
    risk_tags: list[Any] = []
    for item in obligations:
        ids = item.get("requirement_or_case_ids") if isinstance(item, dict) else None
        referenced = [identifier for identifier in ids if identifier in tags_by_case] if isinstance(ids, list) else []
        covered = covered and bool(referenced)
        for identifier in referenced:
            risk_tags.extend(tags_by_case[identifier])
    if current and risk_tags:
        reasons.append("risk_tags_present")
    if not current or not covered:
        reasons.append("risk_tags_unverifiable")
    return reasons


def plan_errors(plan: dict[str, Any]) -> list[str]:
    """A draft or unresolved final plan is never dispatchable."""
    errors: list[str] = []
    if plan.get("draft") is True:
        errors.append("test_execution_plan: draft plan is not dispatchable (draft: true)")
    unresolved = plan.get("unresolved_cases")
    if isinstance(unresolved, list) and unresolved:
        names = [str(item.get("case_id")) if isinstance(item, dict) else str(item) for item in unresolved]
        errors.append("test_execution_plan: unresolved_cases must be resolved before dispatch: " + ", ".join(names))
    return errors


def slo_arguments(args: argparse.Namespace, phase: str) -> tuple[int, str]:
    default = DEFAULT_SLO_MINUTES[phase]
    if args.slo_minutes is None and args.slo_scope_reason is None:
        return default, DEFAULT_SLO_REASON
    if args.slo_minutes is None or args.slo_scope_reason is None or not args.slo_scope_reason.strip():
        raise Refusal("--slo-minutes and a nonempty --slo-scope-reason must be given together")
    if args.slo_minutes < default:
        raise Refusal(f"--slo-minutes {args.slo_minutes} is below the {phase} default {default}")
    return args.slo_minutes, args.slo_scope_reason


def verify_candidate_stage(root, state, *, opening, explicit):
    try:
        kind=lifecycle_kind(state)
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        raise Refusal(str(exc)) from exc
    if state.get("current_state") in TERMINAL:
        raise Refusal("Historical state is read-only")
    if default_live_enabled() and kind not in ("core","native"):
        issue=definition_error(state,False)
        if issue:
            raise Refusal(issue)
        if kind=="excluded":
            raise Refusal("Excluded workflow has no delivery tester stage")
    if not explicit and kind not in ("core","native"):
        return False
    if kind!="core":
        raise Refusal("Core tester requires default v6 delivery, not legacy or native ownership")
    if not explicit and not default_live_enabled():
        raise Refusal("Staged v6 tester requires --candidate-v6")
    from knowledge_candidate_validation import candidate_errors
    from knowledge_core import pointer
    from check_knowledge_targets import CheckError
    try:
        issues = candidate_errors(root, state)
        if issues:
            raise Refusal("; ".join(issues))
        k = state["execution"]["project_knowledge"]
        if opening:
            if any(k.get(key) for key in ("outstanding_boundary", "expected_review", "dispatch_claim")):
                raise Refusal("Resolve previous core dispatch before opening a new tester cycle")
        else:
            if not k.get("outstanding_boundary") or not k.get("dispatch_claim"):
                raise Refusal("Staged tester close requires claimed core boundary")
            boundary = pointer(root, state["workflow_id"], k["outstanding_boundary"])
            if boundary.get("role") != "tester" or boundary.get("state") != state["current_state"]:
                raise Refusal("Staged tester boundary differs from current phase")
        return True
    except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise Refusal(str(exc)) from exc


def open_stage(args: argparse.Namespace) -> int:
    output: dict[str, Any] = {
        "action": "open", "valid": False, "dispatch_authorized": False, "errors": [], "cycle_token": None,
        "envelope_path": None, "stage_clock": None, "pre_tier": None, "intake": None,
        "superseded_attempt_recorded": False,
    }
    root = Path(args.root).resolve()
    try:
        require_safe_id(args.workflow_id)
        state_path, state, expected_sha = load_state(root, args.workflow_id)
        now = resolve_now(args.now)
        phase = tester_phase(state)
        core_stage=verify_candidate_stage(root, state, opening=True, explicit=args.candidate_v6)
        slo_minutes, slo_reason = slo_arguments(args, phase)
    except Refusal as exc:
        output["errors"] = [str(exc)]
        emit(output)
        return 2

    def failed(errors: list[str]) -> int:
        output["errors"] = errors
        emit(output)
        return 1

    errors: list[str] = []
    pre = phase == PRE_STATE
    if pre and args.report is not None:
        errors.append("--report: PRE has no implementation or remediation report")
    if pre and args.testing_source_state is not None:
        errors.append("--testing-source-state: PRE must not supply testing_source_state")

    artifacts = state.get("artifacts") if isinstance(state.get("artifacts"), dict) else {}
    token = f"{TOKEN_PREFIX[phase]}-{uuid.uuid4().hex}"
    envelope: dict[str, Any] = {
        "workflow_id": args.workflow_id,
        "workflow_name": state.get("workflow_name"),
        "current_state": phase,
        "agent": "tester",
        "cycle_token": token,
        "handle": args.handle,
    }
    envelope_artifacts = {key: artifacts.get(key) for key in FOUR}
    envelope_artifacts[PLAN_SLOT[phase]] = artifacts.get(PLAN_SLOT[phase])
    if not pre:
        envelope["testing_source_state"] = args.testing_source_state
        envelope_artifacts["implementation_or_remediation_report"] = (
            args.report if args.report is not None else artifacts.get("implementation_report")
        )
    envelope["artifacts"] = envelope_artifacts
    envelope["assignments"] = {"requirement_ids": args.requirement_id, "case_ids": args.case_id}
    errors.extend(validate(root, state, envelope))

    evidence_dir = root / RUNTIME_REL / f"{args.workflow_id}-evidence"
    # Plan checks run even after a preflight error so one refusal reports every failed check.
    # Draft and tier are read from the canonical JSON plan; an unreadable plan cannot be cleared.
    plan_ref = envelope_artifacts[PLAN_SLOT[phase]]
    plan = load_json_object(root / plan_ref) if is_workspace_path(plan_ref) else None
    if plan is None:
        errors.append(f"artifacts.{PLAN_SLOT[phase]}: JSON object required to evaluate draft and tier rules")
    elif not pre:
        errors.extend(plan_errors(plan))
    elif plan.get("tier") == "micro":
        reasons = pre_micro_reasons(root, state, plan, evidence_dir)
        output["pre_tier"] = {"tier": "micro", "eligible": not reasons, "reasons": reasons}
        if reasons:
            errors.append(f"pre_test_execution_plan: tier micro is not eligible: {', '.join(reasons)}")
    else:
        output["pre_tier"] = {"tier": "standard", "eligible": None, "reasons": []}
    if errors:
        return failed(errors)

    candidate = copy.deepcopy(state)
    if not isinstance(candidate.get("execution"), dict) or not isinstance(candidate.get("metadata"), dict):
        return failed(["runtime state requires execution and metadata objects"])
    stage_clock = {
        "state": phase, "dispatched_at": now, "returned_at": None, "slo_minutes": slo_minutes,
        "slo_scope_reason": slo_reason, "checked_at": None, "elapsed_minutes": None, "status": "within_slo",
        "escalations": [],
    }
    candidate["execution"]["stage_clock"] = stage_clock
    # checked_at and last_verdict appear at the first close: the schema's verdict enum has no null.
    candidate["execution"]["dispatch_return"] = {
        "cycle_token": token, "handle": args.handle, "wait_started_at": now, "status": "waiting", "triage": [],
    }
    if core_stage:
        from knowledge_stage_evidence import artifact_pointer, tester_inputs
        from check_knowledge_targets import CheckError
        try:
            candidate["execution"]["dispatch_return"]["plan"] = artifact_pointer(root, state, PLAN_SLOT[phase])
            candidate["execution"]["dispatch_return"]["inputs"] = tester_inputs(root,state)
            from workflow_definition import b4_profile
            if b4_profile(state["execution"]["project_knowledge"]):
                from knowledge_stage_evidence import tester_cycle_bindings
                envelope["artifact_bindings"] = tester_cycle_bindings(root,state,token)
        except (CheckError, OSError, ValueError, TypeError, KeyError) as exc:
            from knowledge_diagnostics import guidance
            output["validation_diagnostic"]=guidance(
                {"code":getattr(exc,"code","input_unreadable"),"detail":str(exc),"current_state":phase,
                 "path":getattr(exc,"path",None)},operation="tester-open",details=getattr(exc,"diagnostic_details",None))
            return failed([str(exc)])
    candidate["metadata"]["updated_at"] = now
    staged, errors = stage_candidate(root, state_path, candidate, candidate_v6=args.candidate_v6)
    if staged is None:
        return failed(errors)

    # Checks are done; from here on the run writes. The state replace is the commit point: the
    # envelope is only staged before it, and the envelope and the superseded record become visible
    # after it, so a failed state replace leaves no new envelope and no new telemetry line.
    metrics_path = evidence_dir / METRICS_NAME
    envelope_path = evidence_dir / ENVELOPE_NAME
    staged_envelope = envelope_path.with_name(f"{ENVELOPE_NAME}.{os.getpid()}.tmp")
    created_evidence_dir = not evidence_dir.exists()

    def discard_staged_envelope() -> None:
        try:
            staged_envelope.unlink(missing_ok=True)
            if created_evidence_dir:
                evidence_dir.rmdir()
        except OSError:
            pass  # Residue of a failed run is a temp file or an empty directory, never an envelope.

    # Built before the commit because it reads the prior attempt's state blocks and envelope.
    superseded: dict[str, Any] | None = None
    prior_token = block(state, "dispatch_return").get("cycle_token")
    if isinstance(prior_token, str) and prior_token.strip():
        try:
            existing, _ = read_records(metrics_path)
            if all(record.get("cycle_token") != prior_token for record in existing):
                # The unclosed attempt belongs to the phase its own stage clock recorded.
                prior_phase = str(block(state, "stage_clock").get("state") or "").upper()
                superseded = attempt_record(
                    root, args.workflow_id, state, prior_phase if prior_phase in PLAN_SLOT else phase, existing,
                    load_json_object(envelope_path), now, "superseded_unclosed",
                )
        except (OSError, UnicodeError):
            superseded = None
    try:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        staged_envelope.write_text(json.dumps(envelope, indent=2) + "\n", encoding="utf-8", newline="\n")
    except OSError as exc:
        staged.unlink(missing_ok=True)
        discard_staged_envelope()
        return failed([f"dispatch envelope write failed: {exc}"])
    errors = commit_candidate(staged, state_path, expected_sha)
    if errors:
        discard_staged_envelope()
        return failed(errors)
    if superseded is not None:
        try:
            append_record(metrics_path, superseded)
            output["superseded_attempt_recorded"] = True
        except OSError:
            pass  # Telemetry is never a gate.
    try:
        os.replace(staged_envelope, envelope_path)
    except OSError as exc:
        staged_envelope.unlink(missing_ok=True)
        return failed([
            f"dispatch envelope write failed after the runtime state recorded {token}: {exc}; "
            "run open again before dispatching"
        ])

    output.update(
        valid=True, cycle_token=token, stage_clock=stage_clock, intake=intake_of(root, envelope, phase),
        envelope_path=f"{RUNTIME_REL}/{args.workflow_id}-evidence/{ENVELOPE_NAME}",
    )
    emit(output)
    return 0


# close


def run_checker(name: str, root: Path, workflow_id: str, now: str, *extra: str) -> tuple[int, dict[str, Any] | None, str]:
    result = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / name), "--root", str(root), "--workflow-id", workflow_id,
         "--now", now, *extra, "--json"],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = None
    return result.returncode, payload if isinstance(payload, dict) else None, result.stderr.strip()


def clock_after_return(candidate: dict[str, Any], workflow_id: str, now: str) -> tuple[int, dict[str, Any] | None, str]:
    """Final clock verdict with ``returned_at`` set, computed by the checker on a private copy.

    The checker reads only the state file, so a throwaway root lets it judge the
    candidate before anything is written to the real runtime state.
    """
    with tempfile.TemporaryDirectory() as scratch:
        runtime = Path(scratch) / RUNTIME_REL
        runtime.mkdir(parents=True)
        (runtime / f"{workflow_id}.json").write_text(json.dumps(candidate), encoding="utf-8")
        return run_checker("check_stage_clock.py", Path(scratch), workflow_id, now)


def close_stage(args: argparse.Namespace) -> int:
    output: dict[str, Any] = {
        "action": "close", "delivered": False, "stage_return": None, "stage_clock": None, "runtime_updated": False,
        "telemetry": {"written": False, "path": None, "error": None}, "errors": [],
    }
    root = Path(args.root).resolve()
    try:
        require_safe_id(args.workflow_id)
        state_path, state, expected_sha = load_state(root, args.workflow_id)
        if state.get("execution", {}).get("project_knowledge", {}).get("correction_boundary"):
            raise Refusal("Outstanding correction must settle before tester close; retain the same cycle token")
        now = resolve_now(args.now)
        phase = tester_phase(state)
        core_stage=verify_candidate_stage(root, state, opening=False, explicit=args.candidate_v6)
        token = block(state, "dispatch_return").get("cycle_token")
        if not isinstance(token, str) or not token.strip():
            raise Refusal("no execution.dispatch_return.cycle_token; run open before close")
        if args.no_interruptions and args.interruption:
            raise Refusal("--no-interruptions conflicts with --interruption")
        reported = [] if args.no_interruptions else parse_interruptions(args.interruption) or None
    except Refusal as exc:
        output["errors"] = [str(exc)]
        emit(output)
        return 2

    def failed(errors: list[str]) -> int:
        output["errors"] = errors
        emit(output)
        return 1

    return_code, stage_return, return_stderr = run_checker(
        "check_dispatch_return.py", root, args.workflow_id, now, "--staleness-minutes", str(args.staleness_minutes)
    )
    clock_code, clock, clock_stderr = run_checker("check_stage_clock.py", root, args.workflow_id, now)
    output["stage_return"], output["stage_clock"] = stage_return, clock
    if return_code not in {0, 3} or stage_return is None:
        return failed([f"check_dispatch_return.py did not complete (exit {return_code}): {return_stderr}"])
    if clock_code != 0 or clock is None:
        return failed([f"check_stage_clock.py did not complete (exit {clock_code}): {clock_stderr}"])
    delivered = return_code == 0 and stage_return.get("verdict") == "delivered"
    report_pointer = None
    revision_pointer = None
    delivery_dependencies = None
    seal_check = None
    if core_stage:
        filename = "pre-test-report.md" if phase == PRE_STATE else "test-report.json"
        slot = "pre_test_report" if phase == PRE_STATE else "test_report"
        ref = f"{RUNTIME_REL}/{args.workflow_id}-evidence/{filename}"
        kind = "md" if phase == PRE_STATE else "json"
        observed = stage_return.get("report", {})
        def delivery_diagnostic(code, **details):
            from knowledge_diagnostics import delivery_guidance
            output["delivery_diagnostic"] = {
                "code": code, "artifact_slot": slot, "expected_ref": ref,
                "expected_cycle_token": token, "observed_cycle_token": observed.get(kind + "_token"),
                **delivery_guidance(code), **details,
            }
        if not delivered:
            # A missing/stale artifact is a waiting observation, never a
            # completed delivery or a new authorization to dispatch.
            delivery_diagnostic("missing_canonical_report" if not observed.get(kind + "_path")
                                else "canonical_report_cycle_mismatch")
    if core_stage and delivered:
        from check_knowledge_targets import evidence_bytes, ignored_runtime_ref, CheckError
        if observed.get("delivered_by") != filename:
            delivery_diagnostic("canonical_report_phase_mismatch", observed_report=observed.get("delivered_by"))
            return failed(["Staged tester delivery must match the current phase and canonical report slot"])
        if state["artifacts"].get(slot) != ref:
            delivery_diagnostic("canonical_report_slot_mismatch", observed_ref=state["artifacts"].get(slot))
            return failed(["Staged tester delivery must match the current phase and canonical report slot"])
        try:
            ignored_runtime_ref(root, args.workflow_id, ref)
            from knowledge_stage_evidence import validate_tester_delivery
            from knowledge_artifact_history import retain_bytes
            raw=evidence_bytes(root,ref)
            report_pointer={"ref":ref,"sha256":hashlib.sha256(raw).hexdigest()}
            from knowledge_return_correction import tester_corrected_selection
            tester_corrected_selection(root,state,report_pointer)
            try:
                dependencies=validate_tester_delivery(root,state,raw)
            except (CheckError, ValueError) as validation_error:
                if phase == PRE_STATE:
                    # Diagnostics only: use the same constrained PRE parser
                    # as the validator. Do not adopt a report-declared alias,
                    # infer a missing manifest, or bypass existing recovery.
                    from knowledge_stage_evidence import pre_projection
                    from check_knowledge_targets import optional_regular_path
                    try:
                        pre = pre_projection(raw)
                        declared = pre.get("manifest_ref")
                        pinned = state["artifacts"].get("base_spec_test_manifest")
                        if declared is None and pre.get("status") == "ready":
                            delivery_diagnostic("missing_pre_manifest_ref", manifest_slot="base_spec_test_manifest",
                                                expected_manifest_ref=pinned, observed_manifest_ref=declared)
                        elif declared != pinned:
                            delivery_diagnostic("pre_manifest_ref_mismatch", manifest_slot="base_spec_test_manifest",
                                                expected_manifest_ref=pinned, observed_manifest_ref=declared)
                        elif declared is not None and optional_regular_path(root, declared) is None:
                            delivery_diagnostic("missing_pre_manifest", manifest_slot="base_spec_test_manifest",
                                                expected_manifest_ref=pinned)
                    except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError):
                        # Keep the original validation and recovery diagnostic.
                        pass
                    from knowledge_return_correction import retain_preseal_failure
                    try:
                        output["preseal_recovery"]=retain_preseal_failure(root,state,report_pointer,raw,expected_sha)
                    except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as recovery_error:
                        output["preseal_recovery"]={"action":"hold_and_reconcile","retry_safe":False,
                            "transition_authorized":False,"diagnostic_error":str(recovery_error)}
                raise validation_error
            from workflow_definition import b2_profile
            profiled=b2_profile(state["execution"]["project_knowledge"])
            if profiled:
                from knowledge_delivery_revision import seal
                revision_pointer=seal(root,state,report_pointer,raw,dependencies)
            elif (not block(state, "dispatch_return").get("delivered_report")
                    or "delivery_dependencies" in block(state, "dispatch_return")):
                # Fresh ordinary core delivery pins the same dependency set
                # as the protected validator, without changing index/profile
                # semantics. Never retrofit an already sealed legacy cycle.
                delivery_dependencies = dependencies

            def seal_check():
                # Exact state CAS, exact validated report bytes and dependency
                # identities. No result envelope is required at report close.
                current=evidence_bytes(root,ref,report_pointer["sha256"])
                tester_corrected_selection(root,state,report_pointer)
                if validate_tester_delivery(root,state,current)!=dependencies:
                    raise CheckError("tester_delivery_changed","Tester report dependencies changed before seal")
                retain_bytes(root,args.workflow_id,current)
                if delivery_dependencies is not None:
                    from knowledge_delivery_revision import flatten
                    for dependency in flatten(delivery_dependencies):
                        retain_bytes(root,args.workflow_id,evidence_bytes(root,dependency["ref"],dependency["sha256"]))
                if profiled:
                    from knowledge_delivery_revision import active_boundary,verify_live
                    _,boundary,_=active_boundary(root,state)
                    verify_live(root,state,boundary,revision_pointer,report_pointer,dependencies)
        except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            if "delivery_diagnostic" not in output:
                delivery_diagnostic("tester_delivery_invalid",detail=str(exc))
            from knowledge_diagnostics import guidance
            output["validation_diagnostic"]=guidance(
                {"code":getattr(exc,"code","input_unreadable"),"detail":str(exc),"current_state":phase,
                 "path":getattr(exc,"path",None)},operation="tester-close",details=getattr(exc,"diagnostic_details",None))
            return failed([str(exc)])
    candidate = copy.deepcopy(state)
    execution = candidate["execution"]
    if not isinstance(execution.get("stage_clock"), dict):
        execution["stage_clock"] = {"state": phase}
    stage_clock = execution["stage_clock"]
    # A delivered return is recorded once. ``open`` resets both blocks for every new token, so a
    # stored return with a delivered verdict belongs to this token; re-stamping it would grow the
    # elapsed time and could flip the final status on a repeated close.
    already_returned = (
        isinstance(stage_clock.get("returned_at"), str)
        and bool(stage_clock["returned_at"].strip())
        and block(state, "dispatch_return").get("last_verdict") == "delivered"
    )
    if delivered and not already_returned:
        stage_clock["returned_at"] = now
        clock_code, clock, clock_stderr = clock_after_return(candidate, args.workflow_id, now)
        output["stage_clock"] = clock
        if clock_code != 0 or clock is None:
            return failed([f"check_stage_clock.py did not complete at return (exit {clock_code}): {clock_stderr}"])
        stage_clock.update(elapsed_minutes=clock.get("elapsed_minutes"), status=clock.get("status"))
    stage_clock["checked_at"] = now
    execution["dispatch_return"].update(checked_at=now, last_verdict=stage_return.get("verdict"))
    if core_stage:
        old = execution["dispatch_return"].get("delivered_report")
        if old is not None and old != report_pointer:
            return failed(["Current cycle report changed after delivery; reconcile before retry"])
        if report_pointer is not None:
            execution["dispatch_return"]["delivered_report"] = report_pointer
            if revision_pointer is not None:
                execution["dispatch_return"]["delivery_revision"]=revision_pointer
            if delivery_dependencies is not None:
                execution["dispatch_return"]["delivery_dependencies"]=delivery_dependencies
    if not isinstance(candidate.get("metadata"), dict):
        return failed(["runtime state requires a metadata object"])
    candidate["metadata"]["updated_at"] = now
    staged, errors = stage_candidate(root, state_path, candidate, candidate_v6=args.candidate_v6)
    if staged is None:
        return failed(errors)
    errors = commit_candidate(staged, state_path, expected_sha,before_replace=seal_check)
    if errors:
        return failed(errors)
    # The nested checker verdict is an observation; the top-level
    # delivered flag acknowledges publication only after the state CAS
    # returns successfully. A lost acknowledgement requires reconciliation,
    # not a claim that the state definitely did not commit.
    output["runtime_updated"] = True
    output["delivered"] = delivered

    if delivered:
        evidence_dir = root / RUNTIME_REL / f"{args.workflow_id}-evidence"
        telemetry = output["telemetry"]
        telemetry["path"] = f"{RUNTIME_REL}/{args.workflow_id}-evidence/{METRICS_NAME}"
        # Measurement only: any failure here is reported and changes neither verdict nor exit code.
        try:
            existing, _ = read_records(evidence_dir / METRICS_NAME)
            if any(record.get("cycle_token") == token for record in existing):
                telemetry["error"] = "a record for this cycle_token already exists"
            else:
                record = attempt_record(
                    root, args.workflow_id, candidate, phase, existing,
                    load_json_object(evidence_dir / ENVELOPE_NAME), now, "delivered",
                )
                report = load_json_object(evidence_dir / "test-report.json") or {}
                record.update(
                    returned_at=stage_clock["returned_at"],
                    elapsed_minutes=clock.get("elapsed_minutes"),
                    effective_slo_minutes=clock.get("effective_slo_minutes"),
                    usage=parse_usage(args.usage_json),
                    runner_seconds=(
                        report["runner_seconds"]
                        if report.get("cycle_token") == token and is_number(report.get("runner_seconds")) else None
                    ),
                    runtime=args.runtime,
                    resolved_model=args.resolved_model,
                )
                record["interruptions"]["reported"] = reported
                append_record(evidence_dir / METRICS_NAME, record)
                telemetry["written"] = True
        except (OSError, UnicodeError) as exc:
            telemetry["error"] = str(exc)
    emit(output)
    return 0 if delivered else 3


# summary


def elapsed_stats(records: list[dict[str, Any]]) -> dict[str, Any]:
    values = [record["elapsed_minutes"] for record in records if is_number(record.get("elapsed_minutes"))]
    return {
        "known": len(values),
        "unknown": len(records) - len(values),
        "total": round(float(sum(values)), 1) if values else None,
        "median": round(float(statistics.median(values)), 1) if values else None,
    }


def usage_stats(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Sum only reported values; an unknown value is never counted as 0."""
    usages = [record["usage"] if isinstance(record.get("usage"), dict) else {} for record in records]
    known = sum(1 for usage in usages if any(is_number(usage.get(key)) for key in USAGE_KEYS))
    stats: dict[str, Any] = {"known": known, "unknown": len(records) - known}
    for key in USAGE_KEYS:
        values = [usage[key] for usage in usages if is_number(usage.get(key))]
        stats[key] = sum(values) if values else None
    return stats


def intake_stats(records: list[dict[str, Any]]) -> dict[str, Any]:
    intakes = [record["intake"] if isinstance(record.get("intake"), dict) else {} for record in records]
    totals = {}
    for key in ("bytes", "planning_bytes"):
        values = [intake[key] for intake in intakes if is_number(intake.get(key))]
        totals[key] = sum(values) if values else None
    share = None
    if totals["bytes"] and totals["planning_bytes"] is not None:
        share = round(totals["planning_bytes"] / totals["bytes"], 3)
    return {**totals, "planning_share": share}


def summarize(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    runtime = root / RUNTIME_REL
    try:
        for workflow_id in args.workflow_id:
            require_safe_id(workflow_id)
    except Refusal as exc:
        emit({"action": "summary", "errors": [str(exc)]})
        return 2
    if args.workflow_id:
        workflow_ids = sorted(set(args.workflow_id))
    else:
        workflow_ids = sorted(
            {path.parent.name.removesuffix("-evidence") for path in runtime.glob(f"*-evidence/{METRICS_NAME}")}
            | {path.stem for path in runtime.glob("*.json") if not path.name.startswith(".")}
        )
    workflows: list[str] = []
    records: list[dict[str, Any]] = []
    invalid_lines = 0
    for workflow_id in workflow_ids:
        path = runtime / f"{workflow_id}-evidence" / METRICS_NAME
        try:
            if not path.is_file():
                continue
            found, invalid = read_records(path)
        except (OSError, UnicodeError):
            continue
        workflows.append(workflow_id)
        records.extend(found)
        invalid_lines += invalid

    retry_accounting={}
    from knowledge_retry_policy import tester_telemetry
    from check_knowledge_targets import CheckError
    # Explicit IDs include failures with no metrics file. Existing metrics
    # remain observational; the state graph is the sole accounting source.
    for workflow_id in workflow_ids:
        try:
            state=load_json_object(runtime / (workflow_id+".json"))
            if not isinstance(state,dict):
                continue
            knowledge=state.get("execution",{}).get("project_knowledge")
            if not b3_profile({} if knowledge is None else knowledge):
                continue
            retry_accounting[workflow_id]=tester_telemetry(root,state)
        except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            retry_accounting[workflow_id]={"error":str(exc)}
    zero_pre = [r for r in records if r.get("phase") == PRE_STATE and r.get("zero_obligation") is True]
    retest = [r for r in records if r.get("retest") is True]
    emit({
        "action": "summary",
        "workflows": workflows,
        "records": len(records),
        "invalid_lines": invalid_lines,
        **({"retry_accounting":retry_accounting} if retry_accounting else {}),
        "attempts": {
            "total": len(records),
            "delivered": sum(1 for r in records if r.get("outcome") == "delivered"),
            "superseded_unclosed": sum(1 for r in records if r.get("outcome") == "superseded_unclosed"),
        },
        "elapsed_minutes": elapsed_stats(records),
        "usage": usage_stats(records),
        "zero_obligation_pre": {
            "attempts": len(zero_pre), "elapsed_minutes": elapsed_stats(zero_pre), "usage": usage_stats(zero_pre),
        },
        "retest": {
            "attempts": len(retest), "elapsed_minutes": elapsed_stats(retest), "usage": usage_stats(retest),
            "intake": intake_stats(retest),
        },
    })
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="action", required=True)

    opener = commands.add_parser("open", help="Preflight a tester dispatch and record the stage blocks")
    opener.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    opener.add_argument("--workflow-id", required=True)
    opener.add_argument("--case-id", action="append", default=[], help="Assigned case ID. May be repeated.")
    opener.add_argument("--requirement-id", action="append", default=[], help="Assigned requirement ID. May be repeated.")
    opener.add_argument("--testing-source-state", help="TESTING only: IMPLEMENTATION | REMEDIATION | TEST_REMEDIATION")
    opener.add_argument("--report", help="TESTING only: implementation/remediation report (workspace path)")
    opener.add_argument("--handle", choices=("tracked_task", "resumed_turn"), default="tracked_task")
    opener.add_argument("--slo-minutes", type=int, help="Scope-adjusted SLO; at least the phase default")
    opener.add_argument("--slo-scope-reason", help="Approved-scope reason; required with --slo-minutes")
    opener.add_argument("--now", help="ISO-8601 timestamp with offset (default: current UTC time)")
    opener.add_argument('--candidate-v6', action='store_true')
    opener.set_defaults(handler=open_stage)

    closer = commands.add_parser("close", help="Record the stage-return and stage-clock verdicts")
    closer.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    closer.add_argument("--workflow-id", required=True)
    closer.add_argument("--usage-json", help="Inline JSON object with the usage values the runtime showed")
    closer.add_argument("--runtime", help="Runtime label for the telemetry record")
    closer.add_argument("--resolved-model", help="Model label for the telemetry record")
    closer.add_argument("--interruption", action="append", default=[], metavar="KIND[=MINUTES]",
                        help="quota | provider | user_wait | tool | unknown. May be repeated.")
    closer.add_argument("--no-interruptions", action="store_true", help="Record that no interruption occurred")
    closer.add_argument("--staleness-minutes", type=float, default=10, help="Passed to check_dispatch_return.py")
    closer.add_argument("--now", help="ISO-8601 timestamp with offset (default: current UTC time)")
    closer.add_argument('--candidate-v6', action='store_true')
    closer.set_defaults(handler=close_stage)

    summary = commands.add_parser("summary", help="Aggregate dispatch telemetry records")
    summary.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    summary.add_argument("--workflow-id", action="append", default=[], help="Limit to this workflow. May be repeated.")
    summary.set_defaults(handler=summarize)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
