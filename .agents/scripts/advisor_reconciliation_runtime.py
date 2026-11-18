"""Small structural adapter for runtime validation; JS collector remains semantic authority.

Batch B deliberately cannot certify real OMP session lineage or advisor settlement.
Observe mode never blocks terminal runtime completion on absent/missing ledgers;
unsupported enforce mode fails closed rather than claiming a zero-miss guarantee.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def advisor_reconciliation_errors(root: Path, state: dict[str, Any]) -> list[str]:
    execution = state.get('execution')
    checkpoint = execution.get('advisor_reconciliation') if isinstance(execution, dict) else None
    if checkpoint is None:
        return []  # Legacy / non-opted-in workflow; never silently migrate.
    if not isinstance(checkpoint, dict):
        return ['execution.advisor_reconciliation must be an object']
    mode = checkpoint.get('mode')
    if mode not in ('observe', 'enforce'):
        return ['execution.advisor_reconciliation.mode must be observe or enforce']
    workflow_id = state.get('workflow_id')
    if not isinstance(workflow_id, str) or not workflow_id.isascii() or not workflow_id or \
       any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in workflow_id) or len(workflow_id) > 80:
        return ['workflow_id must be a safe ledger identity']
    expected = f'.agents/orchestration/runtime/{workflow_id}-evidence/advisor-concerns.json'
    ledger_ref = checkpoint.get('ledger_ref')
    if ledger_ref is not None and ledger_ref != expected:
        return ['execution.advisor_reconciliation.ledger_ref must equal the canonical workflow evidence path']
    if mode == 'enforce':
        # No caller is allowed to assert attestation=verified until an installed OMP probe
        # demonstrates trusted main/child inventory, native delivery and async drain.
        return ['enforce mode not certified in Batch B; remain observe until runtime probes pass']
    # Observe records are optional and advisory. Do not gate unrelated completion.
    return []
