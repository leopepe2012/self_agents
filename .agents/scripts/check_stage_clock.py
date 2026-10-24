#!/usr/bin/env python3
"""Read-only wall-clock SLO check for tester-owned workflow stages.

Computes the elapsed wall time of the current ``PRE_IMPLEMENT_TESTING`` or
``TESTING`` stage from a persisted runtime state and compares it against the
stage SLO (defaults: PRE 30 minutes, TESTING 20 minutes; an in-state
``execution.stage_clock.slo_minutes`` may only raise the limit). Advisory
only: the verdict never authorizes dropping obligations or skipping guards.

Start time comes from ``execution.stage_clock.dispatched_at`` when present,
otherwise from the newest ``history`` entry whose target equals the current
state. A stage without either source is ``unknown`` (exit 0); malformed
timestamps are a data error (exit 1). ``--now`` overrides the clock for
deterministic re-checks and tests.

Exit codes: 0 check completed (verdict in ``status``; ``exceeded`` is a
verdict, not a script error), 1 data errors during the check, 2 safety
refusal before any evaluation (unsafe workflow id, missing or unparseable
runtime state, invalid ``--now``).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RUNTIME_REL = Path(".agents") / "orchestration" / "runtime"
DEFAULT_SLO_MINUTES = {"PRE_IMPLEMENT_TESTING": 30, "TESTING": 20}
EXCEEDED_RECOMMENDATION = (
    "surface_to_user: stage exceeded its wall-clock SLO; the user decides "
    "continue/abort/re-dispatch. Never drop obligations or weaken guards on the clock alone."
)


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


def history_fallback_at(state: dict[str, Any], current_state: str) -> str | None:
    """Newest history entry timestamp whose target equals the current state."""
    history = state.get("history")
    if not isinstance(history, list):
        return None
    for entry in reversed(history):
        if not isinstance(entry, dict):
            continue
        target = str(entry.get("to") or entry.get("to_state") or "").upper()
        if target == current_state:
            at = entry.get("at")
            if isinstance(at, str) and at.strip():
                return at
    return None


def resolve_effective_slo(
    stage_clock: dict[str, Any] | None, default_slo: int, warnings: list[str]
) -> int | None:
    """Effective SLO is max(default, recorded); below-default recordings are ignored."""
    if not isinstance(stage_clock, dict):
        return None
    recorded = stage_clock.get("slo_minutes")
    if recorded is None:
        return None
    if isinstance(recorded, bool) or not isinstance(recorded, int) or recorded < 1:
        warnings.append(f"stage_clock.slo_minutes: invalid value {recorded!r}; using default")
        return None
    if recorded < default_slo:
        warnings.append(
            f"stage_clock.slo_minutes: {recorded} is below the default {default_slo}; "
            "a scope adjustment may only raise the SLO. Using the default."
        )
        return None
    reason = stage_clock.get("slo_scope_reason")
    if not isinstance(reason, str) or not reason.strip():
        warnings.append(
            "stage_clock.slo_minutes is set above the default without slo_scope_reason; "
            "the contract requires an approved-scope reason for a scope adjustment."
        )
    return recorded


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    parser.add_argument("--workflow-id", required=True, help="Workflow id of the persisted runtime state")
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
    if now is None:
        now = datetime.now(timezone.utc)

    current_state = str(state.get("current_state", "")).upper()
    verdict: dict[str, Any] = {
        "workflow_id": workflow_id,
        "state": current_state or None,
        "monitored": current_state in DEFAULT_SLO_MINUTES,
        "start_source": None,
        "started_at": None,
        "elapsed_minutes": None,
        "default_slo_minutes": None,
        "recorded_slo_minutes": None,
        "effective_slo_minutes": None,
        "status": "unknown",
        "recommendation": None,
        "warnings": warnings,
        "errors": errors,
    }

    if current_state not in DEFAULT_SLO_MINUTES:
        verdict["status"] = "unmonitored"
        verdict["recommendation"] = "none: state has no stage-clock SLO"
    else:
        default_slo = DEFAULT_SLO_MINUTES[current_state]
        verdict["default_slo_minutes"] = default_slo
        execution = state.get("execution")
        stage_clock = execution.get("stage_clock") if isinstance(execution, dict) else None
        recorded_slo = resolve_effective_slo(stage_clock, default_slo, warnings)
        verdict["recorded_slo_minutes"] = recorded_slo if isinstance(recorded_slo, int) else None
        verdict["effective_slo_minutes"] = recorded_slo if isinstance(recorded_slo, int) else default_slo

        dispatched_at: Any = None
        if isinstance(stage_clock, dict):
            dispatched_at = stage_clock.get("dispatched_at")
        start = None
        if isinstance(dispatched_at, str) and dispatched_at.strip():
            verdict["start_source"] = "stage_clock"
            verdict["started_at"] = dispatched_at
            start = parse_timestamp(dispatched_at, "stage_clock.dispatched_at", warnings, errors)
        else:
            fallback = history_fallback_at(state, current_state)
            if fallback is not None:
                verdict["start_source"] = "history"
                verdict["started_at"] = fallback
                start = parse_timestamp(fallback, "history entry at", warnings, errors)
            else:
                warnings.append(
                    "no stage_clock.dispatched_at and no matching history entry; "
                    "cannot determine stage start"
                )

        if start is not None:
            end = now
            if isinstance(stage_clock, dict):
                returned_at = stage_clock.get("returned_at")
                if isinstance(returned_at, str) and returned_at.strip():
                    end = parse_timestamp(
                        returned_at, "stage_clock.returned_at", warnings, errors
                    ) or now
            elapsed = (end - start).total_seconds() / 60.0
            if elapsed < 0:
                errors.append(
                    f"negative elapsed time ({elapsed:.1f}m); timestamps are inconsistent"
                )
            else:
                verdict["elapsed_minutes"] = round(elapsed, 1)
                effective = verdict["effective_slo_minutes"]
                if elapsed > effective:
                    verdict["status"] = "exceeded"
                    verdict["recommendation"] = EXCEEDED_RECOMMENDATION
                else:
                    verdict["status"] = "within_slo"
                    verdict["recommendation"] = "none: stage is within its wall-clock SLO"

    if errors:
        verdict["status"] = "unknown"
        verdict["recommendation"] = "inspect stage-clock timestamps; the check did not complete"
    if args.json:
        print(json.dumps(verdict, indent=2))
    else:
        print(
            f"workflow: {workflow_id} (state {verdict['state']}, "
            f"status {verdict['status']}, elapsed {verdict['elapsed_minutes']}m, "
            f"effective SLO {verdict['effective_slo_minutes']}m, "
            f"start {verdict['start_source']})"
        )
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
