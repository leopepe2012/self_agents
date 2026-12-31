# Test scope shadow

## Purpose

The analyzer replays delivered final `TESTING` cycles and shows which reruns narrower rules would have reused,
and which real failures that reuse would have hidden. Run it on demand:

`python .agents/scripts/test_scope_shadow.py [WORKFLOW_ID ...]`

Without IDs it reads every retained workflow. It prints one JSON object. It does not select tests, accept a
report or decide anything for a workflow.

## Business rules and invariants

- Shadow only. No workflow script, extension, contract step or operational CI step may call it. It writes
  nothing, runs no test and has no switch: not running it is "off".
- Read each source only at the ref and digest that the cycle's receipt pinned. Core keeps no copy, and the next cycle
  overwrites slots such as `test-report.json`. A source that is missing or has other bytes makes the cycle
  `not_evaluable`. Never read newer bytes in its place, and never compare across that gap.
- `would_reuse` needs proof: an executed pass in the previous delivered cycle, the same check and the same inputs.
  A proven change or an earlier nonpass gives `would_run`, even when other facts are missing. Everything else is
  `unknown`.
- Same inputs means that both cycles declare the same `impact_paths` and `expected_result`, and that the matching
  files and the test files are unchanged. A missing declaration is doubt; a different one is a proven change.
- Every command of the case must prove its test files, in both cycles. Two forms do:
  - a `python .agents/scripts/run_scoped_tests.py` call whose pinned plan and runner evidence agree on what was
    tested. The runner, `--plan` and `--output` paths, resolved against the recorded `cwd`, must be exactly the
    runner and those two documents below the `workspace_root` that both record. A path with `..`, a character that
    a shell acts on (operators, expansions, backslashes, single quotes), a partly quoted word or a `cwd` outside
    that workspace proves nothing. The same check also needs the same interpreter call (interpreter and options,
    word for word), the same `cwd` relative to the workspace, and the same files and digests in the plan's
    `input_snapshot`;
  - `pytest`, `python -m pytest` or `python -m unittest` followed only by literal relative `.py` files, with a
    recorded `cwd` inside the workspace. `pytest` may add `::` selectors and one final `-k <identifier>`.
- A previous scoped pass must agree with its runner record: exit code 0, every method passed and unchanged input
  snapshots. A contradicted pass proves neither a pass nor a nonpass, so without a proven change it is `unknown`.
- A committed file counts as unchanged only if its blob can be read locally. The analyzer never fetches one.
- Predictions never read the current cycle's results or `freshness_policy`. Results are used only for scoring.
- Failed and blocked deliveries count as delivered. An attempt without a delivery is listed and skipped. An
  unreadable history entry or a missing result link may hide a delivery, so the next delivery is never compared
  across it: all its cases are `unknown`.
- A cycle with an invalid baseline is `not_evaluable` (`baseline_invalid`) and gets no decisions. All cases of the
  next valid delivery are `unknown`.
- An executed case without a `result` has no result. It is neither a confirmation nor a miss. Whatever was predicted
  for that case, the rerun does not qualify and so earns no saving. In the next comparison the case cannot prove a
  pass.
- A rerun with `qualifies: false` is left out of the qualifying counts and of `median_saving_fraction`. Its own row
  may still show `potential_seconds` and `saving_fraction`, so read those only together with `qualifies`.
- A missing measure is `null`, never `0`. The totals `misses`, `whole_file_runs` and the qualifying counts are
  numbers of observations, so `0` means none observed.
- A command saves time only when all its cases are `would_reuse`. Time held back by `fresh_required` is reported
  separately as `blocked_seconds`.

## Reasons and decisions

It runs outside delivery so that a wrong rule, a crash or a hang cannot delay a workflow, and so that a corrected
rule can be evaluated again on the same evidence. To correct a rule, change it, raise `RULE_VERSION` and rerun.
To roll back, stop running it.

`RULE_VERSION` stayed 1 when the proof rules were tightened, because no version 1 output had informed a decision.
That exception is over: every later correction raises it. It is now 2: version 1 read `[id]` in `impact_paths` as a
character class and could report `unchanged_pass` for a changed bracket path.

The analyzer checks recorded acceptance and links, not independent approval or chronology. A full lifecycle check
would be expensive, and one defect would discard valid neighboring cycles.

## Known pitfalls

- **Few cycles are evaluable.** A new cycle overwrites the report of the previous one, so normally only the last
  cycle of a workflow still has its source. The statistics then lack most reruns and comparisons.
- **A low saving is not evidence against narrow reruns.** Every scoped run is normally followed by
  `validate_test_scope_selector.py --execution-plan <path> --evidence <path>` for the same cases. Only
  `run_scoped_tests.py` is compared by content; every other command is compared by exact text and `cwd`. Those
  paths change with every dispatch, so a case that passed before becomes `would_run` with reason `check_changed`.
  This effect understates savings.
- **A high saving is not proof either.** The time of a `would_reuse` case counts as saved even when the case then
  failed, so read savings together with `misses`. The median covers qualifying reruns only, not all reruns.
- No observed miss is not proof of safety when few reruns qualify. The output gives no safety verdict.
- Content is compared as raw bytes. A CRLF checkout file differs from its LF Git blob, so it forces `would_run`.
- An `impact_paths` glob that matches no file makes the case `unknown`, even when its other globs match, unless an
  earlier nonpass or a proven change already gives `would_run`. Only `*` and `?` are wildcards, brackets are
  literal, and `*` also matches `/`, as in the test-execution-plan builder.
- Module names, directories, wrappers, discovery, other options and combined commands do not prove which files
  were tested. A path that such a command names as an operand can still prove a change: a relative word with a
  separator or a `.py` ending. The program, options, bare words, everything after an option (it may be a value;
  `--` ends this) and everything after a `cd` do not count.
- Any other command that mentions `run_scoped_tests` is unverified: a wrapper, an environment prefix, an attached
  or unknown interpreter option, or a copy of the runner elsewhere. It proves neither the check nor a change.
- One command without valid `case_ids` (distinct IDs of selected cases) may have checked any case. It makes every
  case of that cycle and of the next comparison `unknown`, unless an earlier nonpass or a proven change already
  gives `would_run`. That cycle also reports no savings.
- `whole_file` covers Python `unittest` only. Other runners, including `run_scoped_tests.py`, are
  `not_evaluated`.

## Entry points

- `.agents/scripts/test_scope_shadow.py`: `read_workflow` (delivery order and links), `read_cycle` (evidence
  checks), `classify` (whole-file runs), `identities`, `scoped_passed`, `inputs_changed` and `decide`
  (predictions), `measure` and `score` (results).
- `.agents/tests/test_test_scope_shadow.py`: evidence fixtures and expected decisions.

## Not yet surveyed

An active mode that really reuses results, a promotion decision, evidence without a version 1 verification plan,
and runners other than Python `unittest` for whole-file detection.

## Change history

- [Added the read-only shadow analyzer](../../plans/2026-12-25-test-scope-shadow/).
- [Required stronger proof before reuse](../../plans/2026-12-25-test-scope-shadow-fixes/).
- [Sources read at their pinned digest, overwritten ones not evaluable](../../plans/2026-12-26-guard-simplification-s6/).
- [Rule version 2, brackets in `impact_paths` are literal: follow-up to review finding CR-001 of this package](../../plans/2026-12-31-bracket-paths/).
