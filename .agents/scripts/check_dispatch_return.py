#!/usr/bin/env python3
"""Read-only stage-return checker for tester-owned workflow stages.

Computes whether the current tester dispatch cycle has delivered its report
purely from durable files: the persisted runtime state
(``execution.dispatch_return.cycle_token``), the evidence-directory liveness
sidecar ``<workflow_id>-evidence/cycle-state.json``, and the canonical report
slots (``test-report.json``, or the ``pre-test-report.md`` fenced YAML).
Delivery is token equality only; file mtimes are never a signal. Advisory
like the stage clock: the verdict never drops obligations, weakens a guard,
or authorizes a transition, and the script never mutates runtime state.

Verdicts (with ``T`` the current ``dispatch_return.cycle_token``):

- ``delivered``: a canonical report carries ``cycle_token == T`` (the report
  wins over the sidecar).
- ``in_progress``: the sidecar carries ``T`` and no report does.
- ``not_started``: neither the sidecar nor a report carries ``T``.
- ``stale_leftover``: sidecar/report carry a superseded token; history only.
- ``unknown``: no usable cycle token (``dispatch_return`` missing or blank).
- ``unmonitored``: the current state has no stage-return guard.

Exit codes: 0 delivered; 3 waiting (every other verdict — re-check within the
budget or run the triage ladder per ``RUNTIME_CONTRACT.md``); 1 data errors
during the check; 2 safety refusal before any evaluation (unsafe workflow id,
missing or unparseable runtime state, invalid ``--now``/``--wait-seconds``).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RUNTIME_REL = Path(".agents") / "orchestration" / "runtime"
GUARDED_STATES = {"PRE_IMPLEMENT_TESTING", "TESTING"}
DEFAULT_SLO_MINUTES = {"PRE_IMPLEMENT_TESTING": 30, "TESTING": 20}
DEFAULT_STALENESS_MINUTES = 10
MAX_WAIT_SECONDS = 300
FENCE_RE = re.compile(r"^```[^\n]*\n.*?^```", re.MULTILINE | re.DOTALL)
TOKEN_RE = re.compile(r"^[ ]{0,4}cycle_token:(.*)$", re.MULTILINE)


def parse_timestamp(value: Any, field: str, warnings: list[str], errors: list[str]) -> datetime | None:
    """Parse an ISO-8601 timestamp; naive values are assumed UTC with a warning."""
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{field}: missing or empty timestamp")
        return None
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        errors.append(f"{field}: malformed ISO-8601 timestamp {value!r}")
        return None
    if parsed.tzinfo is None:
        warnings.append(f"{field}: timestamp {value!r} has no timezone; assuming UTC")
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def extract_pre_report_token(md_text: str) -> str | None:
    """Cycle token from the fenced YAML block containing ``pre_test_report:``.

    The whole same-line value is decoded with the scalar grammar of the PRE
    report. No fenced ``pre_test_report:`` block, any such block without a
    ``cycle_token`` line, conflicting values or any malformed value yield
    ``None`` (never a delivery claim). File mtimes are not consulted.
    """
    from check_knowledge_targets import scalar

    unique: set[str] = set()
    for fence in FENCE_RE.findall(md_text):
        if not re.search(r"^\s{0,4}pre_test_report:", fence, re.MULTILINE):
            continue
        values = TOKEN_RE.findall(fence)
        if not values:
            return None
        for value in values:
            try:
                token, rest = scalar(value)
            except ValueError:
                return None
            # A value follows whitespace, and only a separated comment may follow the value.
            if not value[0].isspace() or (rest.strip() and not re.match(r"\s+#", rest)):
                return None
            unique.add(token)
    return unique.pop() if len(unique) == 1 else None


def resolve_budget(state: dict[str, Any], state_name: str) -> dict[str, Any]:
    """Effective wait budget/hard cap, single-sourced from the stage clock.

    The wait budget is the effective stage-clock SLO (``max(default,
    recorded)``; scope adjustments go through ``stage_clock.slo_minutes``
    with its reason rule) and the hard cap is 2x that budget.
    """
    default_slo = DEFAULT_SLO_MINUTES.get(state_name)
    recorded_slo = None
    execution = state.get("execution")
    stage_clock = execution.get("stage_clock") if isinstance(execution, dict) else None
    if isinstance(stage_clock, dict):
        value = stage_clock.get("slo_minutes")
        if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
            recorded_slo = value
    effective_slo = None
    if default_slo is not None:
        effective_slo = max(default_slo, recorded_slo) if recorded_slo else default_slo
    return {
        "default_slo_minutes": default_slo,
        "recorded_slo_minutes": recorded_slo,
        "effective_slo_minutes": effective_slo,
        "wait_budget_minutes": effective_slo,
        "hard_cap_minutes": 2 * effective_slo if effective_slo else None,
    }


def compute_verdict(
    state: dict[str, Any],
    evidence_dir: Path,
    token_arg: str | None,
    now: datetime,
    staleness_minutes: int,
    warnings: list[str],
    errors: list[str],
) -> dict[str, Any]:
    """One durable-file evaluation of the stage-return verdict."""
    state_name = str(state.get("current_state", "")).upper()
    execution = state.get("execution")
    dispatch_return = execution.get("dispatch_return") if isinstance(execution, dict) else None

    token: str | None = token_arg
    token_source = "argument" if token_arg else "runtime"
    if not token and isinstance(dispatch_return, dict):
        value = dispatch_return.get("cycle_token")
        if isinstance(value, str) and value.strip():
            token = value.strip()
    verdict_data: dict[str, Any] = {
        "state": state_name or None,
        "monitored": state_name in GUARDED_STATES,
        "cycle_token": token,
        "token_source": token_source if token else None,
        "report": {
            "json_path": None,
            "json_token": None,
            "md_path": None,
            "md_token": None,
            "delivered_by": None,
        },
        "sidecar": {
            "path": None,
            "cycle_token": None,
            "phase": None,
            "updated_at": None,
            "age_minutes": None,
            "fresh": None,
        },
        "budget": {},
        "waited_minutes": None,
        "verdict": "unknown",
        "recommendation": None,
    }
    if state_name not in GUARDED_STATES:
        verdict_data["verdict"] = "unmonitored"
        verdict_data["recommendation"] = "none: state has no stage-return guard"
        return verdict_data
    if not token:
        warnings.append(
            "no execution.dispatch_return.cycle_token and no --cycle-token; "
            "record the stage-return block before the next tester dispatch"
        )
        verdict_data["recommendation"] = (
            "record execution.dispatch_return with a fresh cycle_token before dispatch "
            "(stage-return guard); nothing to wait on yet"
        )
        return verdict_data

    report = verdict_data["report"]
    sidecar = verdict_data["sidecar"]

    json_path = evidence_dir / "test-report.json"
    md_path = evidence_dir / "pre-test-report.md"
    report["json_path"] = str(json_path) if json_path.is_file() else None
    report["md_path"] = str(md_path) if md_path.is_file() else None

    if json_path.is_file():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"test-report.json: unparseable report: {exc}")
            payload = None
        if isinstance(payload, dict):
            value = payload.get("cycle_token")
            if isinstance(value, str) and value.strip():
                report["json_token"] = value.strip()
    if md_path.is_file():
        try:
            md_text = md_path.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"pre-test-report.md: unreadable report: {exc}")
            md_text = ""
        report["md_token"] = extract_pre_report_token(md_text)

    sidecar_path = evidence_dir / "cycle-state.json"
    sidecar["path"] = str(sidecar_path) if sidecar_path.is_file() else None
    if sidecar_path.is_file():
        try:
            payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"cycle-state.json: unparseable sidecar: {exc}")
            payload = None
        if isinstance(payload, dict):
            value = payload.get("cycle_token")
            if isinstance(value, str) and value.strip():
                sidecar["cycle_token"] = value.strip()
            phase = payload.get("phase")
            if isinstance(phase, str) and phase.strip():
                sidecar["phase"] = phase.strip()
            updated_at = payload.get("updated_at")
            if isinstance(updated_at, str) and updated_at.strip():
                sidecar["updated_at"] = updated_at
                moment = parse_timestamp(
                    updated_at, "cycle-state.json.updated_at", warnings, errors
                )
                if moment is not None:
                    # Callers may pass `now` in whole seconds while updated_at has microseconds.
                    age = (now.replace(microsecond=0) - moment.replace(microsecond=0)).total_seconds() / 60.0
                    if age < 0:
                        errors.append(
                            f"negative sidecar age ({age:.1f}m); timestamps are inconsistent"
                        )
                    else:
                        sidecar["age_minutes"] = round(age, 1)
                        sidecar["fresh"] = age <= staleness_minutes

    verdict_data["budget"] = resolve_budget(state, state_name)
    if isinstance(dispatch_return, dict):
        started = parse_timestamp(
            dispatch_return.get("wait_started_at"),
            "dispatch_return.wait_started_at",
            warnings,
            errors,
        )
        if started is not None:
            waited = (now - started).total_seconds() / 60.0
            if waited < 0:
                errors.append(
                    f"negative wait time ({waited:.1f}m); timestamps are inconsistent"
                )
            else:
                verdict_data["waited_minutes"] = round(waited, 1)

    if report["json_token"] == token:
        report["delivered_by"] = "test-report.json"
        verdict_data["verdict"] = "delivered"
        verdict_data["recommendation"] = (
            "proceed: apply the normal report and transition guards to the delivered report"
        )
        return verdict_data
    if report["md_token"] == token:
        report["delivered_by"] = "pre-test-report.md"
        verdict_data["verdict"] = "delivered"
        verdict_data["recommendation"] = (
            "proceed: apply the normal report and transition guards to the delivered report"
        )
        return verdict_data

    superseded = any(
        value is not None and value != token
        for value in (
            report["json_token"],
            report["md_token"],
            sidecar["cycle_token"],
        )
    )
    budget_minutes = verdict_data["budget"].get("wait_budget_minutes")
    waited = verdict_data["waited_minutes"]
    past_budget = (
        isinstance(budget_minutes, int)
        and isinstance(waited, (int, float))
        and waited >= budget_minutes
    )
    if sidecar["cycle_token"] == token:
        verdict_data["verdict"] = "in_progress"
        if sidecar["fresh"]:
            verdict_data["recommendation"] = (
                "waiting: sidecar is current and fresh; "
                + (
                    "it is still fresh past the wait budget — apply the budget-boundary rule "
                    "(one extension to the hard cap, then surface to the user; a live "
                    "dispatch is never recorded as lost)"
                    if past_budget
                    else "re-check within the wait budget"
                )
            )
        else:
            verdict_data["recommendation"] = (
                "triage: sidecar is STALE past the wait budget; probe the child channel "
                "once, then follow the dispatch-loss rules (no obligation may be dropped)"
                if past_budget
                else "waiting: sidecar is STALE but the wait budget is not exhausted — a "
                "long phase may exceed the cadence; re-check, and probe once the budget "
                "is reached"
            )
    elif superseded:
        verdict_data["verdict"] = "stale_leftover"
        verdict_data["recommendation"] = (
            "triage: only superseded-cycle evidence remains past the wait budget; probe "
            "the child channel once, then follow the dispatch-loss rules "
            "(no obligation may be dropped)"
            if past_budget
            else "waiting: only superseded-cycle evidence exists so far; re-check within "
            "the wait budget (a superseded report is history, never a wait-exit condition)"
        )
    else:
        verdict_data["verdict"] = "not_started"
        verdict_data["recommendation"] = (
            "triage: no current-cycle evidence past the wait budget; probe the child "
            "channel once, then follow the dispatch-loss rules (no obligation may be dropped)"
            if past_budget
            else "waiting: no current-cycle evidence yet; re-check within the wait budget"
        )
    return verdict_data


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    parser.add_argument("--workflow-id", required=True, help="Workflow id of the persisted runtime state")
    parser.add_argument("--cycle-token", help="Override token (default: runtime dispatch_return.cycle_token)")
    parser.add_argument(
        "--staleness-minutes",
        type=float,
        default=DEFAULT_STALENESS_MINUTES,
        help=f"Sidecar freshness threshold in minutes (default: {DEFAULT_STALENESS_MINUTES})",
    )
    parser.add_argument(
        "--wait-seconds",
        type=float,
        default=0.0,
        help=f"Bounded re-check loop in seconds, 0..{MAX_WAIT_SECONDS} (default: 0 = single shot)",
    )
    parser.add_argument("--now", help="ISO-8601 'current time' override for deterministic checks")
    parser.add_argument("--json", action="store_true", help="Print the verdict as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    warnings: list[str] = []
    errors: list[str] = []
    root = Path(args.root).resolve()
    workflow_id = args.workflow_id
    if not workflow_id or "/" in workflow_id or "\\" in workflow_id or ".." in workflow_id:
        print("refused: --workflow-id must be a single safe path segment", file=sys.stderr)
        return 2
    if args.wait_seconds < 0 or args.wait_seconds > MAX_WAIT_SECONDS:
        print(f"refused: --wait-seconds must be within 0..{MAX_WAIT_SECONDS}", file=sys.stderr)
        return 2
    token_arg = args.cycle_token.strip() if isinstance(args.cycle_token, str) else None
    if args.cycle_token is not None and not token_arg:
        print("refused: --cycle-token must be nonempty when provided", file=sys.stderr)
        return 2

    runtime_dir = (root / RUNTIME_REL).resolve()
    state_path = runtime_dir / f"{workflow_id}.json"
    if not state_path.is_file():
        print(f"refused: runtime state not found: {state_path}", file=sys.stderr)
        return 2
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"refused: cannot parse runtime state: {exc}", file=sys.stderr)
        return 2

    now = None
    if args.now is not None:
        now = parse_timestamp(args.now, "--now", warnings, errors)
        if now is None:
            for error in errors:
                print(f"error: {error}", file=sys.stderr)
            return 2

    evidence_dir = (runtime_dir / f"{workflow_id}-evidence").resolve()

    def evaluate() -> dict[str, Any]:
        clock = now or datetime.now(timezone.utc)
        return compute_verdict(
            state, evidence_dir, token_arg, clock, args.staleness_minutes, warnings, errors
        )

    verdict_data = evaluate()
    if args.wait_seconds > 0 and not errors and verdict_data["verdict"] != "delivered":
        deadline = time.monotonic() + args.wait_seconds
        while time.monotonic() < deadline and not errors:
            time.sleep(min(2.0, max(0.2, deadline - time.monotonic())))
            verdict_data = evaluate()
            if verdict_data["verdict"] == "delivered":
                break

    if errors:
        verdict_data["verdict"] = "unknown"
        verdict_data["recommendation"] = "inspect stage-return files; the check did not complete"

    output = {"workflow_id": workflow_id, **verdict_data, "warnings": warnings, "errors": errors}
    if args.json:
        print(json.dumps(output, indent=2))
    else:
        report = verdict_data["report"]
        sidecar = verdict_data["sidecar"]
        print(
            f"workflow: {workflow_id} (state {verdict_data['state']}, "
            f"verdict {verdict_data['verdict']}, token {verdict_data['cycle_token']}, "
            f"delivered_by {report['delivered_by']}, sidecar phase {sidecar['phase']} "
            f"age {sidecar['age_minutes']}m fresh {sidecar['fresh']})"
        )
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    return 0 if verdict_data["verdict"] == "delivered" else 3


if __name__ == "__main__":
    sys.exit(main())
