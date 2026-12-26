# Narrow test reruns, shadow first — design

Status: draft for user approval. This document authorizes no mutation.

## Intent

After a fix, final `TESTING` often reruns whole, very large test files. The user reports this as the main pain, together with the complexity of the test plan. In one measured `TESTING` stage of 179 minutes, 22 of 26 commands ran whole files and one file took about 107 minutes (inferred from log timestamps).

The target is to run, after a fix, only the failed checks and the checks whose inputs changed. Such rules sit inside every delivery workflow, so the user requires a shadow phase: **the new rules must not block anything, and must be correctable when they are wrong**.

What we do not know yet: how much time a rerun after a fix really wastes. Retained evidence examined so far holds only first `TESTING` cycles. The shadow phase is also the baseline measurement.

## Goals

1. Show, for real workflows, what the new rules would run and what they would reuse.
2. Detect cases where the new rules would have hidden a real failure.
3. Stay completely outside the running workflow: no hook, state, evidence file, verdict, transition or selected case changes.
4. Allow a rule to be corrected and evaluated again on the same past workflows.

## Non-goals

- Running PRE in parallel with implementation. The saving is bounded by the shorter stage, and it needs changes to the state model, the single open mutation boundary and Git integration.
- Slimming the test plan. Reconsider after shadow data exists.
- Building the active mode now. Its direction is recorded below so that shadow measures the right thing; it needs its own design and approval.
- Polling CI, sharding locally, or optimizing the slow tests.

## Anti-goals

- A shadow error or hang that delays or fails a workflow.
- Presenting "no miss observed" as proof of safety when few reruns were observed.
- Unknown values reported as zero.

## Approaches

| Approach | Trade-off |
|---|---|
| **1. Out-of-band analyzer over retained evidence (picked)** | Cannot block, because no workflow step calls it. Can replay past workflows after a rule correction. Someone must run it, and it saves no time by itself. |
| 2. Hook when the tester stage closes | Runs automatically, but the host waits for `close` to return, so one hung file read delays the workflow. A new evidence file and a tracked switch also touch recovery scans, pruning and workspace drift checks. |
| 3. Separate `*_shadow` workflow definitions | Duplicates state models, templates, schema enums and validators, and either runs tests twice or never sees real work. |
| 4. Opt-in active flag per workflow | Saves time at once, but the first wrong rule hides a real failure without prior data. |

The user asked for the shadow form. Choosing approach 1 is this design's call.

## Wave 1: the shadow analyzer

One new read-only script, `.agents/scripts/test_scope_shadow.py`, run on demand for all workflows or for named workflow IDs. It prints one JSON result to stdout. It writes no file, runs no test, starts no agent and changes no state. There is no switch: not running it is "off".

### Inputs

For each delivered `TESTING` cycle, read only what the runtime already retains by reference and digest:

- the boundary, with its pinned execution plan and its baseline (commit plus hashes of files that differed from it);
- the receipt, with the exact delivered report;
- the approved verification plan, for `mandatory`, `impact_paths` and `freshness_policy`.

Verify digests through the existing helpers. Never fall back to live, overwritable files such as the current `test-report.json`. File content for a path is its baseline entry when present, otherwise its content in the baseline commit. A missing object, an undelivered cycle or an unversioned verification plan is reported as not evaluable. Do not write a legacy parser.

### Rules

**S1, whole-file runs.** Flag each executed `unittest` command that names a file, module or discovery pattern instead of exact methods and has no recorded expansion reason. Report its runner seconds, its case IDs and whether they are mandatory, or `unknown`. Other runners are `not_evaluated`.

**S2, reuse after a fix.** From the second delivered `TESTING` cycle of a workflow onward, give each selected case one outcome:

- `would_run`: it did not pass in the previous delivered cycle, its check identity changed, or a relevant input changed;
- `would_reuse`: it passed by a fresh execution in the previous delivered cycle, and its check identity and all relevant inputs are identical;
- `unknown`: anything needed for the decision is missing. Active mode would run these.

**Check identity** says what was tested, not how the command line was spelled:

- Scoped `unittest` run: runner, test module and file, exact set of method IDs, and relative working directory. The runner evidence supplies all but the working directory, which it does not record; its `workspace_root` varies by attempt and is no substitute. Take `cwd` from the scoped plan that this run used, joined by `group_id` within the same dispatch, and require the same methods, test source and case IDs in both. Both files must be retained and digest-verified.
- Compare these contents across dispatches. Ignore group names and the `--plan` and `--output` paths. Those paths change with every dispatch, and an unchanged group name can hide different methods.
- Any other command: the exact command and working directory.
- Identity that cannot be read or verified is `unknown`, never "unchanged".

