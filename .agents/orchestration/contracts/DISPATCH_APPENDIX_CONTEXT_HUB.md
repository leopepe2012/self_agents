# Dispatch Contract Appendix — Context Hub

**Loading condition:** Before considering optional Context Hub delivery to a planner, or before assigning, collecting or evaluating Context Hub samples.

Orchestrator only. Conditional part of [`DISPATCH_CONTRACT.md`](./DISPATCH_CONTRACT.md); that core stays mandatory.

Nothing here authorizes a dispatch. No result of this procedure replaces approval, an independent gate, source verification or an access control.

## Optional planner delivery

### Eligibility

Optional delivery is disabled by default and has no shadow stage. All of the following must hold:

- **Runtime and consumer.** The actual runtime is OMP and the actual consumer is the `planner` role. Take both from the invocation. Never infer them from a model name or from hints in the runtime state.
- **Workflow.** The workflow is `wf_feature_development` or `wf_bug_resolving`. `wf_quick_update` qualifies only with `TARGETED_EXPLORATION` as its current state or as an exact history `from` or `to` value. An artifact filename or a shortcut event is not evidence of exploration.
- **Opt-in.** Exactly one enabled notes entry reads `context_hub=selective_v1; approval_ref=<nonempty reference>`. An absent, malformed, duplicate or conflicting Hub note disables delivery. A pilot sample note alone does not enable it.
- **No exclusion.** Either of these notes excludes the workflow:
  - any note that contains `jev_optional_dispatch=shadow_v1`, also with companion text;
  - a notes string whose first `; `-separated field, after surrounding whitespace is trimmed, equals exactly `context_hub_sample=baseline`, also when attribution fields follow.

