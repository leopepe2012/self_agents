"""Small structural adapter for runtime validation; JS collector remains semantic authority.

Batch B deliberately cannot certify real OMP session lineage or advisor settlement.
Observe mode never blocks terminal runtime completion on absent/missing ledgers;
unsupported enforce mode fails closed rather than claiming a zero-miss guarantee.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
import subprocess
import json


def advisor_reconciliation_errors(root: Path, state: dict[str, Any]) -> list[str]:
    execution = state.get('execution')
    checkpoint = execution.get('advisor_reconciliation') if isinstance(execution, dict) else None
    if checkpoint is None:
        return []  # Legacy / non-opted-in workflow; never silently migrate.
    if not isinstance(checkpoint, dict):
        return ['execution.advisor_reconciliation must be an object']
    mode = checkpoint.get('mode')
    if mode not in ('observe', 'checkpoint', 'enforce'):
        return ['execution.advisor_reconciliation.mode must be observe, checkpoint or enforce']
    workflow_id = state.get('workflow_id')
    if not isinstance(workflow_id, str) or not workflow_id.isascii() or not workflow_id or \
       any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in workflow_id) or len(workflow_id) > 80:
        return ['workflow_id must be a safe ledger identity']
    expected = f'.agents/orchestration/runtime/{workflow_id}-evidence/advisor-concerns.json'
    ledger_ref = checkpoint.get('ledger_ref')
    if ledger_ref is not None and ledger_ref != expected:
        return ['execution.advisor_reconciliation.ledger_ref must equal the canonical workflow evidence path']
    if mode in ('checkpoint', 'enforce'):
        if ledger_ref != expected:
            return [f'{mode} requires an explicit canonical ledger_ref']
        if state.get('status') != 'completed' and state.get('current_state') != 'COMPLETED':
            return []  # Nonterminal records may opt in without creating a false-green.
        # Run the shared JS engine only for an opted-in terminal candidate.
        # No shell, Windows child window hidden; no duplicate JSONL parser in Python.
        script = root / '.agents' / 'scripts' / 'advisor-reconcile.mjs'
        if not script.is_file():
            return ['shared enforcement CLI unavailable']
        try:
            result = subprocess.run(
                ['node', str(script), 'check', '--root', str(root), '--workflow-id', workflow_id],
                cwd=root, shell=False, capture_output=True, text=True, timeout=20,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return [f'shared enforcement check unavailable: {type(exc).__name__}']
        if result.returncode != 0:
            try:
                report = json.loads(result.stdout)
                reasons = (report.get('problems') or []) + (report.get('outstanding') or [])
                return ['terminal reconciliation denied: ' + ', '.join(map(str, reasons[:8]))]
            except (ValueError, AttributeError, TypeError):
                return [f'terminal reconciliation check failed with exit {result.returncode}']
        try:
            report = json.loads(result.stdout)
        except ValueError:
            return ['terminal reconciliation produced invalid verdict']
        if report.get('status') != 'pass' or report.get('workflow_id') != workflow_id:
            return ['terminal reconciliation did not return a verified pass']
        return []
    # Observe records are optional and advisory. Do not gate unrelated completion.
    return []
