# Show the next step for open integration debt

<a id="REQ-001"></a>

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"Only when one initial remediation can bind all open debt in the current phase, inspect includes remediation_hint with action arm and every open receipt ID in debt order. Otherwise omit the key. Preserve allowed_actions, debt and blockers."}
]}
```

Example top-level field: `"remediation_hint":{"action":"arm","debt_refs":["<receipt_id>"]}`. The IDs are the corresponding `debt[].receipt_ref` values, not attempt IDs. Never emit null, an empty hint or a partial list.

Require a normal, initialized, nonterminal inspection, nonempty debt with one original (role, phase, slot), that phase current, and each receipt logged for its own attempt. No held claim, armed boundary (including an unclaimed remediation), other outstanding work or pending Git integration. Omit on `BLOCKED`, phase mismatch, mixed work, incomplete receipts or degraded inspection.

This is advice, not approval, a complete payload or a new allowed action. The orchestrator still decides, prepares the exact receipt-path union and submits under live guards. No admission, schema or state change. No open design questions.