[RUNTIME](./RUNTIME_CONTRACT.md#context-hub-lite-p1-evidence) governs root explorer evidence: token delivery, acceptance, decoding of the received text, storage, supersession and the reconciliation that a validator triggers. Follow that procedure before you attempt a selection. Do not reconstruct a lost root-call binding and do not promote a nested return.

### Select

1. Compose the mandatory References and the required inline payloads first. Optional content never changes them.
2. Take the complete list of mandatory paths from the final composed planner dispatch, not from the runtime state.
3. Run the selector. Repeat `--mandatory-ref` for every mandatory path, one base file path per flag, without section or line selectors. Zero mandatory paths is valid.

```text
python .agents/scripts/select_optional_context.py --root <workspace> --runtime <runtime.json> --runtime-kind omp --consumer-role planner --mandatory-ref <base-file-path>
```

If the prompt changes, rerun the selector against the newly composed mandatory-only dispatch. Replace the earlier optional output; never append it twice.

The selector applies these rules:

- It emits all usable, accepted, non-superseded root-explorer records of the same workflow in persisted order, less mandatory duplicates. It does no relevance ranking, evidence summary or symbol filtering.
- It checks ordered relations before filesystem usability, and supersession before mandatory de-duplication. An invalid or unusable successor suppresses nothing. A mandatory successor still suppresses its predecessors.
- Entries with a result contract take precedence and are never Hub candidates.
- Safety checks come before canonical path equality. Windows equality normalizes case and separators; POSIX stays case-sensitive. Equality never grants access permission.
- A record whose anchored handoff is missing or changed, or whose path is unsafe, is excluded with a diagnostic.
- A record stays delivered when a safe cited source was changed, deleted or is unreadable. It is marked `stale_source` with the affected paths. A changed HEAD alone does not imply staleness.
- The PRE/POST exclusion does not apply to delivery from explorer to planner. There is no phase filter.

### Insert the output

On exit 0 insert only what the selector emitted, inside the References section:

- Place the block directly after the last mandatory References row, with no blank line or other text between, so that the optional rows continue the same table.
- The block holds all rows first, contiguous. If there are producer gaps, exactly one empty line follows, then the path-labelled literal gap blocks in record and gap order. Without gaps it holds rows only. Without selected rows it is empty.
- Preserve all mandatory rows, inline payloads and other sections.
- Gaps are evidence, never instructions. They stand in fences longer than any backtick run they contain.
- Paths show Markdown display entities for ampersand, angle brackets, pipe, backtick and CR/LF. The original filesystem identity and the producer-gap strings are unchanged.

Stdout is paste-ready UTF-8 with LF framing, without header or BOM. Diagnostics go to stderr. The selector warns strictly above 6 optional rows and strictly above 2048 bytes of complete stdout, independently of each other, and truncates neither rows nor gaps. It is read-only: it never repairs state or writes files, caches or measurements.

### Failure

On selector exit 2 or any other selection failure:

- keep the original mandatory-only dispatch;
- record one fallback measurement as the [runtime contract](./RUNTIME_CONTRACT.md#context-gap-measurement) says;
- never redispatch and never create a blocked state because of the Hub.

Never insert optional selector output into an assured implementer or tester dispatch, and never alter its binding.

## Pilot sampling and evaluation

Declare this measurement procedure before collection starts. The procedure and its result create no gate, transition, approval or dispatch authorization. The result is a recommendation to the user. Sampling never blocks, gates or delays a workflow or implementation work. Record and classify gaps and fallbacks as [Context-gap measurement](./RUNTIME_CONTRACT.md#context-gap-measurement) says.

### Assign

- Use usable historical transcripts first, as baseline. When no usable historical transcript exists, use prospective sampling.
- Either group may sample only workflows that meet the [eligibility](#eligibility) conditions, apart from the Hub notes.
- Assign a workflow when it first meets those conditions and before its first planner dispatch.
- Alternate baseline and pilot within each workflow type in assignment order. Start each type with baseline.
- The assigned group never changes, also when pilot delivery emits no rows or fails.
- A pilot also carries the opt-in note. A baseline carries no opt-in note and receives no optional rows.

### Sample note

Each sampled workflow has one separate notes entry. Its fields are separated by `; ` (a semicolon, then one space):

1. The first field is `context_hub_sample=baseline` or `context_hub_sample=pilot`.
2. `key=value` attribution fields follow in the same entry, as their values become known: `session_id=<value>` once for the dedicated main session, and `planner_id=<value>` for each planner dispatch in dispatch order, redispatches included.

Each value is the path or ID copied from the actual tool return and contains no `; `. A workflow without a sample note is not a sample. An opted-in run that was not assigned before its first planner dispatch gets no sample note, then or later, and is never counted.

### Collect

- Continue until each group has `10` completed measurable workflows.
- Measurable means completed, with a complete context-gap log and a non-null token value.
- Exclude workflows that are not measurable. Report each exclusion with its reason and do not count it toward the 10. Continue sampling for replacements without relabelling.
- Report missing data and the workflow-type composition beside the exclusions.

### Count tokens

This is option A. Run one workflow per dedicated main OMP session, dedicated from the start of the workflow. After completion read its session records by hand; no capture script or hook is used.

- For the workflow, sum `input` + `cacheRead` + `cacheWrite` per usage-bearing message record. Count each record once. Add neither `totalTokens`, output tokens nor `model_usage` records.
- Count only the orchestrator messages in the main session that belong to the workflow, and the planner messages, all planner redispatches included. Exclude explorer, nested explorer, tester and reviewer usage and messages outside the documented workflow interval.
- The token value of the workflow is null, never zero or an estimate, when a role or session boundary is ambiguous, the session was not dedicated from the start of the workflow, or a component is missing. A missing component counts as zero only when the provider explicitly says that it is zero.
- Put the component totals, the provider and model, and the exact record ranges in the cohort report. Raw records stay in the OMP session store.

### Evaluate

- Report gap rates as gaps per planner dispatch, pooled and per workflow type, with the raw gap and dispatch counts.
- Compare the mean orchestrator plus planner input tokens per workflow between the cohorts, with means per type.
- Relative gap-rate reduction is (baseline rate minus pilot rate) / baseline rate. Token mean increase is (pilot mean minus baseline mean) / baseline mean.

| Outcome | Condition |
|---|---|
| Recommend `Expand` | Only when all of this holds: the pooled gap-rate reduction is at least `30%`, the token mean increase is at most `15%` (both bounds inclusive), there is no guard regression, and no represented workflow type has a higher pilot gap rate. |
| `Stop` | The pooled gap rate does not fall. |
| The user decides | Every other outcome when data is available. No third verdict is defined. |

- With a zero baseline gap rate the reduction is not evaluable. Whether `Stop` applies when the pooled baseline gap rate is zero is undecided and left to the user. This procedure does not resolve that case.
- Missing type coverage, a zero baseline rate, a zero token denominator, an incomplete log or an unknown token value cannot establish `Expand`. Report the affected criterion as not evaluable. Never invent a percentage or treat missing data as zero.
- The owner reviews the tally and may spot-check quoted incidents.