Relevant inputs are the case's test files plus every file matching its `impact_paths`. Compare path sets and content between the two baselines, so added and deleted files count as changes. Paths in the current report's `artifact_changes` count as changed, because the baseline precedes the tester's edits. Test edits of the previous cycle also appear as changed; this errs toward running. A case without `impact_paths`, or whose globs match no file, is `unknown`.

The decision must not use the current cycle's results. `fresh_required` does not change the outcome but is reported beside it, because active mode would still run such a case.

### Results

- **Miss:** a `would_reuse` case that was freshly executed in this cycle and failed. Failures classified `environment_or_tooling` are listed separately, not dropped.
- **Confirmed:** a `would_reuse` case that was freshly executed and passed. A case with no result, or one that was itself reused, confirms nothing.
- **Potential saving:** a command's runner seconds count only when every case of that command is `would_reuse` and none is `fresh_required`. Report the part blocked by `fresh_required` separately. A command without timing or case mapping is `unknown`.
- **Totals:** qualifying reruns, misses, unknown share, whole-file runs and median potential saving.

A rerun **qualifies** only when it has at least one `would_reuse` case, all of those were freshly executed with a result, and every command has timing and case IDs. Other reruns are listed but do not count toward promotion.

### Guidance changes

Both are advisory. Missing data yields `unknown` and blocks nothing.

- `planner.md`: declare `impact_paths` on every case whose inputs are known, not only on `impact_based` cases.
- `playbooks/tester/final_testing.md`: record `case_ids` and `runner_seconds` on each `execution.commands` entry. Current reports do not guarantee them. Confirm that the report checks accept these optional fields. For a scoped run, also list the scoped plan in the case's `evidence_refs`, so that it is retained with the runner evidence.

### Verification of wave 1

- Running the analyzer leaves the checkout and all runtime evidence byte-identical.
- No workflow script, extension or contract step invokes it.
- An unchanged passed case is `would_reuse`. A changed, added or deleted input, a changed check identity, a previously failed case and a current test edit are each `would_run`.
- The same scoped methods under different dispatch paths are `would_reuse`. A changed method under the same group name, or a changed `cwd`, is `would_run`. Missing scoped evidence, or a scoped plan that is missing or does not match it, is `unknown`.
- Undeclared inputs, missing Git objects, missing timing and a digest mismatch are `unknown` or not evaluable, never a crash of the whole run and never `0`.
- A `would_reuse` case that fails is reported as a miss.
- It can be started from a normal main session. The command guard refuses commands that name runtime paths, so workflow IDs are the only selector.

## Correcting a problem

| Problem | Action |
|---|---|
| The analyzer is slow, wrong or crashes | Stop running it. No workflow is affected. |
| A miss appears | Find the undeclared input or wrong rule, correct it, and evaluate the past workflows again. |
| Too many `unknown` | Improve `impact_paths` or report timing. Do not loosen the rule. |

## Promotion gate to active mode

All must hold under the current rule version, and the user must approve explicitly:

- at least 10 qualifying reruns across at least 3 workflows;
- zero misses;
- median potential saving of at least 50% of runner time in those reruns.

These numbers are proposals. Ten clean reruns are weak statistical evidence, so also review the `would_reuse` reasons by hand.

## Wave 2: active mode (direction agreed, not approved for building)

- Mandatory cases stay selected. An unaffected one is satisfied by reuse of its earlier passed evidence, never by omission. A script verifies test identity, original execution and unchanged inputs. Doubt means a fresh run.
- A check that detected a defect always reruns after the fix.
- A whole-file `unittest` run needs a recorded reason and an estimated duration. The estimate informs approval and never decides omission.
- Broad regression follows the existing `trigger_based` policy. A workflow may complete when all mandatory checks passed while CI still runs broad regression. The report names it as pending and never counts it as passed. A red CI blocks merge and opens a new fix. A project without equivalent CI runs the required regression locally before completion.
- It needs an off switch that restores the full run from the next `TESTING` cycle and is not itself seen as workspace drift by a running workflow. Its own design settles where that switch lives.

## Left to the builder

Function and field names, the command classifier, and which existing test helpers to reuse.
