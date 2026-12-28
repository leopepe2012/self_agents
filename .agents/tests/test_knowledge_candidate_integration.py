"""Real Git/CLI candidate planning and intent publication, not installed OMP."""
import errno
import json
import os
import stat
import re
import contextlib
import copy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from test_check_knowledge_targets import Workspace, REPO_ROOT, WORKFLOW_ID, sha256
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
from check_knowledge_targets import (capture_v2_baseline, make_scope_check, status_preview,
    direct_plan_content_only, canonical_digest, RECONCILE_CONTRACT, SCOPE_CHECK)
import knowledge_bootstrap as _knowledge_bootstrap
canonical_bytes = getattr(_knowledge_bootstrap, "canonical_bytes", None)
fragment = getattr(_knowledge_bootstrap, "fragment", None)
import knowledge_activation as _knowledge_activation
plan_check = getattr(_knowledge_activation, "plan_check", None)
bind_checked = getattr(_knowledge_activation, "bind_checked", None)
_RAW_PUBLISH_UPDATE = getattr(_knowledge_activation, "publish_update", None)
import knowledge_operations as _knowledge_operations


def publish_update(root, state_ref, expected_sha, operation, request):
    """Publish a prerequisite fixture state through the cooperative scaffold seam."""
    with _knowledge_operations._scaffold_authority(Path(root).resolve()):
        return _RAW_PUBLISH_UPDATE(root, state_ref, expected_sha, operation, request)


def _scaffold_bootstrap_publish(root, ref, expected):
    with _knowledge_operations._scaffold_authority(Path(root).resolve()):
        return _knowledge_bootstrap.publish(root, ref, expected)


def _host_request(root, method, params, *, actor=None, reservation=None):
    import knowledge_process as process
    root = Path(root).resolve(strict=True)
    capability = "a" * 64
    envelope = {"capability": capability, "root": str(root),
                "actor": actor or {"kind": "main"}, "method": method, "params": params}
    if reservation is not None:
        envelope["reservation"] = reservation
    return _knowledge_operations._serve_request(
        root, process.host_identity(os.getppid()), capability.encode(),
        json.dumps(envelope).encode("utf-8"))


def _submit_request(root, workflow, revision, operation_id, action, payload):
    return _host_request(root, "submit", {
        "workflow_id": workflow, "expected_revision": revision,
        "operation_id": operation_id, "action": action, "payload": payload})["result"]


@contextlib.contextmanager
def _state_cas(root, state_ref):
    """Record replacements of the state file only; evidence writes are not the CAS."""
    target, hits = (Path(root) / state_ref).resolve(), []
    real = _knowledge_activation.replace_locked
    def counted(temp, destination, expected):
        if Path(destination).resolve() == target:
            hits.append(expected)
        return real(temp, destination, expected)
    with patch("knowledge_activation.replace_locked", side_effect=counted):
        yield hits


def _replay_refused(case, label, reason, call):
    """Replay must refuse for the named guard, not merely refuse; the reason is also reported."""
    with case.subTest(replay=label), case.assertRaisesRegex(CheckError, reason) as refused:
        call()
    sys.stderr.write(f"REPLAY-REFUSAL {label}: {refused.exception}\n")


def _repinned(state, swaps):
    """Copy of `state` with every pointer equal to a key of `swaps` replaced, in history, results and publications alike."""
    def walk(value):
        if isinstance(value, dict):
            for old, new in swaps:
                if value == old:
                    return dict(new)
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, list):
            return [walk(item) for item in value]
        return value
    return walk(copy.deepcopy(state))


def _claiming(root, state, old, paths, *, wrote=()):
    """`(state copy, boundary pointer, swaps)` in which the recorded boundary `old` claims `paths`.

    The boundary, its claim, native lifecycle, attempt, receipt, resolution and operation lineage are
    rewritten as new hash-valid files; nothing already pinned is edited, and a committed arm keeps its
    `debt_refs`. `wrote` adds files to the actual changes of a closed boundary.
    Unchanged `paths` keep the boundary digest, which names the native records, so pass a throwaway root.
    """
    from knowledge_lifecycle import lifecycle_ref
    from knowledge_operations import _request_digest
    from test_runtime_state_publication import pointer_file
    workflow = state["workflow_id"]

    def read(ref):
        return json.loads((root / ref["ref"]).read_bytes())

    def save(value):
        name = "widened-" + sha256(canonical_bytes(value)) + ".json"
        return pointer_file(root, f".agents/orchestration/runtime/{workflow}-evidence/{name}", value)

    boundary = read(old)
    new = save({**boundary, "allowed_paths": paths})
    swaps = [(old, new)]
    k = state["execution"]["project_knowledge"]
    pin = k.get("attempts", {}).get(boundary["attempt_id"])
    claims = [k.get("dispatch_claim"), read(pin).get("claim") if pin else None]
    closing = [ref for ref in k["boundary_history"] if read(ref)["boundary"] == old]
    claims += [read(ref).get("claim") for ref in closing]
    for claim in claims:
        if claim and read(claim)["boundary"] == old and all(claim != done for done, _ in swaps):
            swaps.append((claim, save(_repinned(read(claim), swaps))))
    for ref in closing:
        # The native records live at paths named after the boundary digest, each citing the earlier ones.
        chain = read(ref).get("native_lifecycle") or {}
        for phase, name in (("admitted", "admission"), ("started", "started"), ("terminal", "terminal")):
            if chain.get(name):
                swaps.append((chain[name], pointer_file(root, lifecycle_ref(workflow, new, phase),
                                                        _repinned(read(chain[name]), swaps))))
        resolution = read(ref)
        if wrote:
            diagnostic = read(resolution["diagnostic"])
            changed = sorted({*diagnostic["actual_changed_paths"], *wrote})
            swaps.append((resolution["diagnostic"], save({**diagnostic, "actual_changed_paths": changed})))
        # The receipt cites the boundary, claim and diagnostic, and `closed` compares it with the resolution.
        if resolution.get("receipt"):
            swaps.append((resolution["receipt"], save(_repinned(read(resolution["receipt"]), swaps))))
        swaps.append((ref, save(_repinned(resolution, swaps))))
    if pin:
        swaps.append((pin, save(_repinned(read(pin), swaps))))
    forged = _repinned(state, swaps)
    records, head = [], state.get("operation_head")
    while head is not None:
        records.append(read(head))
        head = records[-1]["previous"]
    for record in reversed(records):
        record = _repinned(record, swaps)
        request = record["request"]
        if request["action"] == "arm" and request["payload"].get("boundary") == new:
            request["payload"]["allowed_paths"] = paths
        record.update(previous=head, request_sha256=_request_digest(request))
        # `corrections_pinned` compares the correction log with the newest postimage's.
        if record.get("postimage"):
            record["postimage"] = save({**_repinned(read(record["postimage"]), swaps), "operation_head": head})
        if record.get("reservation"):
            record["reservation"] = save({**_repinned(read(record["reservation"]), swaps),
                                          "request": request, "previous": head})
        head = save(record)
    if records:
        forged["operation_head"] = head
    return forged, new, swaps


def _user_decision(root, workflow, label):
    """Retain one user decision for a host cancel; each cancel consumes its own."""
    return _host_request(root, "put-evidence", {
        "workflow_id": workflow, "name_hint": label + "-user-cancel-decision.md",
        "content_text": "User decision: cancel this workflow (" + label + ").\n"})["result"]
import knowledge_core as _knowledge_core
context = getattr(_knowledge_core, "context", None)
prepare = getattr(_knowledge_core, "prepare", None)
resolve = getattr(_knowledge_core, "resolve", None)
CLAIM = getattr(_knowledge_core, "CLAIM", None)
complete = getattr(_knowledge_core, "complete", None)
completed_blocked_review = getattr(_knowledge_core, "completed_blocked_review", None)
logical_slot = getattr(_knowledge_core, "logical_slot", None)
MUTATION = getattr(_knowledge_core, "MUTATION", None)
RESOLUTION = getattr(_knowledge_core, "RESOLUTION", None)
closed = getattr(_knowledge_core, "closed", None)
import knowledge_transition as _knowledge_transition
model = getattr(_knowledge_transition, "model", None)
_RAW_PUBLISH_TRANSITION = getattr(_knowledge_transition, "publish", None)


def publish_transition(root, ref, expected, request, **kwargs):
    """Publish a prerequisite fixture state through the cooperative scaffold seam."""
    with _knowledge_operations._scaffold_authority(Path(root).resolve()):
        return _RAW_PUBLISH_TRANSITION(root, ref, expected, request, **kwargs)
from check_result_contract import build_report
from test_check_result_contract import build_dispatch, build_result, build_evidence, DATA_REL, GATE
import knowledge_recovery as _knowledge_recovery
historical = getattr(_knowledge_recovery, "historical", None)
admission_refusal = getattr(_knowledge_recovery, "admission_refusal", None)
historical_stage = getattr(_knowledge_recovery, "historical_stage", None)
import knowledge_lifecycle as _knowledge_lifecycle
lifecycle_ref = getattr(_knowledge_lifecycle, "lifecycle_ref", None)
from check_knowledge_targets import CheckError
import argparse
from datetime import datetime, timezone
from types import SimpleNamespace


def remove_git_dir(path):
    """Remove a fixture .git directory; Git object files are read-only on Windows."""
    def writable(func, target, _error):
        os.chmod(target, stat.S_IWRITE)
        func(target)
    shutil.rmtree(path, onexc=writable)


def _admission_code(boundary, prior, *, historical):
    """Refusal code of the shared retry admission, or None when the attempt is admitted."""
    try:
        _knowledge_core.check_retry_predecessor(boundary, prior, historical=historical)
    except CheckError as refusal:
        return refusal.code
    return None


def _assert_warnings(case, result, *expected):
    """`warnings` is exactly `expected`; the key is absent when nothing is over a ceiling."""
    case.assertEqual({key: value for key, value in result.items() if key == "warnings"},
                     {"warnings": list(expected)} if expected else {})


def _forged_provenance(root, state, index, save, label, *, decision=None, provenance=None):
    """State whose retained transition at history `index` is changed and every referring pointer re-pinned."""
    refs = state["execution"]["project_knowledge"]["transition_provenance"]
    old = refs[[i for i, e in enumerate(state["history"]) if e.get("ordinary_decision")].index(index)]
    value = json.loads((root / old["ref"]).read_bytes())
    swaps = []
    if decision:
        previous = state["history"][index]["ordinary_decision"]
        record = json.loads((root / previous["ref"]).read_bytes())
        decision(record)
        replaced = save(label + "-decision.json", record)
        value = _repinned(value, [(previous, replaced)])
        swaps.append((previous, replaced))
    if provenance:
        provenance(value)
    swaps.append((old, save(label + "-provenance.json", value)))
    return _repinned(state, swaps)


def checkout_inventory(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in Path(root).rglob("*")
            if p.is_file() and ".git" not in p.relative_to(root).parts}


def run_tester_stage(argv):
    """Invoke a v6 stage change through the private main-host bridge; summary stays read-only standalone."""
    import io
    from contextlib import redirect_stderr, redirect_stdout
    import tester_stage
    argv = [str(item) for item in argv]
    action = argv[0] if argv else ""
    if action == "summary":
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                code = tester_stage.main(list(argv))
            except SystemExit as error:
                code = error.code if isinstance(error.code, int) else 1
        return code, stdout.getvalue(), stderr.getvalue()
    if action not in ("open", "close", "abandon", "skip-unit"):
        raise AssertionError(f"unsupported tester stage action: {action!r}")
    root = None
    host_argv = [action]
    index = 1
    while index < len(argv):
        item = argv[index]
        if item == "--root":
            if index + 1 >= len(argv):
                raise AssertionError("--root requires a path")
            root = Path(argv[index + 1]).resolve()
            index += 2
            continue
        if item.startswith("--root="):
            root = Path(item.split("=", 1)[1]).resolve()
            index += 1
            continue
        host_argv.append(item)
        index += 1
    if root is None:
        raise AssertionError("tester stage fixture must supply --root")
    result = _host_request(root, "tester-stage", {"argv": host_argv})["result"]
    return result["exit_code"], json.dumps(result["output"], indent=2), ""


class CandidateIntegrationTests(unittest.TestCase):
    def test_direct_revision_control_exception_is_content_only(self):
        plan=".agents/plans/fixture/implementation.md"
        base={"contract":SCOPE_CHECK,"planned_paths":["src/a.py"],"plan_ref":plan,"plan_digest":"a"*64,"policy_digest":"b"*64,
              "controls":{plan:{"kind":"tracked_plan","entry":{"sha256":"a"*64,"mode":0o644},
                                "index_entry":"100644 "+"c"*40+" 0"}}}
        revised=copy.deepcopy(base)
        revised["plan_digest"]=revised["controls"][plan]["entry"]["sha256"]="d"*64
        self.assertTrue(direct_plan_content_only(base,revised))
        for key,value in (("planned_paths",["src/a.py","src/b.py"]),
                          ("plan_ref","other.md"),("policy_digest","f"*64)):
            with self.subTest(key=key):
                bad=copy.deepcopy(revised);bad[key]=value
                self.assertFalse(direct_plan_content_only(base,bad))
        for key,value in (("kind","ignored_runtime"),):
            bad=copy.deepcopy(revised);bad["controls"][plan][key]=value
            self.assertFalse(direct_plan_content_only(base,bad))
        # Index membership is not content identity (DEC-001): a record that
        # differs only in index_entry is not a content-only refusal by itself.
        bad=copy.deepcopy(revised);bad["controls"][plan]["index_entry"]="100644 "+"e"*40+" 0"
        self.assertTrue(direct_plan_content_only(base,bad))
        bad=copy.deepcopy(revised);bad["controls"][plan]["entry"]["mode"]=0o755
        self.assertFalse(direct_plan_content_only(base,bad))
        bad=copy.deepcopy(revised);bad["controls"]["another.md"]=copy.deepcopy(bad["controls"][plan])
        self.assertFalse(direct_plan_content_only(base,bad))

    def test_disabled_checked_intent_all_delivery_names(self):
        self.exercise_disabled_intent()

    def test_silent_native_execution_non_delivery_and_retry(self):
        self.exercise_disabled_intent(recovery=True, host_attempts=True)

    def test_claimed_native_veto_recovery_and_retry(self):
        self.exercise_disabled_intent(recovery=True, veto=True, host_attempts=True)

    def test_v20_initial_registry_conflict_survives_activation_adapter(self):
        self.exercise_disabled_intent(registry_conflict=True)

    def test_w04_sequential_explicit_units(self):
        self.exercise_disabled_intent(multi_unit=True)

    def test_p2_v004_veto_ordinal_and_generation(self):
        """PRE-O-012 / VP-004 (REQ-002): a genuine veto keeps the ordinal; only a new generation resets."""
        core = _knowledge_core
        intent = "a" * 64
        def work_state(generation, new_generation=False):
            return {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                    "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}],
                    "approval": {"works": [{"role": "implementer", "phase": "IMPLEMENTATION", "unit_id": "TASK-001",
                                            "generation": generation, "new_generation": new_generation}]}}
        g1, g2 = work_state(1), work_state(2, True)
        work = core.logical_slot(g1, intent, execution_unit_id="TASK-001", role="implementer")
        def boundary(n, slot=work, intent_digest=intent, did=None):
            return {"dispatch_id": did or f"impl-{n:02d}", "state": "IMPLEMENTATION", "role": "implementer",
                    "intent_digest": intent_digest, "execution_unit_id": "TASK-001", "slot_id": slot,
                    "attempt": n, "dispatch": "prompt-a.json", "allowed_paths": ["src/a.py"]}
        failed = {"outcome": "failed"}
        four_failed = [(boundary(n), failed) for n in range(1, 5)]
        vetoed = (boundary(5), {"outcome": "not_started", "diagnostic": "veto-diagnostic.json"})
        after_veto = four_failed + [vetoed]
        retry = boundary(5, did="impl-05-retry")
        for historical in (False, True):
            with self.subTest(no_start_historical=historical):
                self.assertIsNone(_admission_code(retry, after_veto, historical=historical),
                                  "a genuine veto must not spend an ordinal")
        # Intent revision keeps the work and its spend; only a new approved generation resets.
        self.assertEqual(work, core.logical_slot(g1, "b" * 64, execution_unit_id="TASK-001", role="implementer"))
        fresh = core.logical_slot(g2, intent, execution_unit_id="TASK-001", role="implementer")
        self.assertNotEqual(fresh, work, "new_generation must open a new work")
        spent = [(boundary(n), failed) for n in range(1, 6)]
        reset = [(b, e) for b, e in spent if b["slot_id"] == fresh]
        self.assertEqual(reset, [])
        for historical in (False, True):
            self.assertIsNone(_admission_code(boundary(1, slot=fresh), reset, historical=historical))

    def test_p2_v005_failure_route_and_blocked_resume_keep_independent_works(self):
        """PRE-O-012 / VP-005 (REQ-002, REQ-005): re-entry keeps both works and their consumed spend."""
        core = _knowledge_core
        intent = "a" * 64
        state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                 "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}]}
        def work(unit, current):
            return core.logical_slot(current, intent, execution_unit_id=unit, role="implementer")
        def boundary(unit, n, slot, did):
            return {"dispatch_id": did, "state": "IMPLEMENTATION", "role": "implementer", "intent_digest": intent,
                    "execution_unit_id": unit, "slot_id": slot, "attempt": n}
        first = boundary("TASK-001", 1, work("TASK-001", state), "impl-01")
        second = boundary("TASK-002", 1, work("TASK-002", state), "impl-02")
        records = [(first, {"outcome": "accepted"}), (second, {"outcome": "accepted"})]
        # TESTING production_failure routes back to IMPLEMENTATION, then BLOCKED resumes it.
        reentered = {**state, "history": state["history"] + [
            {"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "TESTING"},
            {"sequence": 3, "from_state": "TESTING", "to_state": "IMPLEMENTATION"},
            {"sequence": 4, "from_state": "IMPLEMENTATION", "to_state": "BLOCKED"},
            {"sequence": 5, "from_state": "BLOCKED", "to_state": "IMPLEMENTATION"}]}
        for unit, accepted in (("TASK-001", first), ("TASK-002", second)):
            reopened = work(unit, reentered)
            self.assertEqual(reopened, accepted["slot_id"], f"{unit} must stay the same work after re-entry")
            prior = [(b, e) for b, e in records if b["slot_id"] == reopened]
            self.assertEqual(prior, [(accepted, {"outcome": "accepted"})],
                             f"{unit} must see its earlier spend so the next ordinal is {len(prior) + 1}")
        self.assertNotEqual(work("TASK-001", reentered), work("TASK-002", reentered))
        # The fresh second unit keeps its accepted head: no duplicate admission.
        duplicate = boundary("TASK-002", 2, work("TASK-002", reentered), "impl-03")
        for historical in (False, True):
            self.assertEqual(_admission_code(duplicate, [records[1]], historical=historical),
                             "retry_predecessor_invalid")
        # Only the failed work reopens, and its ordinal continues from the prior spend.
        failed_first = (first, {"outcome": "failed"})
        reopened = work("TASK-001", reentered)
        spent = [(b, e) for b, e in [failed_first, records[1]] if b["slot_id"] == reopened]
        self.assertEqual(spent, [failed_first], "the failed work must see its prior spend after re-entry")
        retry = boundary("TASK-001", len(spent) + 1, reopened, "impl-04")
        stale_ordinal = boundary("TASK-001", 1, reopened, "impl-05")
        for historical in (False, True):
            self.assertIsNone(_admission_code(retry, spent, historical=historical),
                              "the failed work must reopen with ordinal 2")
            self.assertEqual(_admission_code(stale_ordinal, spent, historical=historical),
                             "retry_predecessor_invalid", "the ordinal must never restart below the prior spend")

    def test_w04b_pre_unit_mapping_revision_requires_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True)

    def test_w06_post_unit_remediation_reapproval_retains_aggregate(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True)

    def test_w06_enabled_no_capture_post_unit_remediation(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True,capture="no-capture")

    def test_w06_settled_capture_post_unit_remediation(self):
        for mode in (True,"post_shared"):
            with self.subTest(captured_units=mode):
                self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                    expand_scope=True,capture="greenfield",captured_units=mode,capture_post_revision=True)

    def test_w06_traced_post_unit_remediation_preserves_completed_ownership(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True,planning_trace=True)

    def test_w06_independent_unit_prepare_and_arm_exclusion(self):
        self.exercise_disabled_intent(multi_unit=True,independent_units=True,host_attempts=True)

    def test_w04c_ordered_handover_failed_successor_retry(self):
        self.exercise_disabled_intent(multi_unit=True,shared_handover=True)

    def test_w04b_post_repair_dependency_revalidation_lifecycle(self):
        for mode in ("mutate", "revalidate"):
            with self.subTest(mode=mode):
                self.exercise_disabled_intent(multi_unit=True, post_repair=mode)

    def admitted(self, what, call):
        """Run an action the approved plan says must be admitted; a guard refusal is a failed assertion."""
        try:
            return call()
        except (CheckError, _knowledge_operations.OperationError) as refusal:
            self.fail(f"{what} must be admitted but was refused: {getattr(refusal, 'code', None)}: {refusal}")

    def test_p2_v001_scoped_production_failure_reopens_only_declared_heads(self):
        """PRE-O-001 / VP-001 (REQ-002, DEC-001): a verified failure scope reopens only its heads."""
        for independent in (False, True):
            with self.subTest(independent_unit=independent):
                self.exercise_disabled_intent(multi_unit=True, independent_units=independent,
                                              post_repair="mutate", failure_scope=("TASK-001",))

    def test_p2_v003_named_pre_unit_reopens_in_phase_on_a_changed_declared_input(self):
        """PRE-O-003 / VP-003 (REQ-002, DEC-002): a named PRE unit is its own work, stale only on its inputs."""
        self.exercise_disabled_intent(named_pre=True)

    def test_w06_shared_post_repair_dependency_revalidation(self):
        self.exercise_disabled_intent(multi_unit=True,shared_handover=True,post_repair="revalidate")

    def exercise_disabled_intent(self, *, recovery=False,veto=False,registry_conflict=False,multi_unit=False,
                                 shared_handover=False,post_repair=None,independent_units=False,
                                 host_attempts=False, failure_scope=None, named_pre=False,
                                 unit_specs=None, pre_probe=None, unit_probe=None, optional_unit=False,
                                 prepare_repo=None):
        if independent_units:
            self.assertTrue(multi_unit and not shared_handover and (not post_repair or failure_scope))
        for name in (("wf_feature_development",) if recovery or registry_conflict or multi_unit or named_pre else
                     ("wf_feature_development", "wf_bug_resolving", "wf_quick_update")):
            with self.subTest(workflow=name):
                ws = Workspace(self, index=False)
                root = ws.root
                with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                    handle.write("\n.agents/orchestration/runtime/\n")
                workflow = WORKFLOW_ID
                folder = f".agents/orchestration/runtime/{workflow}-evidence/"
                def save(ref, value):
                    raw = canonical_bytes(value)
                    ws.write(ref, raw.decode("utf-8"))
                    return {"ref": ref, "sha256": sha256(raw)}
                plan = ".agents/plans/b07/implementation.md"
                source = "src/refund/new.py"
                verification = "tests/test_refund.py"
                plan_text = "# fixture change\nREQ-001 VP-001 TASK-001\n"
                second_source = "src/refund/second.py"
                third_source = "src/refund/third.py"
                reuse_path = "tests/existing_refund.py"
                pre_input = "docs/pre-input.md"
                knowledge_paths=[]
                if multi_unit:
                    ws.write(reuse_path, "# existing read-only verification\n")
                    subprocess.run(["git", "add", "--", reuse_path], cwd=root, check=True, capture_output=True)
                    plan_text += ("\n```yaml\nexecution_units:\n"
                                  "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                                  "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                                  "    paths: [" + source + "]\n"
                                  "    reuse_only_paths: [" + reuse_path + "]\n"
                                  "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                                  "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n"
                                  "    paths: [" + ", ".join([second_source]+([source] if shared_handover else [])+knowledge_paths) + "]\n"
                                  + ("    handover_paths: [" + source + "]\n" if shared_handover else "")
                                  + ("    allow_dependency_revalidation: true\n" if post_repair and not independent_units else "") + "```\n")
                    if independent_units:
                        plan_text=plan_text.replace("dependencies: [TASK-001]","dependencies: []")
                    if optional_unit:
                        plan_text=plan_text[:-len("```\n")]+("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n"
                            "    role: implementer\n    required: false\n    dependencies: []\n"
                            "    change_ids: [CHG-003]\n    paths: ["+third_source+"]\n```\n")
                ws.write(plan, plan_text)
                orch = root / ".agents/orchestration"
                shutil.copytree(REPO_ROOT / ".agents/orchestration" / name, orch / name, dirs_exist_ok=True)
                shutil.copy2(REPO_ROOT / ".agents/orchestration/runtime-state.common.schema.json", orch)
                for slot in ("spec", "tasks", "verification_plan"):
                    ws.write(f".agents/plans/b07/{slot}.md", "REQ-001 VP-001 TASK-001\n")
                ws.write(".agents/plans/b07/implementation-report.md", "fixture actual implementation report\n")
                shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
                (root / GATE).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / GATE, root / GATE)
                subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
                ws.commit("plan fixture")
                binding_baseline = prepare_repo(ws, plan) if prepare_repo else None
                ws.write(".agents/project-knowledge.json", '{"mode":"opt_in"}' if registry_conflict else '{"mode":"disabled"}')
                status = {}
                status_preview(root, argparse.Namespace(policy_snapshot=None), status)
                policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
                artifacts = {"implementation_plan": plan}
                approval = {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                            "approved_scope": ([source, second_source]+knowledge_paths
                                               +([third_source] if optional_unit else [])) if multi_unit else [source],
                            "approved_verification_scope": [verification, reuse_path] if multi_unit else
                                ([verification, pre_input, "docs/pre-unrelated.md"] if named_pre else [verification])}
                if unit_specs:
                    # Paths named "foreign" stay outside approval.
                    approval["approved_verification_scope"] += sorted({path for unit in unit_specs
                        for path in unit["test_write_scope"] if path != verification and "foreign" not in path})
                state_ref = f".agents/orchestration/runtime/{workflow}.json"
                planning = {"wf_feature_development": "PLANNING", "wf_bug_resolving": "FIX_PLANNING",
                            "wf_quick_update": "QUICK_PLANNING"}[name]
                model_text = (orch / name / "state-model.md").read_text(encoding="utf-8")
                template = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", model_text).group(1))
                template.update(workflow_id=workflow, workflow_definition_version=6,
                                active_agent=model(root, name)[0][planning][0], status="running")
                template["approval"].update(approval, required=True)
                template["execution"].update(project_knowledge=fragment(policy))
                template["metadata"]["updated_at"] = "2026-10-24T12:00:00+00:00"
                template["artifacts"].update(artifacts)
                for slot in ("spec", "tasks", "verification_plan"):
                    template["artifacts"][slot] = f".agents/plans/b07/{slot}.md"
                template["artifacts"]["implementation_report"] = ".agents/plans/b07/implementation-report.md"
                template["artifacts"]["pre_test_execution_plan"] = folder+"pre-plan.json"
                template["artifacts"]["test_execution_plan"] = folder+"test-plan.json"
                save(folder+"pre-baseline.json", [])
                save(folder+"pre-plan.json", {"verification_plan_ref": template["artifacts"]["verification_plan"],
                    "source_snapshot_ref": folder+"pre-baseline.json",
                    "obligations": [{**({"pre_obligation_id": vector} if named_pre else {}),
                                     "requirement_or_case_ids": ["REQ-001", "VP-001"], "expected_result": "fixture"}
                                    for vector in ([v for unit in unit_specs for v in unit["vector_ids"]]
                                                   if unit_specs else ["PRE-O-001"])],
                    **({"pre_units": unit_specs or [{"unit_id": "U1", "vector_ids": ["PRE-O-001"], "selector": "fixture",
                                       "test_write_scope": [verification], "required": True, "inputs": [pre_input]}]}
                       if named_pre else {})})
                if named_pre:
                    ws.write(pre_input, "declared input\n")
                save(folder+"test-plan.json", {"selected_cases": {"direct": ["VP-001"], "impacted_regression": [], "conditional": []},
                    "unresolved_cases": [], "source_change_ref": template["artifacts"]["implementation_report"]})
                # Enter PLAN_REVIEW through the actual publishers, then bind the
                # checked plan under recorded ordinary approval (v6 C1 route).
                state = copy.deepcopy(template)
                state.update(current_state=planning)
                state["approval"].update(required=False, status="not_required")
                save(state_ref, state)
                owner = "a" * 64
                scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                             approval["approved_scope"] + approval["approved_verification_scope"],
                             template["artifacts"], [plan]))
                semantic = plan_check(root, state, {"scope_check": scope})
                self.assertEqual(semantic["outcome"], "not_enabled",semantic)
                checked = save(folder+"plan-check.json", semantic)
                edge = next(e for e in model(root, name)[1] if e[0] == planning and e[3] == "PLAN_REVIEW")
                decision = {"contract": "orchestrator-transition-decision/v1", "workflow_id": workflow,
                            "from_state": planning, "event": edge[1], "to_state": "PLAN_REVIEW", "guard": edge[2],
                            "rationale": "fixture reviewed mechanical scope", "evidence": [checked],
                            "plan_check": checked}
                before = save(state_ref, state)
                publish_transition(root, state_ref, before["sha256"],
                    {"event": edge[1], "target": "PLAN_REVIEW",
                     "decision": save(folder+"plan-review-entry.json", decision)})
                state = json.loads((root / state_ref).read_text(encoding="utf-8"))
                approved_state = copy.deepcopy(state)
                approved_state["approval"].update(approval, required=True)
                approved_state["approval"]["approved_plan_artifacts"] = [
                    {"path": approved_state["artifacts"][slot],
                     "sha256": sha256((root / approved_state["artifacts"][slot]).read_bytes())}
                    for slot in ("implementation_plan", "spec", "tasks", "verification_plan")]
                before = save(state_ref, state)
                publish_transition(root, state_ref, before["sha256"],
                    {"candidate": save(folder+"ordinary-approval.json", approved_state)}, update=True)
                state = json.loads((root / state_ref).read_text(encoding="utf-8"))
                baseline = save(folder+"aggregate.json", binding_baseline or capture_v2_baseline(root))
                req = {"plan_check": checked, "baseline": baseline}
                intent = (self.admitted("bind with CLI baseline captured before P", lambda: bind_checked(root, state, req))
                          if binding_baseline else bind_checked(root, state, req))
                self.assertEqual(intent["outcome"], "not_enabled",intent)
                req["intent"] = save(folder+"intent.json", intent["knowledge_intent"])
                original = save(state_ref, state)
                if registry_conflict:
                    from test_check_knowledge_targets import INDEX, INDEX_HEAD
                    policy_raw = (root / policy["ref"]).read_bytes()
                    intent_raw = (root / req["intent"]["ref"]).read_bytes()
                    before = (root / state_ref).read_bytes()
                    ws.write(INDEX, INDEX_HEAD)
                    observed = sha256((root / INDEX).read_bytes())
                    for phase, request, extra in (
                        ("activation-plan", {"scope_check": scope}, []),
                        ("activation-intent", req, [])):
                        with self.subTest(phase=phase):
                            request_ref = save(folder+"conflict-request.json", request)
                            proc = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/knowledge_runtime.py"),
                                "--root", str(root), "--state", state_ref, "--phase", phase,
                                "--core-request", request_ref["ref"], *extra], capture_output=True, text=True, encoding="utf-8")
                            self.assertEqual(proc.returncode, 1, proc.stdout+proc.stderr)
                            refusal = json.loads(proc.stdout)
                            finding = refusal["findings"][0]
                            self.assertEqual(finding["code"], "registry_conflict")
                            self.assertEqual(finding["observed_registry_digest"], observed)
                            self.assertEqual(finding["policy_snapshot"], policy)
                            self.assertEqual(refusal["operation_outcome"]["action"], "successor_reapproval")
                            self.assertFalse(refusal["operation_outcome"]["retry_safe"])
                            self.assertTrue(refusal["operation_outcome"]["successor_requires_explicit_approval"])
                            self.assertFalse(refusal["transition_authorized"])
                            self.assertEqual((root / state_ref).read_bytes(), before)
                            self.assertEqual((root / policy["ref"]).read_bytes(), policy_raw)
                            self.assertEqual((root / req["intent"]["ref"]).read_bytes(), intent_raw)
                    continue
                result = publish_update(root, state_ref, original["sha256"], "bind", req)
                self.assertFalse(result["transition_authorized"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertEqual(persisted["current_state"], "PLAN_REVIEW")
                # Count actual verified intent reads in this single context
                # invocation; ordinary scope/plan and pointer guards remain.
                import check_knowledge_targets as targets
                import knowledge_core as core
                actual_read = targets.evidence_json
                with patch.object(targets, "evidence_json", wraps=actual_read) as intent_reads, \
                        patch.object(core, "evidence_json", wraps=actual_read) as pointer_reads:
                    self.assertEqual(context(root, persisted)[1], intent["knowledge_intent"])
                    calls = [c for reader in (intent_reads, pointer_reads) for c in reader.call_args_list
                             if len(c.args)>=2 and c.args[1]==req["intent"]["ref"]]
                    self.assertEqual(len(calls), 1)
                # No reuse across invocations: changing even formatting of
                # immutable bytes must fail, with state and pin untouched.
                intent_path = root / req["intent"]["ref"]
                original_intent_bytes = intent_path.read_bytes()
                try:
                    intent_path.write_bytes(original_intent_bytes+b" ")
                    with self.assertRaises(CheckError):
                        context(root, persisted)
                finally:
                    intent_path.write_bytes(original_intent_bytes)
                # Real Git + actual ordinary result checker for all delivery names; the child return
                # is a fixture, never a claim of installed agent execution.
                # Real route into IMPLEMENTATION: approved entry, an actual PRE
                # tester cycle and the baseline_ready transition, so the whole
                # ordinary chain stays publisher-verified (strict v6 history).
                verification = "tests/test_refund.py"
                def publish_advance(advance_event, target, *, recovery_resolution=None, completion=None,
                                    failure_scope=None, cited=()):
                    nonlocal persisted
                    source_state = persisted["current_state"]
                    edge = next(e for e in model(root, name)[1]
                                if (e[0], e[1], e[3]) == (source_state, advance_event, target))
                    decision = {"contract": "orchestrator-transition-decision/v1", "workflow_id": workflow,
                                "from_state": source_state, "event": advance_event, "to_state": target,
                                "guard": edge[2], "rationale": "fixture ordinary evaluation", "evidence": [checked],
                                "approval_ref": persisted["approval"]["knowledge_approval_ref"]}
                    if recovery_resolution is not None:
                        decision["recovery_resolution"] = recovery_resolution
                        decision["evidence"].append(recovery_resolution)
                    if failure_scope is not None:
                        decision["failure_scope"] = failure_scope
                        decision["evidence"] += [failure_scope[key] for key in ("resolution", "intent")]
                    if target=="PLAN_REVIEW":
                        decision["plan_check"]=checked
                    decision["evidence"] += list(cited)
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"event": advance_event, "target": target,
                         "decision": save(folder + f"decision-{len(persisted['history'])+1}.json", decision),
                         **({"completion":completion} if completion is not None else {})})
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], target)
                def native_session(active, boundary, claim, action, action_path):
                    """Real parent session transcript with admitted/started/terminal records; the capture parser runs on it."""
                    from harness_evidence_fixture import NativeEvidenceFixture, MODEL
                    from capture_context_observation import capture as capture_observation, selected_gate
                    did = boundary["dispatch_id"]
                    session = ws.outside / (did + ".jsonl")
                    session.write_bytes(NativeEvidenceFixture.transcript(action=action, action_path=action_path)
                                        .replace(b".codex/AGENTS.md", selected_gate(root, MODEL).encode()))
                    session_sha = sha256(str(session.resolve()).encode())
                    admission = save(lifecycle_ref(workflow, active, "admitted"), {
                        "contract": "knowledge-core-native-admission/v1", "workflow_id": workflow, "boundary": active,
                        "claim": claim, "dispatch_id": did, "role": boundary["role"], "state": boundary["state"],
                        "attempt_id": boundary["attempt_id"], "tool_call_id": did, "index": 0})
                    started = save(lifecycle_ref(workflow, active, "started"), {
                        "contract": "knowledge-core-native-start/v1", "admission": admission, "child_id": did,
                        "session_sha256": session_sha})
                    save(lifecycle_ref(workflow, active, "terminal"), {
                        "contract": "knowledge-core-native-terminal/v1", "admission": admission, "started": started,
                        "child_id": did, "session_sha256": session_sha, "status": "completed"})
                    observed = capture_observation(root, workflow, active, session)
                    self.assertEqual(observed["verdict"], "evidenced", observed)
                    return save(folder + did + "-context.json", observed)

                def host_start(active, boundary, claim, action_path, *, race=False):
                    from harness_evidence_fixture import NativeEvidenceFixture, MODEL
                    from capture_context_observation import selected_gate
                    did = boundary["dispatch_id"]
                    revision = sha256((root / state_ref).read_bytes())
                    params = {"workflow_id": workflow, "expected_revision": revision,
                              "action": "claim", "payload": {"boundary": active, "claim": claim}}
                    if race:
                        from concurrent.futures import ThreadPoolExecutor
                        from threading import Barrier
                        barrier = Barrier(2)
                        def contender(index):
                            barrier.wait()
                            try:
                                return _host_request(root, "submit", {
                                    **params, "operation_id": f"{workflow}:{did}-race-{index}"})
                            except _knowledge_operations.OperationError as exc:
                                return exc
                        with ThreadPoolExecutor(max_workers=2) as executor:
                            outcomes = list(executor.map(contender, range(2)))
                        winners = [item for item in outcomes if isinstance(item, dict)]
                        losers = [item for item in outcomes if isinstance(item, _knowledge_operations.OperationError)]
                        self.assertEqual(len(winners), 1)
                        self.assertEqual(len(losers), 1)
                        self.assertIn(losers[0].code, ("stale_revision", "slot_busy"))
                        served = winners[0]
                    else:
                        served = _host_request(root, "submit", {
                            **params, "operation_id": f"{workflow}:{did}-host-claim"})
                    claimed = served["result"]
                    self.assertEqual(claimed["status"], "committed")
                    self.assertEqual(claimed["result"]["outcome"], "claimed")
                    attempt_id = claimed["result"]["attempt_id"]
                    session = ws.outside / (did + ".jsonl")
                    session.write_bytes(NativeEvidenceFixture.transcript(
                        action="write", action_path=action_path).replace(
                            b".codex/AGENTS.md", selected_gate(root, MODEL).encode()))
                    event = {"tool_call_id": did, "index": 0, "role": boundary["role"]}
                    _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": attempt_id,
                        "event": {**event, "status": "admitted"}},
                        reservation=served["reservation"])
                    _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": attempt_id,
                        "event": {**event, "status": "started", "child_id": did,
                                  "session_file": str(session.resolve())}})
                    return {"attempt_id": attempt_id, "workspace": Path(claimed["result"]["workspace"]),
                            "session": session, "event": event, "dispatch_id": did}

                def host_refusal(operation_id, action, payload, *, revision=None):
                    before_bytes = (root / state_ref).read_bytes()
                    before_state = json.loads(before_bytes)
                    with self.assertRaises(_knowledge_operations.OperationError) as refused:
                        _submit_request(root, workflow, revision or sha256(before_bytes),
                                        operation_id, action, payload)
                    after_state = json.loads((root / state_ref).read_bytes())
                    before_head = before_state.pop("operation_head", None)
                    after_head = after_state.pop("operation_head", None)
                    self.assertEqual(after_state, before_state)
                    if before_head != after_head:
                        with self.assertRaises(_knowledge_operations.OperationError) as replayed:
                            _host_request(root, "operation", {"operation_id": operation_id})
                        self.assertEqual(replayed.exception.code, refused.exception.code)
                    return refused.exception

                def host_finish(active, attempt):
                    from capture_context_observation import capture as capture_observation
                    frozen = _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": attempt["attempt_id"],
                        "event": {**attempt["event"], "status": "completed",
                                  "child_id": attempt["dispatch_id"],
                                  "session_file": str(attempt["session"].resolve())}})["result"]
                    snapshot = frozen["snapshot"]
                    self.assertIsNotNone(snapshot)
                    reconciled = _submit_request(root, workflow,
                        sha256((root / state_ref).read_bytes()),
                        f"{workflow}:{attempt['dispatch_id']}-host-integrate", "reconcile-snapshot",
                        {"attempt_id": attempt["attempt_id"], "oid": snapshot["oid"],
                         "expected_old_oid": snapshot["base_oid"], "decision": "integrate"})
                    self.assertEqual(reconciled["status"], "committed")
                    observed = capture_observation(root, workflow, active, attempt["session"])
                    self.assertEqual(observed["verdict"], "evidenced", observed)
                    return save(folder + attempt["dispatch_id"] + "-context.json", observed)

                def stage_tool(action, *args):
                    code, stdout, stderr = run_tester_stage(
                        [action, "--root", str(root), "--workflow-id", workflow, *args])
                    self.assertEqual(code, 0, stdout + stderr)
                    return json.loads(stdout)
                def reload_state():
                    nonlocal persisted
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    return persisted
                def cancel_terminal(recovery_resolution=None):
                    # v6 historical audits require a complete ordinary chain to a
                    # real terminal. A result-free resolution drives BLOCKED ->
                    # CANCELLED; an unclaimed arm is cancelled where it stands.
                    nonlocal persisted
                    if recovery_resolution is not None:
                        blocker_state = copy.deepcopy(persisted)
                        blocker_state["execution"]["blocker"] = {
                            "resume_target": persisted["current_state"], "reason": "fixture cancelled terminal"}
                        before = save(state_ref, persisted)
                        publish_transition(root, state_ref, before["sha256"],
                            {"candidate": save(folder+"terminal-blocker.json", blocker_state)}, update=True)
                        persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                        blocked_event = next(e for e in model(root, name)[1]
                                             if e[0] == persisted["current_state"] and e[3] == "BLOCKED")[1]
                        publish_advance(blocked_event, "BLOCKED", recovery_resolution=recovery_resolution)
                    # Ordinary transition-publish refuses CANCELLED (CancelB): use the
                    # host `cancel` action with a fresh retained user decision.
                    consent = _host_request(root, "put-evidence", {
                        "workflow_id": workflow, "name_hint": "user-cancel-decision.md",
                        "content_text": "User decision: cancel this workflow.\n"})["result"]
                    cancelled = _submit_request(root, workflow,
                        sha256((root / state_ref).read_bytes()),
                        f"{workflow}:terminal-host-cancel", "cancel", {"user_decision_ref": consent})
                    self.assertEqual(cancelled["status"], "committed", cancelled)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], "CANCELLED")
                publish_advance("approved", "PRE_IMPLEMENT_TESTING")
                pre_did="pre_implement_testing-1-1"
                pre_boundaries=[]
                def settle_pre(visit,*,success,scope=None,write=None,debt=None,consent=None,unit_id=None,
                               interfere=None):
                    nonlocal persisted,pre_did
                    paths = [verification] if scope is None else scope
                    written = paths if write is None else write
                    session_path = (written or paths or [verification])[0]
                    pre_prefix=folder+("pre-"+str(visit)+"-" if named_pre or visit>1 else "pre-")
                    opened = stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001",
                                        *(("--unit-id", unit_id) if unit_id else ()))
                    token = opened["cycle_token"]
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_did = f"pre_implement_testing-{visit}-1"
                    pre_dispatch = build_dispatch(workflow_id=workflow, dispatch_id=pre_did,
                        current_state="PRE_IMPLEMENT_TESTING", agent="tester", variant="tester.pre",
                        allowed_events=["baseline_ready", "pre_testing_blocked"],
                        mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                                           "baseline_required": True})
                    pre_dispatch["agent_config"]["repository_root"] = str(root)
                    pre_dispatch_ref = save(pre_prefix+"dispatch.json", pre_dispatch)
                    pre_request = {"dispatch": pre_dispatch_ref, "allowed_paths": paths,
                                   **({"debt_refs": debt} if debt else {})}
                    if multi_unit and not named_pre:
                        original_state = (root/state_ref).read_bytes()
                        with self.assertRaises(CheckError) as denied:
                            prepare(root,persisted,{**pre_request,"allowed_paths":[verification,reuse_path]})
                        self.assertEqual(denied.exception.code,"reuse_only_mutation_forbidden")
                        reused = root/reuse_path
                        original_reuse = reused.read_bytes()
                        try:
                            reused.write_bytes(original_reuse+b"# unauthorized drift\n")
                            with self.assertRaises(CheckError) as denied:
                                prepare(root,persisted,pre_request)
                            self.assertEqual(denied.exception.code,"reuse_only_mutation_forbidden",str(denied.exception))
                        finally:
                            reused.write_bytes(original_reuse)
                        self.assertEqual((root/state_ref).read_bytes(),original_state)
                    pre_proposal = (self.admitted(f"named PRE visit {visit}", lambda: prepare(root, persisted, pre_request))
                                    if named_pre else prepare(root, persisted, pre_request))
                    pre_request["baseline"] = save(pre_prefix+"dispatch-baseline.json", pre_proposal["baseline"])
                    pre_request["preflight"] = save(pre_prefix+"dispatch-preflight.json", pre_proposal["preflight"])
                    pre_boundaries.append(pre_proposal["boundary"])
                    pre_boundary = dict(pre_proposal["boundary"],
                        baseline=pre_request["baseline"], preflight=pre_request["preflight"])
                    pre_request["boundary"] = save(pre_prefix+"dispatch-boundary.json", pre_boundary)
                    if consent:
                        pre_request["consent"] = consent
                    if host_attempts:
                        pre_armed = _submit_request(root, workflow, save(state_ref, persisted)["sha256"],
                            f"{workflow}:{pre_did}-host-arm", "arm", pre_request)
                        self.assertEqual(pre_armed["status"], "committed")
                    else:
                        pre_armed = publish_update(root, state_ref, save(state_ref, persisted)["sha256"], "arm", pre_request)
                    if interfere:
                        interfere("armed", pre_request)
                    pre_claim = save(pre_prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                        "boundary": pre_request["boundary"], "dispatch_id": pre_did,
                        "intent_digest": req["intent"]["sha256"]})
                    if host_attempts:
                        pre_attempt = host_start(pre_request["boundary"], pre_boundary, pre_claim, session_path)
                        for path in written:
                            pre_file = pre_attempt["workspace"] / path
                            pre_file.parent.mkdir(parents=True, exist_ok=True)
                            pre_file.write_text(("fixture verification visit "+str(visit)+"\n"
                                                 if named_pre else "fixture disabled-policy verification\n"),
                                                encoding="utf-8")
                        host_finish(pre_request["boundary"], pre_attempt)
                    else:
                        publish_update(root, state_ref, pre_armed["state_sha256"], "claim",
                            {"boundary": pre_request["boundary"], "claim": pre_claim})
                        native_session(pre_request["boundary"], pre_boundary, pre_claim, "write", session_path)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    artifacts_ids = ["A"+str(number) for number in range(1, 1+(
                        sum(len(unit["vector_ids"]) for unit in unit_specs) if unit_specs else 1))]
                    pre_manifest = save(pre_prefix+"manifest.json", {"workflow_id": workflow,
                        "verification_plan_ref": persisted["artifacts"]["verification_plan"],
                        "source_snapshot_ref": folder+"pre-baseline.json",
                        "entries": [{"artifact_id": artifact, "requirement_or_case_ids": ["REQ-001", "VP-001"]}
                                    for artifact in artifacts_ids]})
                    # Tester close reads the canonical writable alias. The
                    # committed delivery retains immutable evidence per cycle.
                    pre_report_ref = folder+"pre-test-report.md"
                    ws.write(pre_report_ref, "\x60\x60\x60yaml\npre_test_report:\n  status: "+("ready" if success else "failed")+"\n  cycle_token: "+token+
                        "\n  pre_test_execution_plan_ref: "+folder+"pre-plan.json\n  manifest_ref: "+pre_manifest["ref"]+
                        "\n  source_snapshot_ref: "+folder+"pre-baseline.json\n  observations:\n"+
                        "".join("    - artifact_id: "+artifact+"\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed\n"
                                for artifact in artifacts_ids)+
                        "  blockers: "+("[]\n" if success else "\n    - classification: "+
                            ("environment_or_tooling" if named_pre else "verification_plan_gap")+
                            "\n      detail: fixture requires explicit scope reapproval\n")+"\x60\x60\x60\n")
                    if not host_attempts:
                        for path in written:
                            ws.write(path, ("fixture verification visit "+str(visit)+"\n"
                                            if named_pre else "fixture disabled-policy verification\n"))
                    pre_payload = build_result(root, workflow_id=workflow, dispatch_id=pre_did, agent="tester",
                        executor_agent="tester", current_state="PRE_IMPLEMENT_TESTING", variant="tester.pre",
                        proposed_event="baseline_ready" if success else (
                            "pre_testing_blocked" if named_pre else "spec_or_scope_change_required"), changed_paths=written)
                    pre_payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/tester.md"
                    pre_payload["result"] = {"pre_test_report": {"status": "ready" if success else "failed", "cycle_token": token,
                        "report_ref": pre_report_ref, "manifest_ref": pre_manifest["ref"]}}
                    pre_ret = save(pre_prefix+"return.json", pre_payload)
                    pre_ordinary = save(pre_prefix+"ordinary.json", build_evidence(dispatch_id=pre_did,
                        baseline_ref=pre_request["baseline"]["ref"], actual_changed_paths=written,
                        gate_paths_read=[GATE]))
                    persisted["artifacts"]["pre_test_report"] = pre_report_ref
                    persisted["artifacts"]["base_spec_test_manifest"] = pre_manifest["ref"]
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"candidate": save(pre_prefix+"ordinary-update.json", persisted)}, update=True)
                    stage_tool("close")
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    before = save(state_ref, persisted)
                    pre_committed = publish_update(root, state_ref, before["sha256"], "finalize-return",
                        {"boundary": pre_request["boundary"], "return": pre_ret, "ordinary_evidence": pre_ordinary})
                    self.assertIs(pre_committed["ordinary_success"],success)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    return pre_committed["receipt"]

                def recheck():
                    """A freshly checked plan for the review that follows a rewind into planning."""
                    nonlocal checked
                    scope_ref=save(folder+"rechecked-scope.json",make_scope_check(root,workflow,plan,policy["sha256"],
                        approval["approved_scope"]+approval["approved_verification_scope"],
                        persisted["artifacts"],[plan]))
                    value=plan_check(root,persisted,{"scope_check":scope_ref})
                    self.assertEqual(value["outcome"],"not_enabled",value)
                    checked=save(folder+"rechecked-plan.json",value)
                def regrant():
                    """Record the new approval of the rechecked plan."""
                    regranted=copy.deepcopy(persisted)
                    regranted["approval"].update(approval,required=True)
                    publish_transition(root,state_ref,save(state_ref,persisted)["sha256"],
                        {"candidate":save(folder+"rechecked-approval.json",regranted)},update=True)
                    reload_state()
                def bind():
                    """Bind the intent of the rechecked plan under the recorded approval."""
                    fresh={"plan_check":checked,"baseline":baseline}  # a revision keeps the original aggregate
                    bound=bind_checked(root,persisted,fresh)
                    self.assertEqual(bound["outcome"],"not_enabled",bound)
                    fresh["intent"]=save(folder+"rechecked-intent.json",bound["knowledge_intent"])
                    publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"bind",fresh)
                    req.update(fresh)
                    reload_state()
                def rebind():
                    regrant()
                    bind()
                if pre_probe:
                    pre_probe(SimpleNamespace(root=root, ws=ws, workflow=workflow, folder=folder, state_ref=state_ref,
                        save=save, stage_tool=stage_tool, settle_pre=settle_pre, publish_advance=publish_advance,
                        intent=req["intent"]["sha256"], reload=reload_state, verification=verification,
                        pre_input=pre_input, boundaries=pre_boundaries, baseline=baseline,
                        recheck=recheck, rebind=rebind, regrant=regrant, bind=bind, request=req))
                    if not unit_probe:
                        continue
                if pre_probe:
                    pass  # the probe already took PRE to its exit; `unit_probe` continues from IMPLEMENTATION
                elif named_pre:
                    settle_pre(1, success=True)
                    # Own delta and an unrelated write leave the named unit fresh: nothing is next.
                    ws.write("docs/pre-unrelated.md", "unrelated\n")
                    fresh_state = (root/state_ref).read_bytes()
                    code, stdout, stderr = run_tester_stage(["open", "--root", str(root), "--workflow-id", workflow,
                        "--case-id", "VP-001", "--requirement-id", "REQ-001"])
                    self.assertNotEqual(code, 0, stdout + stderr)
                    self.assertEqual((root/state_ref).read_bytes(), fresh_state)
                    # A later change to its declared input opens the next occurrence of the same work in phase.
                    ws.write(pre_input, "declared input changed by later work\n")
                    settle_pre(2, success=True)
                    self.assertEqual(pre_boundaries[1]["slot_id"], pre_boundaries[0]["slot_id"])
                    self.assertEqual(pre_boundaries[1]["attempt"], 2)
                    self.assertNotIn("integrated_debt", (root/state_ref).read_text(encoding="utf-8"))
                    self.admitted("exit after fresh named coverage",
                                  lambda: publish_advance("baseline_ready", "IMPLEMENTATION"))
                    # The audit needs a real terminal: host-cancel the idle workflow with its own user decision.
                    cancelled = _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                        f"{workflow}:named-pre-host-cancel", "cancel",
                        {"user_decision_ref": _user_decision(root, workflow, "named-pre")})
                    self.assertEqual(cancelled["status"], "committed", cancelled)
                    persisted = json.loads((root/state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], "CANCELLED")
                    k = persisted["execution"]["project_knowledge"]
                    count = historical(root, persisted)["resolution_count"]
                    self.assertEqual(count, len(k["boundary_history"]))
                    def forged_sealed(label, change):
                        """In-memory state whose first PRE result pins a re-sealed observation, every pointer re-pinned."""
                        resolution = json.loads((root/k["boundary_history"][0]["ref"]).read_bytes())
                        receipt = json.loads((root/resolution["receipt"]["ref"]).read_bytes())
                        sealed = json.loads((root/receipt["pre_unit_observation"]["ref"]).read_bytes())
                        change(sealed)
                        receipt["pre_unit_observation"] = save(folder+"forged-"+label+"-sealed.json", sealed)
                        resolution["receipt"] = save(folder+"forged-"+label+"-receipt.json", receipt)
                        old_receipt = json.loads((root/k["boundary_history"][0]["ref"]).read_bytes())["receipt"]
                        new_pointer = save(folder+"forged-"+label+"-resolution.json", resolution)
                        # Re-pin the resolution and its receipt in every list that cites them, so the generic
                        # history/publication consistency check cannot refuse before the sealed-observation guard.
                        return _repinned(persisted, [(k["boundary_history"][0], new_pointer), (old_receipt, resolution["receipt"])])
                    for label, change in (
                            ("inputs", lambda sealed: sealed["observation"].__setitem__("inputs_sha256", "0"*64)),
                            ("declaration", lambda sealed: sealed.__setitem__("units_digest", "0"*64)),
                            ("occurrence", lambda sealed: sealed.__setitem__("occurrence", 7)),
                            ("observation-dropped", lambda sealed: sealed.pop("observation"))):
                        _replay_refused(self, "pre-observation-"+label,
                                        "retained result or skip" if label == "inputs" else "exact sealed close observation",
                                        lambda: historical(root, forged_sealed(label, change)))
                    sealed_ref = root/json.loads((root/json.loads((root/k["boundary_history"][1]["ref"]).read_bytes())
                                                  ["receipt"]["ref"]).read_bytes())["pre_unit_observation"]["ref"]
                    sealed_bytes = sealed_ref.read_bytes()
                    for label, damage in (("tampered", lambda: sealed_ref.write_bytes(sealed_bytes + b" ")),
                                          ("missing", lambda: sealed_ref.unlink())):
                        try:
                            damage()
                            _replay_refused(self, "retained-pre-observation-"+label, "SHA-256 mismatch",
                                            lambda: historical(root, persisted))
                        finally:
                            sealed_ref.write_bytes(sealed_bytes)
                    self.assertEqual(historical(root, persisted)["resolution_count"], count)
                    # Replay uses retained observations, never today's files.
                    ws.write(pre_input, "changed after the verdict\n")
                    self.assertEqual(historical(root, persisted)["resolution_count"], count)
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root, persisted)["resolution_count"], count)
                    continue
                else:
                    settle_pre(1,success=True)
                if not pre_probe:
                    publish_advance("baseline_ready", "IMPLEMENTATION")
                self.assertEqual(persisted["active_agent"], "implementer")
                event = "fix_ready" if name == "wf_bug_resolving" else "implementation_ready"
                if multi_unit:
                    def unit_request(uid, did, paths):
                        envelope = build_dispatch(workflow_id=workflow, dispatch_id=did,
                                                   allowed_events=[event,"compile_failed","blocked"])
                        envelope["agent_config"]["repository_root"]=str(root)
                        if uid is not None:
                            envelope["execution_unit_id"]=uid
                        return {"dispatch":save(folder+did+"-dispatch.json",envelope),
                                "allowed_paths":paths}
                    second_scope=[second_source]+([source] if shared_handover else [])+knowledge_paths
                    def finalize_unit(uid,did,path,*,success=True,mutate=True,interfere=None):
                        nonlocal persisted
                        racing=independent_units and uid=="TASK-001" and not did.endswith("-repair")
                        scope=second_scope if uid=="TASK-002" else [path]
                        r=unit_request(uid,did,scope)
                        q=prepare(root,persisted,r)
                        r["baseline"]=save(folder+did+"-baseline.json",q["baseline"])
                        r["preflight"]=save(folder+did+"-preflight.json",q["preflight"])
                        r["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"baseline":r["baseline"],"preflight":r["preflight"]})
                        if interfere:
                            interfere("prepared",r)
                        before=save(state_ref,persisted)
                        if racing:
                            from runtime_state_publication import StateConflictError
                            # Both independent proposals are eligible against the
                            # same idle state. Exactly one may arm its boundary.
                            other=unit_request("TASK-002","independent-racing-unit",second_scope)
                            other_q=prepare(root,persisted,other)
                            self.assertEqual(other_q["boundary"]["unit_dependency_receipts"],{})
                            self.assertNotEqual(other_q["boundary"]["slot_id"],q["boundary"]["slot_id"])
                            for key in ("baseline","preflight"):
                                other[key]=save(folder+"independent-race-"+key+".json",other_q[key])
                            other["boundary"]=save(folder+"independent-race-boundary.json",
                                {**other_q["boundary"],"baseline":other["baseline"],"preflight":other["preflight"]})
                            self.addCleanup((root / other["boundary"]["ref"]).unlink, missing_ok=True)
                        if host_attempts:
                            arm_response = _submit_request(root, workflow, before["sha256"],
                                f"{workflow}:{did}-host-arm", "arm", r)
                            self.assertEqual(arm_response["status"], "committed")
                            armed = arm_response["result"]
                        else:
                            armed=publish_update(root,state_ref,before["sha256"],"arm",r)
                        if racing:
                            armed_bytes=(root/state_ref).read_bytes()
                            armed_state=json.loads(armed_bytes)
                            if host_attempts:
                                stale = host_refusal(f"{workflow}:{did}-stale-other-arm",
                                                     "arm", other, revision=before["sha256"])
                                self.assertEqual(stale.code, "stale_revision")
                                occupied = host_refusal(f"{workflow}:{did}-other-arm", "arm", other)
                                self.assertNotEqual(occupied.code, "stale_revision")
                                armed_bytes = (root/state_ref).read_bytes()
                                armed_state = json.loads(armed_bytes)
                            else:
                                with self.assertRaises(StateConflictError):
                                    publish_update(root,state_ref,before["sha256"],"arm",other)
                                with self.assertRaises(CheckError):
                                    publish_update(root,state_ref,armed["state_sha256"],"arm",other)
                            with self.assertRaises(CheckError):
                                prepare(root,armed_state,other)
                            self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                            self.assertEqual(armed_state["execution"]["project_knowledge"]["outstanding_boundary"],r["boundary"])
                            wrong_claim=save(folder+"independent-race-claim.json",{"contract":CLAIM,
                                "workflow_id":workflow,"boundary":other["boundary"],
                                "dispatch_id":"independent-racing-unit","intent_digest":req["intent"]["sha256"]})
                            if host_attempts:
                                refused = host_refusal(f"{workflow}:{did}-wrong-claim", "claim",
                                    {"boundary":other["boundary"],"claim":wrong_claim})
                                self.assertIn("Dispatch claim differs from armed role/state/intent", str(refused))
                            else:
                                with self.assertRaisesRegex(CheckError,"Dispatch claim differs from armed role/state/intent"):
                                    publish_update(root,state_ref,armed["state_sha256"],"claim",
                                                   {"boundary":other["boundary"],"claim":wrong_claim})
                                self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                        if interfere:
                            interfere("armed",r)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":r["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        if host_attempts:
                            unit_attempt = host_start(r["boundary"], q["boundary"], claim, scope[0],
                                                      race=racing)
                            claimed = {"state_sha256": sha256((root/state_ref).read_bytes())}
                        else:
                            claimed=publish_update(root,state_ref,armed["state_sha256"],"claim",
                                                   {"boundary":r["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if not host_attempts:
                            native_session(r["boundary"],q["boundary"],claim,"write",scope[0])
                        if racing:
                            claimed_bytes=(root/state_ref).read_bytes()
                            if host_attempts:
                                refused = host_refusal(f"{workflow}:{did}-duplicate-claim", "claim",
                                    {"boundary":r["boundary"],"claim":claim})
                                self.assertEqual(refused.code, "slot_busy")
                                persisted = json.loads((root/state_ref).read_bytes())
                            else:
                                with self.assertRaisesRegex(CheckError,"Exactly one unclaimed armed boundary required"):
                                    publish_update(root,state_ref,claimed["state_sha256"],"claim",
                                                   {"boundary":r["boundary"],"claim":claim})
                                self.assertEqual((root/state_ref).read_bytes(),claimed_bytes)
                        # The held unit's own work may be replaced, so probe the other unit.
                        other_work=("TASK-001",[source]) if uid=="TASK-002" else ("TASK-002",second_scope)
                        with self.assertRaises(CheckError) as busy:
                            prepare(root,persisted,unit_request(other_work[0],"parallel-forbidden",other_work[1]))
                        # Otherwise a dependency (dependent TASK-002) or repair order (staged TASK-001) refuses first.
                        # Without host attempts the claim has no attempt record, so prepare refuses earlier.
                        if host_attempts and (independent_units or uid=="TASK-002"):
                            self.assertEqual(busy.exception.code,"slot_busy",str(busy.exception))
                        changed=list(scope) if mutate else []
                        for item in changed:
                            if host_attempts:
                                changed_file = unit_attempt["workspace"] / item
                                changed_file.parent.mkdir(parents=True, exist_ok=True)
                                changed_file.write_text("fixture unit "+uid+" "+did+"\n", encoding="utf-8")
                            else:
                                ws.write(item,"fixture unit "+uid+" "+did+"\n")
                        if host_attempts:
                            if interfere:
                                interfere("writing",unit_attempt["workspace"])
                            host_finish(r["boundary"], unit_attempt)
                            persisted = json.loads((root/state_ref).read_text(encoding="utf-8"))
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                                             changed_paths=changed,proposed_event=event if success else "compile_failed")
                        payload["result"]["compile_validation"]["result"]="passed" if success else "failed"
                        payload["result"]["impact_handoff"]["changed_files"]=changed
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(
                            dispatch_id=did,baseline_ref=r["baseline"]["ref"],actual_changed_paths=changed,
                            gate_paths_read=[GATE]))
                        final_request = {"boundary":r["boundary"],"return":ret,"ordinary_evidence":ordinary}
                        final_revision = sha256((root/state_ref).read_bytes())
                        if host_attempts:
                            final_response = _submit_request(root, workflow, final_revision,
                                f"{workflow}:{did}-host-finalize", "finalize-return", final_request)
                            self.assertEqual(final_response["status"], "committed")
                            final = final_response["result"]
                        else:
                            final=publish_update(root,state_ref,final_revision,"finalize-return",final_request)
                        self.assertIs(final["ordinary_success"],success)
                        self.assertFalse(final["transition_authorized"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        return q["boundary"]
                    invalid_requests=[(None,"implicit-bypass",[source]),
                                      ("TASK-999","unknown-unit",[source]),
                                      ("TASK-001","outside-unit",[source,second_source])]
                    if not independent_units:
                        invalid_requests.append(("TASK-002","unmet-dependency",second_scope))
                    for uid,did,scope in invalid_requests:
                        with self.subTest(uid=uid,did=did), self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request(uid,did,scope))
                    def settle_tester(did, *, success, advance=True):
                        nonlocal persisted
                        opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",
                            "--testing-source-state",persisted["testing"]["source_state"],
                            "--report",persisted["artifacts"]["implementation_report"])
                        persisted=json.loads((root/state_ref).read_bytes())
                        token=opened["cycle_token"]
                        verdict="passed" if success else "failed"
                        test_event="tests_passed" if success else "production_failure"
                        envelope=build_dispatch(workflow_id=workflow,dispatch_id=did,
                            current_state="TESTING",agent="tester",variant="tester.verify",
                            allowed_events=["tests_passed","production_failure","testing_blocked"],
                            mutation_boundary={"ownership":"test_only","write_intent":"test_artifacts",
                                               "baseline_required":True})
                        envelope["agent_config"]["repository_root"]=str(root)
                        dispatch_ref=save(folder+did+"-dispatch.json",envelope)
                        request={"dispatch":dispatch_ref,"allowed_paths":[verification]}
                        q=prepare(root,persisted,request)
                        for key in ("baseline","preflight"):
                            request[key]=save(folder+did+"-"+key+".json",q[key])
                        request["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"baseline":request["baseline"],"preflight":request["preflight"]})
                        armed=publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"arm",request)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":request["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        publish_update(root,state_ref,armed["state_sha256"],"claim",
                            {"boundary":request["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_bytes())
                        native_session(request["boundary"],q["boundary"],claim,"write",verification)
                        # Canonical tester delivery retains the failed report
                        # before the later cycle can reuse its writable alias.
                        report=save(folder+"test-report.json",{
                            "status":verdict,"cycle_token":token,
                            "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                            "test_execution_plan_ref":persisted["artifacts"]["test_execution_plan"],
                            "source_change_ref":persisted["artifacts"]["implementation_report"],
                            "testing_source_state":persisted["testing"]["source_state"],
                            "case_results":[{"case_id":"VP-001","result":verdict,"evidence_mode":"executed",
                                "evidence_refs":[persisted["artifacts"]["implementation_report"]]}],
                            "conclusion":{"result":verdict,"blocking_failures":[] if success else ["fixture production failure"]},
                            "failures":[] if success else [{"case_id":"VP-001","classification":"production_code",
                                                            "probable_cause":"fixture production failure"}]})
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                            agent="tester",executor_agent="tester",current_state="TESTING",
                            variant="tester.verify",proposed_event=test_event,changed_paths=[])
                        payload["context_preflight"]["role_instruction"]=".agents/agent_instructions/tester.md"
                        payload["result"]={"test_report":{"status":verdict,"cycle_token":token,"report_ref":report["ref"]}}
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(dispatch_id=did,
                            baseline_ref=request["baseline"]["ref"],actual_changed_paths=[],gate_paths_read=[GATE]))
                        candidate=copy.deepcopy(persisted)
                        candidate["artifacts"]["test_report"]=report["ref"]
                        publish_transition(root,state_ref,sha256((root/state_ref).read_bytes()),
                            {"candidate":save(folder+did+"-artifact-update.json",candidate)},update=True)
                        stage_tool("close")
                        request_final={"boundary":request["boundary"],"return":ret,"ordinary_evidence":ordinary}
                        final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",request_final)
                        self.assertIs(final["ordinary_success"],success)
                        persisted=json.loads((root/state_ref).read_bytes())
                        if advance:
                            publish_advance(test_event,"CODE_REVIEW" if success else "IMPLEMENTATION")
                        return q["boundary"]
                    def settle_review(did,*,success=True,advance=True,blocked=False,interfere=None):
                        nonlocal persisted
                        review_event="blocked" if blocked else ("review_accepted" if success else "findings_found")
                        envelope=build_dispatch(workflow_id=workflow,dispatch_id=did,current_state="CODE_REVIEW",
                            agent="code_reviewer",variant="reviewer.review",allowed_events=["review_accepted","findings_found","blocked"],
                            mutation_boundary={"ownership":"review_reports","write_intent":"none","baseline_required":False})
                        envelope["agent_config"]["repository_root"]=str(root)
                        request={"dispatch":save(folder+did+"-dispatch.json",envelope)}
                        q=prepare(root,persisted,request,review=True)
                        request["readiness"]=save(folder+did+"-readiness.json",q["readiness"])
                        request["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"readiness":request["readiness"]})
                        armed=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"review-arm",request)
                        if interfere:
                            interfere("armed",request)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":request["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        publish_update(root,state_ref,armed["state_sha256"],"claim",
                            {"boundary":request["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_bytes())
                        native_session(request["boundary"],q["boundary"],claim,"read",source)
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                            agent="code_reviewer",executor_agent="code_reviewer",variant="reviewer.review",
                            current_state="CODE_REVIEW",proposed_event=review_event,changed_paths=[])
                        payload["context_preflight"]["role_instruction"]=".agents/agent_instructions/code_reviewer.md"
                        payload["result"]={"review_summary":{"assessment":"block" if blocked else
                                "no blocking findings" if success else "needs changes"},
                            "review_findings":[] if success or blocked else [{"id":"CR-1","level":"High","title":"Fixture finding",
                                "issue_description":"fixture issue","side_effect":"fixture","position":source,
                                "evidence":"fixture evidence","fix_suggestion":"fixture repair","confidence":"high",
                                "suggested_owner":"implementer"}],
                            "documentation_comment_findings":[]}
                        report=save(folder+did+"-report.json",payload["result"])
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(dispatch_id=did,
                            method="tool_history",baseline_ref=None,mutation_observed=False,actual_changed_paths=[],
                            gate_paths_read=[GATE]))
                        candidate=copy.deepcopy(persisted)
                        candidate["artifacts"]["review_report"]=report["ref"]
                        publish_transition(root,state_ref,sha256((root/state_ref).read_bytes()),
                            {"candidate":save(folder+did+"-artifact-update.json",candidate)},update=True)
                        final_request={"boundary":request["boundary"],"return":ret,"ordinary_evidence":ordinary}
                        if blocked:
                            # A natively completed reviewer owes its report even when it returns blocked.
                            unreported=(root/state_ref).read_bytes()
                            with self.assertRaisesRegex(CheckError,"exact review report pointer"):
                                publish_update(root,state_ref,sha256(unreported),"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),unreported)
                        final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",
                            {**final_request,"review_report":report})
                        persisted=json.loads((root/state_ref).read_bytes())
                        if advance:
                            publish_advance("review_accepted","COMPLETED",completion=save(folder+"completion.json",complete(root,persisted)))
                        return q["boundary"]
                    if unit_probe:
                        unit_probe(SimpleNamespace(root=root, workflow=workflow, folder=folder, state_ref=state_ref,
                            finalize_unit=finalize_unit, unit_request=unit_request, publish_advance=publish_advance,
                            reload=reload_state, event=event, source=source, second_source=second_source,
                            intent=req["intent"]["sha256"], third_source=third_source, save=save,
                            settle_pre=settle_pre, baseline=baseline, plan=plan, request=req,
                            settle_tester=settle_tester, settle_review=settle_review, stage_tool=stage_tool,
                            approved=approval["approved_scope"] + approval["approved_verification_scope"]))
                        continue
                    first=finalize_unit("TASK-001","unit-first",source)
                    self.assertEqual(first["attempt"],1)
                    with self.assertRaises(CheckError):
                        publish_advance(event,"TESTING")
                    with self.assertRaises(CheckError):
                        prepare(root,persisted,unit_request("TASK-001","unit-first-again",[source]))
                    if not independent_units:
                        original_bytes=(root/source).read_bytes()
                        try:
                            ws.write(source,"invalidated accepted dependency\n")
                            with self.assertRaises(CheckError):
                                prepare(root,persisted,unit_request("TASK-002","stale-dependency",second_scope))
                        finally:
                            (root/source).write_bytes(original_bytes)
                    if shared_handover:
                        failed=finalize_unit("TASK-002","unit-second-failed",second_source,success=False)
                        self.assertEqual(failed["attempt"],1)
                        with self.assertRaises(CheckError):
                            publish_advance(event,"TESTING")
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request("TASK-001","retake-shared",[source]))
                    second=finalize_unit("TASK-002","unit-second",second_source)
                    self.assertEqual(second["attempt"],2 if shared_handover else 1)
                    if shared_handover:
                        self.assertEqual(second["slot_id"],failed["slot_id"])
                        original_shared=(root/source).read_bytes()
                        try:
                            ws.write(source,"unauthorized change after handover\n")
                            with self.assertRaises(CheckError):
                                publish_advance(event,"TESTING")
                        finally:
                            (root/source).write_bytes(original_shared)
                    self.assertNotEqual(first["slot_id"],second["slot_id"])
                    self.assertEqual(set(second["unit_dependency_receipts"]),set() if independent_units else {"TASK-001"})
                    publish_advance(event,"TESTING")
                    if post_repair:

                        if failure_scope is None:
                            # DEC-001: a new unit-bearing production failure needs the orchestrator's verified direct scope.
                            settle_tester("w04-post-failure",success=False,advance=False)
                            k=persisted["execution"]["project_knowledge"]
                            self.admitted("scoped production_failure decision",lambda: publish_advance(
                                "production_failure","IMPLEMENTATION",failure_scope={
                                    "resolution":k["boundary_history"][-1],"intent":req["intent"],
                                    "projection_digest":semantic["execution_unit_projection"]["units_digest"],
                                    "unit_ids":["TASK-001"]}))
                        if failure_scope is not None:
                            settle_tester("w04-post-failure",success=False,advance=False)
                            k=persisted["execution"]["project_knowledge"]
                            good={"resolution":k["boundary_history"][-1],"intent":req["intent"],
                                  "projection_digest":semantic["execution_unit_projection"]["units_digest"],
                                  "unit_ids":list(failure_scope)}
                            def refuse_scope(label,bad_scope):
                                nonlocal persisted
                                state_before=(root/state_ref).read_bytes()
                                persisted_before=persisted
                                with self.subTest(failure_scope=label):
                                    try:
                                        with self.assertRaises(CheckError):
                                            publish_advance("production_failure","IMPLEMENTATION",failure_scope=bad_scope)
                                    finally:
                                        leaked=(root/state_ref).read_bytes()!=state_before
                                        if leaked:
                                            # Keep one wrongly admitted publication from hiding the later controls.
                                            (root/state_ref).write_bytes(state_before)
                                            persisted=persisted_before
                                    self.assertFalse(leaked,"a refused scope must leave state unchanged")
                            for label,bad_scope in (("missing",None),
                                    ("empty",{**good,"unit_ids":[]}),
                                    ("duplicate",{**good,"unit_ids":good["unit_ids"]*2}),
                                    ("unsorted",{**good,"unit_ids":["TASK-002","TASK-001"]}),
                                    ("foreign",{**good,"unit_ids":["TASK-009"]}),
                                    ("stale resolution",{**good,"resolution":k["boundary_history"][0]}),
                                    ("wrong projection digest",{**good,"projection_digest":"0"*64})):
                                refuse_scope(label,bad_scope)
                            self.admitted("scoped production_failure decision",
                                lambda: publish_advance("production_failure","IMPLEMENTATION",failure_scope=good))
                            def refused_fresh(did):
                                before_refusal=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError) as fresh:
                                    prepare(root,persisted,unit_request("TASK-002",did,second_scope))
                                # VP-001 names the code only for the independent fresh duplicate; a dependent just waits.
                                if independent_units:
                                    self.assertEqual(fresh.exception.code,"retry_predecessor_invalid")
                                self.assertEqual((root/state_ref).read_bytes(),before_refusal)
                            refused_fresh("unscoped-before-repair")
                            repaired=self.admitted("scoped repair of TASK-001",
                                lambda: finalize_unit("TASK-001","unit-first-repair",source))
                            self.assertEqual(repaired["slot_id"],first["slot_id"])
                            self.assertEqual(repaired["attempt"],2)
                            if independent_units:
                                refused_fresh("unscoped-after-repair")
                            else:
                                with self.assertRaises(CheckError):
                                    publish_advance(event,"TESTING")
                                refreshed=self.admitted("dependent replacement of TASK-002",
                                    lambda: finalize_unit("TASK-002","unit-second-repair",second_source))
                                self.assertEqual(refreshed["slot_id"],second["slot_id"])
                                self.assertEqual(refreshed["attempt"],2)
                                self.assertNotEqual(refreshed["unit_dependency_receipts"],second["unit_dependency_receipts"])
                            self.admitted("implementation exit after the scoped repair",
                                          lambda: publish_advance(event,"TESTING"))
                            # The audit needs a real terminal: host-cancel the idle workflow with its own user decision.
                            cancelled=_submit_request(root,workflow,sha256((root/state_ref).read_bytes()),
                                f"{workflow}:scoped-repair-host-cancel","cancel",
                                {"user_decision_ref":_user_decision(root,workflow,"scoped-repair")})
                            self.assertEqual(cancelled["status"],"committed",cancelled)
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertEqual(persisted["current_state"],"CANCELLED")
                            k=persisted["execution"]["project_knowledge"]
                            count=historical(root,persisted)["resolution_count"]
                            self.assertEqual(count,len(k["boundary_history"]))
                            # Replay re-verifies the retained scope: every variant below must be refused, none by today's files.
                            index=next(i for i,e in enumerate(persisted["history"])
                                       if e.get("to_state")=="IMPLEMENTATION" and (e.get("ordinary_decision") or {}).get("ref")
                                       and "failure_scope" in json.loads((root/e["ordinary_decision"]["ref"]).read_bytes()))
                            retained=json.loads((root/persisted["history"][index]["ordinary_decision"]["ref"]).read_bytes())
                            self.assertEqual(retained["failure_scope"]["unit_ids"],list(failure_scope))
                            def forged_decision(label,change):
                                value=copy.deepcopy(retained)
                                change(value)
                                return _repinned(persisted,[(persisted["history"][index]["ordinary_decision"],
                                                             save(folder+"forged-scope-"+label+".json",value))])
                            foreign=[unit for unit in ("TASK-001","TASK-002") if unit not in failure_scope]
                            for label,change in (
                                    ("dropped",lambda value:value.pop("failure_scope")),
                                    ("other-unit",lambda value:value["failure_scope"].__setitem__("unit_ids",foreign)),
                                    ("unknown-unit",lambda value:value["failure_scope"].__setitem__("unit_ids",["TASK-009"])),
                                    ("projection",lambda value:value["failure_scope"].__setitem__("projection_digest","0"*64)),
                                    ("resolution",lambda value:value["failure_scope"].__setitem__(
                                        "resolution",k["boundary_history"][0]))):
                                # Forging the decision also breaks its retained provenance, which replay compares first.
                                _replay_refused(self,"failure-scope-"+label,"ordinary transition entry differs",
                                                lambda: historical(root,forged_decision(label,change)))
                            # With the provenance re-pinned too, only the semantic comparison can refuse.
                            for label,change in (
                                    ("unknown-unit",lambda value:value["failure_scope"].__setitem__("unit_ids",["TASK-009"])),
                                    ("projection",lambda value:value["failure_scope"].__setitem__("projection_digest","0"*64))):
                                _replay_refused(self,"semantic-scope-"+label,
                                    "Failure scope differs from the failed test, its intent or the completed implementation aggregate",
                                    lambda: historical(root,_forged_provenance(root,persisted,index,save,
                                        folder+"semantic-scope-"+label,decision=change)))
                            # Late evidence: the scope decision published after the repair arm cannot justify that arm.
                            arm_pointer={"ref":folder+"unit-first-repair-boundary.json",
                                         "sha256":sha256((root/(folder+"unit-first-repair-boundary.json")).read_bytes())}
                            decision_pointer=persisted["history"][index]["ordinary_decision"]
                            groups=k["publications"]
                            decided=next(i for i,g in enumerate(groups) if any(
                                f["kind"]=="decision" and f["ref"]==decision_pointer for f in g["facts"]))
                            armed=next(i for i,g in enumerate(groups) if any(f["ref"]==arm_pointer for f in g["facts"]))
                            self.assertLess(decided,armed)
                            late=copy.deepcopy(persisted)
                            late_groups=late["execution"]["project_knowledge"]["publications"]
                            late_groups.insert(armed,late_groups.pop(decided))
                            for number,group in enumerate(late_groups,1):
                                group["publication_seq"]=number
                            _replay_refused(self,"late-scope-decision","slot attempt or retry lineage differs",
                                            lambda: historical(root,late))
                            decision_path=root/persisted["history"][index]["ordinary_decision"]["ref"]
                            decision_bytes=decision_path.read_bytes()
                            try:
                                decision_path.write_bytes(decision_bytes+b" ")
                                _replay_refused(self,"retained-failure-scope-tampered","SHA-256 mismatch",
                                                lambda: historical(root,persisted))
                            finally:
                                decision_path.write_bytes(decision_bytes)
                            # Changed files after the verdict never change a retained history.
                            ws.write(source,"changed after the verdict\n")
                            self.assertEqual(historical(root,persisted)["resolution_count"],count)
                            remove_git_dir(root/".git")
                            self.assertEqual(historical(root,persisted)["resolution_count"],count)
                            continue
                        prior_second_bytes=(root/second_source).read_bytes()
                        repaired=finalize_unit("TASK-001","unit-first-repair",source)
                        # A repair is the same work: same slot, charged attempt 2 (S3, S5).
                        self.assertEqual(repaired["attempt"],2)
                        self.assertEqual(repaired["intent_digest"],first["intent_digest"])
                        self.assertEqual(repaired["slot_id"],first["slot_id"])
                        with self.assertRaises(CheckError):
                            publish_advance(event,"TESTING")
                        refreshed=finalize_unit("TASK-002","unit-second-repair",second_source,
                                               mutate=post_repair=="mutate")
                        # A shared handover already failed once before its success: that charge carries over.
                        self.assertEqual(refreshed["attempt"],3 if shared_handover else 2)
                        self.assertEqual(refreshed["slot_id"],second["slot_id"])
                        self.assertNotEqual(refreshed["unit_dependency_receipts"],second["unit_dependency_receipts"])
                        k=persisted["execution"]["project_knowledge"]
                        final_receipt=json.loads((root/k["results"][-1]["evidence"]["ref"]).read_bytes())
                        completion=final_receipt["execution_unit_completion"]
                        if shared_handover:
                            transfer=final_receipt["unit_handover"]
                            self.assertEqual(transfer["before"],transfer["after"])
                            self.assertEqual(completion["revalidation"]["shared_predecessor_snapshot"],transfer["before"])
                            from knowledge_core import closed
                            from knowledge_result_lineage import committed_payload
                            from knowledge_execution_units import verify_completion
                            records=closed(root,workflow,k)
                            b,e=records[-1]
                            actual_payload,issues=committed_payload(root,workflow,b,e)
                            self.assertEqual(issues,[])
                            forged=copy.deepcopy(final_receipt)
                            forged["execution_unit_completion"]["revalidation"]["shared_predecessor_snapshot"]={}
                            with self.assertRaisesRegex(CheckError,"Dependency revalidation differs"):
                                verify_completion(root,b,forged,actual_payload,[],historical=True,
                                    state=persisted,plan=semantic,records=records[:-1])
                        if post_repair=="revalidate":
                            self.assertEqual(completion["actual_paths"],[])
                            self.assertEqual((root/second_source).read_bytes(),prior_second_bytes)
                            self.assertEqual(completion["revalidation"]["contract"],"knowledge-unit-dependency-revalidation/v1")
                        else:
                            self.assertEqual(completion["actual_paths"],[second_source])
                            self.assertNotIn("revalidation",completion)
                        publish_advance(event,"TESTING")
                        settle_tester("w04-post-success",success=True)

                        settle_review("w04-post-review")
                        self.assertEqual(persisted["status"],"completed")
                        count=9 if shared_handover else 8
                        self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        continue
                    test_did="w04-terminal-test"
                    test_dispatch=build_dispatch(workflow_id=workflow,dispatch_id=test_did,
                        current_state="TESTING",agent="tester",variant="tester.verify",
                        allowed_events=["tests_passed","testing_blocked"],
                        mutation_boundary={"ownership":"test_only","write_intent":"test_artifacts",
                                           "baseline_required":True})
                    test_dispatch["agent_config"]["repository_root"]=str(root)
                    test_request={"dispatch":save(folder+"w04-test-dispatch.json",test_dispatch),
                                  "allowed_paths":[verification]}
                    stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",
                               "--testing-source-state",persisted["testing"]["source_state"],
                               "--report",persisted["artifacts"]["implementation_report"])
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    q=prepare(root,persisted,test_request)
                    test_request["baseline"]=save(folder+"w04-test-baseline.json",q["baseline"])
                    test_request["preflight"]=save(folder+"w04-test-preflight.json",q["preflight"])
                    test_request["boundary"]=save(folder+"w04-test-boundary.json",
                        {**q["boundary"],"baseline":test_request["baseline"],"preflight":test_request["preflight"]})
                    publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"arm",test_request)
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    cancel_terminal()
                    self.assertEqual(historical(root,persisted)["resolution_count"],4 if shared_handover else 3)
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root,persisted)["resolution_count"],4 if shared_handover else 3)
                    continue
                dispatch = build_dispatch(workflow_id=workflow,
                                          allowed_events=[event, "compile_failed", "blocked"])
                dispatch["agent_config"]["repository_root"] = str(root)
                dispatch_ref = save(folder+"dispatch.json", dispatch)
                request = {"dispatch": dispatch_ref, "allowed_paths": [source]}
                original = save(state_ref, persisted)
                # Bound disabled core operations must not consult optional live
                # policy, registry or context resolver. Fail the actual readers
                # if invoked; all mandatory context and scope checks still run.
                with patch("check_knowledge_targets.resolve_knowledge_policy",
                           side_effect=AssertionError("unexpected live policy read")) as live_policy, \
                        patch("check_knowledge_targets.current_registry",
                              side_effect=AssertionError("unexpected disabled registry read")) as registry, \
                        patch("resolve_knowledge_context.select",
                              side_effect=AssertionError("unexpected optional resolver")) as selector:
                    prepared = prepare(root, persisted, request)
                    self.assertIsNone(prepared["preflight"]["policy_drift"])
                    live_policy.assert_not_called()
                    registry.assert_not_called()
                    selector.assert_not_called()
                self.assertEqual(prepared["boundary"]["attempt"], 1)
                request["baseline"] = save(folder+"dispatch-baseline.json", prepared["baseline"])
                # Exercise old bool telemetry with unchanged immutable pin:
                # new arm and claim compare all enforcement fields.
                legacy_preflight = {**prepared["preflight"], "policy_drift": True}
                request["preflight"] = save(folder+"preflight.json", legacy_preflight)
                boundary = {**prepared["boundary"], "baseline": request["baseline"], "preflight": request["preflight"]}
                request["boundary"] = save(folder+"boundary.json", boundary)
                if host_attempts:
                    armed_response = _submit_request(root, workflow, original["sha256"],
                        f"{workflow}:host-implementation-arm", "arm", request)
                    self.assertEqual(armed_response["status"], "committed")
                    armed = armed_response["result"]
                else:
                    armed = publish_update(root, state_ref, original["sha256"], "arm", request)
                claim = save(folder+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                             "boundary": request["boundary"], "dispatch_id": dispatch["dispatch_id"],
                             "intent_digest": req["intent"]["sha256"]})
                save(folder+"claim-request.json", {"boundary": request["boundary"], "claim": claim})
                if recovery and not veto:
                    first = host_start(request["boundary"], boundary, claim, source)
                    parent_marker = root / (folder + "core-parent-live.json")
                    worker_marker = root / (folder + "core-delegated-writer-live.json")
                    self.assertTrue(parent_marker.is_file())
                    worker = _host_request(root, "delegated-writer", {
                        "workflow_id": workflow, "attempt_id": first["attempt_id"],
                        "parent_id": first["dispatch_id"], "child_id": first["dispatch_id"] + ".worker",
                        "parent_tool_call_id": "recovery-worker", "allowed_paths": [source],
                        "status": "reserve"})["result"]
                    self.assertTrue(worker_marker.is_file())
                    first_file = first["workspace"] / source
                    first_file.parent.mkdir(parents=True, exist_ok=True)
                    first_file.write_bytes(b"unreconciled partial mutation\n")
                    reason = save(folder+"non-delivery-reason.json", {"observed": "fixture child stayed silent"})
                    stopped = _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                        f"{workflow}:host-non-delivery", "non-delivery",
                        {"attempt_id": first["attempt_id"], "reason_ref": reason})
                    self.assertEqual(stopped["status"], "committed")
                    self.assertEqual(stopped["result"]["outcome"], "not_delivered")
                    self.assertFalse(stopped["result"]["delivered"])
                    self.assertEqual(first_file.read_bytes(), b"unreconciled partial mutation\n")
                    self.assertFalse(parent_marker.exists())
                    self.assertFalse(worker_marker.exists())
                    self.assertTrue(Path(worker["workspace"]).exists())
                    persisted = json.loads((root/state_ref).read_bytes())
                    self.assertEqual([e["dispatch_id"] for e in
                        persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                    retry = copy.deepcopy(dispatch)
                    retry["dispatch_id"] = "impl-retry"
                    retry_ref = save(folder+"retry-dispatch.json", retry)
                    retry_request = {"dispatch": retry_ref, "allowed_paths": [source]}
                    retry_proposal = prepare(root, persisted, retry_request)
                    self.assertEqual(retry_proposal["boundary"]["attempt"], 2)
                    for key in ("baseline", "preflight"):
                        retry_request[key] = save(folder+"retry-"+key+".json", retry_proposal[key])
                    retry_boundary = {**retry_proposal["boundary"], "baseline": retry_request["baseline"],
                                      "preflight": retry_request["preflight"]}
                    retry_request["boundary"] = save(folder+"retry-boundary.json", retry_boundary)
                    retry_arm = _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                        f"{workflow}:host-retry-arm", "arm", retry_request)
                    self.assertEqual(retry_arm["status"], "committed")
                    retry_claim = save(folder+"retry-claim.json", {
                        "contract": CLAIM, "workflow_id": workflow, "boundary": retry_request["boundary"],
                        "dispatch_id": retry["dispatch_id"], "intent_digest": req["intent"]["sha256"]})
                    second = host_start(retry_request["boundary"], retry_boundary, retry_claim, source)
                    self.assertTrue(parent_marker.is_file())
                    terminal = _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": second["attempt_id"],
                        "event": {**second["event"], "status": "aborted",
                                  "child_id": second["dispatch_id"],
                                  "session_file": str(second["session"].resolve())}})["result"]
                    self.assertIsNotNone(terminal["snapshot"])
                    self.assertFalse(parent_marker.exists())
                    snapshot = terminal["snapshot"]
                    rejected = _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                        f"{workflow}:host-terminal-reject", "reconcile-snapshot",
                        {"attempt_id": second["attempt_id"], "oid": snapshot["oid"],
                         "expected_old_oid": snapshot["base_oid"], "decision": "reject"})
                    self.assertEqual(rejected["status"], "committed")
                    self.assertEqual(rejected["result"]["disposition"], "rejected")
                    persisted = json.loads((root/state_ref).read_bytes())
                    self.assertEqual([e["dispatch_id"] for e in
                        persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                    self.assertEqual(first_file.read_bytes(), b"unreconciled partial mutation\n")
                    self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                    self.assertIsNone(persisted["execution"]["project_knowledge"].get("dispatch_claim"))
                    resolution = persisted["execution"]["project_knowledge"]["boundary_history"][-1]
                    cancel_terminal(resolution)
                    self.assertEqual(persisted["status"], "cancelled")
                    self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                    continue
                if recovery:
                    served = _host_request(root, "submit", {
                        "workflow_id": workflow, "expected_revision": sha256((root/state_ref).read_bytes()),
                        "operation_id": f"{workflow}:host-veto-claim", "action": "claim",
                        "payload": {"boundary": request["boundary"], "claim": claim}})
                    attempt_id = served["result"]["result"]["attempt_id"]
                    _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": attempt_id,
                        "event": {"tool_call_id": "call", "index": 0, "role": "implementer",
                                  "status": "vetoed", "reason": "verified pre-start veto"}},
                        reservation=served["reservation"])
                    # The callback that records the veto closes the attempt itself.
                    persisted = json.loads((root/state_ref).read_bytes())
                    k = persisted["execution"]["project_knowledge"]
                    self.assertIsNone(k.get("outstanding_boundary"))
                    self.assertNotIn("dispatch_claim", k)
                    resolution = k["boundary_history"][-1]
                    vetoed = json.loads((root/resolution["ref"]).read_bytes())
                    self.assertEqual(
                        (vetoed["outcome"], vetoed["boundary"], vetoed["claim"], vetoed["return"]),
                        ("not_started", request["boundary"], claim, None))
                    attempt = json.loads((root/k["attempts"][attempt_id]["ref"]).read_bytes())
                    self.assertEqual((attempt["status"], attempt["disposition"]["disposition"]),
                                     ("rejected", "not_started"))
                    # Only the real PRE baseline result is recorded; the vetoed
                    # implementer dispatch itself must leave no result.
                    self.assertEqual([e["dispatch_id"] for e in k["results"]], [pre_did])
                    retry = copy.deepcopy(dispatch)
                    retry["dispatch_id"] = "impl-retry"
                    retry_ref = save(folder+"retry-dispatch.json", retry)
                    # A genuine veto costs zero and keeps the ordinal.
                    self.assertEqual(prepare(root, persisted, {"dispatch": retry_ref,
                                                               "allowed_paths": [source]})["boundary"]["attempt"], 1)
                    cancel_terminal(resolution)
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root, persisted)["resolution_count"], 2)
                    continue
                claimed = publish_update(root,state_ref,armed["state_sha256"],"claim",
                                         {"boundary": request["boundary"], "claim": claim})
                self.assertEqual(claimed["outcome"], "claimed")
                self.assertFalse(claimed["transition_authorized"])
                native_session(request["boundary"], boundary, claim, "write", source)
                ws.write(source, "approved fixture mutation\n")
                payload = build_result(root, workflow_id=workflow, changed_paths=[source],
                                       proposed_event=event)
                payload["result"]["impact_handoff"]["changed_files"] = [source]
                ret = save(folder+"return.json", payload)
                ordinary = save(folder+"ordinary.json", build_evidence(
                    baseline_ref=request["baseline"]["ref"], actual_changed_paths=[source],
                    gate_paths_read=[GATE]))
                code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                                boundary_evidence=ordinary["ref"]), root)
                self.assertEqual(code, 0, report)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                from knowledge_core import pointer
                before_bytes = (root/state_ref).read_bytes()
                expected = sha256(before_bytes)
                request = {"boundary": request["boundary"], "return": ret, "ordinary_evidence": ordinary}
                if name == "wf_feature_development":
                    # W03a: invalid candidates and pre-CAS failures must not
                    # expose an ordinary index or close the armed boundary.
                    malformed = save(folder+"malformed-return.json", {})
                    with self.assertRaises(CheckError):
                        publish_update(root,state_ref,expected,"finalize-return",{**request,"return":malformed})
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # RT-09: each content-addressed evidence store can fail
                    # before or after its immutable write. State is the only
                    # logical commit point; orphan evidence is never accepted.
                    import knowledge_provenance as closure_provenance
                    original_store=closure_provenance.store
                    kinds=[]
                    def record_store(r,w,k,v,**kwargs):
                        kinds.append(k)
                        return original_store(r,w,k,v,**kwargs)
                    with patch.object(closure_provenance,"store",side_effect=record_store), \
                            patch("knowledge_activation.replace_locked",side_effect=OSError("closure probe")):
                        with self.assertRaisesRegex(OSError,"closure probe"):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    self.assertTrue(kinds)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    for kind in dict.fromkeys(kinds):
                        for after_write in (False,True):
                            with self.subTest(evidence_kind=kind,after_write=after_write):
                                hits=[]
                                def fail_store(r,w,k,v,**kwargs):
                                    if k!=kind:
                                        return original_store(r,w,k,v,**kwargs)
                                    hits.append(k)
                                    if after_write:
                                        original_store(r,w,k,v,**kwargs)
                                    raise OSError("closure evidence store fault")
                                with patch.object(closure_provenance,"store",side_effect=fail_store):
                                    with self.assertRaisesRegex(OSError,"closure evidence store fault"):
                                        publish_update(root,state_ref,expected,"finalize-return",request)
                                self.assertEqual(hits,[kind])
                                self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # Exercise the real caller CLI without minting evidence or
                    # invoking the publisher from the request-only preflight.
                    build_source=save(folder+"closure-build-finalization.json",{"fields":request})
                    names_before=set((root/folder).iterdir())
                    def closure_cli(phase,source_ref):
                        proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                            "--root",str(root),"--state",state_ref,"--phase",phase,
                            "--preflight-operation","finalize-return","--expected-state-sha256",expected,
                            "--core-request",source_ref["ref"]],capture_output=True,text=True,encoding="utf-8")
                        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                        return json.loads(proc.stdout)
                    built=closure_cli("core-request-build",build_source)
                    self.assertEqual(built["request"],request)
                    self.assertEqual(set((root/folder).iterdir()),names_before)
                    preflight_ref=save(folder+"closure-preflight-finalization.json",built["request"])
                    names_before=set((root/folder).iterdir())
                    preview=closure_cli("core-request-preflight",preflight_ref)
                    self.assertEqual(preview["validation_scope"],"request_and_pinned_bytes_only")
                    self.assertFalse(preview["transition_authorized"])
                    self.assertEqual(set((root/folder).iterdir()),names_before)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    with patch("knowledge_activation.replace_locked",side_effect=OSError("pre-CAS fixture fault")):
                        with self.assertRaises(OSError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    alias = save(folder+"return-alias.json",payload)
                    from knowledge_activation import _temporary as stage_temp
                    original_return=(root/ret["ref"]).read_bytes()
                    def tamper_after_stage(parent,raw):
                        temp=stage_temp(parent,raw)
                        (root/ret["ref"]).write_bytes(b"{}")
                        return temp
                    try:
                        with patch("knowledge_activation._temporary",side_effect=tamper_after_stage):
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,expected,"finalize-return",request)
                    finally:
                        (root/ret["ref"]).write_bytes(original_return)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    with _state_cas(root,state_ref) as cas, \
                            patch("knowledge_activation._sync_dir",side_effect=OSError("post-CAS fixture fault")):
                        with self.assertRaises(OSError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    self.assertEqual(len(cas),1)
                    committed_bytes=(root/state_ref).read_bytes()
                    current=sha256(committed_bytes)
                    self.assertNotEqual(current,expected)
                    # Lost acknowledgment: the committed state is the only source of the outcome.
                    lost=json.loads(committed_bytes)
                    knowledge=lost["execution"]["project_knowledge"]
                    self.assertEqual(len(knowledge["boundary_history"]),
                                     len(persisted["execution"]["project_knowledge"]["boundary_history"])+1)
                    resolution_ref=knowledge["boundary_history"][-1]
                    recorded=json.loads((root/resolution_ref["ref"]).read_bytes())
                    self.assertEqual([row["evidence"] for row in knowledge["results"]
                                      if row["dispatch_id"]==dispatch["dispatch_id"]],[recorded["receipt"]])
                    self.assertEqual([row["acceptance_ref"] for row in lost["metadata"]["raw_context"]["agent_outputs"]
                                      if row.get("dispatch_id")==dispatch["dispatch_id"]],[recorded["acceptance"]["ref"]])
                    self.assertEqual(lost["execution"]["review_cycle"],persisted["execution"]["review_cycle"])
                    with patch("knowledge_activation.replace_locked",side_effect=AssertionError("replay must not publish")):
                        for repeated in (request,{**request,"return":alias}):
                            with self.assertRaisesRegex(CheckError,"exact outstanding boundary"):
                                publish_update(root,state_ref,current,"finalize-return",repeated)
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    committed={"resolution":resolution_ref,"receipt":recorded["receipt"],
                               "acceptance":recorded["acceptance"],
                               "ordinary_success":recorded["outcome"]=="accepted"}
                else:
                    committed = publish_update(root,state_ref,expected,"finalize-return",request)
                    self.assertFalse(committed["transition_authorized"])
                acceptance = committed["acceptance"]
                request.update(receipt=committed["receipt"],resolution=committed["resolution"])
                resolution = pointer(root,workflow,request["resolution"])
                proposal = {"receipt":pointer(root,workflow,request["receipt"])}
                after = json.loads((root/state_ref).read_bytes())
                self.assertEqual(len([e for e in after["metadata"]["raw_context"]["agent_outputs"]
                                      if e.get("dispatch_id")==dispatch["dispatch_id"]]),1)
                self.assertEqual(len(after["execution"]["project_knowledge"]["boundary_history"]),
                                 len(persisted["execution"]["project_knowledge"]["boundary_history"])+1)
                self.assertTrue(committed["ordinary_success"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                self.assertNotIn("dispatch_claim", persisted["execution"]["project_knowledge"])
                self.assertEqual(persisted["current_state"], "IMPLEMENTATION")

                # v6 requires a complete ordinary chain to a real terminal, so
                # the accepted disabled-policy commit advances to TESTING, where
                # the host cancels over a never-claimed tester arm.
                publish_advance(event, "TESTING")
                test_did = "testing-cancel-1-1"
                test_dispatch = build_dispatch(workflow_id=workflow, dispatch_id=test_did,
                    current_state="TESTING", agent="tester", variant="tester.verify",
                    allowed_events=["tests_passed", "testing_blocked"],
                    mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                                       "baseline_required": True})
                test_dispatch["agent_config"]["repository_root"] = str(root)
                test_dispatch_ref = save(folder+"cancel-dispatch.json", test_dispatch)
                stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001",
                    "--testing-source-state", persisted["testing"]["source_state"],
                    "--report", persisted["artifacts"]["implementation_report"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                test_request = {"dispatch": test_dispatch_ref, "allowed_paths": [verification]}
                test_proposal = prepare(root, persisted, test_request)
                test_request["baseline"] = save(folder+"cancel-baseline.json", test_proposal["baseline"])
                test_request["preflight"] = save(folder+"cancel-preflight.json", test_proposal["preflight"])
                test_boundary = dict(test_proposal["boundary"],
                    baseline=test_request["baseline"], preflight=test_request["preflight"])
                test_request["boundary"] = save(folder+"cancel-boundary.json", test_boundary)
                publish_update(root, state_ref, save(state_ref, persisted)["sha256"], "arm", test_request)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                cancel_terminal()
                # PRE baseline and the accepted disabled commit are the only
                # recorded resolutions.
                self.assertEqual(historical(root, persisted)["resolution_count"], 2)
                if name in ("wf_feature_development","wf_bug_resolving","wf_quick_update"):
                    altered=copy.deepcopy(persisted)
                    false_report=copy.deepcopy(report)
                    false_report["transition"]["proposed_event"]="blocked"
                    false_acceptance=save(folder+"false-acceptance.json",false_report)
                    false_receipt=copy.deepcopy(proposal["receipt"])
                    false_receipt["ordinary_acceptance"]=false_acceptance
                    false_receipt_ref=save(folder+"false-receipt.json",false_receipt)
                    false_resolution={**resolution,"acceptance":false_acceptance,"receipt":false_receipt_ref}
                    false_resolution_ref=save(folder+"false-resolution.json",false_resolution)
                    # The falsified row is the accepted disabled commit itself:
                    # boundary slot 1 (after the PRE baseline resolution) and
                    # its matching result index and ordinary index entry.
                    altered["execution"]["project_knowledge"]["boundary_history"][1]=false_resolution_ref
                    accepted_index=next(i for i,entry in enumerate(
                        altered["execution"]["project_knowledge"]["results"])
                        if entry["dispatch_id"]==dispatch["dispatch_id"])
                    altered["execution"]["project_knowledge"]["results"][accepted_index]["evidence"]=false_receipt_ref
                    output_index=next(i for i,entry in enumerate(
                        altered["metadata"]["raw_context"]["agent_outputs"])
                        if entry["dispatch_id"]==dispatch["dispatch_id"])
                    altered["metadata"]["raw_context"]["agent_outputs"][output_index]["acceptance_ref"]=false_acceptance["ref"]
                    with self.assertRaisesRegex(CheckError,"ordinary acceptance differs"):
                        historical(root,altered)
                # Remove only this disposable fixture's Git metadata. Historical
                # verification must use retained hashes, not current Git replay.
                remove_git_dir(root / ".git")
                self.assertEqual(historical(root, persisted)["intent_count"], 1)
                if name == "wf_feature_development":
                    diagnostic = folder+"unlinked-diagnostic.json"
                    save(diagnostic, {"reason": "retained until certification"})
                    residue = folder+".venv/cache.txt"
                    ws.write(residue, "unreferenced disposable residue")
                    protected = {ref: (root / ref).read_bytes() for ref in (
                        diagnostic, claim["ref"], request["receipt"]["ref"], request["resolution"]["ref"],
                        ordinary["ref"], acceptance["ref"], ret["ref"])}
                    prune = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply", "--json"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(prune.returncode, 0, prune.stderr+prune.stdout)
                    self.assertEqual(json.loads(prune.stdout)["retention_mode"], "v6_candidate_conservative")
                    self.assertFalse((root / residue).exists())
                    for ref, raw in protected.items():
                        self.assertEqual((root / ref).read_bytes(), raw)
                    self.assertEqual(historical(root, persisted)["resolution_count"], 2)
                    (root / claim["ref"]).write_bytes(b"{}")
                    with self.assertRaises(CheckError):
                        historical(root, persisted)
                    ws.write(residue, "must survive refusal")
                    refused = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(refused.returncode, 2, refused.stderr)
                    self.assertTrue((root / residue).exists())

    # --- S4: freshness only over the approved scope (verification-plan A1, A2) ---

    @staticmethod
    def _s4_git(root, *args):
        return subprocess.run(["git", "-c", "user.name=s4", "-c", "user.email=s4@example.invalid",
                               "-c", "commit.gpgsign=false", *args], cwd=root, check=True,
                              capture_output=True).stdout

    def _s4_units(self, probe, **kwargs):
        """Two independent units on host attempts; `probe` continues from IMPLEMENTATION."""
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True,
                                      unit_probe=probe, **kwargs)

    def _s4_claim(self, p, request):
        boundary = json.loads((p.root / request["boundary"]["ref"]).read_bytes())
        claim = p.save(p.folder + "s4-probe-claim.json", {"contract": CLAIM, "workflow_id": p.workflow,
            "boundary": request["boundary"], "dispatch_id": boundary["dispatch_id"], "intent_digest": p.intent})
        return publish_update(p.root, p.state_ref, sha256((p.root / p.state_ref).read_bytes()), "claim",
                              {"boundary": request["boundary"], "claim": claim})

    def _s4_must_refuse(self, p, label, change, restore, call, admitted):
        """`call` must refuse while `change` holds; a wrong admission is recorded and rolled back."""
        state_path = p.root / p.state_ref
        before = state_path.read_bytes()
        change()
        try:
            try:
                result = call()
                refused = isinstance(result, dict) and bool(result.get("findings"))
            except (CheckError, _knowledge_operations.OperationError):
                refused = True
            if refused:
                self.assertEqual(state_path.read_bytes(), before, f"{label}: a refusal must not change state")
            else:
                admitted.append(label)
        finally:
            restore()
            state_path.write_bytes(before)

    def _s4_receipt_paths(self, p, boundary):
        from knowledge_core import pointer
        k = p.reload()["execution"]["project_knowledge"]
        attempt = pointer(p.root, p.workflow, k["attempts"][boundary["attempt_id"]])
        return pointer(p.root, p.workflow, attempt["receipt"])["paths"]

    def _s4_full_chain_beside(self, noise, path):
        """A1a-c: bind, host claim, integration, TESTING, review and completion beside `noise` on `path`."""
        seen = {}
        def observe(root):
            target = root / path
            return (self._s4_git(root, "ls-files", "--stage", "--", path),
                    self._s4_git(root, "ls-tree", "HEAD", "--", path),
                    target.read_bytes() if target.is_file() else None)
        def prepare_repo(ws, plan):
            noise(ws)
            seen["before"] = observe(ws.root)
            self.admitted("scope check beside outside noise", lambda: make_scope_check(
                ws.root, WORKFLOW_ID, plan, "a" * 64, ["src/refund/new.py"], {"implementation_plan": plan}, [plan]))
        def probe(p):
            def chain():
                p.finalize_unit("TASK-001", "s4-one-repair", p.source)
                p.finalize_unit("TASK-002", "s4-two-repair", p.second_source)
                p.publish_advance(p.event, "TESTING")
                p.settle_tester("s4-test", success=True)
                p.settle_review("s4-review")
            self.admitted("full chain beside outside noise", chain)
            self.assertEqual(p.reload()["status"], "completed")
            self.assertEqual(observe(p.root), seen["before"], "outside index, tree and bytes must be untouched")
        self._s4_units(probe, prepare_repo=prepare_repo)

    def test_s4_a1a_full_chain_beside_a_staged_outside_file(self):
        def noise(ws):
            path = "docs/s4-staged.txt"
            ws.write(path, "committed\n")
            ws.commit("outside file")
            ws.write(path, "staged\n")
            self._s4_git(ws.root, "add", "--", path)
            ws.write(path, "worktree\n")
        self._s4_full_chain_beside(noise, "docs/s4-staged.txt")

    def _s4_submodule(self, ws):
        dependency = ws.outside / "dep"
        dependency.mkdir()
        self._s4_git(dependency, "init", "-q")
        self._s4_git(dependency, "commit", "--allow-empty", "-qm", "dep")
        self._s4_git(ws.root, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
                     str(dependency), "vendor/dep")
        ws.commit("submodule")

    def test_s4_a1b_full_chain_beside_a_committed_clean_submodule(self):
        self._s4_full_chain_beside(self._s4_submodule, "vendor/dep")

    def test_s4_a1c_full_chain_beside_an_index_only_gitlink(self):
        def noise(ws):
            head = self._s4_git(ws.root, "rev-parse", "HEAD").decode().strip()
            self._s4_git(ws.root, "update-index", "--add", "--cacheinfo", f"160000,{head},vendor/other")
        self._s4_full_chain_beside(noise, "vendor/other")

    def test_s4_a1_cli_baseline_before_scope_binds_the_staged_plan(self):
        def prepare_repo(ws, plan):
            ws.write(plan, (ws.root / plan).read_text(encoding="utf-8") + "staged before CLI baseline\n")
            self._s4_git(ws.root, "add", "-f", "--", plan)
            ref = ws.capture_v2("s4-before-scope")
            return json.loads((ws.root / ref).read_bytes())
        def probe(p):
            self.admitted("prepare and claim after bind with CLI baseline before P",
                          lambda: p.finalize_unit("TASK-001", "s4-one-repair", p.source))
        self._s4_units(probe, prepare_repo=prepare_repo)

    def test_s4_a1_staged_plan_control_keeps_its_pinned_identity_at_claim(self):
        plan_ref = ".agents/plans/b07/implementation.md"
        def prepare_repo(ws, plan):
            ws.write(plan, (ws.root / plan).read_text(encoding="utf-8") + "staged before planning\n")
            self._s4_git(ws.root, "add", "-f", "--", plan)
        def probe(p):
            target = p.root / plan_ref
            raw = target.read_bytes()
            mode = stat.S_IMODE(target.stat().st_mode)
            admitted = []
            def interfere(point, value):
                if point != "armed":
                    return
                self._s4_must_refuse(p, "plan bytes changed", lambda: target.write_bytes(raw + b"x\n"),
                                     lambda: target.write_bytes(raw), lambda: self._s4_claim(p, value), admitted)
                self._s4_must_refuse(p, "plan mode changed", lambda: os.chmod(target, stat.S_IREAD),
                                     lambda: os.chmod(target, mode),
                                     lambda: self._s4_claim(p, value), admitted)
                self._s4_git(p.root, "commit", "--allow-empty", "-qm", "commit the pinned plan", "--", plan_ref)
            self.admitted("claim after committing the pinned plan bytes and mode",
                          lambda: p.finalize_unit("TASK-001", "s4-one-repair", p.source, interfere=interfere))
            self.assertEqual(admitted, [])
        self._s4_units(probe, prepare_repo=prepare_repo)

    def test_s4_a1d_outside_drift_before_claim_keeps_the_dispatch_current(self):
        for label, at, commit, success in (
                ("edit between prepare and arm", "prepared", None, True),
                ("outside commit between prepare and arm", "prepared", "outside", True),
                ("edit between arm and claim, failed with empty delta", "armed", None, False),
                ("outside commit between arm and claim", "armed", "outside", True),
                ("empty HEAD move between arm and claim", "armed", "empty", True)):
            with self.subTest(label):
                def prepare_repo(ws, plan):
                    with (ws.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                        handle.write("/s4-ignored.txt\n")
                    ws.write("docs/s4-dirty.txt", "dirty before the workflow\n")
                def probe(p, at=at, commit=commit, success=success):
                    def interfere(point, value):
                        if point != at:
                            return
                        if commit == "empty":
                            self._s4_git(p.root, "commit", "--allow-empty", "-qm", "empty")
                            return
                        (p.root / "docs/s4-dirty.txt").write_text("changed by others\n", encoding="utf-8")
                        (p.root / "s4-ignored.txt").write_text("ignored noise\n", encoding="utf-8")
                        if commit:
                            self._s4_git(p.root, "add", "--", "docs/s4-dirty.txt")
                            self._s4_git(p.root, "commit", "-qm", "outside", "--", "docs/s4-dirty.txt")
                    boundary = self.admitted("claim and resolve despite drift outside scope",
                        lambda: p.finalize_unit("TASK-001", "s4-one-repair", p.source, success=success,
                                                mutate=success, interfere=interfere))
                    self.assertEqual(self._s4_receipt_paths(p, boundary), [p.source] if success else [])
                self._s4_units(probe, prepare_repo=prepare_repo)

    def test_s4_a1d_pre_tester_preseal_ignores_outside_drift(self):
        first = "tests/test_refund.py"
        def prepare_repo(ws, plan):
            ws.write("docs/s4-dirty.txt", "dirty before the original baseline\n")
        def probe(p):
            def interfere(point, value):
                p.ws.write("docs/s4-dirty.txt", "changed by others\n")
            self.admitted("PRE claim, preseal and resolve despite drift outside scope",
                          lambda: p.settle_pre(1, success=True, scope=[first], unit_id="U1", interfere=interfere))
            self.assertEqual(self._s4_receipt_paths(p, p.boundaries[-1]), [first])
        self._pre_probe_run([self._unit("U1", [first])], probe, host_attempts=True, prepare_repo=prepare_repo)

    def test_s4_a1d_in_scope_drift_before_claim_is_still_refused(self):
        def probe(p):
            target = p.root / "tests/test_refund.py"
            raw = target.read_bytes()
            mode = stat.S_IMODE(target.stat().st_mode)
            admitted, reached = [], []
            def commit():
                target.write_bytes(raw + b"committed\n")
                self._s4_git(p.root, "add", "--", "tests/test_refund.py")
                self._s4_git(p.root, "commit", "-qm", "in scope", "--", "tests/test_refund.py")
            def uncommit():
                self._s4_git(p.root, "reset", "-q", "HEAD~1")
                target.write_bytes(raw)
            def interfere(point, value):
                if point != "armed":
                    return
                reached.append(True)
                for label, change, restore in (
                        ("clean commit in scope", commit, uncommit),
                        ("mode in scope", lambda: os.chmod(target, stat.S_IREAD),
                         lambda: os.chmod(target, mode)),
                        ("lost file in scope", target.unlink,
                         lambda: (target.write_bytes(raw), os.chmod(target, mode)))):
                    self._s4_must_refuse(p, label, change, restore, lambda: self._s4_claim(p, value), admitted)
            p.finalize_unit("TASK-001", "s4-one-repair", p.source, interfere=interfere)
            self.assertEqual((reached, admitted), ([True], []))
        self._s4_units(probe)

    def test_s4_a1d_writer_violations_and_head_move_are_refused_before_integration(self):
        tracked = "docs/s4-tracked.txt"
        def commit_tracked(ws, plan):
            ws.write(tracked, "tracked outside\n")
            ws.commit("tracked outside file")
        def submodule(ws, plan):
            self._s4_submodule(ws)
            self.admitted("scope check beside a committed submodule", lambda: make_scope_check(
                ws.root, WORKFLOW_ID, plan, "a" * 64, ["src/refund/new.py"], {"implementation_plan": plan}, [plan]))
        def move_gitlink(p, workspace):
            inner = workspace / "vendor/dep"
            inner.mkdir(parents=True, exist_ok=True)
            self._s4_git(inner, "init", "-q")
            self._s4_git(inner, "commit", "--allow-empty", "-qm", "moved")
        for label, setup, violate in (
                ("add outside", commit_tracked,
                 lambda p, w: (w / "docs/s4-foreign.txt").write_text("x\n", encoding="utf-8")),
                ("modify outside", commit_tracked,
                 lambda p, w: (w / tracked).write_text("changed\n", encoding="utf-8")),
                ("delete outside", commit_tracked, lambda p, w: (w / tracked).unlink()),
                ("rename across the boundary", commit_tracked,
                 lambda p, w: os.replace(w / tracked, w / p.source)),
                ("gitlink move", submodule, move_gitlink),
                ("target HEAD moved after provisioning", commit_tracked,
                 lambda p, w: self._s4_git(p.root, "commit", "--allow-empty", "-qm", "moved HEAD"))):
            with self.subTest(label):
                def probe(p, violate=violate):
                    reached = []
                    def interfere(point, value):
                        if point == "writing":
                            violate(p, value)
                            reached.append(True)
                    try:
                        p.finalize_unit("TASK-001", "s4-one-repair", p.source, interfere=interfere)
                    except (CheckError, _knowledge_operations.OperationError, AssertionError) as refusal:
                        self.assertTrue(reached, f"refused before the writer ran: {refusal}")
                    else:
                        self.fail("the writer's violation was integrated")
                    self.assertFalse((p.root / p.source).exists(), "nothing may reach the target checkout")
                self._s4_units(probe, prepare_repo=setup)

    def _s4_ignored_input_noise(self, root):
        first, added = root / "local-inputs/a.dat", root / "local-inputs/b.dat"
        raw = first.read_bytes()
        return (("ignored bytes", lambda: first.write_bytes(b"changed\n"), lambda: first.write_bytes(raw)),
                ("ignored match added", lambda: added.write_bytes(b"new\n"), added.unlink),
                ("ignored match removed", first.unlink, lambda: first.write_bytes(raw)))

    def _s4_declared_inputs_run(self, enabled, on):
        """One lifecycle whose PRE unit declares an ignored glob and the implementation source.

        `on(point, p, request)` runs at "implementation_armed", "review_prepare", "review_armed" and "completing".
        """
        verification = "tests/test_refund.py"
        unit = self._unit("U1", [verification], inputs=["local-inputs/*.dat", "src/refund/new.py"])
        def ignored_input(root):
            with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                handle.write("\n/local-inputs/\n")
            (root / "local-inputs").mkdir()
            (root / "local-inputs/a.dat").write_bytes(b"declared\n")
        if not enabled:
            def pre(p):
                p.settle_pre(1, success=True, scope=[verification], unit_id="U1")
                p.publish_advance("baseline_ready", "IMPLEMENTATION")
            def probe(p):
                def armed(point):
                    return lambda kind, value: on(point, p, value) if kind == "armed" else None
                p.finalize_unit("TASK-001", "s4-one-repair", p.source, interfere=armed("implementation_armed"))
                p.finalize_unit("TASK-002", "s4-two-repair", p.second_source)
                p.publish_advance(p.event, "TESTING")
                self.admitted("TESTING after a legal change to a declared input",
                              lambda: p.settle_tester("s4-test", success=True))
                envelope = build_dispatch(workflow_id=p.workflow, dispatch_id="s4-t5-review",
                    current_state="CODE_REVIEW", agent="code_reviewer", variant="reviewer.review",
                    allowed_events=["review_accepted", "findings_found", "blocked"],
                    mutation_boundary={"ownership": "review_reports", "write_intent": "none",
                                       "baseline_required": False})
                envelope["agent_config"]["repository_root"] = str(p.root)
                on("review_prepare", p, {"dispatch": p.save(p.folder + "s4-t5-dispatch.json", envelope)})
                p.settle_review("s4-review", advance=False, interfere=armed("review_armed"))
                on("completing", p, None)
                p.publish_advance("review_accepted", "COMPLETED",
                                  completion=p.save(p.folder + "s4-completion.json", complete(p.root, p.reload())))
            self.exercise_disabled_intent(named_pre=True, unit_specs=[unit], pre_probe=pre, multi_unit=True,
                                          independent_units=True, host_attempts=True, unit_probe=probe,
                                          prepare_repo=lambda ws, plan: ignored_input(ws.root))
            return
        folder = f".agents/orchestration/runtime/{WORKFLOW_ID}-evidence/"
        state_ref = f".agents/orchestration/runtime/{WORKFLOW_ID}.json"
        def host(root):
            def save(ref, value):
                raw = canonical_bytes(value)
                (root / ref).write_bytes(raw)
                return {"ref": ref, "sha256": sha256(raw)}
            return SimpleNamespace(root=root, workflow=WORKFLOW_ID, folder=folder, state_ref=state_ref, save=save,
                                   reload=lambda: json.loads((root / state_ref).read_bytes()))
        def capture(point, stage, root, extra=None):
            if point == "pre_open" and stage == "PRE_IMPLEMENT_TESTING":
                ignored_input(root)
                path = root / folder / "pre-plan.json"
                plan = json.loads(path.read_bytes())
                plan["obligations"][0]["pre_obligation_id"] = unit["vector_ids"][0]
                plan["pre_units"] = [unit]
                path.write_bytes(canonical_bytes(plan))
            elif point == "armed" and stage in ("IMPLEMENTATION", "CODE_REVIEW"):
                p, request = host(root), {"boundary": extra["boundary"]}
                p.intent = json.loads((root / extra["boundary"]["ref"]).read_bytes())["intent_digest"]
                on("implementation_armed" if stage == "IMPLEMENTATION" else "review_armed", p, request)
        self.admitted("enabled lifecycle with declared PRE inputs", lambda: self.run_stages(
            lifecycle=True, active_v6=True, capture="greenfield", open_capture=capture,
            freshness_hook=lambda point, root, request: on(point, host(root), request)))

    def test_s4_a1g_ignored_declared_input_is_compared_at_every_claim_and_completion(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                admitted, reached = [], []
                def on(point, p, request):
                    if point == "review_prepare":
                        return
                    reached.append(point)
                    call = ((lambda: complete(p.root, p.reload())) if point == "completing"
                            else (lambda: self._s4_claim(p, request)))
                    for name, change, restore in self._s4_ignored_input_noise(p.root):
                        self._s4_must_refuse(p, f"{point}: {name}", change, restore, call, admitted)
                self._s4_declared_inputs_run(enabled, on)
                self.assertEqual((reached, admitted),
                                 (["implementation_armed", "review_armed", "completing"], []))

    def test_s4_a1_t5_review_prepare_requires_the_tested_snapshot(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                reached = []
                def on(point, p, request):
                    if point != "review_prepare":
                        return
                    reached.append(point)
                    state_path = p.root / p.state_ref
                    def review_prepare():
                        before = state_path.read_bytes()
                        try:
                            return prepare(p.root, p.reload(), request, review=True)
                        finally:
                            self.assertEqual(state_path.read_bytes(), before, "review prepare wrote state")
                    source = p.root / "src/refund/new.py"
                    raw = source.read_bytes()
                    admitted = []
                    for name, change, restore in (
                            ("source edited, same changed set", lambda: source.write_bytes(raw + b"late\n"),
                             lambda: source.write_bytes(raw)), *self._s4_ignored_input_noise(p.root)):
                        self._s4_must_refuse(p, name, change, restore, review_prepare, admitted)
                    with self.subTest("changed snapshot"):
                        self.assertEqual(admitted, [], "review prepare admitted a snapshot TESTING never accepted")
                    # Contained so a refused control cannot abort the driver and add cascade failures.
                    with self.subTest("restored snapshot"):
                        self.admitted("review prepare on the restored snapshot", review_prepare)
                    outside = p.root / "docs/s4-outside.txt"
                    outside.parent.mkdir(exist_ok=True)
                    outside.write_text("outside\n", encoding="utf-8")
                    with self.subTest("outside edit"):
                        try:
                            self.admitted("review prepare beside an outside edit", review_prepare)
                        finally:
                            outside.unlink()
                self._s4_declared_inputs_run(enabled, on)
                self.assertEqual(reached, ["review_prepare"])

    def test_s4_a1g_not_enabled_preflight_carries_a_snapshot_digest(self):
        from test_runtime_state_publication import armed_operations_fixture, claim_payload_for_state
        root, workflow, state_ref = armed_operations_fixture(self, "armed_implementation")
        payload, boundary = claim_payload_for_state(root, workflow, state_ref)
        target = root / "src/refund/new.py"
        target.parent.mkdir(parents=True, exist_ok=True)
        before = (root / state_ref).read_bytes()
        original = target.read_bytes() if target.exists() else None
        target.write_bytes(b"changed inside P before claim\n")
        with self.assertRaises((CheckError, _knowledge_operations.OperationError)):
            _submit_request(root, workflow, sha256(before), f"{workflow}:s4-claim", "claim", payload)
        target.write_bytes(original) if original is not None else target.unlink()
        preflight = json.loads((root / boundary["preflight"]["ref"]).read_bytes())
        self.assertRegex(preflight.get("snapshot_digest") or "", r"^[0-9a-f]{64}$", sorted(preflight))

    def test_s4_a1g_ignored_noise_without_declared_inputs_keeps_claim_current(self):
        from test_runtime_state_publication import armed_operations_fixture, claim_payload_for_state
        root, workflow, state_ref = armed_operations_fixture(self, "armed_implementation")
        payload, boundary = claim_payload_for_state(root, workflow, state_ref)
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("/s4-undeclared-input/\n")
        (root / "s4-undeclared-input").mkdir()
        (root / "s4-undeclared-input/a.dat").write_bytes(b"unrelated ignored input\n")
        self.admitted("host claim beside undeclared ignored input", lambda: _submit_request(
            root, workflow, sha256((root / state_ref).read_bytes()), f"{workflow}:s4-ignored-claim",
            "claim", payload))

    def test_s4_a1g_enabled_preflights_carry_a_snapshot_digest(self):
        digests = []
        def capture(point, stage, root, extra=None):
            if point == "armed" and stage != "CODE_REVIEW" and extra["role"] != "code_reviewer":
                boundary = json.loads((root / extra["boundary"]["ref"]).read_bytes())
                preflight = json.loads((root / boundary["preflight"]["ref"]).read_bytes())
                digests.append((stage, preflight.get("snapshot_digest")))
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield", open_capture=capture)
        self.assertIn("IMPLEMENTATION", [stage for stage, _ in digests])
        self.assertEqual([stage for stage, digest in digests if not digest], [], digests)

    def test_s4_a1g_enabled_missing_doc_remediates_despite_outside_noise(self):
        noisy = []
        def capture(point, stage, root, extra=None):
            if point == "pre_open" and stage == "TESTING" and not noisy:
                (root / "docs").mkdir(exist_ok=True)
                (root / "docs/s4-noise.txt").write_text("outside approval\n", encoding="utf-8")
                noisy.append(True)
        self.admitted("missing-doc remediation beside outside noise", lambda: self.run_stages(
            lifecycle=True, active_v6=True, capture="greenfield", s6="b1", open_capture=capture,
            limits={"max_review_cycles": 1, "testing_max_cycles": 1}))
        self.assertTrue(noisy)

    def _s4_two_units(self, probe, *, first_inputs=None, second_inputs=None):
        first, other = "tests/test_refund.py", "tests/test_second.py"
        self._pre_probe_run([self._unit("U1", [first], inputs=first_inputs),
                             self._unit("U2", [other], inputs=second_inputs)],
                            lambda p: probe(p, first, other), host_attempts=True)

    def test_s4_a2b_units_writing_their_own_files_do_not_stale_each_other(self):
        def probe(p, first, second):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.settle_pre(2, success=True, scope=[second], unit_id="U2")
            self.admitted("aggregate and baseline_ready without reopening U1",
                          lambda: p.publish_advance("baseline_ready", "IMPLEMENTATION"))
            self.assertEqual(len(p.boundaries), 2)
        self._s4_two_units(probe)

    def test_s4_a2d_declared_input_integrated_by_another_unit_reopens_only_that_unit(self):
        def probe(p, first, second):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.settle_pre(2, success=True, scope=[second], unit_id="U2")
            self.admitted("only U1 reopens", lambda: p.settle_pre(3, success=True, scope=[first], unit_id="U1"))
            self.assertEqual(p.boundaries[-1]["pre_unit"]["occurrence"], 2)
            self.admitted("U2 stayed fresh", lambda: p.publish_advance("baseline_ready", "IMPLEMENTATION"))
        self._s4_two_units(probe, first_inputs=["tests/test_second.py"], second_inputs=["tests/test_second.py"])

    def test_s4_a2d_read_only_input_is_not_writable(self):
        def probe(p, first, second):
            request = self._scope_request(p, [first, second])
            with self.assertRaisesRegex(CheckError, "Named PRE dispatch scope"):
                prepare(p.root, p.reload(), request)
        self._s4_two_units(probe, first_inputs=["tests/test_second.py"])

    def test_s4_a2e_restoring_the_other_units_file_does_not_reopen_the_first(self):
        def probe(p, first, second):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            self.assertFalse((p.root / second).exists())
            p.settle_pre(2, success=True, scope=[second], unit_id="U2")
            (p.root / second).unlink()
            opened = p.stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001")
            self.assertEqual([opened["pre_unit"]["unit_id"], opened["pre_unit"]["occurrence_id"][-1]], ["U2", 2])
        self._s4_two_units(probe)

    def historical_stage_fixture(self):
        """Retained PRE history that passes every upstream historical_stage check.

        Evidence pointers stay inside a disposable workflow evidence directory
        so the real historical readers, not mocks, drive the two lookup paths.
        """
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"

        def save(name, value):
            raw = canonical_bytes(value)
            ref = folder + name
            target = root / ref
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            return {"ref": ref, "sha256": sha256(raw)}

        source = "src/refund/new.py"
        verification = "tests/test_refund.py"
        approval = {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                    "approved_scope": [source], "approved_verification_scope": [verification]}
        intent = {"approval_ref": "fixture-approval",
                  "planned_paths": [source, verification],
                  "enabled": False}
        intent_ref = save("intent.json", intent)
        dispatch = {"result_contract": "result-contract/v1", "invocation_kind": "workflow",
                    "workflow_id": workflow, "current_state": "PRE_IMPLEMENT_TESTING",
                    "agent": "tester", "dispatch_id": "pre-1", "variant": "tester.pre",
                    "allowed_events": ["baseline_ready", "pre_testing_blocked"],
                    "mutation_boundary": {"ownership": "test_only",
                                          "write_intent": "test_artifacts",
                                          "baseline_required": True}}
        history = [{"sequence": 1, "from_state": "PLAN_REVIEW",
                    "to_state": "PRE_IMPLEMENT_TESTING"}]
        state = {"workflow_id": workflow, "workflow_name": "wf_quick_update",
                 "current_state": "PRE_IMPLEMENT_TESTING",
                 "active_agent": "tester", "history": history, "approval": approval}
        boundary = {
            "workflow_id": workflow, "contract": MUTATION,
            "state": "PRE_IMPLEMENT_TESTING", "role": "tester",
            "dispatch_id": "pre-1", "intent_digest": intent_ref["sha256"],
            "slot_id": logical_slot(state, intent_ref["sha256"]),
            "entry_sequence": len(history), "approval_snapshot": approval,
            "dispatch": save("dispatch.json", dispatch),
            "baseline": save("baseline.json", {}),
            "preflight": save("preflight.json", {
                "reconcile_contract": RECONCILE_CONTRACT,
                "runtime_gate": "knowledge-runtime-gate/v1", "phase": "preflight",
                "workflow_id": workflow, "intent_digest": intent_ref["sha256"],
                "enabled": False, "findings": [], "latest_result_sha256": None,
                "outcome": "ready", "transition_authorized": False}),
            "intent_provenance": save("intent-provenance.json", {"intent": intent_ref}),
            "allowed_paths": [verification], "approval_ref": intent["approval_ref"],
            "scope_digest": canonical_digest(sorted(intent["planned_paths"])),
            "ownership": "test_only"}
        boundary_ref = save("boundary.json", boundary)
        return_ref = save("return.json", {
            "result_contract": "result-contract/v1", "variant": "tester.pre",
            "invocation_kind": "workflow", "dispatch_id": "pre-1", "agent": "tester",
            "executor_agent": "tester", "workflow_id": workflow,
            "current_state": "PRE_IMPLEMENT_TESTING",
            "proposed_event": "baseline_ready", "changed_paths": [], "gaps": [],
            "result": {"pre_test_report": {
                "status": "ready", "cycle_token": "pre-fixture",
                "report_ref": folder + "pre-test-report.md",
                "manifest_ref": folder + "base-spec-manifest.json"}}})
        acceptance_ref = save("acceptance.json", {
            "result_contract": "result-contract/v1", "dispatch_id": "pre-1",
            "variant": "tester.pre", "schema": {"outcome": "valid", "errors": []},
            "dispatch_boundary": {"outcome": "verified", "reasons": []},
            "transition": {"outcome": "not_evaluated",
                           "proposed_event": "baseline_ready",
                           "in_allowed_events": True},
            "transition_authorized": False})
        diagnostic_ref = save("ordinary-evidence.json", {
            "dispatch_id": "pre-1", "method": "baseline_comparison",
            "baseline_ref": boundary["baseline"]["ref"],
            "actual_changed_paths": [], "out_of_scope_paths": []})
        receipt_ref = save("receipt.json", {
            "reconcile_contract": RECONCILE_CONTRACT,
            "runtime_gate": "knowledge-runtime-gate/v1", "phase": "result",
            "workflow_id": workflow, "intent_digest": intent_ref["sha256"],
            "enabled": False, "findings": [], "latest_result_sha256": None,
            "outcome": "not_enabled", "transition_authorized": False,
            "dispatch_id": "pre-1", "changed_paths": []})
        resolution = {"contract": RESOLUTION, "workflow_id": workflow,
                      "dispatch_id": "pre-1", "boundary": boundary_ref,
                      "outcome": "accepted", "diagnostic": diagnostic_ref,
                      "receipt": receipt_ref, "return": return_ref,
                      "acceptance": acceptance_ref}
        k = {"intent": intent_ref, "enabled": False,
             "boundary_history": [save("resolution.json", resolution)], "results": []}
        state["execution"] = {"project_knowledge": k}
        state["metadata"] = {"raw_context": {"agent_outputs": [{
            "result_contract": "result-contract/v1", "dispatch_id": "pre-1",
            "agent": "tester", "variant": "tester.pre",
            "result_ref": return_ref["ref"],
            "acceptance_ref": acceptance_ref["ref"]}]}}
        return {"root": root, "state": state, "intent": intent,
                "boundary": boundary, "resolution": resolution,
                "evidence": [boundary_ref, boundary["baseline"],
                             boundary["preflight"], boundary["intent_provenance"],
                             diagnostic_ref, receipt_ref, return_ref, acceptance_ref,
                             k["boundary_history"][0]]}

    def test_kgf_followup_historical_missing_intent_provenance_rejects(self):
        """VP-001 AC-001: absent boundary provenance rejects."""
        fixture = self.historical_stage_fixture()
        boundary = copy.deepcopy(fixture["boundary"])
        boundary.pop("intent_provenance")
        with self.assertRaises(CheckError) as caught:
            historical_stage(fixture["root"], fixture["state"], fixture["intent"],
                             boundary, fixture["resolution"], None)
        self.assertEqual(caught.exception.code, "core_recovery_invalid")
        self.assertIn("provenance", str(caught.exception).lower())

    def test_kgf_followup_historical_missing_resolution_boundary_rejects(self):
        """VP-001 AC-002: absent matching boundary history rejects, not StopIteration."""
        fixture = self.historical_stage_fixture()
        state = copy.deepcopy(fixture["state"])
        state["execution"]["project_knowledge"]["boundary_history"] = []
        with self.assertRaises(CheckError) as caught:
            historical_stage(fixture["root"], state, fixture["intent"],
                             fixture["boundary"], fixture["resolution"], None)
        self.assertEqual(caught.exception.code, "core_recovery_invalid")
        self.assertIn("boundary_history", str(caught.exception))

    def test_kgf_followup_historical_valid_frontier_zero_preserved(self):
        """VP-003 AC-003: valid retained replay still accepts frontier zero unchanged."""
        fixture = self.historical_stage_fixture()
        protected = {ref["ref"]: (fixture["root"] / ref["ref"]).read_bytes()
                     for ref in fixture["evidence"]}
        historical_stage(fixture["root"], fixture["state"], fixture["intent"],
                         fixture["boundary"], fixture["resolution"], None)
        for ref, raw in protected.items():
            self.assertEqual((fixture["root"] / ref).read_bytes(), raw)

    def test_all_six_core_stages_accept_verified_success_and_failure(self):
        # The original staged matrix, now on one real active-v6 lifecycle:
        # PREPARE_CODEBASE/PRE/IMPLEMENTATION/TESTING/CODE_REVIEW/REMEDIATION
        # each take a verified failed return before the accepted one, through
        # the actual arm/claim/commit publishers and ordinary transitions.
        self.run_stages(lifecycle=True, active_v6=True, full_matrix=True)

    def test_candidate_approval_to_atomic_completion_with_actual_tester_open_close(self):
        self.run_stages(lifecycle=True,active_v6=True,incident_close=True)



    def test_candidate_review_findings_and_production_remediation(self):
        """S5: the second review and TESTING rounds run past their ceilings with warnings only."""
        # TESTING entry 1 is at its limit, entry 2 over it. Pinning slot_attempts routes both through the host.
        for name, limits in (("direct publication, review and TESTING limits",
                              {"max_review_cycles": 1, "testing_max_cycles": 1}),
                             ("direct publication, TESTING below its limit",
                              {"max_review_cycles": 1, "testing_max_cycles": 3}),
                             ("host publication, every limit",
                              {"max_review_cycles": 1, "testing_max_cycles": 1, "slot_attempts": 1})):
            with self.subTest(name):
                self.run_stages(lifecycle=True, active_v6=True, remediation="production", limits=limits)

    def test_s6_b1_missing_knowledge_after_acceptance_remediates(self):
        """B1: accepted review, then `core-complete` names doc and index; review/TESTING ceilings only warn."""
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",s6="b1",
                        limits={"max_review_cycles":1,"testing_max_cycles":1})

    def test_s6_b1_traced_missing_knowledge_after_acceptance_remediates(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",s6="b1",
                        planning_trace=True,trace_units=True,limits={"max_review_cycles":1,"testing_max_cycles":1})

    def test_s6_b2_traced_post_unit_revision_then_missing_knowledge(self):
        """B2: a genuine finding expands the approved plan, the unit is retained, then doc and index are missing."""
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",s6="b2",remediation="production",
                        expand_scope=True,remediation_units=True,planning_trace=True,
                        limits={"max_review_cycles":1,"testing_max_cycles":1})

    def test_s6_b3_missing_knowledge_authority_across_reentries(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",s6="b3",
                        limits={"max_review_cycles":1,"testing_max_cycles":1})

    def test_s6_b3_traced_missing_knowledge_authority_across_reentries(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",s6="b3",
                        planning_trace=True,trace_units=True,limits={"max_review_cycles":1,"testing_max_cycles":1})

    def test_s6_n3_untraced_post_unit_repair_cannot_exempt_retained_code(self):
        """N3: a repair boundary claiming retained unit code must refuse, never leave it out of the snapshot."""
        from test_check_knowledge_targets import INDEX
        source, expanded = "src/refund/new.py", "src/refund/additional.py"
        repair = sorted([INDEX, ".agents/domain/shop/refund.md", expanded])
        captured = {}

        def open_capture(point, stage, root, extra=None):
            if point != "armed":
                return
            if stage == "REMEDIATION" and sorted(extra["scope"]) == repair:
                name = "open"
            elif stage == "TESTING" and "open" in captured and "closed" not in captured:
                name = "closed"
            else:
                return
            captured[name] = Path(tempfile.mkdtemp(prefix=f"s6-n3-{name}-")).resolve()
            self.addCleanup(remove_git_dir, captured[name])
            shutil.copytree(root, captured[name], dirs_exist_ok=True)

        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield", s6="b2", remediation="production",
                        expand_scope=True, remediation_units=True, open_capture=open_capture,
                        limits={"max_review_cycles": 1, "testing_max_cycles": 1})
        self.assertEqual(sorted(captured), ["closed", "open"])

        @contextlib.contextmanager
        def drifted(root, path):
            original = (root / path).read_bytes()
            (root / path).write_bytes(original + b"\n# drift\n")
            try:
                yield
            finally:
                (root / path).write_bytes(original)

        for name, root in sorted(captured.items()):
            state = json.loads((root / f".agents/orchestration/runtime/{WORKFLOW_ID}.json").read_bytes())
            k = state["execution"]["project_knowledge"]
            if name == "open":
                old = k["outstanding_boundary"]
            else:
                closed_refs = [json.loads((root / ref["ref"]).read_bytes())["boundary"]
                               for ref in k["boundary_history"]]
                old = next(ref for ref in reversed(closed_refs)
                           if json.loads((root / ref["ref"]).read_bytes())["allowed_paths"] == repair)
            with self.subTest(control="documents plus disjoint extension code", boundary=name):
                context(root, state)
                with drifted(root, expanded):
                    if name == "open":
                        context(root, state)
                with drifted(root, source), self.assertRaisesRegex(
                        CheckError, "retained implementation snapshot is stale"):
                    context(root, state)
            with self.subTest(control="rewritten records agree", boundary=name):
                # Same paths rewrite the native records in place, hence the copy.
                copied = Path(tempfile.mkdtemp(prefix=f"s6-n3-{name}-control-")).resolve()
                self.addCleanup(remove_git_dir, copied)
                shutil.copytree(root, copied, dirs_exist_ok=True)
                context(copied, _claiming(copied, state, old, repair)[0])
            forged = _claiming(root, state, old, sorted([*repair, source]),
                               wrote=[source] if name == "closed" else ())[0]
            refusal = "Post-unit remediation cannot mutate retained implementation ownership"
            with self.subTest(boundary=name, retained="changed"), drifted(root, source), \
                    self.assertRaisesRegex(CheckError, refusal):
                context(root, forged)
            with self.subTest(boundary=name, retained="unchanged"), self.assertRaisesRegex(CheckError, refusal):
                context(root, forged)

    def _host_testing_publication(self, root, state_ref, workflow, expected, request, edges):
        """A transition through the real host: one CAS, one history edge, and the recorded result reads back."""
        operation_id = f"{workflow}:testing-entry-{edges}"
        with patch("knowledge_transition.replace_locked", wraps=_knowledge_transition.replace_locked) as cas:
            response = _submit_request(root, workflow, expected, operation_id, "transition-publish", request)
            committed = (root / state_ref).read_bytes()
            self.assertEqual(_host_request(root, "operation", {"operation_id": operation_id})["result"], response)
            self.assertEqual(
                _submit_request(root, workflow, expected, operation_id, "transition-publish", request), response)
        self.assertEqual(cas.call_count, 1)
        self.assertEqual((root / state_ref).read_bytes(), committed)
        self.assertEqual(response["revision"], sha256(committed))
        self.assertEqual(len(json.loads(committed)["history"]), edges + 1)
        return response["result"]

    def test_candidate_review_findings_and_test_only_remediation(self):
        self.run_stages(lifecycle=True, active_v6=True, remediation="test")



    def test_candidate_advisor_only_findings_route(self):
        # Mock only the external checkpoint verdict; actual core result,
        # topology, transition publication, retest and completion are exercised.
        self.run_stages(lifecycle=True, active_v6=True, remediation="production", advisor_only=True)

    def test_candidate_blocked_reviewer_requires_native_marker(self):
        ws=Workspace(self,index=False)
        root=ws.root
        workflow=WORKFLOW_ID
        ref=f".agents/orchestration/runtime/{workflow}-evidence/advisor-concerns.json"
        state={"workflow_id":workflow,"execution":{"advisor_reconciliation":{"mode":"checkpoint","ledger_ref":ref}}}
        boundary={"cycle":2}
        marker={"invocation_key":"native-invocation","review_state":"CODE_REVIEW","dispatch_cycle":2,"state":"pending"}
        def persist():
            ws.write(ref,json.dumps({"workflow_id":workflow,"pending_review":marker}))
        persist()
        self.assertTrue(completed_blocked_review(root,state,boundary))
        marker["state"]="failed"
        persist()
        self.assertFalse(completed_blocked_review(root,state,boundary))
        marker["state"]="conflict"
        persist()
        with self.assertRaises(CheckError):
            completed_blocked_review(root,state,boundary)
        marker.update(state="pending",dispatch_cycle=1)
        persist()
        with self.assertRaises(CheckError):
            completed_blocked_review(root,state,boundary)


    def test_w04d_logical_writer_failed_result_retries_and_completes(self):
        for mode in (True,"shared","post_shared"):
            with self.subTest(captured_units=mode):
                self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",captured_units=mode)

    def test_w06_same_side_logical_handover_and_aggregate_replay(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",captured_units="same_side")

    def test_w06_cancel_accepted_pending_logical_pre(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",
                        captured_units=True,idle_cancel_stage="PRE_IMPLEMENT_TESTING")

    def test_w06_traced_direct_pre_revision_preserves_approval_graph(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,planning_trace=True)

    def test_w06_traced_unit_pre_reapproval_retains_both_projections(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,planning_trace=True)

    def test_w06_traced_explicit_verification_revision_lifecycle(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        planning_trace=True,verification_reapproval=True)

    def test_vp011_foreign_out_of_scope_file_is_refused_naming_the_path(self):
        diagnostic, before, after = self.run_stages(lifecycle=True, active_v6=True, foreign_scope=True)
        self.assertEqual(after, before)
        self.assertIn("src/foreign.py", diagnostic)

    def test_vp020_testing_blocked_requires_blocker_first(self):
        diagnostic, before, after = self.run_stages(lifecycle=True, active_v6=True, blocker_preflight=True)
        self.assertEqual(after, before)
        # Both terms and the required ordering must be present; prose may name
        # the blocker before the publication command (or vice versa).
        self.assertIn("execution.blocker", diagnostic)
        self.assertIn("ordinary-publish", diagnostic)
        self.assertIn("before BLOCKED publication", diagnostic)

    def test_review_and_remediation_settled_cancellation_across_deliveries(self):
        for name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            for stage in ("CODE_REVIEW", "REMEDIATION"):
                with self.subTest(workflow=name, stage=stage):
                    result = self.run_stages(lifecycle=True, active_v6=True, workflow_name=name,
                                             remediation="production" if stage == "REMEDIATION" else None,
                                             idle_cancel_stage=stage)
                    self.assertEqual(result, "idle_cancelled")

    def test_candidate_blocked_implementation_resume(self):
        self.run_stages(lifecycle=True, active_v6=True, resume=True)

    def test_s3_rearm_unclaimed_same_work(self):
        """REQ-004 / VP-005: the same work replaces an armed, unclaimed boundary free of charge."""
        from test_runtime_state_publication import armed_operations_fixture, claim_payload_for_state
        for capture, action in (("armed_implementation", "arm"), ("armed_code_review", "review-arm")):
            with self.subTest(action=action):
                root, workflow, state_ref = armed_operations_fixture(self, capture)
                review = action == "review-arm"
                evidence = ("readiness",) if review else ("baseline", "preflight")
                folder = f".agents/orchestration/runtime/{workflow}-evidence/"
                def save(name, value):
                    raw = canonical_bytes(value)
                    (root / folder / name).write_bytes(raw)
                    return {"ref": folder + name, "sha256": sha256(raw)}
                def state():
                    return json.loads((root / state_ref).read_bytes())
                def knowledge():
                    return state()["execution"]["project_knowledge"]
                def submit(label, verb, payload, *, revision=None):
                    return _submit_request(root, workflow, revision or sha256((root / state_ref).read_bytes()),
                                           f"{workflow}:{action}-{label}", verb, payload)
                def refused(label, verb, payload, *, revision=None):
                    before = knowledge()
                    with self.assertRaises(_knowledge_operations.OperationError, msg=label) as denied:
                        submit(label, verb, payload, revision=revision)
                    self.assertEqual(knowledge(), before, label)
                    return denied.exception
                old_claim, old = claim_payload_for_state(root, workflow, state_ref)
                dispatch = json.loads((root / old["dispatch"]["ref"]).read_bytes())
                dispatch["dispatch_id"] = old["dispatch_id"] + "-rearm"
                request = {"dispatch": save("rearm-dispatch.json", dispatch)}
                if not review:
                    request["allowed_paths"] = old["allowed_paths"]
                try:
                    proposal = prepare(root, state(), request, review=review)
                except CheckError as error:
                    self.fail(f"same-work re-arm must be prepared over an unclaimed boundary: {error}")
                for key in evidence:
                    request[key] = save(f"rearm-{key}.json", proposal[key])
                request["boundary"] = save("rearm-boundary.json",
                    {**proposal["boundary"], **{key: request[key] for key in evidence}})
                armed = knowledge()
                self.assertEqual(refused("stale", action, request, revision="0" * 64).code, "stale_revision")
                if not review:
                    refused("other-scope", action,
                            {**request, "allowed_paths": old["allowed_paths"] + ["tests/test_refund.py"]})
                self.assertEqual(submit("again", action, request)["status"], "committed")
                current = knowledge()
                self.assertEqual(current["expected_review" if review else "outstanding_boundary"],
                                 request["boundary"])
                self.assertEqual(current["boundary_history"], armed["boundary_history"])
                self.assertEqual(current.get("attempts"), armed.get("attempts"))
                self.assertEqual(proposal["boundary"]["attempt"], old["attempt"],
                                 "the replaced arm must not be charged")
                refused("old-boundary-claim", "claim", old_claim)
                claim, _ = claim_payload_for_state(root, workflow, state_ref)
                self.assertEqual(submit("claim", "claim", claim)["result"]["outcome"], "claimed")
                refused("claimed", action, request)

    def test_s3_review_without_result_blocks_and_cancels(self):
        """REQ-004 / VP-005: a reviewer that yields no result still reaches BLOCKED, then CANCELLED."""
        from test_runtime_state_publication import armed_operations_fixture, claim_payload_for_state
        for closer, outcome in (("veto", "not_started"), ("silence", "not_delivered")):
            with self.subTest(closer=closer):
                root, workflow, state_ref = armed_operations_fixture(self, "armed_code_review")
                folder = f".agents/orchestration/runtime/{workflow}-evidence/"
                def save(name, value):
                    raw = canonical_bytes(value)
                    (root / folder / name).write_bytes(raw)
                    return {"ref": folder + name, "sha256": sha256(raw)}
                def state():
                    return json.loads((root / state_ref).read_bytes())
                def submit(verb, payload):
                    return _submit_request(root, workflow, sha256((root / state_ref).read_bytes()),
                                           f"{workflow}:{closer}-{verb}", verb, payload)
                def evidence(name, text):
                    return _host_request(root, "put-evidence", {
                        "workflow_id": workflow, "name_hint": name, "content_text": text})["result"]
                before = state()
                payload, boundary = claim_payload_for_state(root, workflow, state_ref)
                self.assertEqual(boundary["role"], "code_reviewer", "fixture precondition")
                served = _host_request(root, "submit", {
                    "workflow_id": workflow, "expected_revision": sha256((root / state_ref).read_bytes()),
                    "operation_id": f"{workflow}:{closer}-claim", "action": "claim", "payload": payload})
                attempt_id = served["result"]["result"]["attempt_id"]
                def native(status, reservation=None, **extra):
                    return _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": attempt_id,
                        "event": {"tool_call_id": "review-call", "index": 0, "role": "code_reviewer",
                                  "status": status, **extra}}, reservation=reservation)
                if closer == "veto":
                    native("vetoed", served["reservation"], reason="verified pre-start veto")
                else:
                    session = tempfile.TemporaryDirectory()
                    self.addCleanup(session.cleanup)
                    child = Path(session.name) / "reviewer.jsonl"
                    child.write_text("{}\n", encoding="utf-8")
                    native("admitted", served["reservation"])
                    native("started", child_id="review-child", session_file=str(child.resolve()))
                    submit("non-delivery", {"attempt_id": attempt_id, "reason_ref": evidence(
                        "silent-reviewer.md", "Observed: the reviewer stayed silent.\n")})
                k = state()["execution"]["project_knowledge"]
                resolution = k["boundary_history"][-1]
                closed_record = json.loads((root / resolution["ref"]).read_bytes())
                self.assertEqual(
                    {key: closed_record[key] for key in ("outcome", "boundary", "return", "acceptance", "receipt")},
                    {"outcome": outcome, "boundary": payload["boundary"], "return": None,
                     "acceptance": None, "receipt": None})

                blocked = state()
                blocked["execution"]["blocker"] = {"resume_target": "CODE_REVIEW", "reason": "reviewer gave no result"}
                saved = save("review-blocker.json", blocked)
                publish_transition(root, state_ref, sha256((root / state_ref).read_bytes()),
                                   {"candidate": saved}, update=True)
                edge = next(e for e in model(root, before["workflow_name"])[1]
                            if e[0] == "CODE_REVIEW" and e[3] == "BLOCKED")
                decision = save("review-blocked-decision.json", {
                    "contract": "orchestrator-transition-decision/v1", "workflow_id": workflow,
                    "from_state": "CODE_REVIEW", "event": edge[1], "to_state": "BLOCKED", "guard": edge[2],
                    "rationale": "reviewer ended without a result", "evidence": [resolution],
                    "approval_ref": blocked["approval"]["knowledge_approval_ref"],
                    "recovery_resolution": resolution})
                publish_transition(root, state_ref, sha256((root / state_ref).read_bytes()),
                                   {"event": edge[1], "target": "BLOCKED", "decision": decision})
                self.assertEqual(state()["current_state"], "BLOCKED")
                cancelled = submit("cancel", {"user_decision_ref": evidence(
                    "user-cancel-decision.md", "User decision: cancel this workflow.\n")})
                self.assertEqual(cancelled["status"], "committed", cancelled)
                after = state()
                k = after["execution"]["project_knowledge"]
                self.assertEqual(after["current_state"], "CANCELLED")
                self.assertEqual(after["execution"].get("review_cycle"), before["execution"].get("review_cycle"))
                self.assertEqual(k.get("results"), before["execution"]["project_knowledge"].get("results"))
                self.assertEqual(k["boundary_history"][-1], resolution)

    def test_w01a_default_v6_accepted_implementation_refusal_can_stop(self):
        self.run_stages(lifecycle=True, active_v6=True, implementation_refusal_stop=True)

    def test_w01a_direct_cancel_after_accepted_implementation_and_release(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_cancel_stage="IMPLEMENTATION")

    def test_w01a_direct_cancel_after_accepted_tester_preserves_verdict(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_cancel_stage="TESTING")

    def test_w01a_operational_block_after_accepted_return_resume_and_complete(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_operational_stage="IMPLEMENTATION")



    INCIDENT_FIXTURE=REPO_ROOT/".agents/tests/fixtures/pre_incident_n4/pre-test-report.md"
    INCIDENT_SHA="3b31b18fcdcf1cb6c351c3cb4a12047be408357640eee7086c208d1582129cd6"

    def close_refuses_incident_fixture(self,root,state_ref,folder,report_path,raw_report,stage_tool):
        """PRE-O-014 / VP-012 + VP-016: exact incident bytes in the canonical PRE slot, refused before any publication."""
        fixture=CandidateIntegrationTests.INCIDENT_FIXTURE.read_bytes()
        self.assertEqual(sha256(fixture.replace(b"\r\n",b"\n")),CandidateIntegrationTests.INCIDENT_SHA)
        first=next(n for n,line in enumerate(fixture.decode("utf-8").splitlines(),1) if line.startswith("    - {"))
        def snapshot():
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
            return {"state":(root/state_ref).read_bytes(),"history":state["history"],
                    "outputs":state["metadata"]["raw_context"]["agent_outputs"],"artifacts":state["artifacts"],
                    "listing":sorted(p.name for p in (root/folder).iterdir())}
        # The incident report carries its own cycle token. Adopt that token as this fixture cycle's token (state and
        # envelope) so the stage-return guard accepts the report as current and close reaches preseal validation.
        incident_token=re.search(rb"cycle_token: (pre-[0-9a-f]{32})",fixture).group(1).decode()
        original_state=(root/state_ref).read_bytes()
        envelope_path=root/(folder+"tester-dispatch-envelope.json")
        original_envelope=envelope_path.read_bytes()
        aligned=json.loads(original_state)
        aligned["execution"]["dispatch_return"]["cycle_token"]=incident_token
        (root/state_ref).write_bytes(canonical_bytes(aligned))
        envelope=json.loads(original_envelope)
        envelope["cycle_token"]=incident_token
        envelope_path.write_bytes(json.dumps(envelope).encode("utf-8"))
        before=snapshot()
        report_path.write_bytes(fixture)
        try:
            refused=stage_tool("close",expected=1)
            after=snapshot()
        finally:
            report_path.write_bytes(raw_report)
            (root/state_ref).write_bytes(original_state)
            envelope_path.write_bytes(original_envelope)
        self.assertFalse(refused["runtime_updated"])
        self.assertRegex(refused["errors"][0],
            r"^PRE report pre_test_report\.observations\[0\] at line "+str(first)+": .+")
        self.assertEqual(after["state"],before["state"])
        for key in ("history","outputs","artifacts"):
            self.assertEqual(after[key],before[key],key)
        self.assertEqual(sorted(set(after["listing"])-set(before["listing"])),[],
                         "refused close must not publish a delivery revision, artifact snapshot or seal")
        self.assertEqual(report_path.read_bytes(),raw_report)


    def test_publisher_s2_fresh_return_and_late_fences(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="fresh")

    def test_publisher_s2_verified_failure_is_not_success(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="failure")

    def test_publisher_s2_review_receipt_readiness(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="review")
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="review_failure")

    def publisher_s2_final_checks(self, root, state_ref, request, resolution_request,
                                 payload, stage, active, claim, source, dependency=None):
        """PRE-O-002/003: mutate external facts only after real candidate staging."""
        from knowledge_activation import _temporary as stage_bytes
        original = (root/state_ref).read_bytes()
        expected = sha256(original)
        workflow = json.loads(original)["workflow_id"]
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        def save_probe(name, value):
            ref = folder+"publisher-s2-"+stage.lower()+"-"+name+".json"
            raw = canonical_bytes(value)
            (root/ref).write_bytes(raw)
            return {"ref": ref, "sha256": sha256(raw)}
        if stage == "IMPLEMENTATION":
            wrong = save_probe("wrong-dispatch", {**payload, "dispatch_id": "foreign-dispatch"})
            with self.subTest(publisher_s2_return="wrong_dispatch"):
                with self.assertRaises(CheckError):
                    publish_update(root, state_ref, expected, "finalize-return", {**request, "return": wrong})
                self.assertEqual((root/state_ref).read_bytes(), original)
            contradictory = copy.deepcopy(payload)
            contradictory["result"]["compile_validation"]["result"] = "failed"
            wrong_compile = save_probe("contradictory-compile", contradictory)
            with self.subTest(publisher_s2_return="contradictory_compile"):
                with self.assertRaises(CheckError):
                    publish_update(root, state_ref, expected, "finalize-return", {**request, "return": wrong_compile})
                self.assertEqual((root/state_ref).read_bytes(), original)
            with self.subTest(publisher_s2_return="conflicting_index"):
                conflict = json.loads(original)
                rows = conflict["metadata"]["raw_context"]["agent_outputs"]
                matching = [e for e in rows if e.get("dispatch_id") == payload["dispatch_id"]]
                row = matching[0] if matching else {
                    "result_contract": "result-contract/v1", "dispatch_id": payload["dispatch_id"],
                    "agent": payload["agent"], "variant": payload["variant"],
                    "result_ref": request["return"]["ref"], "acceptance_ref": resolution_request["acceptance"]["ref"]}
                rows.append({**row, "result_ref": wrong["ref"]})
                try:
                    conflict_raw = canonical_bytes(conflict)
                    (root/state_ref).write_bytes(conflict_raw)
                    with self.assertRaises(CheckError):
                        publish_update(root, state_ref, sha256(conflict_raw), "finalize-return", request)
                    self.assertEqual((root/state_ref).read_bytes(), conflict_raw)
                finally:
                    (root/state_ref).write_bytes(original)
            with self.subTest(publisher_s2_return="pre_replace_interruption"):
                with patch("knowledge_activation.replace_locked", side_effect=OSError("publisher-s2 before replacement")):
                    with self.assertRaisesRegex(OSError, "publisher-s2 before replacement"):
                        publish_update(root, state_ref, expected, "finalize-return", request)
                self.assertEqual((root/state_ref).read_bytes(), original)
        # Each independent fence is observed at its relevant frontier, rather than
        # multiplying all owner/delta probes across every delivery stage.
        paths = ({
            "return": root/request["return"]["ref"],
            "lifecycle": root/lifecycle_ref(workflow, active, "terminal"),
            "live_writer": root/(folder+"core-delegated-writer-live.json"),
            "actual_delta": root/"src/publisher-s2-foreign.py",
        } if stage == "IMPLEMENTATION" else {})
        if dependency is not None:
            paths["pre_manifest" if stage == "PRE_IMPLEMENT_TESTING" else
                  "final_case_evidence" if stage == "TESTING" else "review_report"] = root/dependency
        for scenario, target in paths.items():
            with self.subTest(publisher_s2_late=scenario, stage=stage):
                before = target.read_bytes() if target.exists() else None
                def drift_after_stage(parent, raw):
                    temp = stage_bytes(parent, raw)
                    if scenario == "lifecycle":
                        target.unlink()
                    elif scenario == "live_writer":
                        target.write_bytes(canonical_bytes({
                            "contract": "knowledge-core-delegated-writer/v1", "workflow_id": workflow,
                            "parent_id": payload["dispatch_id"], "child_id": payload["dispatch_id"]+".worker",
                            "parent_tool_call_id": "nested", "claim": claim, "allowed_paths": [source]}))
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes((before or b"")+b" ")
                    return temp
                try:
                    with patch("knowledge_activation._temporary", side_effect=drift_after_stage):
                        with self.assertRaises(CheckError):
                            publish_update(root, state_ref, expected, "finalize-return", request)
                    self.assertEqual((root/state_ref).read_bytes(), original)
                finally:
                    if before is None:
                        target.unlink(missing_ok=True)
                    else:
                        target.write_bytes(before)

    def run_stages(self, *, lifecycle, probe=None, direct_revisions=1, correct_stage=None, host_review=None,
                   recover_bind=False, legacy_fenced_review=False,
                   preparation=False, remediation=None, workflow_name="wf_feature_development", advisor_only=False,
                   resume=False, revision=False, expand_scope=False,active_v6=False,supplied_plan=False,capture=None,reject_review=False,reject_mutation=False,shared_workspace=None,incident_close=False,blocker_preflight=False,foreign_scope=False,
                   full_matrix=False,open_capture=None,implementation_refusal_stop=False,idle_cancel_stage=None,idle_operational_stage=None,closure_unindexed=False,captured_units=False,unit_revision=False,tester_facade=False,legacy_tester_seal=False,planning_trace=False,trace_units=False,remediation_units=False,verification_reapproval=False,capture_post_revision=False,capture_pre_revision=False,publisher_s2=None,
                   s6=None,limits=None,host_attempt=None,freshness_hook=None):
        # s6 ("b1"|"b2"|"b3"): captured greenfield. Only source is written before the
        # first accepted review; `core-complete` then opens findings_found -> REMEDIATION for doc/index.
        if s6:
            self.assertTrue(lifecycle and active_v6 and capture=="greenfield" and not (captured_units or revision
                            or resume or preparation or full_matrix or unit_revision or capture_post_revision))
        # Only a run that sets `limits` asserts ceiling warnings.
        ceilings={"slot_attempts":5,"max_review_cycles":3,"testing_max_cycles":3,**(limits or {})}
        testing_entries=[]
        testing_resumes=[]
        if verification_reapproval:
            self.assertTrue(revision and unit_revision and planning_trace and not remediation_units)
        # Real Git and checker; fixture child returns (not installed agents).
        if full_matrix:
            # One real v6 lifecycle whose every core stage takes a verified
            # failed attempt before its successful one (original six-stage
            # success/failure matrix, driven through the actual publishers).
            self.assertTrue(lifecycle and active_v6 and not (resume or revision or expand_scope
                            or capture or remediation not in (None,"production")
                            or workflow_name!="wf_feature_development"))
            preparation=True
            remediation="production"
        # This is not an authorized workflow transition or installed agent test.
        name = workflow_name
        ws = shared_workspace or Workspace(self, index=False)
        root = ws.root
        static_command="python .agents/scripts/validate_runtime_state.py"
        reuse_case="VP-002"
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        def save(ref, value):
            raw = canonical_bytes(value)
            ws.write(ref, raw.decode("utf-8"))
            return {"ref": ref, "sha256": sha256(raw)}
        plan = ".agents/plans/b07/implementation.md"
        source = "src/refund/new.py"
        expanded_source = "src/refund/additional.py"
        remediation_source = "src/refund/remediation.py" if capture_post_revision else expanded_source
        later_source = "src/refund/later.py"
        if capture_pre_revision:
            self.assertTrue(capture=="greenfield" and captured_units and revision and unit_revision
                            and not remediation and not planning_trace)
            self.assertIn(int(capture_pre_revision),(1,2))
        if capture_post_revision:
            self.assertTrue(capture=="greenfield" and captured_units and remediation=="production"
                            and expand_scope and not remediation_units and not planning_trace)
        unit_sources=([expanded_source] if captured_units else [])+([later_source] if captured_units=="same_side" else [])
        verification = "tests/test_refund.py"
        plan_text="# fixture change\nREQ-001 VP-001 TASK-001\n"
        knowledge_paths=[]
        semantic_outcome="not_enabled"
        intent_outcome="not_enabled"
        if capture:
            # Exercise actual v2 policy/registry changes on the unmodified v6
            # implementation, while keeping synthetic runner evidence explicit.
            self.assertTrue(active_v6)
            self.assertFalse(preparation or (revision and not capture_pre_revision) or resume)
            if remediation:
                self.assertTrue((capture=="no-capture" and remediation_units and expand_scope)
                                or capture_post_revision or s6)
            from test_check_knowledge_targets import INDEX, DOCS, REFUND, INDEX_HEAD, fence
            doc=DOCS[REFUND]
            if capture=="greenfield":
                knowledge_paths=[INDEX,doc]
                sources=f"src/refund/**, {verification}"
                plan_text+="\n"+fence("knowledge_bootstrap: true\nknowledge_targets:\n"
                     f"  - capability: {REFUND}\n    doc: {doc}\n"
                     "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
                     "knowledge_registry_changes:\n"
                     f"  - capability: {REFUND}\n    doc: {doc}\n"
                     f"    operation: register\n    sources: [{sources}]\n    tasks: [TASK-001]\n")
                if captured_units:
                    plan_text=plan_text.replace("tasks: [TASK-001]", "tasks: [TASK-002]")
                    plan_text+="\n"+fence("execution_units:\n"
                        "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                        "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                        f"    paths: [{source}]\n"
                        "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                        + ("    required: true\n    dependencies: [TASK-003]\n    change_ids: [CHG-002]\n"
                           if captured_units=="same_side" else
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n")
                        + f"    paths: [{expanded_source}, {INDEX}, {doc}"
                        + (f", {source}]\n    handover_paths: [{source}]\n" if captured_units=="shared" else "]\n")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-002]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{expanded_source}]\n    handover_paths: [{expanded_source}]\n"
                           if captured_units=="post_shared" else "")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{source}]\n    handover_paths: [{source}]\n"
                           "  - unit_id: TASK-004\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-002]\n    change_ids: [CHG-004]\n"
                           f"    paths: [{later_source}]\n"
                           "  - unit_id: TASK-005\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-004]\n    change_ids: [CHG-005]\n"
                           f"    paths: [{later_source}]\n    handover_paths: [{later_source}]\n"
                           if captured_units=="same_side" else ""))
                semantic_outcome="passed"
            else:
                self.assertEqual(capture,"no-capture")
                plan_text+="\n"+fence("knowledge_bootstrap: false\nknowledge_targets: []\n"
                     "no_knowledge_rationale:\n  - capability: unmapped\n    code: no_capability\n"
                     f"    capture_class: mechanical\n    paths: [{source}, {verification}]\n    note: Mechanical fixture.\n")
                semantic_outcome="enabled_no_capture_required"
            intent_outcome="passed"
        # The fixture owner of doc/index is the implementer; B3 also approves one unrelated production file.
        s6_owned=[source]+knowledge_paths if s6 else [source]
        if s6=="b3":
            unit_sources=[expanded_source]
        # B3 always declares the unit that owns source: B4 also repairs unit code before any post-unit revision.
        declared_unit=trace_units or remediation_units or s6=="b3"
        if unit_revision and not capture_pre_revision:
            self.assertTrue(revision and not capture)
            plan_text+="\n```yaml\nexecution_units:\n"
            plan_text+=("  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                        "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                        f"    paths: [{source}]\n"
                        + ("    task_ids: [TASK-001]\n" if planning_trace else "") + "```\n")
        if preparation:
            plan_text+="\n\x60\x60\x60yaml\npreparation_targets:\n  - surface_id: fixture-surface\n    path: "+source+"\n    kind: file\n    signature: fixture surface\n    task_ids: [TASK-001]\n    obligation_ids: [VP-001]\n\x60\x60\x60\n"
        if declared_unit:
            self.assertTrue((s6=="b3" or (planning_trace if trace_units else expand_scope and remediation=="production"))
                            and not unit_revision and not captured_units)
            plan_text+="\n```yaml\nexecution_units:\n  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n    paths: ["+", ".join(s6_owned)+"]\n```\n"
        if planning_trace:
            def trace_doc(value):
                return "\n\x60\x60\x60json\n"+json.dumps({"planning_trace_version":1,**value})+"\n\x60\x60\x60\n"
            extra_change=([{"id":"CHG-002","action":"modify","requirement_refs":["REQ-001"],"paths":[expanded_source]}]
                          if s6=="b3" else [])
            plan_text+=trace_doc({"change_map":[{"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],
                                                 "paths":s6_owned}]+extra_change})
        ws.write(plan,plan_text)
        if lifecycle:
            orch = root / ".agents/orchestration"
            shutil.copytree(REPO_ROOT / ".agents/orchestration" / name, orch / name, dirs_exist_ok=True)
            shutil.copy2(REPO_ROOT / ".agents/orchestration/runtime-state.common.schema.json", orch)
            for slot in ("spec", "tasks", "verification_plan"):
                ws.write(f".agents/plans/b07/{slot}.md", "REQ-001 VP-001 TASK-001\n")
            if planning_trace:
                ws.write(".agents/plans/b07/spec.md",trace_doc({"requirements":[
                    {"id":"REQ-001","disposition":"change_required"},
                    {"id":"REQ-002","disposition":"regression_only"}]}))
                ws.write(".agents/plans/b07/tasks.md",trace_doc({"tasks":[
                    *([{"id":"TASK-004","state":"REMEDIATION","role":"implementer","paths":[expanded_source],
                        "change_refs":["CHG-002"],"verification_refs":[],"pre_obligation_refs":[]}] if s6=="b3" else []),
                    {"id":"TASK-001","state":"IMPLEMENTATION","role":"implementer","paths":s6_owned,
                     "change_refs":["CHG-001"],"verification_refs":[],"pre_obligation_refs":[]},
                    {"id":"TASK-002","state":"PRE_IMPLEMENT_TESTING","role":"tester","paths":[verification],
                     "change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001"]},
                    {"id":"TASK-003","state":"TESTING","role":"tester","paths":[verification],
                     "change_refs":[],"verification_refs":["VP-001"],"pre_obligation_refs":[]}]}))
                ws.write(".agents/plans/b07/verification_plan.md",trace_doc({"verification_plan":{"cases":[
                    {"id":"VP-001","mandatory":True,"requirement_refs":["REQ-001","REQ-002"]}],
                    "verification_mapping":[{"pre_obligation_id":"PRE-O-001",
                        "requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]}}))
            ws.write(".agents/plans/b07/implementation-report.md", "fixture actual implementation report\n")
        shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
        (root / GATE).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / GATE, root / GATE)
        if shared_workspace is None:
            subprocess.run(["git", "add", "-f", "--", plan, ".agents/plans"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "add", "-A", "--", DATA_REL], cwd=root, check=True, capture_output=True)
            ws.commit("plan fixture")
        if not capture:
            ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
        artifacts = {"implementation_plan": plan}
        state = {"workflow_id": workflow, "workflow_name": name, "workflow_definition_version": 6,
                 "current_state": "PLAN_REVIEW", "artifacts": artifacts,
                 "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                              "approved_scope": [source]+unit_sources+knowledge_paths, "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": fragment(policy)}}
        if lifecycle:
            model_text = (root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
            template = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",model_text).group(1))
            template.update(workflow_id=workflow,workflow_definition_version=6,current_state="PLAN_REVIEW",
                            active_agent=model(root,name)[0]["PLAN_REVIEW"][0],status="running")
            template["approval"].update(state["approval"],required=True)
            template["execution"].update(state["execution"])
            if limits is not None:
                template["execution"]["max_review_cycles"]=ceilings["max_review_cycles"]
                template["testing"]["max_cycles"]=ceilings["testing_max_cycles"]
                if "slot_attempts" in limits:
                    # Pinned where a real workflow pins it: with the envelope, at creation.
                    from knowledge_projection import envelope as pinned_envelope
                    template["execution"]["project_knowledge"].update(pinned_envelope(ceilings["slot_attempts"]))
            template["metadata"]["updated_at"]="2026-10-24T12:00:00+00:00"
            template["artifacts"].update(artifacts)
            for slot in ("spec","tasks","verification_plan"):
                template["artifacts"][slot]=f".agents/plans/b07/{slot}.md"
            template["artifacts"]["implementation_report"]=".agents/plans/b07/implementation-report.md"
            template["artifacts"]["pre_test_execution_plan"]=folder+"pre-plan.json"
            template["artifacts"]["test_execution_plan"]=folder+"test-plan.json"
            template["approval"]["approved_plan_artifacts"] = [
                {"path": template["artifacts"][slot],
                 "sha256": sha256((root / template["artifacts"][slot]).read_bytes())}
                for slot in ("implementation_plan", "spec", "tasks", "verification_plan")
                if (root / template["artifacts"][slot]).is_file()
            ]
            save(folder+"pre-baseline.json",[])
            save(folder+"pre-plan.json",{"verification_plan_ref":template["artifacts"]["verification_plan"],
                "source_snapshot_ref":folder+"pre-baseline.json",
                "obligations":[{"requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]})
            save(folder+"test-plan.json",{"selected_cases":{"direct":["VP-001"],"impacted_regression":[],"conditional":[]},"unresolved_cases":[],
                "source_change_ref":template["artifacts"]["implementation_report"]})
            if planning_trace:
                pre_plan=json.loads((root/template["artifacts"]["pre_test_execution_plan"]).read_text(encoding="utf-8"))
                pre_plan["obligations"][0]["pre_obligation_id"]="PRE-O-001"
                save(template["artifacts"]["pre_test_execution_plan"],pre_plan)
                final_plan=json.loads((root/template["artifacts"]["test_execution_plan"]).read_text(encoding="utf-8"))
                final_plan["verification_plan_ref"]=template["artifacts"]["verification_plan"]
                save(template["artifacts"]["test_execution_plan"],final_plan)
            state=template
            artifacts=state["artifacts"]
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        if active_v6:
            self.assertTrue(lifecycle)
            owner="a"*64
            approved=copy.deepcopy(state["approval"])
            planning={"wf_feature_development":"PLANNING","wf_bug_resolving":"FIX_PLANNING","wf_quick_update":"QUICK_PLANNING"}[name]
            if supplied_plan:
                planning={"wf_feature_development":"CODEBASE_EXPLORATION","wf_bug_resolving":"COMPLEXITY_ASSESSMENT"}[name]
            state.update(current_state=planning,active_agent=model(root,name)[0][planning][0])
            state["approval"].update(required=False,status="not_required")
            save(state_ref,state)
            if supplied_plan and name=="wf_bug_resolving":
                updated=copy.deepcopy(state)
                updated["planning"].update(mode="full",complexity="complex",risk_level="high")
                before=save(state_ref,state)
                publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"bug-classification.json",updated)},update=True)
                state=json.loads((root/state_ref).read_text(encoding="utf-8"))
                self.assertEqual(state["planning"]["mode"],"full")
        registration=None
        if preparation and active_v6:
            # Use a newly captured scope for the malformed plan so the refusal
            # exercises preparation semantics, not merely a stale plan hash.
            ws.write(plan,plan_text.replace("signature: fixture surface","signature: >-"))
            try:
                malformed_scope=save(folder+"malformed-preparation-scope.json",make_scope_check(
                    root,workflow,plan,policy["sha256"],[source,verification]+knowledge_paths,
                    artifacts,[plan]))
                invalid=plan_check(root,state,{"scope_check":malformed_scope})
                self.assertTrue(any(f["code"]=="preparation_declaration_invalid" for f in invalid["findings"]))
                self.assertNotIn("contract",invalid)
            finally:
                ws.write(plan,plan_text)
        if active_v6 and lifecycle:
            # W05d: attempt to smuggle an authoritative read-only plan input
            # into the checked mutable union. This runs at the real scope
            # builder before semantic approval, including B4 registration.
            for protected_slot in ("spec","tasks","verification_plan"):
                protected_path=artifacts[protected_slot]
                with self.subTest(protected_slot=protected_slot),self.assertRaisesRegex(
                        CheckError,"Protected planning artifact is a read-only reference"):
                    make_scope_check(root,workflow,plan,policy["sha256"],
                        [source,verification]+knowledge_paths+[protected_path],
                        artifacts,[plan],registration=registration)
        # Remediation may revise the exact tasks control only if it was
        # already pinned as a planning control at original approval.
        plan_controls=[plan]+([artifacts["tasks"]] if planning_trace and (remediation_units or verification_reapproval) else [])
        scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                     [source, verification]+unit_sources+knowledge_paths,
                     artifacts, plan_controls, registration=registration))
        semantic = plan_check(root, state, {"scope_check": scope})
        self.assertEqual(semantic["outcome"], semantic_outcome, semantic["findings"])
        if planning_trace:
            trace=semantic["planning_trace"]
            self.assertEqual(trace["contract"],"knowledge-planning-trace/v1")
            self.assertEqual(set(trace["sources"]),{"spec","implementation_plan","tasks","verification_plan"})
            self.assertTrue(all(not (root/pair["snapshot"]["ref"]).exists() for pair in trace["sources"].values()))
            spec_path=root/artifacts["spec"]
            original_spec=spec_path.read_bytes()
            try:
                spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"change_required"'))
                refused=plan_check(root,state,{"scope_check":scope})
                self.assertEqual(refused["outcome"],"failed")
                self.assertTrue(any(f["code"]=="planning_trace_invalid" for f in refused["findings"]))
                if not trace_units:
                    # Actual CLI returned-finding path, not just a unit projection.
                    request_ref=save(folder+"w05e-trace-preflight.json",{"scope_check":scope})
                    state_bytes=(root/state_ref).read_bytes()
                    proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                        "--root",str(root),"--state",state_ref,"--phase","core-request-preflight",
                        "--preflight-operation","activation-plan","--core-request",request_ref["ref"],
                        "--expected-state-sha256",sha256(state_bytes)],cwd=root,capture_output=True,text=True,encoding="utf-8")
                    self.assertEqual(proc.returncode,1,proc.stdout+proc.stderr)
                    refusal=json.loads(proc.stdout)
                    self.assertEqual(refusal["findings"],refused["findings"])
                    self.assertEqual(refusal["operation_outcome"]["action"],"correct_planning_trace")
                    self.assertEqual(refusal["operation_outcome"]["recovery_disposition"],"targeted_correction")
                    info=refusal["diagnostics"][0]
                    self.assertEqual(info["code"],"planning_trace_invalid")
                    self.assertEqual(info["operation"],"activation-plan")
                    self.assertFalse(info["retry_safe"])
                    self.assertFalse(info["transition_authorized"])
                    self.assertFalse(refusal["state_mutated"])
                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
            finally:
                spec_path.write_bytes(original_spec)
            self.assertEqual(plan_check(root,state,{"scope_check":scope}),semantic)
            if trace_units:
                plan_path=root/plan
                original_plan=plan_path.read_bytes()
                try:
                    plan_path.write_bytes(original_plan.replace(b"change_ids: [CHG-001]",b"change_ids: [CHG-999]"))
                    wrong_scope=save(folder+"wrong-trace-unit-scope.json",make_scope_check(
                        root,workflow,plan,policy["sha256"],[source,verification]+(knowledge_paths if s6 else []),
                        artifacts,[plan]))
                    wrong=plan_check(root,state,{"scope_check":wrong_scope})
                    self.assertEqual(wrong["outcome"],"failed")
                    self.assertTrue(any(f["code"]=="planning_trace_invalid" for f in wrong["findings"]),wrong)
                finally:
                    plan_path.write_bytes(original_plan)
                self.assertEqual(plan_check(root,state,{"scope_check":scope}),semantic)
        checked = save(folder+"plan-check.json", semantic)
        if active_v6:
            source_state=state["current_state"]
            edge=next(e for e in model(root,name)[1] if e[0]==source_state and e[3]=="PLAN_REVIEW")
            if supplied_plan:
                self.assertEqual(edge[1],"provided_plan_ready")
            decision_value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                "from_state":source_state,"event":edge[1],"to_state":"PLAN_REVIEW","guard":edge[2],
                "rationale":"fixture reviewed scope and declaration","evidence":[checked]}
            before=save(state_ref,state)
            missing=save(folder+"missing-plan-check.json",decision_value)
            with self.assertRaisesRegex(CheckError,"preapproval plan check"):
                publish_transition(root,state_ref,before["sha256"],{"event":edge[1],"target":"PLAN_REVIEW","decision":missing})
            decision_value["plan_check"]=checked
            from knowledge_transition import build_decision
            fields={key:decision_value[key] for key in ("rationale","evidence","plan_check")}
            self.assertEqual(build_decision(root,state,edge[1],"PLAN_REVIEW",fields),decision_value)
            with self.assertRaisesRegex(CheckError,"preapproval plan check"):
                build_decision(root,state,edge[1],"PLAN_REVIEW",{key:value for key,value in fields.items() if key!="plan_check"})
            decision=save(folder+"plan-review-entry.json",decision_value)
            publish_transition(root,state_ref,before["sha256"],{"event":edge[1],"target":"PLAN_REVIEW","decision":decision})
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
            updated=copy.deepcopy(state)
            updated["approval"].update(approved,required=True)
            before=save(state_ref,state)
            publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"ordinary-approval.json",updated)},update=True)
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
        baseline = save(folder+"aggregate.json", capture_v2_baseline(root))
        req = {"plan_check": checked, "baseline": baseline}
        if active_v6:
            substitute=save(folder+"substitute-plan-check.json",semantic)
            with self.assertRaisesRegex(CheckError,"exact plan check presented"):
                bind_checked(root,state,{**req,"plan_check":substitute})
        if planning_trace:
            # A different but structurally valid graph cannot reuse review.
            spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"unchanged"'))
            try:
                with self.assertRaisesRegex(CheckError,"Semantic plan receipt is stale"):
                    bind_checked(root,state,req)
            finally:
                spec_path.write_bytes(original_spec)
        intent = bind_checked(root, state, req)
        self.assertEqual(intent["outcome"], intent_outcome)
        req["intent"] = save(folder+"intent.json", intent["knowledge_intent"])
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        original = save(state_ref, state)
        result = publish_update(root, state_ref, original["sha256"], "bind", req)
        self.assertFalse(result["transition_authorized"])
        persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(persisted["current_state"], "PLAN_REVIEW")
        self.assertEqual(context(root, persisted)[1], intent["knowledge_intent"])
        if planning_trace:
            for pair in trace["sources"].values():
                self.assertEqual((root/pair["snapshot"]["ref"]).read_bytes(),
                                 (root/pair["original"]["ref"]).read_bytes())
            spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"unchanged"'))
            try:
                with self.assertRaisesRegex(CheckError,"Live planning trace differs"):
                    context(root,persisted)
            finally:
                spec_path.write_bytes(original_spec)
        stages = [
            ("PREPARE_CODEBASE", "implementer", "implementer.prepare", "codebase_prepared", "preparation_blocked"),
            ("PRE_IMPLEMENT_TESTING", "tester", "tester.pre", "baseline_ready", "pre_testing_blocked"),
            ("IMPLEMENTATION", "implementer", "implementer.change", "fix_ready" if name=="wf_bug_resolving" else "implementation_ready", "compile_failed"),
            ("REMEDIATION", "implementer", "implementer.change", "remediation_ready", "compile_failed"),
            ("TESTING", "tester", "tester.verify", "tests_passed", "testing_blocked"),
            ("CODE_REVIEW", "code_reviewer", "reviewer.review", "review_accepted", "blocked"),
        ]
        if not lifecycle:
            persisted.update(status="running", history=[], metadata={"raw_context": {"agent_outputs": []}})
        if not active_v6:
            persisted["execution"]["review_cycle"] = 1
        previous = "PLAN_REVIEW"
        def advance(event,target,completion=None,advisor_check=None,revision_decision=None,recovery_resolution=None,admission_refusal=None,cancel_confirmation=None,operational_blocker=None,*,probe_stale_aggregate=False,s6_failure=None):
            nonlocal persisted
            source_state=persisted["current_state"]
            _,edges=model(root,name)
            edge=next(e for e in edges if (e[0],e[1],e[3])==(source_state,event,target))
            # Fixture orchestrator decision, not an authenticated user event.
            decision_value={
                "contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                "from_state":source_state,"event":event,"to_state":target,"guard":edge[2],
                "rationale":"fixture ordinary evaluation","evidence":[checked],
                "approval_ref":persisted["approval"].get("remediation_approval_ref") if source_state=="REMEDIATION_APPROVAL" else persisted["approval"].get("knowledge_approval_ref")}
            if target=="PLAN_REVIEW":
                decision_value["plan_check"]=checked
            if closure_unindexed=="default" and source_state in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","IMPLEMENTATION","TESTING","REMEDIATION","CODE_REVIEW") and recovery_resolution is None:
                refs=persisted["execution"]["project_knowledge"]["boundary_history"]
                if refs:
                    selected=json.loads((root/refs[-1]["ref"]).read_text(encoding="utf-8"))
                    if selected.get("return"):
                        decision_value["evidence"].extend(selected[field] for field in ("return","acceptance","diagnostic"))
            if recovery_resolution is not None:
                decision_value["recovery_resolution"]=recovery_resolution
                decision_value["evidence"].append(recovery_resolution)
            if admission_refusal is not None:
                decision_value["admission_refusal"]=admission_refusal
                decision_value["evidence"].append(admission_refusal)
            if operational_blocker is not None:
                decision_value["operational_blocker"]=operational_blocker
                decision_value["evidence"].extend([operational_blocker,
                    json.loads((root/operational_blocker["ref"]).read_bytes())["diagnostic"]])
            if cancel_confirmation is not None:
                decision_value["cancel_confirmation"]=cancel_confirmation
                decision_value["evidence"].append(cancel_confirmation)
            if s6_failure is not None:
                decision_value["evidence"].extend([s6_failure,
                    persisted["execution"]["project_knowledge"]["boundary_history"][-1]])
            if advisor_check is not None:
                check=save(folder+"advisor-check.json",advisor_check)
                decision_value.update(advisor_check=check,advisor_concern_ids=advisor_check["outstanding"])
                decision_value["evidence"].append(check)
            decision=revision_decision or save(folder+f"decision-{len(persisted['history'])+1}.json",decision_value)
            request={"event":event,"target":target,"decision":decision}
            if completion is not None:
                request["completion"]=completion
            if s6_failure is not None:
                request["completion"]=s6_failure
            before=save(state_ref,persisted)
            if active_v6 and event=="approved" and source_state in ("PLAN_REVIEW","REMEDIATION_APPROVAL"):
                from knowledge_transition import build_decision
                fields={key:decision_value[key] for key in ("rationale","evidence","approval_ref")}
                self.assertEqual(build_decision(root,persisted,event,target,fields),decision_value)
                for value in (checked,None):
                    with self.assertRaisesRegex(CheckError,"permitted only on entry"):
                        build_decision(root,persisted,event,target,{**fields,"plan_check":value})
                    bad=save(folder+"extra-plan-check.json",{**decision_value,"plan_check":value})
                    with self.assertRaisesRegex(CheckError,"permitted only on entry"):
                        publish_transition(root,state_ref,before["sha256"],{**request,"decision":bad})
                    self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
            if active_v6 and target=="COMPLETED":
                misplaced=save(folder+"misplaced-completion.json",{**decision_value,"completion":completion})
                with self.assertRaisesRegex(CheckError,"belongs to the transition request"):
                    publish_transition(root,state_ref,before["sha256"],{**request,"decision":misplaced})
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                bad={key:value for key,value in request.items() if key!="completion"}
                with self.assertRaises(CheckError) as caught:
                    publish_transition(root,state_ref,before["sha256"],bad)
                self.assertEqual(caught.exception.code,"request_field_required")
                self.assertEqual(caught.exception.path,"$.completion")
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
            if (full_matrix or captured_units=="same_side") and source_state=="IMPLEMENTATION" and event=="implementation_ready":
                if probe_stale_aggregate:
                    self.assertEqual(captured_units,"same_side")
                    # CR-CAND-01 / RT-32: inject drift only after the
                    # actual aggregate gate and candidate state staging.
                    # The real publisher must refuse without committing
                    # state or history; then the normal lost-ack test runs.
                    from knowledge_transition import _temporary as stage_transition
                    accepted_path=root/expanded_source
                    original_source=accepted_path.read_bytes()
                    original_state=(root/state_ref).read_bytes()
                    self.assertEqual(sha256(original_state),before["sha256"])
                    injected=[]
                    def drift_after_stage(parent,raw):
                        staged=stage_transition(parent,raw)
                        accepted_path.write_bytes(original_source+b"# RT32 injected stale unit\n")
                        injected.append(True)
                        return staged
                    refusal=None
                    try:
                        with patch("knowledge_transition._temporary",side_effect=drift_after_stage):
                            try:
                                publish_transition(root,state_ref,before["sha256"],request)
                            except CheckError as error:
                                refusal=error
                        self.assertEqual(injected,[True],str(refusal))
                        observed_state=(root/state_ref).read_bytes()
                        observed=json.loads(observed_state)
                        self.assertTrue(observed_state==original_state,
                            f"CR-CAND-01: state changed to {observed['current_state']}; "
                            f"history delta={len(observed['history'])-len(persisted['history'])}")
                        self.assertIsNotNone(refusal,"CR-CAND-01: missing stale evidence refusal")
                        self.assertRegex(str(refusal),"Accepted execution unit evidence is stale")
                    finally:
                        accepted_path.write_bytes(original_source)
                # RT-32: successful stage CAS with lost acknowledgement.
                # Reload and inspect the persisted transition; do not rebase
                # and publish a second event.
                with patch("knowledge_transition._sync_dir",side_effect=OSError("stage post-CAS fault")):
                    with self.assertRaisesRegex(OSError,"stage post-CAS fault"):
                        publish_transition(root,state_ref,before["sha256"],request)
                observed=(root/state_ref).read_bytes()
                published=json.loads(observed)
                self.assertEqual(published["current_state"],target)
                self.assertEqual(len(published["history"]),len(persisted["history"])+1)
                self.assertEqual(published["history"][-1]["ordinary_decision"],request["decision"])
                for digest in (before["sha256"],sha256(observed)):
                    with self.assertRaises(CheckError):
                        publish_transition(root,state_ref,digest,request)
                    self.assertEqual((root/state_ref).read_bytes(),observed)
                persisted=published
                return
            elif s6_failure is not None or s6 and target=="COMPLETED" or "slot_attempts" in (limits or {}) and target=="TESTING":
                result=self._host_testing_publication(root,state_ref,workflow,before["sha256"],request,
                                                      len(persisted["history"]))
            else:
                result=publish_transition(root,state_ref,before["sha256"],request)
            self.assertEqual(result["publication_status"],"committed")
            self.assertEqual(result["state_sha256"],sha256((root/state_ref).read_bytes()))
            self.assertFalse(result["transition_authorized"])
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(persisted["current_state"],target)
            if limits is not None:
                warned=[]
                if target=="TESTING" and source_state=="BLOCKED":
                    self.assertEqual(persisted["testing"]["cycle"],testing_entries[-1],"resume must not add a cycle")
                    testing_resumes.append(persisted["testing"]["cycle"])
                elif target=="TESTING":
                    cycle=persisted["testing"]["cycle"]
                    testing_entries.append(cycle)
                    if cycle>ceilings["testing_max_cycles"]:
                        warned=[f"Testing cycle {cycle} exceeds testing.max_cycles={ceilings['testing_max_cycles']}."]
                _assert_warnings(self,result,*warned)
        def rebind(*, expanded=False):
            nonlocal persisted, req, checked, intent
            previous=req["intent"]
            migration_step=len(persisted["execution"]["project_knowledge"]["intent_provenance"])
            pre_reapproving=bool(capture_pre_revision and not expanded)
            suffix="-"+str(migration_step) if capture_pre_revision or direct_revisions>1 else ""
            prior_check=req["plan_check"]
            paths=[source,verification]+unit_sources+knowledge_paths+([remediation_source] if expanded else [])
            registration=None
            revised_text=plan_text+"\n# Revised fixture plan\n"*(migration_step if direct_revisions>1 else 1)
            if pre_reapproving:
                revised_text=revised_text.replace("change_ids: [CHG-001]",
                                                  f"change_ids: [CHG-{100-migration_step:03d}]")
            elif unit_revision:
                revised_text=revised_text.replace("unit_id: TASK-001",
                    "unit_id: UNIT-002" if planning_trace else "unit_id: TASK-002")
            if expanded and capture=="no-capture":
                revised_text=revised_text.replace(f"paths: [{source}, {verification}]",
                    f"paths: [{source}, {verification}, {expanded_source}]")
            if expanded and planning_trace:
                self.assertTrue(remediation_units)
                # Preserve the existing trace, adding a new CHG and TASK
                # for the newly approved remediation-only path.
                old_change={"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":s6_owned}
                new_change={"id":"CHG-002","action":"modify","requirement_refs":["REQ-001"],"paths":[expanded_source]}
                original_trace=trace_doc({"change_map":[old_change]})
                self.assertIn(original_trace,revised_text)
                revised_text=revised_text.replace(original_trace,trace_doc({"change_map":[old_change,new_change]}))
                task_ref=persisted["artifacts"]["tasks"]
                original_tasks=(root/task_ref).read_bytes()
                from knowledge_plan_trace import declaration
                task_data=declaration(original_tasks,"tasks")
                task_data["tasks"].append({"id":"TASK-004","state":"REMEDIATION","role":"implementer",
                    "paths":[expanded_source],"change_refs":["CHG-002"],"verification_refs":[],"pre_obligation_refs":[]})
                ws.write(task_ref,trace_doc({"tasks":task_data["tasks"]}))
            ws.write(plan,revised_text)
            revision_request={}
            revised_controls=list(plan_controls)
            if verification_reapproval:
                import difflib
                import stat
                from knowledge_plan_trace import declaration
                from knowledge_core import pointer as revision_pointer
                vp=persisted["artifacts"]["verification_plan"]
                prior=revision_pointer(root,workflow,req["plan_check"])
                original=prior["verification_revision_identity"]
                old_raw=(root/vp).read_bytes()
                old_vp=declaration(old_raw,"verification_plan")["verification_plan"]
                new_vp=copy.deepcopy(old_vp)
                new_vp["cases"].append({"id":"VP-002","mandatory":False,"requirement_refs":["REQ-002"]})
                new_raw=trace_doc({"verification_plan":new_vp}).encode("utf-8")
                (root/vp).write_bytes(new_raw)
                # Extend the accountable POST task, never alter the protected
                # PRE observation/case or its approved mapping.
                task_path=persisted["artifacts"]["tasks"]
                task_data=declaration((root/task_path).read_bytes(),"tasks")
                next(row for row in task_data["tasks"] if row["id"]=="TASK-003")["verification_refs"].append("VP-002")
                ws.write(task_path,trace_doc({"tasks":task_data["tasks"]}))
                def projection_ref(label,raw,graph):
                    return save(folder+label+".json",{"source":{"path":vp,"sha256":sha256(raw)},
                        "verification_plan":graph})
                proposed_ref=folder+"vp-revision-proposed.bin"
                (root/proposed_ref).write_bytes(new_raw)
                diff="".join(difflib.unified_diff(old_raw.decode("utf-8-sig").splitlines(keepends=True),
                    new_raw.decode("utf-8-sig").splitlines(keepends=True),fromfile=vp+" (before)",tofile=vp+" (after)"))
                proposal={"contract":"knowledge-verification-revision/v1","workflow_id":workflow,
                    "prior_intent":previous,"prior_plan_check":req["plan_check"],"path":vp,
                    "original":original["snapshot"],"proposed":{"ref":proposed_ref,"sha256":sha256(new_raw)},
                    "mode":stat.S_IMODE((root/vp).stat().st_mode),"diff_digest":sha256(diff.encode("utf-8")),
                    "before_projection":projection_ref("vp-revision-before",old_raw,old_vp),
                    "after_projection":projection_ref("vp-revision-after",new_raw,new_vp)}
                draft=save(folder+"vp-revision-draft.json",{**proposal,"approval":None})
                before=(root/state_ref).read_bytes()
                preview=plan_check(root,persisted,{"scope_check":prior["scope_check"],"verification_revision":draft})
                self.assertEqual(preview["outcome"],"verification_revision_approval_required")
                self.assertEqual(preview["verification_revision"]["added"],["VP-002"])
                self.assertFalse(preview["transition_authorized"])
                self.assertEqual((root/state_ref).read_bytes(),before)
                def approve_revision(label,value):
                    approval=save(folder+label+"-approval.json",{
                        "contract":"knowledge-verification-revision-approval/v1",
                        "confirmed":True,"approval_ref":"user-approval:fixture-"+label,"proposal":value})
                    return save(folder+label+".json",{**value,"approval":approval})
                approved_revision=approve_revision("vp-revision",proposal)
                forged=copy.deepcopy(new_vp)
                forged["cases"][0]["mandatory"]=False
                forged_revision=approve_revision("vp-forged-projection",{**proposal,
                    "after_projection":projection_ref("vp-forged-after",new_raw,forged)})
                revised_controls.append(vp)
                with self.assertRaisesRegex(CheckError,"projection differs from authoritative versioned verification rows"):
                    make_scope_check(root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],
                        revised_controls,verification_revision=forged_revision,revision_state=persisted)
                self.assertEqual((root/state_ref).read_bytes(),before)
                revision_request={"verification_revision":approved_revision}
            scope=save(folder+"revised-scope"+suffix+".json",make_scope_check(root,workflow,plan,policy["sha256"],
                paths,persisted["artifacts"],revised_controls,registration=registration,
                verification_revision=revision_request.get("verification_revision"),revision_state=persisted))
            semantic=plan_check(root,persisted,{"scope_check":scope,**revision_request})
            self.assertEqual(semantic["outcome"],semantic_outcome,semantic)
            if verification_reapproval:
                self.assertEqual(semantic["verification_revision"]["added"],["VP-002"])
                self.assertEqual(semantic["verification_revision"]["removed"],[])
                self.assertEqual(semantic["verification_revision"]["changed"],[])
                self.assertEqual(semantic["verification_revision"]["evidence"],approved_revision)
            if expanded and (remediation_units or capture_post_revision):
                from knowledge_execution_units import POST_UNIT_REVISION_CONTRACT
                proof=semantic["unit_revision"]
                self.assertEqual(proof["contract"],POST_UNIT_REVISION_CONTRACT)
                self.assertEqual(proof["previous_intent"],previous)
                self.assertEqual(proof["projection_digest"],proof["prior_projection_digest"])
                self.assertEqual(set(proof["aggregate"]["unit_receipts"]),
                                 ({"TASK-001","TASK-002","TASK-003"} if captured_units=="post_shared"
                                  else {"TASK-001","TASK-002"}) if capture_post_revision else {"TASK-001"})
                original=(root/plan).read_bytes()
                before=(root/state_ref).read_bytes()
                try:
                    changed=original.replace(b"change_ids: [CHG-001]",b"change_ids: [CHG-097]")
                    self.assertNotEqual(changed,original)
                    (root/plan).write_bytes(changed)
                    wrong_scope=save(folder+"wrong-remediation-unit-scope.json",make_scope_check(
                        root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],plan_controls))
                    wrong=plan_check(root,persisted,{"scope_check":wrong_scope})
                    self.assertEqual(wrong["outcome"],"failed",wrong)
                    self.assertIn("execution_unit_revision_unsupported",[f["code"] for f in wrong["findings"]])
                    self.assertEqual((root/state_ref).read_bytes(),before)
                finally:
                    (root/plan).write_bytes(original)
                self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
                if planning_trace:
                    # A structurally valid trace that rewrites the old CHG
                    # action under the new approval must still refuse.
                    try:
                        changed=original.replace(b'"action": "modify"',b'"action": "create"',1)
                        self.assertNotEqual(changed,original)
                        (root/plan).write_bytes(changed)
                        changed_scope=save(folder+"rewritten-completed-trace-scope.json",make_scope_check(
                            root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],plan_controls))
                        refused=plan_check(root,persisted,{"scope_check":changed_scope})
                        self.assertEqual(refused["outcome"],"failed",refused)
                        self.assertTrue(any(f["code"]=="planning_trace_invalid" and
                            "cannot rewrite completed trace ownership" in f["detail"] for f in refused["findings"]),refused)
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    finally:
                        (root/plan).write_bytes(original)
                    self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
                from knowledge_core import closed, pointer
                from knowledge_execution_units import post_unit_revision
                k=persisted["execution"]["project_knowledge"]
                prior_plan_ref=k["plan_check"]
                prior_intent=pointer(root,workflow,previous)
                prior_plan=pointer(root,workflow,prior_plan_ref)
                records=closed(root,workflow,k)
                def retained_revision():
                    return post_unit_revision(root,persisted,previous,prior_plan_ref,
                        prior_intent,prior_plan,semantic,records,
                        entry=len(persisted["history"]))
                self.assertEqual(retained_revision(),proof)
                source_path=root/source
                original_source=source_path.read_bytes()
                try:
                    source_path.write_bytes(original_source+b"\n# stale unit bytes\n")
                    # The aggregate binder refuses the unreconciled delta
                    # before the unit-specific freshness check is reached.
                    with self.assertRaises(CheckError) as caught:
                        plan_check(root,persisted,{"scope_check":scope})
                    self.assertEqual(caught.exception.code,"revision_unreconciled_delta")
                    # Independently verify the narrower retained-unit guard,
                    # without disabling or mocking the earlier binder.
                    with self.assertRaisesRegex(CheckError,"snapshot is stale"):
                        retained_revision()
                    self.assertEqual((root/state_ref).read_bytes(),before)
                finally:
                    source_path.write_bytes(original_source)
                self.assertEqual(retained_revision(),proof)
                self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
            checked=save(folder+"revised-plan-check"+suffix+".json",semantic)
            req={"plan_check":checked,"baseline":baseline}
            if expanded and active_v6:
                approved=copy.deepcopy(persisted)
                approved["approval"].update(remediation_status="approved",requested_remediation_scope=[remediation_source],
                    approved_remediation_scope=[remediation_source],remediation_approval_ref="fixture-remediation-approval",
                    knowledge_approval_ref="fixture-remediation-approval")
                with self.assertRaisesRegex(CheckError,"previously presented plan check"):
                    ordinary_update(approved,"missing-remediation-plan-check")
                simultaneous=copy.deepcopy(approved)
                simultaneous["approval"]["remediation_plan_check"]=checked
                with self.assertRaisesRegex(CheckError,"while approval is pending"):
                    ordinary_update(simultaneous,"simultaneous-remediation-approval")
                presented=copy.deepcopy(persisted)
                presented["approval"]["requested_remediation_scope"]=[remediation_source]
                presented["approval"]["remediation_plan_check"]=checked
                ordinary_update(presented,"presented-remediation-plan")
                # Rebuild from the state that now carries the presented check, then apply only approval fields and the new pins.
                approved=copy.deepcopy(persisted)
                approved["approval"].update(remediation_status="approved",requested_remediation_scope=[remediation_source],
                    approved_remediation_scope=[remediation_source],remediation_approval_ref="fixture-remediation-approval",
                    knowledge_approval_ref="fixture-remediation-approval",
                    approved_plan_artifacts=current_plan_pins(persisted))
                ordinary_update(approved,"checked-remediation-approval")
                substitute=save(folder+"substitute-remediation-check.json",semantic)
                with self.assertRaisesRegex(CheckError,"exact presented plan check"):
                    bind_checked(root,persisted,{**req,"plan_check":substitute})
            if unit_revision and not expanded:
                self.assertIn("unit_revision",semantic)
                proof=semantic["unit_revision"]
                self.assertEqual(proof["previous_intent"],previous)
                self.assertNotEqual(proof["prior_projection_digest"],proof["projection_digest"])
                if pre_reapproving and migration_step>1:
                    old_proof=json.loads((root/prior_check["ref"]).read_bytes())["unit_revision"]
                    self.assertGreater(proof["closed_count"],old_proof["closed_count"])
                advance("plan_ready","PLAN_REVIEW")
                stale_approval=copy.deepcopy(persisted)
                stale_approval["approval"].update(status="approved",required=True,
                    knowledge_approval_ref=json.loads((root/previous["ref"]).read_bytes())["approval_ref"])
                with self.assertRaisesRegex(CheckError,"new explicit approval"):
                    bind_checked(root,stale_approval,req)
                approved=copy.deepcopy(persisted)
                approved["approval"].update(status="approved",required=True,
                    knowledge_approval_ref="fixture-unit-reapproval"+suffix,
                    approved_plan_artifacts=current_plan_pins(persisted))
                ordinary_update(approved,"unit-reapproval"+suffix)
            if not expanded and not unit_revision:
                # Without an exact ordinary revision decision, both legacy
                # and traced plans must reject reuse of the prior approval.
                # The trace guard runs before the legacy binder.
                before=(root/state_ref).read_bytes()
                if planning_trace:
                    with self.assertRaisesRegex(CheckError,"Same approval cannot change approved planning trace") as denied:
                        bind_checked(root,persisted,req)
                    self.assertEqual(denied.exception.code,"planning_trace_invalid")
                else:
                    with self.assertRaisesRegex(CheckError,"requires new explicit approval"):
                        bind_checked(root,persisted,req)
                self.assertEqual((root/state_ref).read_bytes(),before)
                edge=next(e for e in model(root,name)[1] if
                          (e[0],e[1],e[3])==(persisted["current_state"],"plan_revision_ready","PRE_IMPLEMENT_TESTING"))
                revision_value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                    "from_state":persisted["current_state"],"event":"plan_revision_ready",
                    "to_state":"PRE_IMPLEMENT_TESTING","guard":edge[2],"entry_sequence":len(persisted["history"]),
                    "approval_ref":persisted["approval"]["knowledge_approval_ref"],
                    "rationale":"fixture same approved behavior, public contract and scope; no preparation",
                    "evidence":[previous,checked,persisted["execution"]["project_knowledge"]["boundary_history"][-1],
                                persisted["history"][-1]["ordinary_decision"]]}
                stale=save(folder+"stale-revision-decision"+suffix+".json",{**revision_value,"entry_sequence":0})
                with self.assertRaisesRegex(CheckError,"exact ordinary revision decision"):
                    bind_checked(root,persisted,{**req,"revision_decision":stale})
                req["revision_decision"]=save(folder+"direct-revision-decision"+suffix+".json",revision_value)
                if planning_trace:
                    # A valid alternate normalized change graph within the same
                    # writable paths still needs a new ordinary approval.
                    original=(root/plan).read_bytes()
                    before=(root/state_ref).read_bytes()
                    try:
                        changed=original.replace(b'"action": "modify"',b'"action": "create"')
                        self.assertNotEqual(changed,original)
                        (root/plan).write_bytes(changed)
                        alternate_scope=save(folder+"alternate-trace-scope.json",make_scope_check(
                            root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],[plan]))
                        alternate=plan_check(root,persisted,{"scope_check":alternate_scope})
                        self.assertEqual(alternate["outcome"],"not_enabled",alternate)
                        self.assertNotEqual(alternate["planning_trace"]["graph_digest"],
                                            semantic["planning_trace"]["graph_digest"])
                        alternate_check=save(folder+"alternate-trace-check.json",alternate)
                        alternate_decision=save(folder+"alternate-trace-decision.json",
                            {**revision_value,"evidence":[alternate_check if ref==checked else ref
                                                       for ref in revision_value["evidence"]]})
                        with self.assertRaisesRegex(CheckError,"Same approval cannot change approved planning trace") as denied:
                            bind_checked(root,persisted,{**req,"plan_check":alternate_check,
                                                       "revision_decision":alternate_decision})
                        self.assertEqual(denied.exception.code,"planning_trace_invalid")
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    finally:
                        (root/plan).write_bytes(original)
                    self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
            if planning_trace:
                if expanded or verification_reapproval:
                    self.assertNotEqual(semantic["planning_trace"]["graph_digest"],trace["graph_digest"])
                    self.assertNotEqual(semantic["planning_trace"]["sources"]["tasks"]["snapshot"],
                                        trace["sources"]["tasks"]["snapshot"])
                else:
                    self.assertEqual(semantic["planning_trace"]["graph_digest"],trace["graph_digest"])
                self.assertNotEqual(semantic["planning_trace"]["sources"]["implementation_plan"]["snapshot"],
                                    trace["sources"]["implementation_plan"]["snapshot"])
            intent=bind_checked(root,persisted,req)
            self.assertEqual(intent["outcome"],intent_outcome)
            self.assertEqual(intent["knowledge_intent"]["previous_intent_digest"],previous["sha256"])
            req["intent"]=save(folder+"revised-intent"+suffix+".json",intent["knowledge_intent"])
            before=save(state_ref,persisted)
            direct_bind="revision_decision" in req
            prior_state=copy.deepcopy(persisted)
            if direct_bind:
                # Ordinary publication and a stale decision never carry the digest substitution.
                ordinary=copy.deepcopy(persisted)
                for pin in ordinary["approval"]["approved_plan_artifacts"]:
                    if pin["path"]==plan:
                        pin["sha256"]=sha256((root/plan).read_bytes())
                before_bytes=(root/state_ref).read_bytes()
                with self.assertRaises((CheckError,_knowledge_operations.OperationError)):
                    ordinary_update(ordinary,"ordinary-plan-digest-substitution")
                self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                with self.assertRaises((CheckError,_knowledge_operations.OperationError)):
                    publish_update(root,state_ref,before["sha256"],"bind",{**req,"revision_decision":stale})
                self.assertEqual((root/state_ref).read_bytes(),before_bytes)
            try:
                if recover_bind and direct_bind:
                    # The bind dies after its plan ref transaction; a fresh operation finishes it.
                    import knowledge_snapshot
                    class _BindCrash(RuntimeError):
                        pass
                    reserved=f"{workflow}:revision-bind{suffix}"
                    with patch.object(knowledge_snapshot,"_settle_plan",side_effect=_BindCrash("after plan ref")):
                        with self.assertRaises(_BindCrash):
                            _submit_request(root,workflow,before["sha256"],reserved,"bind",req)
                    recovered=_submit_request(root,workflow,sha256((root/state_ref).read_bytes()),
                                              reserved+"-recover","bind",req)
                    self.assertEqual(recovered["status"],"committed",recovered)
                else:
                    publish_update(root,state_ref,before["sha256"],"bind",req)
            except _knowledge_operations.OperationError as refusal:
                if not direct_bind:
                    raise
                self.fail("a verified direct PRE revision bind must advance the same plan digest atomically, refused: "
                          f"{refusal.code}: {refusal}")
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            if direct_bind:
                old={pin["path"]:pin["sha256"] for pin in prior_state["approval"]["approved_plan_artifacts"]}
                new={pin["path"]:pin["sha256"] for pin in persisted["approval"]["approved_plan_artifacts"]}
                self.assertEqual(set(new),set(old))
                self.assertEqual([path for path in new if new[path]!=old[path]],[plan],
                                 "only the same-path implementation plan digest advances")
                self.assertEqual(new[plan],sha256((root/plan).read_bytes()))
                self.assertEqual({k:v for k,v in persisted["approval"].items() if k!="approved_plan_artifacts"},
                                 {k:v for k,v in prior_state["approval"].items() if k!="approved_plan_artifacts"})
            self.assertEqual(context(root,persisted)[1],intent["knowledge_intent"])
            if pre_reapproving:
                self.assertEqual(intent["knowledge_intent"]["previous_result_digest"],proof["previous_result"]["sha256"])
            if expanded and (remediation_units or capture_post_revision):
                self.assertEqual(intent["knowledge_intent"]["baseline_digest"],baseline["sha256"])
                self.assertEqual(intent["knowledge_intent"]["previous_result_digest"],proof["previous_result"]["sha256"])
                if capture_post_revision:
                    self.assertEqual(intent["knowledge_intent"]["declaration"],prior_intent["declaration"])
                    from knowledge_execution_units import verify_post_unit_intent
                    forged=copy.deepcopy(intent["knowledge_intent"])
                    forged["transition_registry_digest"]="0"*64
                    with self.assertRaisesRegex(CheckError,"the last reconciled registry"):
                        verify_post_unit_intent(root,prior_intent,forged,semantic)

        def current_plan_pins(state):
            """Explicit reapproval pins the exact newly presented checked package, never the prior approval's bytes."""
            return [{"path":state["artifacts"][slot],"sha256":sha256((root/state["artifacts"][slot]).read_bytes())}
                    for slot in ("implementation_plan","spec","tasks","verification_plan")]

        def host_cancel(label):
            """Real cancellation: host `cancel` with a fresh retained user decision (ordinary publication refuses it)."""
            nonlocal persisted
            consent=_user_decision(root,workflow,label)
            cancelled=_submit_request(root,workflow,sha256((root/state_ref).read_bytes()),
                f"{workflow}:{label}-host-cancel","cancel",{"user_decision_ref":consent})
            self.assertEqual(cancelled["status"],"committed",cancelled)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(persisted["current_state"],"CANCELLED")
            return consent

        def ordinary_update(candidate,label):
            nonlocal persisted
            before=save(state_ref,persisted)
            publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+label+".json",candidate)},update=True)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))

        def stage_tool(action, *args, expected=0):
            code, stdout, stderr = run_tester_stage([
                action, "--root", str(root), "--workflow-id", workflow,
                *(() if active_v6 else ("--candidate-v6",)), *args])
            self.assertEqual(code, expected, stdout + stderr)
            return json.loads(stdout)

        if lifecycle:
            rem_stage=next(stage for stage in stages if stage[0]=="REMEDIATION")
            test_stage=next(stage for stage in stages if stage[0]=="TESTING")
            review_stage=next(stage for stage in stages if stage[0]=="CODE_REVIEW")
            stages=[stage for stage in stages if stage[0]!="REMEDIATION" and (preparation or stage[0]!="PREPARE_CODEBASE")]
            if remediation:
                if not advisor_only:
                    stages[-1]=("CODE_REVIEW","code_reviewer","reviewer.review","findings_found","blocked")
                stages+=([rem_stage] if remediation=="production" else [])+[test_stage,review_stage]
            if resume:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="IMPLEMENTATION")
                stages.insert(idx,("IMPLEMENTATION","implementer","implementer.change","blocked","compile_failed"))
            if revision:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="PRE_IMPLEMENT_TESTING")
                stages[idx:idx]=[("PRE_IMPLEMENT_TESTING","tester","tester.pre",
                    "spec_or_scope_change_required","pre_testing_blocked")] * (int(capture_pre_revision) or direct_revisions)
            before=save(state_ref,persisted)
            invalid=copy.deepcopy(persisted)
            invalid["current_state"]="IMPLEMENTATION"
            req_update={"candidate":save(folder+"invalid-update.json",invalid)}
            with self.assertRaisesRegex(CheckError,"cannot change"):
                publish_transition(root,state_ref,before["sha256"],req_update,update=True)
            self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
            for key in ("cycle","max_cycles"):
                invalid=copy.deepcopy(persisted)
                invalid["testing"][key]+=1
                with self.assertRaisesRegex(CheckError,"testing cycle or budget"):
                    publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"invalid-budget-"+key+".json",invalid)},update=True)
            ordinary=copy.deepcopy(persisted)
            ordinary["metadata"]["additional_context"]["notes"].append("fixture ordinary update")
            req_update={"candidate":save(folder+"ordinary-update.json",ordinary)}
            result=publish_transition(root,state_ref,before["sha256"],req_update,update=True)
            self.assertEqual(result["outcome"],"ordinary_updated")
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            advance("approved","PREPARE_CODEBASE" if preparation else "PRE_IMPLEMENT_TESTING")
        visits={}
        first_post=None
        explicit_pre=None
        explicit_final=None
        # S6: rows appended after a missing-knowledge refusal take their per-visit directives from here.
        s6_queue={}
        s6_refs=[]
        def s6_row(row, **directive):
            stages.append(row)
            s6_queue.setdefault(row[0],[]).append(directive)
        def s6_text(path, linked):
            if path not in knowledge_paths:
                return "fixture "+path+" remediation"+("" if linked is True else f" {linked}")+"\n"
            if path==INDEX:
                return INDEX_HEAD+f"| {REFUND} | {doc} | {sources} |\n"
            history=(" [history](../../../.agents/plans/b07/)" if linked is True else
                     f" Text {linked}." if linked else "")
            return f"# Refund fixture\n\nChange {workflow}.{history}\n"
        def s6_core_complete(missing_paths):
            """Real `core-complete` CLI: read-only, exit 1 with exactly the missing paths; returns the pinned JSON."""
            before=(root/state_ref).read_bytes()
            proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                "--root",str(root),"--state",state_ref,"--phase","core-complete"],cwd=root,
                capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(proc.returncode,1,proc.stdout+proc.stderr)
            output=json.loads(proc.stdout)
            self.assertEqual(output["outcome"],"failed",output)
            self.assertFalse(output["transition_authorized"])
            self.assertEqual({item["path"] for item in output["findings"]},set(missing_paths),output["findings"])
            self.assertTrue(all(item["capability"]==REFUND for item in output["findings"]),output["findings"])
            self.assertEqual((root/state_ref).read_bytes(),before)
            receipt={key:value for key,value in output.items() if key not in ("operation_outcome","diagnostics")}
            return receipt,save(folder+f"completion-s6-{len(s6_refs)+1}.json",receipt)
        def s6_refused_publications(receipt, failure_ref):
            """B1.2: no substitute for the exact findings_found -> REMEDIATION publication changes state."""
            nonlocal persisted
            # The separate host `complete` action may not pin the real failed receipt either.
            state_sha=save(state_ref,persisted)["sha256"]
            with self.subTest(s6_publication="complete-action"):
                with self.assertRaisesRegex(_knowledge_operations.OperationError,"or is not successful"):
                    _submit_request(root,workflow,state_sha,f"{workflow}:s6-complete-{len(s6_refs)+1}",
                                    "complete",{"completion":failure_ref})
                after=json.loads((root/state_ref).read_bytes())
                self.assertEqual({k:v for k,v in after.items() if k!="operation_head"},
                                 {k:v for k,v in persisted.items() if k!="operation_head"})
                persisted=after
            state_sha=save(state_ref,persisted)["sha256"]
            review_ref=persisted["execution"]["project_knowledge"]["boundary_history"][-1]
            round_prefix=folder+f"s6-{len(s6_refs)+1}-"
            def probe(label, target="REMEDIATION", event="findings_found", completion=failure_ref,
                      evidence=None, **extra):
                edge=next(e for e in model(root,name)[1] if (e[0],e[1],e[3])==("CODE_REVIEW",event,target))
                value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                    "from_state":"CODE_REVIEW","event":event,"to_state":target,"guard":edge[2],
                    "rationale":"fixture S6 probe "+label,
                    "evidence":[checked,completion,review_ref] if evidence is None else evidence,
                    "approval_ref":persisted["approval"].get("knowledge_approval_ref"),**extra}
                request={"event":event,"target":target,"completion":completion,
                         "decision":save(round_prefix+label+"-decision.json",value)}
                with self.subTest(s6_publication=label):
                    with self.assertRaises((CheckError,_knowledge_operations.OperationError)):
                        publish_transition(root,state_ref,state_sha,request)
                    self.assertEqual(sha256((root/state_ref).read_bytes()),state_sha)
            def forged(label, **change):
                return save(round_prefix+"forged-"+label+".json",{**receipt,**change})
            probe("pass-receipt",target="COMPLETED",event="review_accepted")
            probe("forged-pass",completion=forged("pass",outcome="passed",findings=[]))
            probe("snapshot-error",completion=forged("snapshot",findings=receipt["findings"]+[
                {"code":"review_snapshot_mismatch","capability":None,"path":None,"detail":"forged"}]))
            probe("wrong-cycle",completion=forged("cycle",review_cycle=receipt["review_cycle"]+1))
            probe("wrong-report",completion=forged("report",review_report_sha256="0"*64))
            probe("without-failure-pointer",evidence=[checked,review_ref])
            probe("without-review-pointer",evidence=[checked,failure_ref])
            probe("to-testing",target="TESTING")
            probe("to-approval",target="REMEDIATION_APPROVAL")
            check={"workflow_id":workflow,"mode":"checkpoint","status":"needs_resolution",
                   "problems":[],"outstanding":["advisor-concern-1"]}
            advisor=save(round_prefix+"advisor-check.json",check)
            with patch("knowledge_transition.verify_advisor_after_review",return_value=check):
                probe("advisor-substitute",evidence=[checked,failure_ref,review_ref,advisor],
                      advisor_check=advisor,advisor_concern_ids=check["outstanding"])
            for old in s6_refs:
                probe("earlier-receipt",completion=old)
        def s6_selector(missing_paths):
            """The open repair set at this history prefix, and the one writer-scope rule built on it."""
            from knowledge_core import closed
            import knowledge_transition_history as transition_history
            from knowledge_core import effective_pass
            from knowledge_transition_history import missing_knowledge_repair, repair_scope
            records=closed(root,workflow,persisted["execution"]["project_knowledge"])
            if missing_paths is None:
                self.assertIsNone(missing_knowledge_repair(root,persisted,records))
                return
            expected=sorted(missing_paths)
            self.assertEqual(missing_knowledge_repair(root,persisted,records),expected)
            # One pass verifies the review edge once, however many attempts read it; approval is still checked.
            with effective_pass(), patch.object(transition_history,"verify_missing_knowledge",
                    wraps=transition_history.verify_missing_knowledge) as verified:
                missing_knowledge_repair(root,persisted,records)
                first=verified.call_count
                self.assertGreater(first,0)
                missing_knowledge_repair(root,persisted,records)
                self.assertEqual(verified.call_count,first)
                lacking=copy.deepcopy(persisted)
                lacking["approval"]["approved_scope"]=[source]
                with self.assertRaises(CheckError):
                    missing_knowledge_repair(root,lacking,records)
            # Built history: a blocked review gives no verdict, so the repair set survives it.
            blocked=copy.deepcopy(persisted)
            blocked["history"].append({**blocked["history"][-1],"from_state":"CODE_REVIEW","event":"blocked",
                                       "to_state":"BLOCKED"})
            self.assertEqual(missing_knowledge_repair(root,blocked,records),expected)
            # Debt remediation writes exactly its receipt union, inside the repair set.
            narrow=[INDEX]
            self.assertEqual(repair_scope(root,persisted,records,narrow,remediation_paths=narrow),narrow)
            for label,scope,union,message in (
                    ("wider than the debt",[INDEX,doc],narrow,"must write exactly"),
                    ("other file than the debt",[doc],narrow,"must write exactly"),
                    ("debt outside the repair",[source],[source],"must stay inside")):
                with self.subTest(s6_debt=label), self.assertRaisesRegex(CheckError,message):
                    repair_scope(root,persisted,records,scope,remediation_paths=union)
            if len(expected)>1:
                with self.subTest(s6_debt="narrow without a debt arm"), self.assertRaisesRegex(
                        CheckError,"must write exactly"):
                    repair_scope(root,persisted,records,narrow)
        def s6_failed_repair(request, directive):
            """B4: after a verified `failed` report the repair may also write approved code (option A)."""
            from knowledge_core import closed, pointer
            from knowledge_execution_units import dispatch_fields
            from knowledge_transition_history import repair_scope
            k=persisted["execution"]["project_knowledge"]
            records=closed(root,workflow,k)
            failed=records[-1][1]
            delivery=pointer(root,workflow,failed["receipt"])["tester_delivery"]
            snapshot=root/next(pair["snapshot"] for pair in failed["artifact_snapshots"]
                               if pair["original"]==delivery)["ref"]
            state_bytes=(root/state_ref).read_bytes()
            try:
                wide=prepare(root,persisted,request)
            except CheckError as error:
                self.fail("rule A: code refused after a failed report: "+str(error))
            self.assertEqual(sorted(wide["boundary"]["allowed_paths"]),sorted(request["allowed_paths"]))
            # The retained report decides, never the replaceable live alias.
            alias=root/(folder+"test-report.json")
            live=alias.read_bytes()
            def replay():
                # Retained-evidence replay of the repair scope, before and after the live alias changes.
                expected=repair_scope(root,persisted,records,request["allowed_paths"])
                self.assertEqual(sorted(expected),sorted(request["allowed_paths"]))
                self.assertEqual(repair_scope(root,persisted,records,request["allowed_paths"],historical=True),expected)
                self.assertEqual(prepare(root,persisted,request)["boundary"]["allowed_paths"],
                                 wide["boundary"]["allowed_paths"])
            replay()
            # Direct comparison on retained evidence: resolution already refuses a report from another
            # cycle, so this state is built by repinning every hash from the report up to the resolution.
            from knowledge_artifact_history import manifest, retain_bytes
            from knowledge_transition_history import _failed_test_returned
            boundary=records[-1][0]
            receipt=pointer(root,workflow,failed["receipt"])
            report=json.loads(snapshot.read_bytes())
            def repinned(cycle):
                stored=retain_bytes(root,workflow,canonical_bytes({**report,"cycle_token":cycle}))
                changed=_repinned(receipt,[(delivery,{"ref":delivery["ref"],"sha256":stored["sha256"]})])
                entry={**failed,"receipt":save(folder+"s6-cycle-receipt.json",changed)}
                entry["artifact_snapshots"]=manifest(workflow,boundary,entry,changed)
                return records[:-1]+[(boundary,entry)]
            with self.subTest(s6_retained_report="same cycle"):
                self.assertTrue(_failed_test_returned(root,persisted,repinned(report["cycle_token"])))
            with self.subTest(s6_retained_report="other cycle"), self.assertRaisesRegex(
                    CheckError,"Retained test report differs from the return"):
                _failed_test_returned(root,persisted,repinned("superseded"))
            try:
                alias.write_bytes(canonical_bytes({**json.loads(live),"status":"blocked"}))
                replay()
            finally:
                alias.write_bytes(live)
            retained=snapshot.read_bytes()
            try:
                snapshot.write_bytes(retained+b" ")
                for label,paths in (("wide",request["allowed_paths"]),("documents",directive["repair"])):
                    with self.subTest(s6_broken_report=label), self.assertRaises(CheckError):
                        prepare(root,persisted,{**request,"allowed_paths":paths})
            finally:
                snapshot.write_bytes(retained)
            # Rule-only: no fixture plan declares reuse-only or handover here, so a doctored plan
            # goes straight to `dispatch_fields`.
            code=directive.get("rule_code")
            if code:
                for label,message in (("reuse-only","reuse-only paths cannot be mutated"),
                                      ("handover","Shared implementation path requires")):
                    plan_value=copy.deepcopy(pointer(root,workflow,k["plan_check"]))
                    plan_value.pop("planning_trace",None)
                    units=plan_value["execution_unit_projection"]["units"]
                    units[0]["paths"]=sorted({*units[0]["paths"],code})
                    if label=="reuse-only":
                        units[0]["reuse_only_paths"]=[code]
                    else:
                        units.append({**units[0],"unit_id":"TASK-009","paths":[code],"handover_paths":[code],
                                      "dependencies":[units[0]["unit_id"]]})
                    with self.subTest(s6_rule_only=label), self.assertRaisesRegex(CheckError,message):
                        dispatch_fields(root,persisted,plan_value,{"agent":"implementer"},
                                        request["allowed_paths"],records,k["intent"]["sha256"])
            self.assertEqual((root/state_ref).read_bytes(),state_bytes)
        for stage, agent, variant, passed_event, failed_event in stages:
            visits[stage]=visits.get(stage,0)+1
            directive=s6_queue[stage].pop(0) if s6_queue.get(stage) else {}
            with self.subTest(stage=stage):
                if lifecycle and active_v6:
                    pending = subprocess.run(
                        ["git", "status", "--porcelain"], cwd=root, check=True,
                        capture_output=True, text=True).stdout.strip()
                    if pending:
                        ws.commit("fixture baseline before " + stage)
                review = agent == "code_reviewer"
                if not lifecycle:
                    persisted.update(current_state=stage, active_agent=agent)
                    persisted["history"].append({"sequence": len(persisted["history"])+1,
                                                 "from_state": previous, "to_state": stage})
                    previous = stage
                else:
                    self.assertEqual(persisted["current_state"],stage)
                if directive.get("source_state"):
                    self.assertEqual(persisted["testing"]["source_state"],directive["source_state"])
                if "selector" in directive:
                    s6_selector(directive["selector"])
                if directive.get("resumed"):
                    # `testing.source_state` is transition-owned: an ordinary update cannot move it.
                    before=save(state_ref,persisted)
                    moved=copy.deepcopy(persisted)
                    moved["testing"]["source_state"]="IMPLEMENTATION"
                    with self.assertRaisesRegex(CheckError,"testing cycle or budget"):
                        publish_transition(root,state_ref,before["sha256"],
                            {"candidate":save(folder+"s6-moved-source.json",moved)},update=True)
                    self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                    kept=copy.deepcopy(persisted)
                    kept["metadata"]["additional_context"]["notes"].append("fixture resumed repair testing")
                    ordinary_update(kept,"s6-same-source")
                    self.assertEqual(persisted["testing"]["source_state"],"REMEDIATION")
                if blocker_preflight and stage == "TESTING":
                    self.assertIsNone(persisted["execution"].get("blocker"))
                    original = (root / state_ref).read_bytes()
                    try:
                        advance("testing_blocked", "BLOCKED")
                    except CheckError as error:
                        return str(error), original, (root / state_ref).read_bytes()
                    self.fail("testing_blocked published without a blocker")
                attempts=(1,2) if full_matrix else ((2,) if lifecycle and resume and stage=="IMPLEMENTATION" and visits[stage]==2 else ((1,) if lifecycle else (1,2)))
                if captured_units and stage=="IMPLEMENTATION":
                    attempts=((0,-1,-2,1,2,3,5,6) if captured_units=="same_side" else
                              (0,1,2,3,4) if captured_units=="post_shared" else (0,1,2))
                for attempt in attempts:
                    early_unit=captured_units and stage=="IMPLEMENTATION" and attempt==0
                    early_peer=captured_units=="same_side" and stage=="IMPLEMENTATION" and attempt in (-1,-2)
                    later_first=captured_units=="same_side" and stage=="IMPLEMENTATION" and attempt==3
                    later_peer=captured_units=="same_side" and stage=="IMPLEMENTATION" and attempt in (5,6)
                    post_unit=stage=="IMPLEMENTATION" and (later_first or later_peer or
                        captured_units=="post_shared" and attempt in (3,4))
                    if early_unit or later_first:
                        attempt=1
                    elif early_peer:
                        attempt=-attempt
                    elif later_peer:
                        attempt-=4
                    elif post_unit:
                        attempt-=2
                    success = early_unit or later_first or ((attempt == 2) if full_matrix or (captured_units and stage=="IMPLEMENTATION") else (lifecycle or attempt == 2))
                    unit_prefix=("early-" if early_unit else "early-peer-" if early_peer else
                                 "later-first-" if later_first else "post-" if post_unit else "")
                    did = f"{stage.lower()}-{visits[stage]}-{unit_prefix}{attempt}"
                    prefix = folder+did+"-"
                    event = passed_event if success else failed_event
                    if ((publisher_s2 == "failure" and stage == "IMPLEMENTATION")
                            or (publisher_s2 == "review_failure" and stage == "TESTING")):
                        success, event = False, failed_event
                    if lifecycle and event in ("blocked","spec_or_scope_change_required"):
                        success=False
                    if directive.get("fail") or directive.get("blocked"):
                        success, event = False, failed_event
                    dispatch = build_dispatch(workflow_id=workflow, dispatch_id=did, current_state=stage,
                        agent=agent, variant=variant,
                        allowed_events=[passed_event, failed_event],
                        mutation_boundary={"ownership": "review_reports" if review else "test_only" if agent == "tester" else "approved_production",
                            "write_intent": "none" if review else "test_artifacts" if agent == "tester" else "production",
                            "baseline_required": not review})
                    dispatch["agent_config"]["repository_root"] = str(root)
                    if captured_units and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]=("TASK-001" if early_unit else "TASK-003" if early_peer else
                            "TASK-004" if later_first else "TASK-005" if later_peer else "TASK-003" if post_unit else "TASK-002")
                    if unit_revision and not capture_pre_revision and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]="UNIT-002" if planning_trace else "TASK-002"
                    if declared_unit and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]="TASK-001"
                    dispatch_ref = save(prefix+"dispatch.json", dispatch)
                    request = {"dispatch": dispatch_ref}
                    if not review:
                        request["allowed_paths"] = [verification if agent == "tester" else (
                            remediation_source if expand_scope and stage=="REMEDIATION" else source)]
                        if captured_units and stage=="IMPLEMENTATION" and not (early_unit or early_peer):
                            request["allowed_paths"]=[later_source if later_first or later_peer else
                                 expanded_source]+([source] if captured_units=="shared" else [])
                        # A unit dispatch names its exact unit paths, although S6 writes only source at first.
                        if s6 and declared_unit and stage=="IMPLEMENTATION":
                            request["allowed_paths"]=list(s6_owned)
                        if directive.get("paths") is not None:
                            request["allowed_paths"]=list(directive["paths"])
                        if capture=="greenfield" and stage=="IMPLEMENTATION" and not (s6 or early_unit or early_peer or post_unit):
                            request["allowed_paths"]+=knowledge_paths
                            # A unit dispatch owns its exact unit paths; omitting one is refused.
                            if captured_units and visits[stage]==1:
                                before=(root/state_ref).read_bytes()
                                denied={**request,"allowed_paths":request["allowed_paths"][:-1]}
                                with self.assertRaises(CheckError) as failure:
                                    prepare(root,persisted,denied)
                                self.assertEqual(failure.exception.code,"execution_unit_projection_invalid")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                    token=did
                    if agent == "tester":
                        if lifecycle:
                            save(state_ref,persisted)
                            extra=["--testing-source-state",persisted["testing"]["source_state"],"--report",persisted["artifacts"]["implementation_report"]] if stage=="TESTING" else []
                            if planning_trace:
                                slot="pre_test_execution_plan" if stage=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
                                path=root/persisted["artifacts"][slot]
                                original_plan=path.read_bytes()
                                bad_plan=json.loads(original_plan)
                                if stage=="PRE_IMPLEMENT_TESTING":
                                    bad_plan["obligations"][0]["expected_result"]="unapproved expectation"
                                    reason="omits or changes approved obligations"
                                else:
                                    bad_plan["selected_cases"]["direct"]=[]
                                    reason="omits mandatory verification"
                                before_open=(root/state_ref).read_bytes()
                                try:
                                    path.write_bytes(canonical_bytes(bad_plan))
                                    if stage=="TESTING":
                                        # Existing dispatch-envelope membership guard runs
                                        # before the core trace guard. Exercise that refusal
                                        # separately, then leave the VP ID in the excluded
                                        # list to reach the actual mandatory-selection guard.
                                        denied=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra,expected=1)
                                        self.assertFalse(denied["dispatch_authorized"],denied)
                                        self.assertIsNone(denied["cycle_token"])
                                        self.assertTrue(any("case ID VP-001: not present in test_execution_plan" in e
                                                            for e in denied["errors"]),denied)
                                        self.assertEqual((root/state_ref).read_bytes(),before_open)
                                        bad_plan["excluded_cases"]=[{"case_id":"VP-001","reason":"fixture impact exclusion"}]
                                        path.write_bytes(canonical_bytes(bad_plan))
                                    from knowledge_stage_evidence import tester_inputs
                                    with self.assertRaisesRegex(CheckError,reason):
                                        tester_inputs(root,persisted)
                                    denied=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra,expected=1)
                                    self.assertFalse(denied["dispatch_authorized"],denied)
                                    self.assertIsNone(denied["cycle_token"])
                                    self.assertTrue(any(reason in e for e in denied["errors"]),denied)
                                    info=denied["validation_diagnostic"]
                                    self.assertEqual(info["code"],"planning_trace_invalid")
                                    self.assertEqual(info["operation"],"tester-open")
                                    self.assertFalse(info["retry_safe"])
                                    self.assertFalse(info["transition_authorized"])
                                    self.assertEqual((root/state_ref).read_bytes(),before_open)
                                finally:
                                    path.write_bytes(original_plan)
                            if open_capture is not None:
                                open_capture("pre_open", stage, root)
                            opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra)
                            token=opened["cycle_token"]
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            # A stage-open plan cannot be silently rewritten before arm.
                            plan_slot="pre_test_execution_plan" if stage=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
                            plan_path=root/persisted["artifacts"][plan_slot]
                            original_bytes=plan_path.read_bytes()
                            plan_path.write_bytes(original_bytes+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"execution plan differs"):
                                    prepare(root,persisted,request)
                            finally:
                                plan_path.write_bytes(original_bytes)
                        else:
                            persisted["execution"]["dispatch_return"] = {"cycle_token": did}
                    before = save(state_ref, persisted)
                    if stage == "PREPARE_CODEBASE" and attempt == 1:
                        bad_dispatch = save(prefix+"wrong-variant.json", {**dispatch, "variant": "implementer.change"})
                        with self.assertRaises(CheckError):
                            prepare(root, persisted, {**request, "dispatch": bad_dispatch})
                    if captured_units and early_unit:
                        writer_dispatch={**dispatch,"dispatch_id":did+"-premature-writer","execution_unit_id":"TASK-002"}
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,{"dispatch":save(prefix+"premature-writer.json",writer_dispatch),
                                                   "allowed_paths":[expanded_source]+knowledge_paths+([source] if captured_units=="shared" else [])})
                        if captured_units=="post_shared":
                            before_post=(root/state_ref).read_bytes()
                            later_dispatch={**dispatch,"dispatch_id":did+"-premature-post","execution_unit_id":"TASK-003"}
                            with self.assertRaises(CheckError):
                                prepare(root,persisted,{"dispatch":save(prefix+"premature-post.json",later_dispatch),
                                                       "allowed_paths":[expanded_source]})
                            self.assertEqual((root/state_ref).read_bytes(),before_post)
                    if planning_trace and not review and not directive.get("wide"):
                        denied={**request,"allowed_paths":request["allowed_paths"]+[source if agent=="tester" else verification]}
                        state_bytes=(root/state_ref).read_bytes()
                        if remediation_units and stage=="TESTING" and visits[stage]>1:
                            # The revised intent protects completed unit paths before trace admission.
                            with self.assertRaisesRegex(CheckError,"Post-unit remediation cannot mutate retained implementation ownership") as failure:
                                prepare(root,persisted,denied)
                            self.assertEqual(failure.exception.code,"execution_unit_projection_invalid")
                            self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            # The new remediation-only path is not a retained unit path,
                            # but still lies outside the tester's declared task ownership.
                            denied={**request,"allowed_paths":request["allowed_paths"]+[expanded_source]}
                        # An open missing-knowledge repair refuses with its exact-scope rule before the trace.
                        repairing=bool(s6_refs) and stage=="REMEDIATION" and directive.get("selector","open") is not None
                        with self.assertRaisesRegex(CheckError,"Missing-knowledge repair must write exactly" if repairing
                                else "dispatch scope exceeds declared task ownership") as failure:
                            prepare(root,persisted,denied)
                        if not repairing:
                            self.assertEqual(failure.exception.code,"planning_trace_invalid")
                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                    if publisher_s2 == "fresh" and not review:
                        for scenario in ("wrong_role", "opposite_role_path"):
                            with self.subTest(publisher_s2_admission=scenario, stage=stage):
                                denied = dict(request)
                                if scenario == "wrong_role":
                                    wrong_dispatch = {**dispatch, "agent": "implementer" if agent == "tester" else "tester"}
                                    denied["dispatch"] = save(prefix+"wrong-role.json", wrong_dispatch)
                                else:
                                    denied["allowed_paths"] = [source if agent == "tester" else verification]
                                original_state = (root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    prepare(root, persisted, denied)
                                self.assertEqual((root/state_ref).read_bytes(), original_state)
                    if publisher_s2 == "review" and review:
                        # After acceptance the report alias is replaceable. Admission
                        # consumes the exact current receipt and its retained report.
                        from knowledge_core import pointer, closed as pinned_closed
                        records = pinned_closed(root, workflow, persisted["execution"]["project_knowledge"])
                        final_boundary, final_resolution = records[-1]
                        final_receipt = pointer(root, workflow, final_resolution["receipt"])
                        self.assertEqual(final_boundary["state"], "TESTING")
                        retained = next(pair["snapshot"] for pair in final_resolution["artifact_snapshots"]
                                        if pair["original"] == final_receipt["tester_delivery"])
                        final_path = root/retained["ref"]
                        final_bytes = final_path.read_bytes()
                        original_state = (root/state_ref).read_bytes()
                        # These are integrity probes only, not unsuccessful/nonfinal lineage.
                        for scenario in ("missing_final", "stale_final", "corrupt_failed_report", "corrupt_pre_report"):
                            with self.subTest(publisher_s2_review_admission=scenario):
                                try:
                                    if scenario == "missing_final":
                                        final_path.unlink()
                                    elif scenario == "stale_final":
                                        final_path.write_bytes(final_bytes+b" ")
                                    elif scenario == "corrupt_failed_report":
                                        final_path.write_bytes(canonical_bytes({**json.loads(final_bytes), "status": "failed"}))
                                    else:
                                        final_path.write_bytes((root/persisted["artifacts"]["pre_test_report"]).read_bytes())
                                    with self.assertRaises(CheckError):
                                        prepare(root, persisted, request, review=True)
                                    self.assertEqual((root/state_ref).read_bytes(), original_state)
                                finally:
                                    final_path.write_bytes(final_bytes)
                    for label,paths,unit in directive.get("refuse",()):
                        state_bytes=(root/state_ref).read_bytes()
                        denied_dispatch={**dispatch,"dispatch_id":did+"-"+label,
                                         **({"execution_unit_id":unit} if unit else {})}
                        with self.subTest(s6_refused=label), self.assertRaises(CheckError):
                            prepare(root,persisted,{"dispatch":save(prefix+label+"-dispatch.json",denied_dispatch),
                                                   "allowed_paths":paths})
                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                    if directive.get("wide"):
                        s6_failed_repair(request, directive)
                    if freshness_hook is not None and review:
                        freshness_hook("review_prepare", root, request)
                    proposal = prepare(root, persisted, request, review=review)
                    # Charged attempts are cumulative per approved work across entries (plan :22,:24): every earlier
                    # visit charged all of its attempts. The resume branch already supplies its cumulative ordinal.
                    cumulative = attempt if (lifecycle and resume and stage=="IMPLEMENTATION" and visits[stage]==2) \
                        else attempt + (visits[stage] - 1) * len(attempts)
                    self.assertEqual(proposal["boundary"]["attempt"], cumulative)
                    expected_warnings=[]
                    if cumulative>ceilings["slot_attempts"]:
                        expected_warnings.append(f"Attempt {cumulative} exceeds slot_attempts={ceilings['slot_attempts']}.")
                    if review and visits[stage]>ceilings["max_review_cycles"]:
                        expected_warnings.append(
                            f"Review cycle {visits[stage]} exceeds max_review_cycles={ceilings['max_review_cycles']}.")
                    if publisher_s2 == "review" and review:
                        self.assertEqual(proposal["boundary"]["latest_result_sha256"],
                                         final_resolution["receipt"]["sha256"])
                        return
                    if declared_unit and stage=="IMPLEMENTATION":
                        self.assertEqual(proposal["boundary"]["execution_unit_id"],"TASK-001")
                    if captured_units and stage=="IMPLEMENTATION":
                        if early_unit:
                            early_slot=proposal["boundary"]["slot_id"]
                        elif early_peer:
                            if attempt==1:
                                early_peer_slot=proposal["boundary"]["slot_id"]
                                self.assertNotEqual(early_peer_slot,early_slot)
                            else:
                                self.assertEqual(proposal["boundary"]["slot_id"],early_peer_slot)
                        elif later_first:
                            later_first_slot=proposal["boundary"]["slot_id"]
                            self.assertNotIn(later_first_slot,(early_slot,early_peer_slot,writer_slot))
                        elif post_unit:
                            if attempt==1:
                                post_slot=proposal["boundary"]["slot_id"]
                                self.assertNotIn(post_slot,(early_slot,writer_slot))
                                if later_peer:
                                    self.assertNotIn(post_slot,(later_first_slot,early_peer_slot))
                            else:
                                self.assertEqual(proposal["boundary"]["slot_id"],post_slot)
                        elif attempt==1:
                            writer_slot=proposal["boundary"]["slot_id"]
                            self.assertNotEqual(writer_slot,early_slot)
                        else:
                            self.assertEqual(proposal["boundary"]["slot_id"],writer_slot)
                    for key in ("readiness",) if review else ("baseline", "preflight"):
                        request[key] = save(prefix+key+".json", proposal[key])
                    boundary = dict(proposal["boundary"])
                    boundary.update({key: request[key] for key in ("readiness",) if review})
                    if not review:
                        boundary.update(baseline=request["baseline"], preflight=request["preflight"])
                    active = save(prefix+"boundary.json", boundary)
                    request["boundary"] = active
                    armed = publish_update(root, state_ref, before["sha256"], "review-arm" if review else "arm", request)
                    if limits is not None:
                        _assert_warnings(self,armed,*expected_warnings)
                    if open_capture is not None:
                        extra = {"role": agent, "dispatch": did, "boundary": active,
                                 "scope": request.get("allowed_paths", [])}
                        open_capture("armed", stage, root, extra)
                    if host_attempt is not None and stage=="IMPLEMENTATION":
                        # The real host claims, integrates and finalizes this attempt instead of the scaffold.
                        host_attempt(root, state_ref, workflow, source, (did+"\n").encode())
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        continue
                    claim = save(prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                        "boundary": active, "dispatch_id": did, "intent_digest": req["intent"]["sha256"]})
                    claimed = publish_update(root, state_ref, armed["state_sha256"], "claim", {"boundary": active, "claim": claim})
                    if directive.get("live_probe"):
                        # A retained unit file outside the S6 set still has to match its accepted bytes.
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        retained=root/source
                        retained_bytes=retained.read_bytes()
                        try:
                            retained.write_bytes(retained_bytes+b"\n# drift\n")
                            with self.assertRaises(CheckError):
                                context(root,persisted)
                        finally:
                            retained.write_bytes(retained_bytes)
                        context(root,persisted)
                    if limits is not None:
                        _assert_warnings(self,claimed,*expected_warnings)
                        if review:
                            self.assertEqual(json.loads((root/state_ref).read_bytes())["execution"]["review_cycle"],
                                             visits[stage]-1,"an unfinished review must not count")
                    if active_v6:
                        admission=save(lifecycle_ref(workflow,active,"admitted"),{
                            "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                            "boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,
                            "attempt_id":boundary["attempt_id"],"tool_call_id":did,"index":0})
                        started=save(lifecycle_ref(workflow,active,"started"),{
                            "contract":"knowledge-core-native-start/v1","admission":admission,
                            "child_id":did,"session_sha256":"b"*64})
                        save(lifecycle_ref(workflow,active,"terminal"),{
                            "contract":"knowledge-core-native-terminal/v1","admission":admission,
                            "started":started,"child_id":did,"session_sha256":"b"*64,"status":"failed" if (full_matrix and not success and review) else "completed"})
                    if (reject_review and review) or (reject_mutation and stage=="IMPLEMENTATION"):
                        from knowledge_return_rejection import proposal as reject_proposal
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        raw_ref=prefix+"malformed-return.txt"
                        if reject_mutation=="context" and not review:
                            value=build_result(root,workflow_id=workflow,dispatch_id=did,agent=agent,
                                executor_agent=agent,current_state=stage,variant=variant,proposed_event=event,changed_paths=[])
                            value["result"]["impact_handoff"]["changed_files"]=[]
                            value["context_preflight"]["role_instruction"]="wrong-role.md"
                            raw=save(raw_ref,value)
                        else:
                            ws.write(raw_ref,"fixture malformed terminal return")
                            raw={"ref":raw_ref,"sha256":sha256((root/raw_ref).read_bytes())}
                        evidence=build_evidence(dispatch_id=did,method="tool_history" if review else "baseline_comparison",
                            mutation_observed=False,baseline_ref=None if review else request["baseline"]["ref"],
                            actual_changed_paths=[],gate_paths_read=[GATE])
                        ordinary=save(prefix+"reject-ordinary.json",evidence)
                        code,checker,_=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],result=raw_ref,boundary_evidence=ordinary["ref"]),root)
                        self.assertNotEqual(code,0)
                        checker_ref=save(prefix+"reject-checker.json",checker)
                        req_reject={"raw_return":raw,"ordinary_evidence":ordinary,"checker":checker_ref,
                                    "correction_unavailable_reason":"Fixture has no structured result to correct"}
                        before=save(state_ref,persisted)
                        invalid_evidence=save(prefix+"reject-scope-violation.json",{**evidence,"out_of_scope_paths":["src/foreign.py"]})
                        with self.assertRaisesRegex(CheckError,"scope findings"):
                            reject_proposal(root,persisted,{**req_reject,"ordinary_evidence":invalid_evidence})
                        if review:
                            invalid_evidence=save(prefix+"reject-review-write.json",{**evidence,"mutation_observed":True})
                            with self.assertRaisesRegex(CheckError,"no observed mutation"):
                                reject_proposal(root,persisted,{**req_reject,"ordinary_evidence":invalid_evidence})
                        else:
                            source_path=root/source
                            original_source=source_path.read_bytes() if source_path.exists() else None
                            try:
                                ws.write(source,"fixture delta\n")
                                with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                                    reject_proposal(root,persisted,req_reject)
                            finally:
                                if original_source is None:
                                    source_path.unlink()
                                else:
                                    source_path.write_bytes(original_source)
                        terminal_path=root/lifecycle_ref(workflow,active,"terminal")
                        terminal_bytes=terminal_path.read_bytes()
                        terminal_path.unlink()
                        try:
                            with self.assertRaises(CheckError):
                                reject_proposal(root,persisted,req_reject)
                        finally:
                            terminal_path.write_bytes(terminal_bytes)
                        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                        diagnostic=reject_proposal(root,persisted,req_reject)["diagnostic"]
                        self.assertEqual(diagnostic["category"],"evidence_invalid" if reject_mutation=="context" and not review else "contract_violation")
                        req_reject["diagnostic"]=save(prefix+"reject-diagnostic.json",diagnostic)
                        req_reject["resolution"]=save(prefix+"reject-resolution.json",reject_proposal(root,persisted,req_reject)["resolution"])
                        old_cycle=persisted["execution"]["review_cycle"]
                        result=publish_update(root,state_ref,before["sha256"],"reject-return",req_reject)
                        self.assertEqual(result["outcome"],"return_rejected")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(persisted["execution"]["review_cycle"],old_cycle)
                        self.assertFalse(any(e.get("dispatch_id")==did for e in persisted["metadata"]["raw_context"]["agent_outputs"]))
                        ordinary_state=copy.deepcopy(persisted)
                        ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"Invalid terminal return; recorded blocker"}
                        ordinary_update(ordinary_state,"rejected-return-blocker")
                        with self.assertRaises(CheckError):
                            advance("blocked","BLOCKED")
                        advance("blocked","BLOCKED",recovery_resolution=req_reject["resolution"])
                        host_cancel("rejected-return")
                        self.assertEqual(historical(root,persisted)["resolution_count"],4 if review else 2)
                        return
                    changed = []
                    if success and not review and directive.get("write"):
                        for item,linked in directive["write"]:
                            ws.write(item,s6_text(item,linked))
                            changed.append(item)
                    elif success and not review:
                        target = verification if agent == "tester" else (
                            remediation_source if expand_scope and stage=="REMEDIATION" else source)
                        if captured_units and stage=="IMPLEMENTATION" and not (early_unit or early_peer):
                            target=later_source if later_first or later_peer else expanded_source
                        ws.write(target, did+"\n")
                        changed = [target]
                        if capture=="greenfield" and stage=="IMPLEMENTATION" and not (s6 or early_unit or early_peer or post_unit):
                            ws.write(INDEX,INDEX_HEAD+f"| {REFUND} | {doc} | {sources} |\n")
                            ws.write(doc,f"# Refund fixture\n\nChange {workflow}. [history](../../../.agents/plans/b07/)\n")
                            changed+=knowledge_paths
                    if captured_units=="shared" and stage=="IMPLEMENTATION" and not early_unit:
                        # Failed and successful writers both advance the shared file.
                        ws.write(source,did+" shared\n")
                        changed.append(source)
                    if (post_unit or early_peer) and not success:
                        # Failed successor changes actual shared bytes but
                        # cannot complete the unit.
                        shared_path=(source if early_peer else later_source if later_peer else expanded_source)
                        ws.write(shared_path,did+" failed shared\n")
                        changed.append(shared_path)
                    payload = build_result(root, workflow_id=workflow, dispatch_id=did, agent=agent,
                        executor_agent=agent, current_state=stage, variant=variant, proposed_event=event, changed_paths=changed)
                    payload["context_preflight"]["role_instruction"] = f".agents/agent_instructions/{agent}.md"
                    if variant == "implementer.prepare":
                        payload["result"] = {"codebase_preparation_manifest_ref": None,
                            "compile_validation": {"commands": ["fixture compile"] if success else [],
                                                   "result": "passed" if success else "blocked", "mode": "executed"}}
                        if lifecycle and success:
                            compile=save(prefix+"compile.json",payload["result"]["compile_validation"])
                            identity={"path":plan,"sha256":intent["knowledge_intent"]["plan_digest"]}
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,"implementation_plan_ref":identity,
                                "entries":[{"surface_id":"fixture-surface","path":source,"signature":"fixture surface"}],"gaps":[],
                                "compile_validation_ref":{"path":compile["ref"],"plan_snapshot_ref":identity}})
                            payload["result"]["codebase_preparation_manifest_ref"]=manifest["ref"]
                        else:
                            manifest = save(prefix+"manifest.json", {"targets": []}) if success else None
                            payload["result"]["codebase_preparation_manifest_ref"] = manifest["ref"] if manifest else None
                    elif variant == "tester.pre":
                        if lifecycle:
                            ref=folder+"pre-test-report.md"
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,
                                "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                                "source_snapshot_ref":folder+"pre-baseline.json",
                                "entries":[{"artifact_id":"A1","requirement_or_case_ids":["REQ-001","VP-001"]}]})
                            ws.write(ref,"\x60\x60\x60yaml\npre_test_report:\n  status: "+("ready" if success else "failed")+"\n  cycle_token: "+token+
                                "\n  pre_test_execution_plan_ref: "+folder+"pre-plan.json\n  manifest_ref: "+manifest["ref"]+
                                "\n  source_snapshot_ref: "+folder+"pre-baseline.json\n  observations:\n    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed\n  blockers: "+
                                ("[]\n" if success else ("\n    - classification: environment_or_tooling\n      detail: fixture environment unavailable\n" if full_matrix else "\n    - classification: verification_plan_gap\n      detail: fixture scope gap\n"))+"\x60\x60\x60\n")
                            report={"ref":ref}
                        else:
                            manifest = save(prefix+"manifest.json", {"entries": []}) if success else None
                            report = save(prefix+"pre-report.json", {"status": "ready"}) if success else None
                        payload["result"] = {"pre_test_report": {"status": "ready" if success else ("failed" if lifecycle else "blocked"),
                            "cycle_token": token, "report_ref": report["ref"] if report else None,
                            "manifest_ref": manifest["ref"] if manifest else None}}
                    elif variant == "tester.verify":
                        earlier_report=(root/(folder+"test-report.json")).read_bytes() if directive.get("no_report") else None
                        # Non-lifecycle compatibility fixtures intentionally have no
                        # canonical implementation report or final report case rows.
                        case_results=[{"case_id":"VP-001","result":"passed","evidence_mode":"executed",
                                       "evidence_refs":[persisted["artifacts"]["implementation_report"]]}] if lifecycle else []
                        if (tester_facade or publisher_s2) and success:
                            # Separate case evidence from the input/source-change
                            # pin, so POST probes exercise output dependencies.
                            post_case_evidence=save(prefix+"case-evidence.json",{"case_id":"VP-001","result":"passed"})
                            case_results[0]["evidence_refs"]=[post_case_evidence["ref"]]
                        report = save(folder+"test-report.json",{"status":"passed","cycle_token":token,
                            "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                            "test_execution_plan_ref":folder+"test-plan.json",
                            "source_change_ref":persisted["artifacts"]["implementation_report"],
                            "testing_source_state":persisted["testing"]["source_state"],
                            "case_results":case_results,
                            "conclusion":{"result":"passed","blocking_failures":[]},"failures":[]}) if lifecycle else (
                                save(prefix+"test-report.json", {"status": "passed"}) if success else None)
                        if (full_matrix or publisher_s2 == "review_failure" or directive.get("blocked")) and not success:
                            value=json.loads((root/report["ref"]).read_bytes())
                            value.update(status="blocked",case_results=[],
                                conclusion={"result":"blocked","blocking_failures":["fixture runner unavailable"]},
                                failures=[{"classification":"environment_or_tooling","probable_cause":"fixture runner unavailable"}])
                            report=save(report["ref"],value)
                        if directive.get("blocked_report"):
                            value=json.loads((root/report["ref"]).read_bytes())
                            value.update(status="blocked",case_results=[],
                                conclusion={"result":"blocked","blocking_failures":["fixture runner unavailable"]},
                                failures=[{"classification":"production_code","probable_cause":"fixture suspected defect"}])
                            report=save(report["ref"],value)
                        elif directive.get("fail"):
                            value=json.loads((root/report["ref"]).read_bytes())
                            value.update(status="failed",case_results=[{"case_id":"VP-001","result":"failed",
                                    "evidence_mode":"executed",
                                    "evidence_refs":[persisted["artifacts"]["implementation_report"]]}],
                                conclusion={"result":"failed","blocking_failures":["VP-001"]},
                                failures=[{"case_id":"VP-001","classification":"production_code",
                                           "probable_cause":"fixture production failure"}])
                            report=save(report["ref"],value)
                        if directive.get("no_report"):
                            # Blocked without any delivery; the alias keeps the earlier `failed` report.
                            (root/(folder+"test-report.json")).write_bytes(earlier_report)
                            report=None
                        payload["result"] = {"test_report": {"status": "passed" if success else
                            "failed" if directive.get("fail") and not (directive.get("blocked_report")
                                or directive.get("no_report")) else "blocked",
                            "cycle_token": token, "report_ref": report["ref"] if report else None}}
                    elif review:
                        payload["result"] = {"review_summary": {"assessment": "no blocking findings" if success else "block"},
                            "review_findings": [], "documentation_comment_findings": []}
                        if event=="findings_found":
                            payload["result"]["review_summary"]["assessment"]="needs changes"
                            payload["result"]["review_findings"]=[{"id":"CR-001","level":"High","title":"Fixture finding",
                                "issue_description":"fixture issue","side_effect":"fixture", "position":directive.get("finding") or (verification if remediation=="test" else (remediation_source if expand_scope else source)),
                                "evidence":"fixture evidence","fix_suggestion":"fixture repair","confidence":"high",
                                "suggested_owner":"tester" if remediation=="test" else "implementer"}]
                    else:
                        payload["result"]["compile_validation"]["result"] = "passed" if success else "failed"
                        payload["result"]["impact_handoff"]["changed_files"] = changed
                    ret = save(prefix+"return.json", payload)
                    ordinary = save(prefix+"ordinary.json", build_evidence(dispatch_id=did,
                        method="tool_history" if review else "baseline_comparison", mutation_observed=False,
                        baseline_ref=None if review else request["baseline"]["ref"], actual_changed_paths=changed,
                        gate_paths_read=[GATE]))
                    code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                        boundary_evidence=ordinary["ref"]), root)
                    self.assertEqual(code, 0, report)
                    acceptance = save(prefix+"acceptance.json", report)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    index_entry={"result_contract":"result-contract/v1","dispatch_id":did,"agent":agent,
                                 "variant":variant,"result_ref":ret["ref"],"acceptance_ref":acceptance["ref"]}
                    shortened_lane=closure_unindexed=="default" and success
                    resolution_request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                    if success and variant == "implementer.prepare":
                        persisted["artifacts"]["codebase_preparation_manifest"] = payload["result"]["codebase_preparation_manifest_ref"]
                    elif (success or lifecycle) and variant == "tester.pre":
                        persisted["artifacts"]["pre_test_report"] = payload["result"]["pre_test_report"]["report_ref"]
                        persisted["artifacts"]["base_spec_test_manifest"] = payload["result"]["pre_test_report"]["manifest_ref"]
                    elif (success or directive.get("fail") or directive.get("blocked")
                            or ((full_matrix or publisher_s2 == "review_failure") and stage=="TESTING")) and variant == "tester.verify" \
                            and not directive.get("no_report"):
                        persisted["artifacts"]["test_report"] = payload["result"]["test_report"]["report_ref"]
                    if agent == "tester" and success:
                        wrong_token = copy.deepcopy(persisted)
                        wrong_token["execution"]["dispatch_return"] = {"cycle_token": "superseded"}
                        wrong_token["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                        with self.assertRaisesRegex((CheckError, ValueError), "cycle token"):
                            resolve(root, wrong_token, resolution_request)
                    if review and event!="blocked":
                        if host_review:
                            report_ptr = _host_request(root, "put-evidence", {"workflow_id": workflow,
                                "name_hint": "review-report", "content": payload["result"]})["result"]
                            if host_review == "authority":
                                self._unauthorized_review_refs(root, state_ref, workflow, folder, save,
                                                               persisted, payload["result"], report_ptr)
                        elif legacy_fenced_review:
                            from knowledge_stage_evidence import verify_review_report
                            ref = prefix+"review-report.md"
                            text = "# Review\n\n```json\n"+json.dumps(payload["result"],indent=2)+"\n```\n"
                            ws.write(ref, text)
                            report_ptr = {"ref": ref, "sha256": sha256((root/ref).read_bytes())}
                            with self.assertRaisesRegex(CheckError,"^Persisted review report differs from actual structured return"):
                                verify_review_report(text.encode(), {**payload["result"], "extra": 1}, workflow, report_ptr)
                            with self.assertRaisesRegex(CheckError,"requires one exact structured return projection"):
                                verify_review_report((text+text).encode(), payload["result"], workflow, report_ptr)
                        else:
                            report_ptr = save(prefix+"review-report.json", payload["result"])
                        persisted["artifacts"]["review_report"] = report_ptr["ref"]
                        resolution_request["review_report"] = report_ptr
                    if active_v6:
                        # Publish ordinary artifact changes under the live CAS.
                        original_bytes=(root/state_ref).read_bytes()
                        if stage=="PREPARE_CODEBASE":
                            invalid=copy.deepcopy(persisted)
                            invalid["artifacts"]["test_report"]=prefix+"foreign-stage-output.json"
                            with self.assertRaisesRegex(CheckError,"cannot change artifact slot"):
                                publish_transition(root,state_ref,sha256(original_bytes),
                                    {"candidate":save(prefix+"wrong-stage-artifact.json",invalid)},update=True)
                            self.assertEqual((root/state_ref).read_bytes(),original_bytes)
                        if host_review == "authority" and review and event!="blocked":
                            # Interrupted after retention, before the slot publication: nothing was granted.
                            candidate = save(prefix+"ordinary-update.json", persisted)
                            with patch("knowledge_transition.replace_locked", side_effect=OSError("slot fault")):
                                with self.assertRaisesRegex(OSError, "slot fault"):
                                    publish_transition(root,state_ref,sha256(original_bytes),
                                        {"candidate":candidate},update=True)
                            self.assertEqual((root/state_ref).read_bytes(),original_bytes)
                            self.assertEqual(_host_request(root, "put-evidence", {"workflow_id": workflow,
                                "name_hint": "review-report", "content": payload["result"]})["result"], report_ptr)
                        try:
                            publish_transition(root,state_ref,sha256(original_bytes),{"candidate":save(prefix+"ordinary-update.json",persisted)},update=True)
                        except (CheckError, _knowledge_operations.OperationError) as refused:
                            if not (host_review and review):
                                raise
                            # Returned, not failed here: later stages would only cascade.
                            return f"{event}: {getattr(refused,'code',None)}: {refused}"
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if host_review == "authority" and review and event!="blocked":
                            self.assertEqual(json.loads((root/state_ref).read_bytes())["artifacts"]["review_report"],
                                             report_ptr["ref"])
                            # After retention and slot publication: identical bytes are the same input.
                            self.assertEqual(_host_request(root, "put-evidence", {"workflow_id": workflow,
                                "name_hint": "review-report", "content": payload["result"]})["result"], report_ptr)
                            self.assertEqual(persisted["artifacts"]["review_report"], report_ptr["ref"])
                    if open_capture is not None and agent == "tester":
                        open_capture("pre_close", stage, root)
                    before = save(state_ref, persisted)
                    if lifecycle and agent=="tester":
                        if success:
                            report_path=root/payload["result"]["pre_test_report" if variant=="tester.pre" else "test_report"]["report_ref"]
                            raw_report=report_path.read_bytes()
                            if tester_facade:
                                # The actual close publisher must retain the
                                # exact claim/boundary and never mark absent
                                # or stale report evidence as delivered.
                                for missing in (True,False):
                                    # Each wait is judged against the snapshot immediately before it.
                                    prior_state=json.loads((root/state_ref).read_bytes())
                                    try:
                                        if missing:
                                            report_path.unlink()
                                        else:
                                            report_path.write_bytes(raw_report.replace(token.encode(),b"superseded-fixture-token"))
                                        waiting=stage_tool("close",expected=3)
                                        self.assertFalse(waiting["delivered"],waiting)
                                        self.assertEqual(waiting["delivery_diagnostic"]["code"],
                                            "missing_canonical_report" if missing else "canonical_report_cycle_mismatch")
                                        self.assertEqual(waiting["delivery_diagnostic"]["expected_cycle_token"],token)
                                        self.assertFalse(waiting["delivery_diagnostic"]["retry_safe"])
                                        self.assertFalse(waiting["delivery_diagnostic"]["transition_authorized"])
                                        self.assertTrue(waiting["delivery_diagnostic"]["expected_constraint"])
                                        persisted=json.loads((root/state_ref).read_bytes())
                                        prior_k=prior_state["execution"]["project_knowledge"]
                                        k=persisted["execution"]["project_knowledge"]
                                        # A wait appends exactly one publication; it delivers and authorizes nothing.
                                        self.assertEqual(k["publication_seq"],prior_k["publication_seq"]+1)
                                        self.assertEqual(len(k["publications"]),len(prior_k["publications"])+1)
                                        self.assertEqual(k["publications"][:-1],prior_k["publications"])
                                        self.assertEqual({key:v for key,v in k.items() if key not in ("publication_seq","publications")},
                                                         {key:v for key,v in prior_k.items() if key not in ("publication_seq","publications")})
                                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],
                                                         prior_state["metadata"]["raw_context"]["agent_outputs"])
                                        self.assertNotIn("delivered_report",persisted["execution"]["dispatch_return"])
                                        self.assertIsNotNone(persisted["execution"]["dispatch_return"].get("last_verdict"))
                                        self.assertIsNotNone(persisted["execution"]["dispatch_return"].get("checked_at"))
                                        self.assertEqual(persisted["current_state"],prior_state["current_state"])
                                        self.assertEqual(persisted["history"],prior_state["history"])
                                    finally:
                                        report_path.write_bytes(raw_report)
                                persisted=CandidateIntegrationTests._wait_verdicts(
                                    self,root,state_ref,folder,report_path,raw_report,token,stage_tool)
                                before=save(state_ref,persisted)
                                # Later refusals and the lost-ack close are judged against the state after the waits.
                                original_knowledge=copy.deepcopy(persisted["execution"]["project_knowledge"])
                                # A current token in the other phase's report
                                # is not delivery of the canonical phase slot.
                                other=root/(folder+("test-report.json" if variant=="tester.pre" else "pre-test-report.md"))
                                prior_other=other.read_bytes() if other.exists() else None
                                try:
                                    report_path.unlink()
                                    other.write_bytes(canonical_bytes({"cycle_token":token}) if variant=="tester.pre"
                                        else ("\x60\x60\x60yaml\npre_test_report:\n  cycle_token: "+token+"\n\x60\x60\x60\n").encode())
                                    refused=stage_tool("close",expected=1)
                                    self.assertFalse(refused["runtime_updated"],refused)
                                    self.assertFalse(refused["delivered"],refused)
                                    self.assertEqual(refused["delivery_diagnostic"]["code"],"canonical_report_phase_mismatch")
                                    self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                finally:
                                    report_path.write_bytes(raw_report)
                                    if prior_other is None:
                                        other.unlink(missing_ok=True)
                                    else:
                                        other.write_bytes(prior_other)
                                if variant=="tester.pre":
                                    manifest_path=root/manifest["ref"]
                                    original_manifest_bytes=manifest_path.read_bytes()
                                    try:
                                        manifest_path.unlink()
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertEqual(refused["delivery_diagnostic"]["code"],"missing_pre_manifest")
                                        self.assertFalse(refused["delivery_diagnostic"]["retry_safe"])
                                        self.assertFalse(refused["validation_diagnostic"]["transition_authorized"])
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        manifest_path.write_bytes(original_manifest_bytes)
                                    try:
                                        report_path.write_bytes(raw_report.replace(manifest["ref"].encode(),
                                            (folder+"foreign-manifest.json").encode()))
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertEqual(refused["delivery_diagnostic"]["code"],"pre_manifest_ref_mismatch")
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        report_path.write_bytes(raw_report)
                                    # A required but omitted/null manifest reference
                                    # is distinct from a non-null foreign alias.
                                    for absent in (b"", b"  manifest_ref: null\n"):
                                        try:
                                            report_path.write_bytes(raw_report.replace(
                                                ("  manifest_ref: "+manifest["ref"]+"\n").encode(),absent))
                                            refused=stage_tool("close",expected=1)
                                            self.assertFalse(refused["runtime_updated"],refused)
                                            self.assertFalse(refused["delivered"],refused)
                                            self.assertEqual(refused["delivery_diagnostic"]["code"],"missing_pre_manifest_ref")
                                            self.assertEqual(refused["delivery_diagnostic"]["expected_manifest_ref"],manifest["ref"])
                                            self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                        finally:
                                            report_path.write_bytes(raw_report)
                                else:
                                    # Missing POST output evidence is a refusal,
                                    # not proof of successful case execution.
                                    case_path=root/post_case_evidence["ref"]
                                    case_bytes=case_path.read_bytes()
                                    try:
                                        case_path.unlink()
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertFalse(refused["delivered"],refused)
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        case_path.write_bytes(case_bytes)
                            if variant=="tester.pre":
                                invalid=raw_report.replace(b"blockers: []",b"blockers:\n    - classification: unknown\n      detail: fixture blocker")
                            else:
                                bad=json.loads(raw_report)
                                bad["failures"]=[{"case_id":"VP-001","classification":"production_code","probable_cause":"fixture failure"}]
                                invalid=json.dumps(bad).encode()
                            report_path.write_bytes(invalid)
                            try:
                                failed_close=stage_tool("close",expected=1)
                                self.assertFalse(failed_close["runtime_updated"])
                                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                            finally:
                                report_path.write_bytes(raw_report)
                            if variant=="tester.pre" and incident_close:
                                # Own subTest: a red diagnostic must not abort the rest of the lifecycle.
                                with self.subTest(obligation="PRE-O-014 incident close"):
                                    CandidateIntegrationTests.close_refuses_incident_fixture(self,root,state_ref,folder,report_path,raw_report,stage_tool)
                        if tester_facade and success:
                            # Use the real close implementation and state
                            # publication, injecting faults only at its CAS.
                            import tester_stage as close_impl
                            def actual_close():
                                code,stdout,stderr=run_tester_stage(
                                    ["close","--root",str(root),"--workflow-id",workflow,
                                     *(() if active_v6 else ("--candidate-v6",))])
                                return code,json.loads(stdout)
                            original_state_bytes=(root/state_ref).read_bytes()
                            original_commit=close_impl.commit_candidate
                            fault_path=root/(manifest["ref"] if variant=="tester.pre" else post_case_evidence["ref"])
                            fault_bytes=fault_path.read_bytes()
                            def drift_before_seal(*args,**kwargs):
                                fault_path.write_bytes(fault_bytes+b" ")
                                return original_commit(*args,**kwargs)
                            try:
                                with patch.object(close_impl,"commit_candidate",side_effect=drift_before_seal):
                                    code,refused=actual_close()
                                self.assertEqual(code,1,refused)
                                self.assertFalse(refused["runtime_updated"])
                                self.assertFalse(refused["delivered"],refused)
                                self.assertEqual(refused["stage_return"]["verdict"],"delivered")
                                self.assertEqual((root/state_ref).read_bytes(),original_state_bytes)
                            finally:
                                fault_path.write_bytes(fault_bytes)
                            with patch.object(close_impl,"replace_locked",side_effect=OSError("tester close pre-CAS fault")):
                                code,refused=actual_close()
                            self.assertEqual(code,1,refused)
                            self.assertFalse(refused["runtime_updated"],refused)
                            self.assertFalse(refused["delivered"],refused)
                            self.assertEqual((root/state_ref).read_bytes(),original_state_bytes)
                            original_replace=close_impl.replace_locked
                            def lost_ack(*args,**kwargs):
                                original_replace(*args,**kwargs)
                                raise OSError("tester close post-CAS acknowledgement fault")
                            with patch.object(close_impl,"replace_locked",side_effect=lost_ack):
                                code,refused=actual_close()
                            self.assertEqual(code,1,refused)
                            # No acknowledgement in the response, but actual
                            # persisted state is authoritative after lost ack.
                            self.assertFalse(refused["runtime_updated"],refused)
                            self.assertFalse(refused["delivered"],refused)
                            self.assertEqual(refused["stage_return"]["verdict"],"delivered")
                            committed_close=json.loads((root/state_ref).read_bytes())
                            # The committed close records its one tester-stage publication and nothing else.
                            closed_k=committed_close["execution"]["project_knowledge"]
                            self.assertEqual(closed_k["publication_seq"],original_knowledge["publication_seq"]+1)
                            self.assertEqual(closed_k["publications"][:-1],original_knowledge["publications"])
                            self.assertEqual({key:v for key,v in closed_k.items() if key not in ("publication_seq","publications")},
                                             {key:v for key,v in original_knowledge.items() if key not in ("publication_seq","publications")})
                            self.assertEqual(committed_close["execution"]["dispatch_return"]["last_verdict"],"delivered")
                            close_pin=copy.deepcopy(committed_close["execution"]["dispatch_return"])
                            returned_at=committed_close["execution"]["stage_clock"]["returned_at"]
                        # A stage that delivered no report has nothing to close.
                        if not directive.get("no_report"):
                            closed_stage=stage_tool("close")
                            self.assertTrue(closed_stage["delivered"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if tester_facade:
                            delivery=persisted["execution"]["dispatch_return"]
                            self.assertNotIn("delivery_revision",delivery)
                            self.assertIn("delivery_dependencies",delivery)
                            self.assertEqual(delivery["delivery_dependencies"]["plan"],delivery["plan"])
                            if success:
                                self.assertEqual(delivery["delivered_report"],close_pin["delivered_report"])
                                for key in ("delivery_dependencies","delivery_revision"):
                                    self.assertEqual(delivery.get(key),close_pin.get(key))
                                self.assertEqual(persisted["execution"]["stage_clock"]["returned_at"],returned_at)
                        if legacy_tester_seal:
                            # Simulate a persisted pre-upgrade close in the
                            # isolated fixture, not a live API that drops pins.
                            delivery=persisted["execution"]["dispatch_return"]
                            self.assertIn("delivery_dependencies",delivery)
                            delivery.pop("delivery_dependencies")
                            saved_report=copy.deepcopy(delivery["delivered_report"])
                            saved_returned=persisted["execution"]["stage_clock"]["returned_at"]
                            save(state_ref,persisted)
                            repeated=stage_tool("close")
                            self.assertTrue(repeated["delivered"],repeated)
                            persisted=json.loads((root/state_ref).read_bytes())
                            self.assertNotIn("delivery_dependencies",persisted["execution"]["dispatch_return"])
                            self.assertEqual(persisted["execution"]["dispatch_return"]["delivered_report"],saved_report)
                            self.assertEqual(persisted["execution"]["stage_clock"]["returned_at"],saved_returned)
                        if not directive.get("no_report"):
                            sealed=persisted["execution"]["dispatch_return"]["delivered_report"]
                            self.assertEqual(sealed["sha256"],sha256((root/sealed["ref"]).read_bytes()))
                            self.assertEqual((root/(folder+"core-artifact-"+sealed["sha256"]+".bin")).read_bytes(),(root/sealed["ref"]).read_bytes())
                        before=save(state_ref,persisted)
                    if lifecycle and review and event!="blocked":
                        bad=save(prefix+"wrong-review-report.json",{"review_findings":[]})
                        wrong=copy.deepcopy(persisted)
                        # Isolate the report-projection guard on a private
                        # comparison state; never publish this index.
                        wrong["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                        wrong["artifacts"]["review_report"]=bad["ref"]
                        with self.assertRaisesRegex(CheckError,"differs from actual structured return"):
                            resolve(root,wrong,{**resolution_request,"review_report":bad},review=True)
                    # Resolve a private indexed copy solely for fixture comparison.
                    # Actual finalization must create its own checker/index.
                    comparison_state=copy.deepcopy(persisted)
                    comparison_state["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                    if foreign_scope and stage=="IMPLEMENTATION":
                        foreign=root/"src/foreign.py"
                        foreign.parent.mkdir(parents=True,exist_ok=True)
                        foreign.write_bytes(b"foreign\n")
                        original=(root/state_ref).read_bytes()
                        try:
                            resolve(root,comparison_state,resolution_request,review=review)
                        except CheckError as error:
                            self.assertEqual(foreign.read_bytes(),b"foreign\n")
                            return str(error),original,(root/state_ref).read_bytes()
                        self.fail("settlement accepted a foreign out-of-scope change")
                    if directive.get("live_probe"):
                        # A write outside the armed boundary is never settled.
                        foreign=root/"src/foreign.py"
                        foreign.write_bytes(b"foreign\n")
                        try:
                            with self.assertRaises(CheckError):
                                resolve(root,comparison_state,resolution_request,review=review)
                        finally:
                            foreign.unlink()
                    resolved = resolve(root, comparison_state, resolution_request, review=review)
                    old_cycle=persisted["execution"]["review_cycle"]
                    with _state_cas(root,state_ref) as cas:
                        # W03e: tester close and review artifact validation remain
                        # independent of the single index/resolution CAS.
                        if shortened_lane:
                            # W05a.2b: the actual native return omits only identity.
                            # Keep the original complete fixture for comparison above.
                            identity_fields=("result_contract","variant","invocation_kind","dispatch_id",
                                             "agent","executor_agent","workflow_id","current_state",
                                             "bundle_sha256","prompt_sha256")
                            shortened={k:v for k,v in payload.items() if k not in identity_fields}
                            ret=save(ret["ref"],shortened)
                            legacy_code,legacy_report,_=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],
                                result=ret["ref"],boundary_evidence=ordinary["ref"],
                                ),root)
                            self.assertNotEqual(legacy_code,0)
                            if stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default"):
                                # W05b: raw reference only, exact canonical compile
                                # facts from the approved manifest; no inline duplicate.
                                shortened["result"]={k:v for k,v in shortened["result"].items()
                                                     if k!="compile_validation"}
                                shortened["result"]["compile_validation_ref"]=compile
                                ret=save(ret["ref"],shortened)
                        final_request={"boundary":active,"return":ret,"ordinary_evidence":ordinary}
                        if review and "review_report" in resolution_request:
                            final_request["review_report"]=resolution_request["review_report"]
                        original_state=(root/state_ref).read_bytes()
                        original_index=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        # Before the first resolution the history key is absent;
                        # preparation may also precede any tester delivery.
                        original_history=copy.deepcopy(persisted["execution"]["project_knowledge"].get("boundary_history",[]))
                        original_delivery_present="dispatch_return" in persisted["execution"]
                        original_delivery=copy.deepcopy(persisted["execution"].get("dispatch_return"))
                        original_advisor=copy.deepcopy(persisted["execution"].get("advisor_reconciliation"))
                        self.assertFalse(any(e.get("dispatch_id")==did for e in original_index))
                        if publisher_s2 == "fresh" and not review:
                            dependency = (manifest["ref"] if variant == "tester.pre" else
                                          post_case_evidence["ref"] if variant == "tester.verify" else
                                          report_ptr["ref"] if review else None)
                            self.publisher_s2_final_checks(root, state_ref, final_request, resolution_request,
                                payload, stage, active, claim, source, dependency)
                        if tester_facade and agent=="tester" and success:
                            # Semantically unchanged JSON is still a different
                            # dependency revision. Neither close retry nor
                            # core finalization may silently adopt it.
                            dependency_path=root/(manifest["ref"] if variant=="tester.pre" else post_case_evidence["ref"])
                            dependency_bytes=dependency_path.read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                refused=stage_tool("close",expected=1)
                                self.assertFalse(refused["runtime_updated"],refused)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                                with self.assertRaisesRegex(CheckError,"dependenc|changed after seal"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        if shortened_lane:
                            malformed=save(prefix+"closure-invalid-return.json",{})
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",{**final_request,"return":malformed})
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            bad_payloads=[{**shortened,"dispatch_id":"foreign-dispatch"},
                                          {k:v for k,v in shortened.items() if k!="result"},
                                          {k:v for k,v in shortened.items() if k!="context_preflight"},
                                          {k:v for k,v in shortened.items() if k!="proposed_event"}]
                            if "compile_validation" in shortened["result"]:
                                bad_payloads.append({**shortened,"result":{k:v for k,v in shortened["result"].items()
                                                                         if k!="compile_validation"}})
                            if "compile_validation_ref" in shortened["result"]:
                                bad_payloads.extend([
                                    {**shortened,"result":{k:v for k,v in shortened["result"].items() if k!="compile_validation_ref"}},
                                    {**shortened,"result":{**shortened["result"],"compile_validation":payload["result"]["compile_validation"]}},
                                    {**shortened,"result":{**shortened["result"],"compile_validation_ref":{**compile,"sha256":"0"*64}}}])
                            for bad_payload in bad_payloads:
                                invalid_return=save(prefix+"closure-invalid-normalized.json",bad_payload)
                                with self.assertRaises(CheckError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",
                                                   {**final_request,"return":invalid_return})
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if shortened_lane and stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default"):
                            # RT-25: a refused manifest is repaired and finalized
                            # under the same original claim and CAS.
                            manifest_path=root/manifest["ref"]
                            manifest_bytes=manifest_path.read_bytes()
                            original_manifest=json.loads(manifest_bytes)
                            surface=original_manifest["entries"][0]
                            bad_manifests=[
                                ({**original_manifest,"gaps":[{"surface_id":surface["surface_id"],"reason":"duplicate"}]},"duplicate surface_id"),
                                ({**original_manifest,"entries":[{**surface,"signature":"different signature"}]},"Prepared signature differs"),
                                ({**original_manifest,"entries":[]},"missing surface_id"),
                                ({**original_manifest,"entries":[{**surface,"surface_id":"foreign"}]},"unapproved target")]
                            for invalid_manifest,message in bad_manifests:
                                try:
                                    manifest_path.write_bytes(canonical_bytes(invalid_manifest))
                                    with self.assertRaisesRegex(CheckError,message):
                                        publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                    self.assertEqual((root/state_ref).read_bytes(),original_state)
                                finally:
                                    manifest_path.write_bytes(manifest_bytes)
                            compile_path=root/compile["ref"]
                            compile_bytes=compile_path.read_bytes()
                            try:
                                compile_path.write_bytes(canonical_bytes({**payload["result"]["compile_validation"],"commands":["another command"]}))
                                with self.assertRaisesRegex(CheckError,"compile_validation_ref differs"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                                # The full inline legacy transport must still
                                # enforce exact equality, never prefer stale facts.
                                inline=save(prefix+"legacy-inline-preparation.json",payload)
                                with self.assertRaisesRegex(CheckError,"differing fields commands"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",{**final_request,"return":inline})
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                            finally:
                                compile_path.write_bytes(compile_bytes)
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,"0"*64,"finalize-return",final_request)
                        self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if shortened_lane and stage=="IMPLEMENTATION":
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("normalized return pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if stage=="PRE_IMPLEMENT_TESTING" and success:
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("tester pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if stage=="TESTING" and success:
                            report_file=root/original_delivery["delivered_report"]["ref"]
                            original_report=report_file.read_bytes()
                            from knowledge_activation import _temporary as stage_finalization_bytes
                            def change_report_after_stage(parent,raw):
                                temp=stage_finalization_bytes(parent,raw)
                                report_file.write_bytes(original_report+b" ")
                                return temp
                            try:
                                with patch("knowledge_activation._temporary",side_effect=change_report_after_stage):
                                    with self.assertRaises(CheckError):
                                        publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            finally:
                                report_file.write_bytes(original_report)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if review and event=="blocked" and host_review=="authority":
                            # An incomplete reviewer gains nothing from an exact, clean retained input.
                            clean=_host_request(root,"put-evidence",{"workflow_id":workflow,"name_hint":"review-report",
                                "content":{**payload["result"],"review_summary":{"assessment":"no blocking findings"}}})["result"]
                            # Published first, so the reviewer's missing verdict is the only fault.
                            published_clean=json.loads(original_state)
                            published_clean["artifacts"]["review_report"]=clean["ref"]
                            publish_transition(root,state_ref,before["sha256"],
                                {"candidate":save(prefix+"clean-slot.json",published_clean)},update=True)
                            with self.subTest(substitution="incomplete reviewer"):
                                slot_bytes=(root/state_ref).read_bytes()
                                with self.assertRaisesRegex(CheckError,
                                        "^Review report pointer must match actual completed review disposition$"):
                                    publish_update(root,state_ref,sha256(slot_bytes),"finalize-return",
                                        {**final_request,"review_report":clean})
                                self.assertEqual((root/state_ref).read_bytes(),slot_bytes)
                            (root/state_ref).write_bytes(original_state)
                        if review and event!="blocked":
                            without_report={k:v for k,v in final_request.items() if k!="review_report"}
                            with self.assertRaisesRegex(CheckError,"exact review report pointer"):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",without_report)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            if publisher_s2 == "fresh":
                                self.publisher_s2_final_checks(root, state_ref, final_request, resolution_request,
                                    payload, stage, active, claim, source, report_ptr["ref"])
                            if host_review == "authority":
                                substituted=_host_request(root,"put-evidence",{"workflow_id":workflow,
                                    "name_hint":"review-report","content":{**payload["result"],
                                        "review_summary":{"assessment":"substituted"}}})["result"]
                                swapped=json.loads(original_state)
                                swapped["artifacts"]["review_report"]=substituted["ref"]
                                publish_transition(root,state_ref,before["sha256"],
                                    {"candidate":save(prefix+"substituted-slot.json",swapped)},update=True)
                                swapped_bytes=(root/state_ref).read_bytes()
                                with self.subTest(substitution="content"), self.assertRaisesRegex(
                                        CheckError,"^Persisted review report differs from actual structured return"):
                                    publish_update(root,state_ref,sha256(swapped_bytes),"finalize-return",
                                        {**final_request,"review_report":substituted})
                                self.assertEqual((root/state_ref).read_bytes(),swapped_bytes)
                                (root/state_ref).write_bytes(original_state)
                                # Nothing is accepted before the CAS; the exact request below then commits.
                                with patch("knowledge_activation.replace_locked",side_effect=OSError("review pre-CAS fault")):
                                    with self.assertRaisesRegex(OSError,"review pre-CAS fault"):
                                        publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                            # A lost acknowledgment has no result to read warnings from.
                            if limits is not None and (visits[stage]>1 or "slot_attempts" in limits):
                                result=publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                _assert_warnings(self,result,*expected_warnings)
                            else:
                                # Simulate lost acknowledgment after atomic reviewer
                                # cycle/index/history replacement.
                                with patch("knowledge_activation._sync_dir",side_effect=OSError("review post-CAS fault")):
                                    with self.assertRaises(OSError):
                                        publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                committed_bytes=(root/state_ref).read_bytes()
                                self.assertNotEqual(committed_bytes,original_state)
                                # The committed state is the only source of the outcome; the
                                # assertions below prove its one index row, resolution and cycle.
                                resolution_ref=json.loads(committed_bytes)["execution"]["project_knowledge"]["boundary_history"][-1]
                                recorded=json.loads((root/resolution_ref["ref"]).read_bytes())
                                result={"resolution":resolution_ref,"receipt":recorded["receipt"],
                                        "acceptance":recorded["acceptance"],
                                        "ordinary_success":recorded["outcome"]=="accepted"}
                                if host_review == "authority":
                                    with self.subTest(substitution="changed replay request"), self.assertRaises(CheckError):
                                        publish_update(root,state_ref,sha256(committed_bytes),"finalize-return",
                                            {**final_request,"review_report":substituted})
                                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                        else:
                            result=publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertFalse(result["retry_safe"])
                            self.assertFalse(result["transition_authorized"])
                            if limits is not None:
                                _assert_warnings(self,result,*expected_warnings)
                        after=(root/state_ref).read_bytes()
                        published=json.loads(after)
                        new_entry={**index_entry,"acceptance_ref":result["acceptance"]["ref"]}
                        self.assertEqual(published["metadata"]["raw_context"]["agent_outputs"],original_index+[new_entry])
                        self.assertNotIn("dispatch_claim",published["execution"]["project_knowledge"])
                        self.assertIsNone(published["execution"]["project_knowledge"].get(
                            "expected_review" if review else "outstanding_boundary"))
                        if not review:
                            self.assertIn({"dispatch_id":did,"evidence":result["receipt"]},
                                          published["execution"]["project_knowledge"]["results"])
                        self.assertEqual("dispatch_return" in published["execution"],original_delivery_present)
                        self.assertEqual(published["execution"].get("dispatch_return"),original_delivery)
                        self.assertEqual(published["execution"].get("advisor_reconciliation"),original_advisor)
                        if review:
                            self.assertEqual(published["execution"]["review_cycle"],old_cycle+(1 if event!="blocked" else 0))
                            expected_review=copy.deepcopy(resolved["review"])
                            if expected_review is not None and shortened_lane:
                                # The comparison used the full envelope; the
                                # committed review must pin the actual raw bytes.
                                expected_review["return"]=final_request["return"]
                            self.assertEqual(published["execution"]["project_knowledge"]["review"],expected_review)
                        self.assertEqual(published["execution"]["project_knowledge"]["boundary_history"],
                                         original_history+[result["resolution"]])
                        self.assertEqual(json.loads((root/result["acceptance"]["ref"]).read_bytes()),report)
                        with patch("knowledge_activation.replace_locked",side_effect=AssertionError("finalization replay cannot replace state")), \
                                self.assertRaisesRegex(CheckError,"exact outstanding boundary"):
                            publish_update(root,state_ref,sha256(after),"finalize-return",final_request)
                        self.assertEqual((root/state_ref).read_bytes(),after)
                        if publisher_s2 and stage == "IMPLEMENTATION":
                            for scenario in ("stale_preimage", "altered_committed_replay"):
                                with self.subTest(publisher_s2_replay=scenario, stage=stage):
                                    replay_request = final_request
                                    replay_digest = before["sha256"]
                                    if scenario == "altered_committed_replay":
                                        replay_digest = sha256(after)
                                        alias = save(prefix+"publisher-s2-replay-alias.json",payload)
                                        replay_request = {**final_request, "return": alias}
                                    with self.assertRaises(CheckError):
                                        publish_update(root,state_ref,replay_digest,"finalize-return",replay_request)
                                    self.assertEqual((root/state_ref).read_bytes(),after)
                        resolution_request["receipt"]=result["receipt"]
                        resolution=json.loads((root/result["resolution"]["ref"]).read_bytes())
                        if legacy_tester_seal and agent=="tester" and success:
                            receipt=json.loads((root/result["receipt"]["ref"]).read_bytes())
                            deps=receipt["stage_dependencies"]
                            self.assertNotIn("plan",deps)
                            self.assertNotIn("report_evidence",deps)
                            self.assertIn("manifest" if variant=="tester.pre" else "case_evidence",deps)
                        if tester_facade and agent=="tester" and success and variant=="tester.verify":
                            self.assertIn({"original":post_case_evidence,"snapshot":{
                                "ref":folder+"core-artifact-"+post_case_evidence["sha256"]+".bin",
                                "sha256":post_case_evidence["sha256"]}},resolution["artifact_snapshots"])
                        # W05a.2a: actual fresh protected finalization and
                        # replay retain deterministic metadata, not new facts.
                        if shortened_lane:
                            from check_result_contract import extract_payload
                            from knowledge_core import pointer as original_pointer
                            from knowledge_delivery_revision import snapshot_ref
                            from knowledge_result_lineage import committed_payload
                            raw_snapshot=snapshot_ref(workflow,resolution["return"]["sha256"])
                            saved_raw=original_pointer(root,workflow,raw_snapshot,json=False)
                            raw_payload,raw_errors=extract_payload(saved_raw.decode("utf-8-sig"))
                            self.assertFalse(raw_errors)
                            ref_only=stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default")
                            expected_projection={
                                "contract":"knowledge-normalized-return/v3",
                                "dispatch":boundary["dispatch"],
                                "claim":resolution["claim"],"raw_return":resolution["return"],
                                "raw_snapshot":raw_snapshot,
                                "envelope":{**payload,"executor_agent":dispatch["agent"]}}
                            expected_projection.update(ordinary_snapshot=snapshot_ref(workflow,resolution["diagnostic"]["sha256"]),
                                                       acceptance_snapshot=snapshot_ref(workflow,resolution["acceptance"]["sha256"]))
                            if ref_only:
                                expected_projection["compile_evidence"]={"original":compile,"snapshot":snapshot_ref(workflow,compile["sha256"])}
                            self.assertEqual(resolution["normalized_return"],expected_projection)
                            self.assertEqual(raw_payload,shortened)
                            self.assertNotIn("dispatch_id",raw_payload)
                            self.assertEqual(resolution["normalized_return"]["envelope"]["dispatch_id"],did)
                            self.assertEqual((root/final_request["return"]["ref"]).read_bytes(),saved_raw)
                            self.assertEqual(committed_payload(root,workflow,boundary,resolution,historical=True),
                                             (expected_projection["envelope"],[]))
                            forged=copy.deepcopy(resolution)
                            forged["normalized_return"]["envelope"]["dispatch_id"]="forged"
                            with self.assertRaises(CheckError):
                                committed_payload(root,workflow,boundary,forged,historical=True)
                            self.assertEqual((root/state_ref).read_bytes(),after)
                        else:
                            self.assertNotIn("normalized_return",resolution)
                    self.assertEqual(len(cas),1,"one state CAS per finalized return")
                    self.assertIs(result["ordinary_success"], success and event not in ("findings_found","test_artifact_failure"))
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], stage)
                    if directive.get("live_probe"):
                        context(root,persisted)
                    if ((publisher_s2 == "review" and stage == "PRE_IMPLEMENT_TESTING")
                            or (publisher_s2 == "review_failure" and stage == "TESTING")):
                        # Probe the real entry boundary: normal transition publication
                        # cannot produce CODE_REVIEW with either negative lineage.
                        # Do not forge a review-stage history to reach prepare's later fence.
                        from knowledge_core import latest, pointer, closed as settled_closed
                        from knowledge_result_lineage import committed_payload
                        from knowledge_transition import transition_edge
                        original_state = (root/state_ref).read_bytes()
                        knowledge = persisted["execution"]["project_knowledge"]
                        records = settled_closed(root, workflow, knowledge)
                        latest_boundary, latest_resolution = records[-1]
                        last, receipt = latest(root, workflow, knowledge)
                        self.assertEqual(latest_boundary["state"], stage)
                        self.assertEqual(last, latest_resolution["receipt"])
                        self.assertEqual(receipt, pointer(root, workflow, last))
                        actual_payload, issues = committed_payload(root, workflow, latest_boundary, latest_resolution)
                        self.assertEqual(issues, [])
                        with self.subTest(publisher_s2_review_entry=stage):
                            if stage == "PRE_IMPLEMENT_TESTING":
                                self.assertEqual(latest_resolution["outcome"], "accepted")
                                self.assertEqual(actual_payload["proposed_event"], "baseline_ready")
                                self.assertFalse(any(b["state"] == "TESTING" for b, _ in records))
                                with self.assertRaisesRegex(CheckError, "^Event/target not uniquely defined in authoritative state model$") as refused:
                                    transition_edge(root, persisted, "tests_passed", "CODE_REVIEW")
                            else:
                                self.assertEqual(latest_resolution["outcome"], "failed")
                                self.assertFalse(result["ordinary_success"])
                                self.assertEqual(actual_payload["proposed_event"], "testing_blocked")
                                delivered = pointer(root, workflow, receipt["tester_delivery"])
                                self.assertEqual(delivered["status"], "blocked")
                                self.assertEqual(delivered["failures"][0]["classification"], "environment_or_tooling")
                                with self.assertRaisesRegex(CheckError, "^Ordinary accepted return differs from proposed event$") as refused:
                                    advance("tests_passed", "CODE_REVIEW")
                            self.assertEqual(refused.exception.code, "candidate_transition_invalid")
                            self.assertEqual((root/state_ref).read_bytes(), original_state)
                        if stage == "TESTING":
                            return
                    if publisher_s2 and (review or (publisher_s2 == "failure" and stage == "IMPLEMENTATION")):
                        if review:
                            self.assertEqual(persisted["execution"]["review_cycle"], 1)
                        elif publisher_s2 == "failure":
                            self.assertFalse(result["ordinary_success"])
                            self.assertIsNone(persisted["execution"]["project_knowledge"].get("outstanding_boundary"))
                        return
                    if captured_units and not review:
                        committed=json.loads((root/resolution_request["receipt"]["ref"]).read_bytes())
                        if stage=="IMPLEMENTATION":
                            if early_unit:
                                self.assertIn("execution_unit_completion",committed)
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                retry={**dispatch,"dispatch_id":did+"-redispatch"}
                                with self.assertRaises(CheckError):
                                    prepare(root,persisted,{"dispatch":save(prefix+"redispatch.json",retry),
                                                           "allowed_paths":[source]})
                                continue
                            if early_peer:
                                self.assertIn("unit_handover",committed)
                                self.assertEqual("execution_unit_completion" in committed,success)
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                if not success:
                                    writer_dispatch={**dispatch,"dispatch_id":did+"-premature-writer","execution_unit_id":"TASK-002"}
                                    with self.assertRaises(CheckError):
                                        prepare(root,persisted,{"dispatch":save(prefix+"premature-writer-after-fail.json",writer_dispatch),
                                                               "allowed_paths":[expanded_source]+knowledge_paths})
                                    self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                            if captured_units=="shared" or post_unit and not later_first:
                                self.assertIn("unit_handover",committed)
                            if not success:
                                self.assertNotIn("execution_unit_completion",committed)
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                            self.assertIn("execution_unit_completion",committed)
                            if (captured_units=="post_shared" and not post_unit
                                    or captured_units=="same_side" and not later_peer):
                                # Accepted writer or first later owner does not
                                # settle remaining mandatory production work.
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                    if idle_operational_stage==stage:
                        from check_knowledge_targets import canonical_digest as operational_digest
                        k=persisted["execution"]["project_knowledge"]
                        boundaries=copy.deepcopy(k["boundary_history"])
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        self.assertEqual(resolution["outcome"],"accepted")
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"fixture external runner unavailable"}
                        ordinary_update(ordinary,"w01a-operational-blocker")
                        before=(root/state_ref).read_bytes()
                        diagnostic=save(prefix+"operational-diagnostic.json",{"observed":"fixture runner unavailable"})
                        value={"contract":"knowledge-core-operational-blocker/v1","workflow_id":workflow,
                               "from_state":stage,"classification":"environment_or_tooling",
                               "reason":persisted["execution"]["blocker"]["reason"],"state_sha256":sha256(before),
                               "history_digest":operational_digest(persisted["history"]),"intent":k["intent"],
                               "boundary_history_digest":operational_digest(boundaries),"diagnostic":diagnostic}
                        proof=save(prefix+"operational-proof.json",value)
                        with self.assertRaisesRegex(CheckError,"Ordinary accepted return differs from proposed event"):
                            advance("blocked","BLOCKED")
                        stale=save(prefix+"stale-operational-proof.json",{**value,"state_sha256":"0"*64})
                        with self.assertRaisesRegex(CheckError,"differs from exact idle frontier"):
                            advance("blocked","BLOCKED",operational_blocker=stale)
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING",operational_blocker=proof)
                        advance("blocked","BLOCKED",operational_blocker=proof)
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        advance("resume_implementation","IMPLEMENTATION")
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        # Normal readiness and final completion still use the
                        # original accepted return and existing full gates.
                    if idle_cancel_stage==stage:
                        from knowledge_transition import proposal
                        from check_knowledge_targets import canonical_digest as cancel_history_digest
                        k=persisted["execution"]["project_knowledge"]
                        before=(root/state_ref).read_bytes()
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        boundaries=copy.deepcopy(k["boundary_history"])
                        testing=copy.deepcopy(persisted["testing"])
                        pre_receipt=None
                        if captured_units:
                            self.assertEqual(stage,"PRE_IMPLEMENT_TESTING")
                            pre_receipt=resolution_request["receipt"]
                            pre_raw=(root/pre_receipt["ref"]).read_bytes()
                            self.assertFalse((root/INDEX).exists())
                            self.assertFalse((root/doc).exists())
                            retained_test=(root/verification).read_bytes()
                        # Cancellation is host-only: the ordinary publisher refuses the target outright.
                        with self.assertRaisesRegex(CheckError,"host cancel action"):
                            advance("cancelled","CANCELLED")
                        self.assertEqual((root/state_ref).read_bytes(),before)
                        consent=_user_decision(root,workflow,"idle-"+stage.lower())
                        # One fact per refusal: a validly hashed non-user record, and a wrong digest on the user's path.
                        not_user=save(folder+"not-a-user-decision.json",{"claim":"not a retained user decision"})
                        for label,code,revision,payload in (
                                ("missing-consent","invalid_request",None,{}),
                                ("non-user-evidence","user_decision_invalid",None,{"user_decision_ref":not_user}),
                                ("wrong-digest","evidence_unusable",None,{"user_decision_ref":{**consent,"sha256":"0"*64}}),
                                ("stale-revision","stale_revision","0"*64,{"user_decision_ref":consent})):
                            with self.subTest(host_cancel_refusal=label):
                                with self.assertRaises(_knowledge_operations.OperationError) as denied:
                                    _submit_request(root,workflow,revision or sha256((root/state_ref).read_bytes()),
                                                    f"{workflow}:{stage}-{label}","cancel",payload)
                                self.assertEqual(denied.exception.code,code,str(denied.exception))
                            refused=json.loads((root/state_ref).read_bytes())
                            refused.pop("operation_head",None)
                            unchanged=json.loads(before)
                            unchanged.pop("operation_head",None)
                            self.assertEqual(refused,unchanged,"a refused cancel must leave the business state unchanged")
                        persisted=json.loads((root/state_ref).read_bytes())
                        # Simulate an outstanding core boundary at the proposal
                        # layer; the real publisher also validates persisted state.
                        invalid=copy.deepcopy(persisted)
                        invalid["execution"]["project_knowledge"]["outstanding_boundary"]=active
                        with self.assertRaisesRegex(CheckError,"Resolve outstanding core work"):
                            proposal(root,invalid,{})
                        cancel_revision=sha256((root/state_ref).read_bytes())
                        cancelled=_submit_request(root,workflow,cancel_revision,
                            f"{workflow}:{stage}-host-cancel","cancel",{"user_decision_ref":consent})
                        self.assertEqual(cancelled["status"],"committed",cancelled)
                        committed=(root/state_ref).read_bytes()
                        self.assertEqual(_submit_request(root,workflow,cancel_revision,
                            f"{workflow}:{stage}-host-cancel","cancel",{"user_decision_ref":consent}),cancelled)
                        self.assertEqual((root/state_ref).read_bytes(),committed)
                        persisted=json.loads((root/state_ref).read_bytes())
                        self.assertEqual(persisted["current_state"],"CANCELLED")
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(persisted["testing"],testing)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(historical(root,persisted)["resolution_count"],len(boundaries))
                        terminal=(root/state_ref).read_bytes()
                        # The original user decision is immutable.
                        raw=(root/consent["ref"]).read_bytes()
                        try:
                            (root/consent["ref"]).write_bytes(b"{}")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            (root/consent["ref"]).write_bytes(raw)
                        if pre_receipt:
                            self.assertEqual((root/pre_receipt["ref"]).read_bytes(),pre_raw)
                            self.assertEqual((root/verification).read_bytes(),retained_test)
                            self.assertFalse((root/INDEX).exists())
                            self.assertFalse((root/doc).exists())
                            self.assertIsNone(persisted["execution"]["project_knowledge"]["completion"])
                            remove_git_dir(root/".git")
                            self.assertEqual(historical(root,persisted)["resolution_count"],len(boundaries))
                        return "idle_cancelled"
                    if implementation_refusal_stop and stage=="IMPLEMENTATION":
                        # Reproduce incident B using the actual unprofiled v6
                        # publisher and accepted return, not a fabricated failure.
                        k=persisted["execution"]["project_knowledge"]
                        self.assertNotIn("contract_profile",k)
                        self.assertEqual(resolution["outcome"],"accepted")
                        self.assertEqual(payload["proposed_event"],"implementation_ready")
                        history=copy.deepcopy(k["boundary_history"])
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        self.assertIsNone(k.get("outstanding_boundary"))
                        denied_dispatch=copy.deepcopy(dispatch)
                        denied_dispatch["dispatch_id"]="w01a-next-unit"
                        denied={"dispatch":save(prefix+"denied-dispatch.json",denied_dispatch),
                                "allowed_paths":request["allowed_paths"]}
                        with self.assertRaises(CheckError) as error:
                            prepare(root,persisted,denied)
                        self.assertEqual(error.exception.code,"retry_predecessor_invalid")
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"fixture second unit admission denied"}
                        ordinary_update(ordinary,"w01a-blocker")
                        # Existing event agreement remains strict without proof.
                        with self.assertRaisesRegex(CheckError,"Ordinary accepted return differs from proposed event"):
                            advance("blocked","BLOCKED")
                        proof=admission_refusal(root,persisted,denied)
                        self.assertEqual(proof["code"],"retry_predecessor_invalid")
                        self.assertFalse(proof["transition_authorized"])
                        proof_ref=save(prefix+"admission-refusal.json",proof)
                        # The same proof cannot authorize a normal success event.
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING",admission_refusal=proof_ref)
                        advance("blocked","BLOCKED",admission_refusal=proof_ref)
                        host_cancel("admission-refusal")
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],history)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        self.assertEqual(historical(root,persisted)["resolution_count"],len(history))
                        return
                    if review:
                        self.assertEqual(persisted["execution"]["review_cycle"],old_cycle+(1 if event!="blocked" else 0))
                if lifecycle:
                    targets={"PREPARE_CODEBASE":"PRE_IMPLEMENT_TESTING","PRE_IMPLEMENT_TESTING":"IMPLEMENTATION","IMPLEMENTATION":"TESTING","TESTING":"CODE_REVIEW","CODE_REVIEW":"COMPLETED","REMEDIATION":"TESTING"}
                    target=targets[stage]
                    if directive.get("fail"):
                        advance(failed_event,"REMEDIATION")
                    elif directive.get("blocked"):
                        held=copy.deepcopy(persisted)
                        held["execution"]["blocker"]={"resume_target":"TESTING","reason":"fixture runner unavailable"}
                        ordinary_update(held,"s6-testing-blocker")
                        advance(failed_event,"BLOCKED")
                        advance("resume_testing","TESTING")
                    elif resume and passed_event=="blocked" and stage=="IMPLEMENTATION":
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":"fixture resolved blocker"}
                        ordinary_update(ordinary,"record-blocker")
                        advance("blocked","BLOCKED")
                        with self.assertRaisesRegex(CheckError,"recorded blocker resume_target"):
                            advance("resume_testing","TESTING")
                        advance("resume_implementation","IMPLEMENTATION")
                    elif revision and passed_event=="spec_or_scope_change_required":
                        advance(passed_event,"PLANNING")
                        old_approval=persisted["approval"]["knowledge_approval_ref"]
                        rebind()
                        if unit_revision:
                            self.assertNotEqual(intent["knowledge_intent"]["approval_ref"],old_approval)
                            self.assertEqual(persisted["current_state"],"PLAN_REVIEW")
                            advance("approved","PRE_IMPLEMENT_TESTING")
                        else:
                            self.assertEqual(intent["knowledge_intent"]["approval_ref"],old_approval)
                            with self.assertRaisesRegex(CheckError,"exact decision used for rebind"):
                                advance("plan_revision_ready","PRE_IMPLEMENT_TESTING")
                            advance("plan_revision_ready","PRE_IMPLEMENT_TESTING",revision_decision=req["revision_decision"])
                    elif advisor_only and review and visits[stage]==1:
                        check={"workflow_id":workflow,"mode":"checkpoint","status":"needs_resolution",
                               "problems":[],"outstanding":["advisor-concern-1"]}
                        with patch("knowledge_transition.verify_advisor_after_review",return_value=check):
                            with self.assertRaisesRegex(CheckError,"differs from proposed event"):
                                advance("findings_found","REMEDIATION")
                            # A mismatched current check cannot authorize remediation.
                            stale={**check,"outstanding":["stale"]}
                            with self.assertRaisesRegex(CheckError,"differs from current checkpoint"):
                                advance("findings_found","REMEDIATION",advisor_check=stale)
                            advance("findings_found","REMEDIATION",advisor_check=check)
                        self.assertEqual(payload["proposed_event"],"review_accepted")
                    elif passed_event=="findings_found":
                        target="REMEDIATION_APPROVAL" if expand_scope else ("REMEDIATION" if s6 or remediation=="production" else "TESTING")
                        advance(passed_event,target)
                        if expand_scope:
                            ordinary=copy.deepcopy(persisted)
                            ordinary["approval"].update(remediation_status="approved",requested_remediation_scope=[remediation_source],
                                approved_remediation_scope=[remediation_source],remediation_approval_ref="fixture-remediation-approval",
                                knowledge_approval_ref="fixture-remediation-approval")
                            if not active_v6:
                                ordinary_update(ordinary,"scope-expansion-approval")
                            rebind(expanded=True)
                            advance("approved","REMEDIATION")
                        if remediation=="test":
                            self.assertEqual(persisted["testing"]["source_state"],"TEST_REMEDIATION")
                    elif review and correct_stage and visits[stage]==1:
                        k=persisted["execution"]["project_knowledge"]
                        delivery=next(item for item in reversed(k["boundary_history"])
                            if json.loads((root/json.loads((root/item["ref"]).read_bytes())["boundary"]["ref"]).read_bytes())
                               ["state"]==correct_stage)
                        self._correct(root,state_ref,workflow,"earlier-"+correct_stage.lower(),"delivery",delivery)
                        persisted=json.loads((root/state_ref).read_bytes())
                        self.assertEqual(persisted["current_state"],correct_stage)
                        stages.extend(stages[next(n for n,row in enumerate(stages) if row[0]==correct_stage):])
                    elif review and s6 and len(s6_refs)<(2 if s6=="b3" else 1):
                        # CHG-001/B: the accepted review stands; only `complete` finds the obligations missing.
                        second=bool(s6_refs)
                        missing=[doc] if second else list(knowledge_paths)
                        receipt,failure_ref=s6_core_complete(missing)
                        s6_refused_publications(receipt,failure_ref)
                        advance("findings_found","REMEDIATION",s6_failure=failure_ref)
                        s6_refs.append(failure_ref)
                        self.assertIsNone(persisted["execution"]["project_knowledge"].get("completion"))
                        with self.assertRaises(CheckError):
                            complete(root,persisted)
                        extras=[("s6-extra-source",missing+[source],None)]
                        if s6 in ("b2","b3"):
                            extras.append(("s6-extra-approved-file",missing+[expanded_source],None))
                        if s6=="b2":
                            extras.append(("s6-unit-regrant",missing,"TASK-001"))
                        if second:
                            extras.append(("s6-index-again",list(knowledge_paths),None))
                        # Code the failed-report repair may add: a REMEDIATION task path under trace, else unit code.
                        code=expanded_source if planning_trace else source
                        def widened(*paths, unit=None, label):
                            return (label,sorted({*missing,*paths}),unit)
                        wide_refused=[widened(code,verification,label="s6-wide-tester"),
                                      widened(code,"src/refund/unapproved.py",label="s6-wide-unapproved"),
                                      ("s6-wide-without-documents",[code],None),
                                      ("s6-wide-missing-document",sorted([missing[0],code]),None),
                                      widened(code,unit="TASK-001",label="s6-wide-unit-regrant")]
                        if s6=="b3" and not second:
                            # Index only; TESTING blocks and resumes, then routes production_failure twice.
                            s6_row(rem_stage,paths=missing,write=[(INDEX,True)],refuse=extras,selector=missing)
                            s6_row(test_stage,blocked=True)
                            # A `blocked` report widens nothing: the next repair is still documents only.
                            s6_row((*test_stage[:4],"production_failure"),fail=True,blocked_report=True,resumed=True,
                                   refuse=[("s6-tester-source",[verification,source],None)])
                            s6_row(rem_stage,paths=missing,write=[(doc,False)],refuse=extras,
                                   source_state="REMEDIATION")
                            s6_row((*test_stage[:4],"production_failure"),fail=True)
                            # A verified `failed` report: documents and approved code. Under trace `source`
                            # belongs to the IMPLEMENTATION task only.
                            refused=wide_refused+([widened(source,label="s6-wide-implementation-code"),
                                widened(source,code,label="s6-wide-both-code")] if planning_trace else [])
                            s6_row(rem_stage,paths=sorted([*missing,code]),write=[(code,"failed-repair"),(doc,"revised")],
                                   source_state="REMEDIATION",wide=True,repair=missing,rule_code=code,refuse=refused)
                            # `failed` then `blocked`: the earlier failed report grants nothing.
                            s6_row((*test_stage[:4],"production_failure"),fail=True,no_report=True)
                            s6_row(rem_stage,paths=missing,write=[(doc,"after-blocked")],source_state="REMEDIATION",
                                   refuse=extras+[widened(code,label="s6-closed-code")])
                        else:
                            s6_row(rem_stage,paths=missing,write=[(item,True) for item in missing],
                                   refuse=extras,live_probe=s6=="b2")
                        if s6=="b2":
                            # After the post-unit revision only code outside the retained unit may be added.
                            s6_row((*test_stage[:4],"production_failure"),fail=True)
                            s6_row(rem_stage,paths=sorted([*missing,expanded_source]),
                                   write=[(expanded_source,"failed-repair")],wide=True,repair=missing,live_probe=True,
                                   refuse=[widened(source,label="s6-post-retained-code"),
                                           widened(source,expanded_source,label="s6-post-both-code"),
                                           widened(expanded_source,verification,label="s6-post-tester")])
                        s6_row(test_stage,refuse=[("s6-tester-doc",[verification,doc],None)])
                        if second:
                            # A genuine later finding follows the ordinary route, not the doc grant.
                            s6_row((*review_stage[:3],"findings_found","blocked"),finding=expanded_source)
                            # Ordinary rules apply again: only a trace refuses the doc in place of its task paths.
                            s6_row(rem_stage,paths=[expanded_source],write=[(expanded_source,True)],
                                   refuse=[("s6-stale-grant",[doc],None)] if planning_trace else [],selector=None)
                            s6_row(test_stage)
                        s6_row(review_stage)
                    elif review:
                        if freshness_hook is not None:
                            freshness_hook("completing", root, None)
                        completion=save(folder+"completion.json",complete(root,persisted))
                        if host_review:
                            report_path=root/persisted["artifacts"]["review_report"]
                            report_bytes=report_path.read_bytes()
                            before_completion=(root/state_ref).read_bytes()
                            try:
                                report_path.write_bytes(report_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    advance(passed_event,target,completion)
                                self.assertEqual((root/state_ref).read_bytes(),before_completion)
                            finally:
                                report_path.write_bytes(report_bytes)
                        if tester_facade:
                            dependency_path=root/post_case_evidence["ref"]
                            dependency_bytes=dependency_path.read_bytes()
                            before_completion=(root/state_ref).read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    advance(passed_event,target,completion)
                                self.assertEqual((root/state_ref).read_bytes(),before_completion)
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        advance(passed_event,target,completion)
                    else:
                        if tester_facade and stage=="TESTING":
                            dependency_path=root/post_case_evidence["ref"]
                            dependency_bytes=dependency_path.read_bytes()
                            before_transition=(root/state_ref).read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    advance(passed_event,target)
                                self.assertEqual((root/state_ref).read_bytes(),before_transition)
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            manifest=root/persisted["artifacts"]["base_spec_test_manifest"]
                            original=manifest.read_bytes()
                            manifest.write_bytes(original+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"Tester evidence differs|Delivery report/dependencies/workspace"):
                                    advance(passed_event,target)
                            finally:
                                manifest.write_bytes(original)
                        if stage=="PREPARE_CODEBASE":
                            manifest=root/persisted["artifacts"]["codebase_preparation_manifest"]
                            original=manifest.read_bytes()
                            manifest.write_bytes(original+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"Preparation dependencies changed"):
                                    advance(passed_event,target)
                            finally:
                                manifest.write_bytes(original)
                        if captured_units=="same_side" and stage=="IMPLEMENTATION":
                            self.assertTrue(later_peer and success)
                            advance(passed_event,target,probe_stale_aggregate=True)
                        else:
                            advance(passed_event,target)
        expected_count=2*len(stages) if full_matrix else (len(stages) if lifecycle else 12)
        if captured_units:
            expected_count+=7 if captured_units=="same_side" else 4 if captured_units=="post_shared" else 2
        self.assertEqual(len(persisted["execution"]["project_knowledge"]["boundary_history"]),expected_count)
        self.assertIsNotNone(persisted["execution"]["project_knowledge"]["review"])
        if limits is not None:
            self.assertEqual(testing_entries,list(range(1,visits["TESTING"]-len(testing_resumes)+1)))
        if lifecycle:
            self.assertEqual(persisted["status"],"completed")
            self.assertEqual(persisted["current_state"],"COMPLETED")
            self.assertEqual(persisted["execution"]["project_knowledge"]["completion"],completion)
            self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if s6:
                self.assertEqual(len(s6_refs),2 if s6=="b3" else 1)
                routed=[json.loads((root/item["ordinary_decision"]["ref"]).read_bytes()) for item in persisted["history"]
                        if (item.get("from_state"),item.get("to_state"))==("CODE_REVIEW","REMEDIATION")]
                for ref in s6_refs:
                    self.assertTrue(any(ref in decision["evidence"] for decision in routed),ref)
            if capture_pre_revision:
                from knowledge_core import pointer
                chain=[pointer(root,workflow,p,historical=True)
                       for p in persisted["execution"]["project_knowledge"]["intent_provenance"]]
                self.assertEqual(len(chain),1+int(capture_pre_revision)+int(capture_post_revision))
                for item in chain[1:1+int(capture_pre_revision)]:
                    proof=pointer(root,workflow,item["plan_check"],historical=True)["unit_revision"]
                    predecessor=root/proof["previous_result"]["ref"]
                    raw=predecessor.read_bytes()
                    try:
                        predecessor.write_bytes(raw+b" ")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                    finally:
                        predecessor.write_bytes(raw)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if remediation_units or capture_post_revision:
                proof=json.loads((root/req["plan_check"]["ref"]).read_bytes())["unit_revision"]
                aggregate_path=root/proof["aggregate_transition"]["ref"]
                original=aggregate_path.read_bytes()
                try:
                    aggregate_path.write_bytes(original+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    aggregate_path.write_bytes(original)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if planning_trace and (revision or remediation_units):
                # The earlier implementation-plan snapshot is independently
                # authoritative even after a revised plan replaces its alias.
                for slot in (("implementation_plan","tasks","verification_plan") if verification_reapproval
                             else ("implementation_plan","tasks") if remediation_units else ("implementation_plan",)):
                    old_snapshot=root/trace["sources"][slot]["snapshot"]["ref"]
                    original=old_snapshot.read_bytes()
                    try:
                        old_snapshot.write_bytes(original+b" ")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                    finally:
                        old_snapshot.write_bytes(original)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if planning_trace:
                # Historical replay consumes the exact approved source snapshot,
                # not a new projection derived from mutable planning aliases.
                pair=trace["sources"]["spec"]
                snapshot_path=root/pair["snapshot"]["ref"]
                original=snapshot_path.read_bytes()
                try:
                    snapshot_path.write_bytes(original+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    snapshot_path.write_bytes(original)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if tester_facade:
                # Historical verification must use the retained snapshot,
                # not the mutable POST case evidence alias.
                dependency_path=root/post_case_evidence["ref"]
                dependency_bytes=dependency_path.read_bytes()
                snapshot=root/(folder+"core-artifact-"+post_case_evidence["sha256"]+".bin")
                snapshot_bytes=snapshot.read_bytes()
                try:
                    dependency_path.unlink()
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                    snapshot.write_bytes(snapshot_bytes+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    snapshot.write_bytes(snapshot_bytes)
                    dependency_path.write_bytes(dependency_bytes)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            history=persisted["execution"]["project_knowledge"]["boundary_history"]
            snapshots=[]
            for ptr in history:
                item=json.loads((root/ptr["ref"]).read_text(encoding="utf-8"))
                snapshots.extend(item.get("artifact_snapshots",[]))
            self.assertTrue(snapshots)
            if closure_unindexed=="default":
                # All committed raw inputs must remain verifiable without
                # original aliases, including pointers in ordinary decisions.
                records=[json.loads((root/ptr["ref"]).read_text(encoding="utf-8")) for ptr in history]
                candidate=records[0]["normalized_return"]
                aliases={}
                for item in records:
                    for field in ("return","acceptance","diagnostic"):
                        original=root/item[field]["ref"]
                        aliases[original]=original.read_bytes()
                compile_snapshots=[]
                if closure_unindexed in ("all","default") and preparation:
                    for item in records:
                        compile_evidence=item.get("normalized_return",{}).get("compile_evidence")
                        if compile_evidence:
                            compile_path=root/compile_evidence["original"]["ref"]
                            aliases[compile_path]=compile_path.read_bytes()
                            compile_snapshots.append(root/compile_evidence["snapshot"]["ref"])
                    self.assertTrue(compile_snapshots)
                try:
                    for i,original in enumerate(aliases):
                        if i%2:
                            original.write_bytes(b"later alias bytes")
                        else:
                            original.unlink()
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                    for field in ("raw_snapshot","acceptance_snapshot","ordinary_snapshot"):
                        target=root/candidate[field]["ref"]
                        content=target.read_bytes()
                        try:
                            target.write_bytes(b"tampered committed snapshot")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            target.write_bytes(content)
                    for target in compile_snapshots:
                        content=target.read_bytes()
                        try:
                            target.write_bytes(b"tampered compile snapshot")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            target.write_bytes(content)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                finally:
                    for original,content in aliases.items():
                        original.write_bytes(content)
            transitions=persisted["execution"]["project_knowledge"]["transition_provenance"]
            self.assertTrue(transitions)
            altered=copy.deepcopy(persisted)
            altered["execution"]["project_knowledge"]["transition_provenance"].pop()
            with self.assertRaises(CheckError):
                historical(root,altered)
            if active_v6:
                # Removing both review-check pointers while retaining matching
                # hashes must not downgrade an activated record to staged history.
                altered=copy.deepcopy(persisted)
                entry=altered["history"][0]
                self.assertEqual(entry["to_state"],"PLAN_REVIEW")
                old_decision=json.loads((root/entry["ordinary_decision"]["ref"]).read_text(encoding="utf-8"))
                old_decision.pop("plan_check")
                entry["ordinary_decision"]=save(folder+"omitted-review-check.json",old_decision)
                old_proof=json.loads((root/transitions[0]["ref"]).read_text(encoding="utf-8"))
                old_proof.pop("review_plan_check")
                old_proof["entry"]=entry
                altered["execution"]["project_knowledge"]["transition_provenance"][0]=save(folder+"omitted-review-proof.json",old_proof)
                with self.assertRaises(CheckError):
                    historical(root,altered)
                # Independently exercise the historical transition reader, since
                # the full audit can refuse earlier at the intent-history hash.
                from knowledge_transition_history import verify as verify_transitions
                with self.assertRaisesRegex(CheckError,"mandatory preapproval plan check"):
                    verify_transitions(root,altered,{},[])
            older=next(p for p in snapshots if p["original"]["ref"].endswith("pre-test-report.md"))
            current=root/older["original"]["ref"]
            current.write_bytes(b"later canonical report")
            self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            target=root/older["snapshot"]["ref"]
            raw=target.read_bytes()
            target.write_bytes(b"tampered snapshot")
            with self.assertRaises(CheckError):
                historical(root,persisted)
            target.write_bytes(raw)
            self.assertEqual(persisted["execution"]["review_cycle"],visits["CODE_REVIEW"] if s6 else (2 if remediation or correct_stage else 1) if active_v6 else (3 if remediation else 2))
            if capture=="greenfield":
                self.assertTrue((root/INDEX).is_file())
                self.assertTrue((root/doc).is_file())
                receipt=json.loads((root/completion["ref"]).read_text(encoding="utf-8"))
                self.assertEqual(receipt["outcome"],"passed")
            elif capture=="no-capture":
                self.assertFalse((root/INDEX).exists())
                receipt=json.loads((root/completion["ref"]).read_text(encoding="utf-8"))
                self.assertEqual(receipt["outcome"],"enabled_no_capture_required")
            if active_v6:
                validator=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/validate_runtime_state.py"),"--root",str(root),"--state",state_ref],capture_output=True,text=True)
                self.assertEqual(validator.returncode,0,validator.stdout+validator.stderr)
                verified=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),"--root",str(root),"--state",state_ref,"--phase","verify"],capture_output=True,text=True)
                self.assertEqual(verified.returncode,0,verified.stdout+verified.stderr)
        if probe is not None:
            probe(SimpleNamespace(root=root, workflow=workflow, folder=folder, save=save, state=persisted))
        if lifecycle and open_capture is not None:
            open_capture("terminal", persisted["current_state"], root)

    # --- Review remediation PRE baseline (spec-first) ---

    def _replay_case(self, label, reason, call):
        """One replay negative in its own subTest; an admitted replay fails only that case."""
        with self.subTest(replay=label), self.assertRaisesRegex(CheckError, reason):
            call()

    def _correct(self, root, state_ref, workflow, label, kind, target):
        """One host `successor` invalidation under its own retained user decision."""
        response = _submit_request(root, workflow, sha256((root / state_ref).read_bytes()),
            f"{workflow}:{label}", "successor", {"kind": "invalidate", "target": {"kind": kind, "ref": target},
                "reason": "fixture correction " + label, "user_decision_ref": _user_decision(root, workflow, label)})
        self.assertEqual(response["status"], "committed", response)
        return response["result"]

    def _delivery(self, root, persisted, dispatch_id):
        for item in persisted["execution"]["project_knowledge"]["boundary_history"]:
            resolution = json.loads((root / item["ref"]).read_bytes())
            if resolution["dispatch_id"] == dispatch_id:
                return item, resolution
        self.fail("No delivery for " + dispatch_id)

    def _receipt_id(self, p, dispatch_id):
        view = _host_request(p.root, "inspect", {"workflow_id": p.workflow})["result"]
        return next(row["receipt"]["receipt_id"] for row in view["attempts"] if row["dispatch_id"] == dispatch_id)

    def _withdraw_unit(self, p, dispatch_id, label):
        """Invalidate one delivered unit's integration receipt (and its linked delivery), then keep the delta."""
        receipt = self._receipt_id(p, dispatch_id)
        self._correct(p.root, p.state_ref, p.workflow, label, "receipt", receipt)
        self._keep(p, receipt, label)

    def _keep(self, p, receipt, label):
        response = _submit_request(p.root, p.workflow, sha256((p.root / p.state_ref).read_bytes()),
            f"{p.workflow}:{label}-keep", "successor", {"kind": "accept-as-is",
                "target": {"kind": "receipt", "ref": receipt}, "reason": "fixture keep",
                "user_decision_ref": _user_decision(p.root, p.workflow, label + "-keep")})
        self.assertEqual(response["status"], "committed", response)

    def _finish_cancelled(self, p, label):
        cancelled = _submit_request(p.root, p.workflow, sha256((p.root / p.state_ref).read_bytes()),
            f"{p.workflow}:{label}-host-cancel", "cancel",
            {"user_decision_ref": _user_decision(p.root, p.workflow, label + "-cancel")})
        self.assertEqual(cancelled["status"], "committed", cancelled)
        persisted = p.reload()
        k = persisted["execution"]["project_knowledge"]
        self.assertEqual(historical(p.root, persisted)["resolution_count"], len(k["boundary_history"]))
        return persisted

    def _finish_completed(self, p, label):
        """Fresh final test and review after an implementation exit; the completed history must verify."""
        self.admitted("fresh final test", lambda: p.settle_tester(label + "-test", success=True))
        self.admitted("fresh review and completion", lambda: p.settle_review(label + "-review"))
        persisted = p.reload()
        self.assertEqual(persisted["status"], "completed")
        k = persisted["execution"]["project_knowledge"]
        self.assertEqual(historical(p.root, persisted)["resolution_count"], len(k["boundary_history"]))

    def _pre_probe_run(self, units, probe, **kwargs):
        self.exercise_disabled_intent(named_pre=True, unit_specs=units, pre_probe=probe, **kwargs)

    @staticmethod
    def _unit(unit_id, scope, *, inputs=None, required=True):
        return {"unit_id": unit_id, "vector_ids": ["V-" + unit_id], "selector": "fixture",
                "test_write_scope": scope, "required": required, **({"inputs": inputs} if inputs else {})}

    def _scope_request(self, p, paths):
        """Open the tester stage and build the named PRE dispatch request for `paths`."""
        p.stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001")
        dispatch = build_dispatch(workflow_id=p.workflow, dispatch_id="pre-scope-1",
            current_state="PRE_IMPLEMENT_TESTING", agent="tester", variant="tester.pre",
            allowed_events=["baseline_ready", "pre_testing_blocked"],
            mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts", "baseline_required": True})
        dispatch["agent_config"]["repository_root"] = str(p.root)
        return {"dispatch": p.save(p.folder + "scope-dispatch.json", dispatch), "allowed_paths": paths}

    def _consistently_repinned(self, p, state, old, new, label):
        """`state` after `old` became `new` in every retained record, and in every record citing a re-pinned one."""
        originals = {}
        for path in sorted((p.root / p.folder).glob("*.json")):
            ref = p.folder + path.name
            if not path.name.startswith("forged-") and ref not in (old["ref"], new["ref"]):
                raw = path.read_bytes()
                value = json.loads(raw)
                # Operation records stay as committed: they are the chain the audit checks the rest against.
                if not (isinstance(value, dict) and value.get("contract") == "knowledge-operation/v1"):
                    originals[ref] = (sha256(raw), value)
        swaps, rewritten = {old["ref"]: (old, new)}, {}
        changed = True
        while changed:
            changed = False
            for ref, (digest, value) in originals.items():
                forged = _repinned(value, list(swaps.values()))
                # The host attempt record copies its boundary's scope, so the forgery must too.
                if isinstance(forged, dict) and forged.get("boundary") == new and "allowed_paths" in forged:
                    forged["allowed_paths"] = json.loads((p.root / new["ref"]).read_bytes())["allowed_paths"]
                if forged != value and rewritten.get(ref) != forged:
                    rewritten[ref], changed = forged, True
                    swaps[ref] = ({"ref": ref, "sha256": digest},
                                  p.save(p.folder + f"forged-{label}-{Path(ref).name}", forged))
        return _repinned(state, list(swaps.values()))

    def _scope_frontiers(self, p, granted, refused, altered=()):
        """Real prepare, claim and terminal audit accept `granted` for U1 and refuse every other request.

        `refused` are other scopes; `altered` are further `(label, change(boundary))` retained scopes.
        """
        message = "Named PRE dispatch scope must equal the approved write scope of unit U1"
        request = self._scope_request(p, granted)
        persisted = p.reload()
        proposal = self.admitted("the exact declared scope", lambda: prepare(p.root, persisted, request))
        for label, paths in refused:
            with self.subTest(frontier="prepare", request=label), self.assertRaisesRegex(CheckError, message):
                prepare(p.root, persisted, {**request, "allowed_paths": paths})
        request["baseline"] = p.save(p.folder + "scope-baseline.json", proposal["baseline"])
        request["preflight"] = p.save(p.folder + "scope-preflight.json", proposal["preflight"])
        request["boundary"] = p.save(p.folder + "scope-boundary.json",
            {**proposal["boundary"], "baseline": request["baseline"], "preflight": request["preflight"]})
        publish_update(p.root, p.state_ref, sha256((p.root / p.state_ref).read_bytes()), "arm", request)
        armed = p.reload()
        state_path = p.root / p.state_ref
        arm_bytes = state_path.read_bytes()
        boundary = json.loads((p.root / request["boundary"]["ref"]).read_bytes())
        changes = [(label, lambda value, paths=paths: value.__setitem__("allowed_paths", paths))
                   for label, paths in refused] + list(altered)
        def retained(number, change):
            value = copy.deepcopy(boundary)
            change(value)
            return p.save(p.folder + f"forged-scope-{number}-boundary.json", value)
        def claim(name, ref):
            claimed = p.save(p.folder + name, {"contract": CLAIM, "workflow_id": p.workflow, "boundary": ref,
                "dispatch_id": "pre-scope-1", "intent_digest": p.intent})
            publish_update(p.root, p.state_ref, sha256(state_path.read_bytes()), "claim",
                           {"boundary": ref, "claim": claimed})
        for number, (label, change) in enumerate(changes):
            ref = retained(number, change)
            forged = canonical_bytes(_repinned(armed, [(request["boundary"], ref)]))
            state_path.write_bytes(forged)
            try:
                with self.subTest(frontier="claim", request=label):
                    with self.assertRaisesRegex(CheckError, message):
                        claim(f"forged-scope-{number}-claim.json", ref)
                    self.assertEqual(state_path.read_bytes(), forged, "a refused claim must change nothing")
            finally:
                state_path.write_bytes(arm_bytes)
        claimed = p.save(p.folder + "scope-claim.json", {"contract": CLAIM, "workflow_id": p.workflow,
            "boundary": request["boundary"], "dispatch_id": "pre-scope-1", "intent_digest": p.intent})
        served = self.admitted("claim of the exact declared scope", lambda: _submit_request(
            p.root, p.workflow, sha256(state_path.read_bytes()), f"{p.workflow}:scope-host-claim", "claim",
            {"boundary": request["boundary"], "claim": claimed}))
        # A silent claimed attempt closes result-free, so the terminal history audits its retained scope.
        reason = p.save(p.folder + "scope-reason.json", {"observed": "fixture child stayed silent"})
        retired = _submit_request(p.root, p.workflow, sha256(state_path.read_bytes()),
            f"{p.workflow}:scope-non-delivery", "non-delivery",
            {"attempt_id": served["result"]["attempt_id"], "reason_ref": reason})
        self.assertEqual(retired["result"]["outcome"], "not_delivered", retired)
        terminal = self._finish_cancelled(p, "scope")
        for number, (label, change) in enumerate(changes):
            forged = self._consistently_repinned(p, terminal, request["boundary"], retained(number, change),
                                                 str(number))
            with self.subTest(frontier="history", request=label), self.assertRaisesRegex(CheckError, message):
                historical(p.root, forged)

    def test_pre_o_001_empty_named_scope_grants_no_path(self):
        second = "tests/test_second.py"
        units = [self._unit("U1", []), self._unit("U2", [second])]
        self._pre_probe_run(units, lambda p: self._scope_frontiers(p, [], [("other unit's path", [second])]))

    def test_pre_o_002_foreign_declaration_never_narrows_the_check(self):
        foreign = "tests/foreign_scope.py"
        approved = "tests/test_refund.py"
        declarations = (("foreign only", [foreign], []), ("mixed", [foreign, approved], [approved]))
        def declare(scope, requested):
            def change(boundary):
                value = boundary["pre_unit"]
                value["units"][0]["test_write_scope"] = scope
                value["units_digest"] = canonical_digest(value["units"])
                boundary["allowed_paths"] = requested
            return change
        with self.subTest(declaration="fully approved"):
            # Claim and history see each foreign declaration as a consistently altered retained scope.
            self._pre_probe_run([self._unit("U1", [approved])], lambda p: self._scope_frontiers(
                p, [approved], [("empty", [])],
                altered=[(label, declare(declared, requested)) for label, declared, requested in declarations]))
        for label, declared, requested in declarations:
            def probe(p, label=label, requested=requested):
                request = self._scope_request(p, requested)
                with self.subTest(declaration=label, frontier="prepare"), self.assertRaisesRegex(
                        CheckError, "Named PRE dispatch scope"):
                    prepare(p.root, p.reload(), request)
            self._pre_probe_run([self._unit("U1", declared)], probe)

    def test_pre_o_003_debt_receipt_narrowing_stays_exact(self):
        first, second = "tests/test_refund.py", "tests/test_second.py"
        foreign = "tests/foreign_scope.py"
        def probe(p):
            from knowledge_execution_units import pre_unit_fields
            message = "Named PRE dispatch scope must equal the approved write scope of unit U1"
            p.settle_pre(1, success=False, scope=[first, second], write=[first])
            view = _host_request(p.root, "inspect", {"workflow_id": p.workflow})["result"]
            receipts = [row["receipt"]["receipt_id"] for row in view["attempts"] if row.get("receipt")]
            self.assertEqual(len(receipts), 1, view)
            with self.subTest(control="narrowed without debt"), self.assertRaises(AssertionError) as denied:
                p.settle_pre(2, success=True, scope=[first])
            self.assertIn(message, str(denied.exception))
            p.settle_pre(3, success=True, scope=[first], debt=receipts,
                         consent=_user_decision(p.root, p.workflow, "debt-narrowing"))
            self.assertEqual(p.boundaries[-1]["allowed_paths"], [first])
            persisted = p.reload()
            records = closed(p.root, p.workflow, persisted["execution"]["project_knowledge"])
            with self.subTest(control="foreign receipt path"), self.assertRaisesRegex(CheckError, message):
                pre_unit_fields(p.root, persisted, [foreign], records[:-1], p.intent,
                                retained=records[-1][0], historical=True, remediation_paths=[foreign])
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            self._finish_cancelled(p, "debt-narrowing")
        self._pre_probe_run([self._unit("U1", [first, second])], probe, host_attempts=True)

    def _named_lifecycle(self, probe_exit):
        first, second = "tests/test_refund.py", "tests/test_second.py"
        third = "tests/test_third.py"
        def probe(p):
            args = ["open", "--root", str(p.root), "--workflow-id", p.workflow,
                    "--case-id", "VP-001", "--requirement-id", "REQ-001"]
            before = (p.root / p.state_ref).read_bytes()
            code, stdout, stderr = run_tester_stage([*args, "--unit-id", "U2"])
            self.assertNotEqual(code, 0, stdout + stderr)
            self.assertIn("not the next PRE unit in plan order", stdout)
            self.assertEqual((p.root / p.state_ref).read_bytes(), before)
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.settle_pre(2, success=False, scope=[second], write=[], unit_id="U2")
            p.settle_pre(3, success=True, scope=[second], unit_id="U2")
            decision = _user_decision(p.root, p.workflow, "skip-u3")
            p.stage_tool("skip-unit", "--unit-id", "U3", "--decision-ref", json.dumps(decision))
            stale = p.reload()
            from knowledge_execution_units import pre_exit_proof
            # The live transition refuses at the unit ledger first; the core exit guard names its own cause.
            with self.subTest(control="stale core exit proof"), self.assertRaisesRegex(
                    CheckError, "Named PRE exit lacks a fresh result or recorded skip for every unit"):
                pre_exit_proof(p.root, stale)
            with self.subTest(control="stale exit transition"), self.assertRaises(CheckError):
                p.publish_advance("baseline_ready", "IMPLEMENTATION")
            self.assertEqual(p.reload(), stale)
            p.settle_pre(4, success=True, scope=[first], write=[], unit_id="U1")
            one, two, three, four = p.boundaries
            self.assertEqual(one["slot_id"], four["slot_id"])
            self.assertEqual(two["slot_id"], three["slot_id"])
            self.assertNotEqual(one["slot_id"], two["slot_id"])
            self.assertEqual([b["attempt"] for b in p.boundaries], [1, 1, 2, 2])
            self.assertEqual([b["pre_unit"]["occurrence"] for b in p.boundaries], [1, 1, 1, 2])
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            persisted = self._finish_cancelled(p, "named-lifecycle")
            probe_exit(p, persisted, decision)
        # U1 declares U2's file as an input, so U2's delivery is what makes U1 stale.
        self._pre_probe_run([self._unit("U1", [first], inputs=[second]),
                             self._unit("U2", [second], inputs=["docs/pre-input.md"]),
                             self._unit("U3", [third], required=False)], probe)

    def test_pre_o_012_exit_declaration_is_the_closing_boundary_one(self):
        def tamper(p, persisted, decision):
            index = next(i for i, e in enumerate(persisted["history"])
                         if (e.get("from_state"), e.get("event")) == ("PRE_IMPLEMENT_TESTING", "baseline_ready"))
            def required_skip(value):
                row = value["pre_unit_aggregate"]["observations"][0]
                row.update(skip=decision, inputs_sha256=None)
            def optional_only(value):
                aggregate = value["pre_unit_aggregate"]
                unit = aggregate["units"][2]
                value["pre_unit_aggregate"] = {"units": [unit], "units_digest": canonical_digest([unit]),
                    "observations": [{"unit_id": "U3", "result": None, "skip": decision, "inputs_sha256": None}]}
            self._replay_case("required-unit-skip", "retained result or skip", lambda: historical(p.root,
                _forged_provenance(p.root, persisted, index, p.save, p.folder + "required-skip",
                                   provenance=required_skip)))
            self._replay_case("optional-only-exit", "Historical named PRE exit declaration differs from closing boundary",
                lambda: historical(p.root, _forged_provenance(p.root, persisted, index, p.save,
                                   p.folder + "optional-only", provenance=optional_only)))
        self._named_lifecycle(tamper)

    def test_pre_o_014_named_units_keep_order_slots_retry_skip_and_staleness(self):
        def replay(p, persisted, decision):
            count = historical(p.root, persisted)["resolution_count"]
            self.assertEqual(count, 4)
            p.ws.write(p.pre_input, "changed after the verdict\n")
            self.assertEqual(historical(p.root, persisted)["resolution_count"], count)
        self._named_lifecycle(replay)

    def _independent_survivor(self, order):
        def probe(p):
            for uid in order:
                path = p.source if uid == "TASK-001" else p.second_source
                p.finalize_unit(uid, uid.lower() + "-first-repair", path)
            p.publish_advance(p.event, "TESTING")
            self._withdraw_unit(p, "task-001-first-repair", "correct-a")
            self.assertEqual(p.reload()["current_state"], "IMPLEMENTATION")
            carried = (p.root / p.state_ref).read_bytes()
            # A is withdrawn and undelivered: the phase has no current delivery to exit on.
            with self.subTest(control="withdrawn unit blocks exit"), self.assertRaisesRegex(
                    CheckError, "Latest resolution does not belong to current stage slot"):
                p.publish_advance(p.event, "TESTING")
            persisted = p.reload()
            self.assertEqual(persisted["current_state"], "IMPLEMENTATION")
            with self.assertRaises(CheckError) as retry:
                prepare(p.root, persisted, p.unit_request("TASK-002", "b-retry", [p.second_source]))
            self.assertEqual(retry.exception.code, "retry_predecessor_invalid", str(retry.exception))
            self.assertEqual(p.reload()["execution"], json.loads(carried)["execution"])
            replaced = p.finalize_unit("TASK-001", "task-001-second-repair", p.source)
            self.assertEqual(replaced["attempt"], 2)
            self.admitted("exit on new A plus the surviving B", lambda: p.publish_advance(p.event, "TESTING"))
            self._finish_completed(p, "survivor")
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_pre_o_006_independent_survivor_carries_in_both_delivery_orders(self):
        for order in (("TASK-001", "TASK-002"), ("TASK-002", "TASK-001")):
            with self.subTest(delivery_order=order):
                self._independent_survivor(order)

    def _withdrawn_blocks_exit(self, p, plan, uid):
        """The exit refuses, and the unit closure names the withdrawn unit whichever exit guard runs first."""
        from knowledge_execution_units import satisfied_receipts
        with self.assertRaisesRegex(CheckError, "Required execution unit is not satisfied|"
                                    "Latest resolution does not belong to current stage slot"):
            p.publish_advance(p.event, "TESTING")
        persisted = p.reload()
        records = closed(p.root, p.workflow, persisted["execution"]["project_knowledge"])
        with self.assertRaisesRegex(CheckError, "Required execution unit is not satisfied"):
            satisfied_receipts(p.root, persisted, plan, records, p.intent, [uid])

    def test_pre_o_007_dependent_of_a_withdrawn_unit_is_never_carried(self):
        def probe(p):
            from knowledge_execution_units import completion_record
            p.finalize_unit("TASK-001", "a-repair", p.source)
            first = p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.publish_advance(p.event, "TESTING")
            self._withdraw_unit(p, "a-repair", "correct-a")
            persisted = p.reload()
            self.assertEqual(persisted["current_state"], "IMPLEMENTATION")
            k = persisted["execution"]["project_knowledge"]
            records = closed(p.root, p.workflow, k)
            plan = json.loads((p.root / k["plan_check"]["ref"]).read_bytes())
            # A shared plan the projection accepts: the successor declares the handover path it owns.
            from knowledge_execution_units import projection
            text = (p.root / p.plan).read_bytes()
            owned = f"paths: [{p.second_source}]".encode()
            self.assertIn(owned, text)
            shared = {**plan, "execution_unit_projection": projection(text.replace(owned,
                f"paths: [{p.source}, {p.second_source}]\n    handover_paths: [{p.source}]".encode()), p.approved)}
            with self.subTest(control="unchanged plan carries B"):
                self.assertEqual(completion_record(persisted, plan, records, p.intent, "TASK-002")[0]["dispatch_id"],
                                 "b-repair")
            for label, variant, digest in (("shared", shared, p.intent),
                    ("different intent", plan, "0" * 64)):
                with self.subTest(old_completion=label), self.assertRaisesRegex(
                        CheckError, "^Required execution unit is not satisfied: TASK-002$"):
                    completion_record(persisted, variant, records, digest, "TASK-002")
            self._withdrawn_blocks_exit(p, plan, "TASK-001")
            p.finalize_unit("TASK-001", "a2-repair", p.source)
            with self.subTest(control="old B on new A"), self.assertRaisesRegex(
                    CheckError, "Required execution unit is not satisfied: TASK-002|"
                    "Accepted execution unit dependency evidence was superseded: TASK-002"):
                p.publish_advance(p.event, "TESTING")
            p.reload()
            second = p.finalize_unit("TASK-002", "b2-repair", p.second_source)
            self.assertNotEqual(second["unit_dependency_receipts"], first["unit_dependency_receipts"])
            self.admitted("exit on fresh B over new A", lambda: p.publish_advance(p.event, "TESTING"))
            # The other direction: correct the dependent only; its prerequisite carries.
            self._withdraw_unit(p, "b2-repair", "correct-b")
            persisted = p.reload()
            self.assertEqual(persisted["current_state"], "IMPLEMENTATION")
            with self.subTest(control="carried prerequisite is not retried"):
                with self.assertRaises(CheckError) as retry:
                    prepare(p.root, persisted, p.unit_request("TASK-001", "a-retry", [p.source]))
                self.assertEqual(retry.exception.code, "retry_predecessor_invalid", str(retry.exception))
            third = p.finalize_unit("TASK-002", "b3-repair", p.second_source)
            self.assertEqual(third["unit_dependency_receipts"], second["unit_dependency_receipts"])
            self.admitted("exit on new B over the carried A", lambda: p.publish_advance(p.event, "TESTING"))
            self._finish_completed(p, "dependent")
        self.exercise_disabled_intent(multi_unit=True, host_attempts=True, unit_probe=probe)

    def test_pre_o_009_evidence_sealed_with_a_delivery_withdraws_that_delivery(self):
        def probe(p):
            from knowledge_core import effective_work
            # B first: A's whole delivery is an independent publication after the evidence is sealed.
            second = p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.finalize_unit("TASK-001", "a-repair", p.source)
            persisted = p.reload()
            k = persisted["execution"]["project_knowledge"]
            _, resolution = self._delivery(p.root, persisted, "b-repair")
            delivery = next(g for g in k["publications"]
                            if {"kind": "return", "ref": resolution["return"]} in g["facts"])
            sealed = next(f["ref"] for f in delivery["facts"] if f["kind"] == "ordinary_evidence")
            self.assertEqual([g["publication_seq"] for g in k["publications"]
                              if any(f["ref"] == sealed for f in g["facts"])], [delivery["publication_seq"]],
                             "fixture precondition: the evidence is sealed with B's delivery")
            # A later independent reference: the exit decision cites it.
            p.publish_advance(p.event, "TESTING", cited=[sealed])
            persisted = p.reload()
            k = persisted["execution"]["project_knowledge"]
            later = [g["publication_seq"] for g in k["publications"] if g["publication_seq"] >
                     delivery["publication_seq"] and any(f["ref"] == sealed for f in g["facts"])]
            self.assertEqual(len(later), 1, "fixture precondition: exactly one later use")
            before = copy.deepcopy(k["publications"])
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-b-evidence", "evidence", sealed)
            self.assertEqual([row["publication_seq"] for row in result["stale"]], later)
            self.assertEqual(result["rewind_to"], "IMPLEMENTATION")
            persisted = p.reload()
            k = persisted["execution"]["project_knowledge"]
            self.assertEqual(k["publications"][:len(before)], before)
            self._withdrawn_blocks_exit(p, json.loads((p.root / k["plan_check"]["ref"]).read_bytes()), "TASK-002")
            persisted = p.reload()
            records = closed(p.root, p.workflow, persisted["execution"]["project_knowledge"])
            works = effective_work(p.root, persisted, records)
            a_slot = next(b["slot_id"] for b, _ in records if b["dispatch_id"] == "a-repair")
            with self.subTest(control="unrelated delivery"):
                self.assertIsNotNone(works[a_slot]["head"])
            self.assertIsNone(works[second["slot_id"]]["head"],
                              "a delivery sealed with invalidated evidence must not stay eligible")
            replaced = p.finalize_unit("TASK-002", "b2-repair", p.second_source)
            self.assertEqual(replaced["attempt"], 2)
            self.admitted("exit on replaced B", lambda: p.publish_advance(p.event, "TESTING"))
            self._finish_completed(p, "co-sealed")
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_pre_o_008_earlier_phase_correction_replaces_its_basis_and_progresses(self):
        for stage, preparation in (("PRE_IMPLEMENT_TESTING", False), ("PREPARE_CODEBASE", True)):
            def unproven(run, stage=stage):
                from knowledge_core import check_retry_predecessor, reopened_work
                k = run.state["execution"]["project_knowledge"]
                records = closed(run.root, run.workflow, k)
                # The phase built on the corrected basis: only the replacement exit of `stage` reopens it.
                downstream, exit_event = {"PRE_IMPLEMENT_TESTING": ("IMPLEMENTATION", "baseline_ready"),
                    "PREPARE_CODEBASE": ("PRE_IMPLEMENT_TESTING", "codebase_prepared")}[stage]
                index = [i for i, (b, _) in enumerate(records) if b["state"] == downstream][-1]
                boundary = records[index][0]
                prior = [row for row in records[:index] if row[0]["slot_id"] == boundary["slot_id"]]
                self.assertEqual(boundary["attempt"], 2)
                def judge(state):
                    check_retry_predecessor(boundary, prior,
                        historical=True,
                        reopened=lambda: reopened_work(run.root, state, boundary, records[:index], prior,
                                                       historical=True))
                judge(run.state)
                history = run.state["history"]
                rewound = next(h["sequence"] for h in history if h.get("successor"))
                replacement = next(h for h in history if h["sequence"] > rewound
                                   and (h["from_state"], h["event"]) == (stage, exit_event))
                proof = {"kind": "decision", "ref": replacement["ordinary_decision"]}
                unproven = copy.deepcopy(run.state)
                log = unproven["execution"]["project_knowledge"]
                self.assertEqual(sum(g["facts"].count(proof) for g in log["publications"]), 1)
                for group in log["publications"]:
                    group["facts"] = [f for f in group["facts"] if f != proof]
                self.assertTrue(any(f["kind"] == "successor" for g in log["publications"] for f in g["facts"]))
                with self.assertRaises(CheckError) as refused:
                    judge(unproven)
                self.assertEqual(refused.exception.code, "retry_predecessor_invalid")
            with self.subTest(corrected=stage):
                self.run_stages(lifecycle=True, active_v6=True, preparation=preparation,
                                correct_stage=stage, probe=unproven)

    # --- Correction paths without a PRE test (cr_003_matrix) ---

    def test_final_optional_only_correction_never_exits_on_carried_results_alone(self):
        def probe(p):
            from knowledge_execution_units import aggregate
            p.finalize_unit("TASK-001", "a-repair", p.source)
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.finalize_unit("TASK-003", "c-repair", p.third_source)
            p.publish_advance(p.event, "TESTING")
            self._withdraw_unit(p, "c-repair", "correct-c")
            persisted = p.reload()
            self.assertEqual(persisted["current_state"], "IMPLEMENTATION")
            # Both required units survive and neither has a delivery of this entry.
            with self.subTest(control="live exit"), self.assertRaisesRegex(
                    CheckError, "Latest resolution does not belong to current stage slot"):
                p.publish_advance(p.event, "TESTING")
            persisted = p.reload()
            k = persisted["execution"]["project_knowledge"]
            records = closed(p.root, p.workflow, k)
            plan = json.loads((p.root / k["plan_check"]["ref"]).read_bytes())
            with self.subTest(control="aggregate"), self.assertRaisesRegex(
                    CheckError, "Implementation exit after a correction requires a current unit delivery"):
                aggregate(p.root, persisted, plan, records, p.intent)
            for uid, path in (("TASK-001", p.source), ("TASK-002", p.second_source)):
                with self.subTest(survivor=uid):
                    with self.assertRaises(CheckError) as retry:
                        prepare(p.root, persisted, p.unit_request(uid, uid.lower() + "-retry", [path]))
                    self.assertEqual(retry.exception.code, "retry_predecessor_invalid", str(retry.exception))
            replaced = p.finalize_unit("TASK-003", "c2-repair", p.third_source)
            self.assertEqual(replaced["attempt"], 2)
            self.admitted("exit on the redelivered optional unit", lambda: p.publish_advance(p.event, "TESTING"))
            self._finish_cancelled(p, "optional")
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True,
                                      optional_unit=True, unit_probe=probe)

    def test_final_delivery_correction_is_dated_by_its_finalization(self):
        def probe(p):
            p.finalize_unit("TASK-001", "a-repair", p.source)
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            cited_item, _ = self._delivery(p.root, p.reload(), "b-repair")
            p.publish_advance(p.event, "TESTING", cited=[cited_item])
            # An armed delivery whose acceptance publication is missing has no date. Removing the finalization's
            # facts is now refused earlier by the log rule (first control), so the dating rule's own refusal is
            # reached by hiding the acceptance from the date lookup and leaving the log untouched (second control).
            import knowledge_projection
            item, _ = self._delivery(p.root, p.reload(), "a-repair")
            consents = [_user_decision(p.root, p.workflow, "undated-" + str(number)) for number in (1, 2)]
            def invalidate(number):
                return _submit_request(p.root, p.workflow, sha256((p.root / p.state_ref).read_bytes()),
                    f"{p.workflow}:undated-{number}", "successor", {"kind": "invalidate",
                        "target": {"kind": "delivery", "ref": item}, "reason": "fixture undated",
                        "user_decision_ref": consents[number - 1]})
            original = (p.root / p.state_ref).read_bytes()
            state = json.loads(original)
            group = next(g for g in state["execution"]["project_knowledge"]["publications"]
                         if g["operation_id"] == f"{p.workflow}:a-repair-host-finalize")
            group["facts"] = [f for f in group["facts"] if f["kind"] not in ("boundary", "return")]
            (p.root / p.state_ref).write_bytes(canonical_bytes(state))
            with self.subTest(control="removed acceptance"), self.assertRaisesRegex(
                    _knowledge_operations.OperationError,
                    "Retained successor correction differs from its committed operation"):
                invalidate(1)
            (p.root / p.state_ref).write_bytes(original)
            def unaccepted(groups, pointer, resolution, _real=knowledge_projection._delivery_seqs):
                own, accepted = _real(groups, pointer, resolution)
                return (own, None) if resolution["dispatch_id"] == "a-repair" else (own, accepted)
            with self.subTest(control="undated"), patch.object(knowledge_projection, "_delivery_seqs", unaccepted):
                with self.assertRaises(_knowledge_operations.OperationError) as undated:
                    invalidate(2)
                self.assertEqual(undated.exception.code, "successor_target_undated", str(undated.exception))
                self.assertEqual((p.root / p.state_ref).read_bytes(), original)
            for uid, path, did, cited in (("TASK-001", p.source, "a-repair", False),
                                          ("TASK-002", p.second_source, "b-repair", True)):
                with self.subTest(delivery=did, later_citation=cited):
                    persisted = p.reload()
                    item, _ = self._delivery(p.root, persisted, did)
                    groups = persisted["execution"]["project_knowledge"]["publications"]
                    accepted = next(g["publication_seq"] for g in groups
                                    if g["operation_id"] == f"{p.workflow}:{did}-host-finalize")
                    self.assertEqual(cited, any(g["publication_seq"] > accepted and
                        any(f["ref"] == item for f in g["facts"]) for g in groups), "fixture precondition")
                    receipt = self._receipt_id(p, did)
                    result = self._correct(p.root, p.state_ref, p.workflow, "correct-" + did, "delivery", item)
                    record = json.loads((p.root / result["successor"]["ref"]).read_bytes())
                    self.assertEqual(record["target_seq"], accepted)
                    self.assertEqual(result["rewind_to"], "IMPLEMENTATION")
                    self.assertEqual(p.reload()["current_state"], "IMPLEMENTATION")
                    self._keep(p, receipt, "correct-" + did)
                    p.reload()
                    with self.assertRaisesRegex(CheckError, "Latest resolution does not belong to current stage slot"):
                        p.publish_advance(p.event, "TESTING")
                    p.reload()
                    self.assertEqual(p.finalize_unit(uid, "again-" + did, path)["attempt"], 2)
                    self.admitted("exit on the replaced delivery", lambda: p.publish_advance(p.event, "TESTING"))
            self._finish_cancelled(p, "delivery-date")
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_final_evidence_no_delivery_uses_reopens_the_latest_delivery(self):
        def probe(p):
            p.finalize_unit("TASK-001", "a-repair", p.source)
            idle = p.save(p.folder + "idle-update.json", p.reload())
            publish_transition(p.root, p.state_ref, sha256((p.root / p.state_ref).read_bytes()),
                               {"candidate": idle}, update=True)
            p.reload()
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.publish_advance(p.event, "TESTING")
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-idle", "evidence", idle)
            self.assertEqual(result["rewind_to"], "IMPLEMENTATION")
            persisted = p.reload()
            self.assertEqual(persisted["current_state"], "IMPLEMENTATION")
            with self.subTest(control="carried delivery is not retried"):
                with self.assertRaises(CheckError) as retry:
                    prepare(p.root, persisted, p.unit_request("TASK-001", "a-retry", [p.source]))
                self.assertEqual(retry.exception.code, "retry_predecessor_invalid", str(retry.exception))
            self.assertEqual(p.finalize_unit("TASK-002", "b2-repair", p.second_source)["attempt"], 2)
            self.admitted("exit on the reopened latest delivery", lambda: p.publish_advance(p.event, "TESTING"))
            self._finish_cancelled(p, "idle-evidence")
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def _redeliver(self, p, visit, suffix):
        """Fresh PRE, its exit, and both units again; each old unit head must have been reopened."""
        p.settle_pre(visit, success=True, write=[])
        p.publish_advance("baseline_ready", "IMPLEMENTATION")
        for uid, path in (("TASK-001", p.source), ("TASK-002", p.second_source)):
            boundary = p.finalize_unit(uid, f"{uid.lower()}-{suffix}-repair", path)
            self.assertEqual(boundary["attempt"], visit)
        self.admitted("exit after the cascade", lambda: p.publish_advance(p.event, "TESTING"))

    def test_final_approval_rewind_needs_a_rechecked_plan_and_retires_pre(self):
        first = "tests/test_refund.py"
        def probe(p):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            # The bound intent is an approval input; withdrawing it leaves the aggregate baseline effective.
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-approval", "evidence",
                                   p.request["intent"])
            self.assertEqual(result["rewind_to"], "PLAN_REVIEW")
            self.assertEqual(p.reload()["current_state"], "PLAN_REVIEW")
            with self.subTest(control="stale review basis"), self.assertRaisesRegex(
                    CheckError, "Approval after a successor rewind requires a freshly checked plan-review entry"):
                p.publish_advance("approved", "PRE_IMPLEMENT_TESTING")
            p.reload()
            p.publish_advance("changes_requested", "PLANNING")
            p.reload()
            p.recheck()
            p.publish_advance("plan_ready", "PLAN_REVIEW")
            p.rebind()
            p.publish_advance("approved", "PRE_IMPLEMENT_TESTING")
            # The new approval retired the old PRE head: the same unit is dispatched and delivered again.
            p.settle_pre(2, success=True, scope=[first], write=[], unit_id="U1")
            self.assertEqual(p.boundaries[1]["slot_id"], p.boundaries[0]["slot_id"])
            self.assertEqual(p.boundaries[1]["attempt"], 2)
            self.admitted("exit on the PRE of the new approval",
                          lambda: p.publish_advance("baseline_ready", "IMPLEMENTATION"))
            self._finish_cancelled(p, "approval-rewind")
        self._pre_probe_run([self._unit("U1", [first])], probe)

    def test_final_withdrawn_baseline_is_never_bound_again(self):
        first = "tests/test_refund.py"
        def probe(p):
            state_path = p.root / p.state_ref
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-baseline", "evidence", p.baseline)
            self.assertEqual(result["rewind_to"], "PLAN_REVIEW")
            p.reload()
            p.publish_advance("changes_requested", "PLANNING")
            p.reload()
            p.recheck()
            p.publish_advance("plan_ready", "PLAN_REVIEW")
            p.reload()
            p.regrant()
            before = state_path.read_bytes()
            with self.subTest(control="approved without rebind"):
                with self.assertRaises(CheckError):
                    p.publish_advance("approved", "PRE_IMPLEMENT_TESTING")
                self.assertEqual(state_path.read_bytes(), before)
            p.reload()
            before = state_path.read_bytes()
            with self.assertRaisesRegex(
                    CheckError, "Withdrawn aggregate baseline cannot be bound again; cancel the workflow"):
                p.bind()
            self.assertEqual(state_path.read_bytes(), before)
            p.reload()
            self.assertEqual(self._finish_cancelled(p, "withdrawn-baseline")["current_state"], "CANCELLED")
        self._pre_probe_run([self._unit("U1", [first])], probe)

    def test_final_baseline_withdrawn_after_the_bind_blocks_approval(self):
        first = "tests/test_refund.py"
        def probe(p):
            state_path = p.root / p.state_ref
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            # A first rewind gives a second review in which the plan is bound but not yet approved.
            self._correct(p.root, p.state_ref, p.workflow, "correct-intent", "evidence", p.request["intent"])
            p.reload()
            p.publish_advance("changes_requested", "PLANNING")
            p.reload()
            p.recheck()
            p.publish_advance("plan_ready", "PLAN_REVIEW")
            p.reload()
            p.rebind()
            entries = len(p.reload()["history"])
            self._correct(p.root, p.state_ref, p.workflow, "correct-baseline", "evidence", p.baseline)
            persisted = p.reload()
            self.assertEqual((persisted["current_state"], len(persisted["history"])), ("PLAN_REVIEW", entries),
                             "fixture precondition: no rewind")
            before = state_path.read_bytes()
            with self.assertRaisesRegex(
                    CheckError, "Withdrawn aggregate baseline cannot be bound again; cancel the workflow"):
                p.publish_advance("approved", "PRE_IMPLEMENT_TESTING")
            self.assertEqual(state_path.read_bytes(), before)
            p.reload()
            self.assertEqual(self._finish_cancelled(p, "bound-withdrawn")["current_state"], "CANCELLED")
        self._pre_probe_run([self._unit("U1", [first])], probe)

    # --- Correction authority, withdrawn returns and recorded skips (CR-010..CR-012) ---

    def _forged_correction(self, p, result, change):
        """Current state whose retained successor record of `result` is changed and consistently re-pinned."""
        record = json.loads((p.root / result["successor"]["ref"]).read_bytes())
        change(record)
        forged = p.save(p.folder + "forged-successor.json", record)
        return _repinned(p.reload(), [(result["successor"], forged)])

    def _forged_retry_refused(self, p, result, change):
        """Live: the forged correction is refused by name before it can make TASK-002 dispatchable."""
        state_path = p.root / p.state_ref
        genuine = state_path.read_bytes()
        forged = canonical_bytes(self._forged_correction(p, result, change))
        state_path.write_bytes(forged)
        try:
            with self.subTest(audit="live"):
                with self.assertRaisesRegex(
                        CheckError, "Retained successor correction differs from its committed operation"):
                    prepare(p.root, json.loads(forged),
                            p.unit_request("TASK-002", "b-forged-retry", [p.second_source]))
                self.assertEqual(state_path.read_bytes(), forged)
        finally:
            state_path.write_bytes(genuine)

    def _forged_history_refused(self, p, result, change):
        self._finish_cancelled(p, "forged-correction")  # positive control: the genuine history verifies
        with self.subTest(audit="history"), self.assertRaisesRegex(
                CheckError, "Retained successor correction differs from its committed operation"):
            historical(p.root, self._forged_correction(p, result, change))

    def test_final_forged_stale_row_never_frees_an_unrelated_head(self):
        def probe(p):
            p.finalize_unit("TASK-001", "a-repair", p.source)
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            receipt = self._receipt_id(p, "a-repair")
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-a", "receipt", receipt)
            self.assertEqual((result["rewind_to"], p.reload()["current_state"]),
                             ("IMPLEMENTATION", "IMPLEMENTATION"), "fixture precondition: a same-phase correction")
            self.assertFalse(any(entry.get("successor") for entry in p.reload()["history"]),
                             "fixture precondition: no rewind entry")
            self._keep(p, receipt, "correct-a")
            groups = p.reload()["execution"]["project_knowledge"]["publications"]
            unrelated = next(g for g in groups if g["operation_id"] == f"{p.workflow}:b-repair-host-finalize")
            row = {key: unrelated[key] for key in ("publication_seq", "operation_id", "phase")}
            def name_b(record):
                self.assertNotIn(row, record["stale"], "fixture precondition: B never used A")
                record["stale"] = sorted(record["stale"] + [row], key=lambda item: item["publication_seq"])
            self._forged_retry_refused(p, result, name_b)
            with self.subTest(control="genuine record"):
                with self.assertRaises(CheckError) as retry:
                    prepare(p.root, p.reload(), p.unit_request("TASK-002", "b-retry", [p.second_source]))
                self.assertEqual(retry.exception.code, "retry_predecessor_invalid", str(retry.exception))
            p.reload()
            self.assertEqual(p.finalize_unit("TASK-001", "a2-repair", p.source)["attempt"], 2)
            self._forged_history_refused(p, result, name_b)
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_final_forged_target_cutoff_of_a_rewound_correction_is_refused(self):
        def probe(p):
            p.finalize_unit("TASK-001", "a-repair", p.source)
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.publish_advance(p.event, "TESTING")
            item, _ = self._delivery(p.root, p.reload(), "b-repair")
            receipt = self._receipt_id(p, "b-repair")
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-b", "delivery", item)
            self.assertEqual(result["rewind_to"], "IMPLEMENTATION", "fixture precondition: a rewind entry")
            self._keep(p, receipt, "correct-b")
            def earlier(record):
                record["target_seq"] -= 1
            self._forged_retry_refused(p, result, earlier)
            def elsewhere(record):
                record["rewind_to"] = "PRE_IMPLEMENT_TESTING"
            self._forged_retry_refused(p, result, elsewhere)
            p.reload()
            self.assertEqual(p.finalize_unit("TASK-002", "b2-repair", p.second_source)["attempt"], 2)
            self.admitted("exit over the genuine correction", lambda: p.publish_advance(p.event, "TESTING"))
            self._forged_history_refused(p, result, earlier)
            with self.subTest(audit="history", forged="rewind_to"), self.assertRaisesRegex(
                    CheckError, "Retained successor correction differs from its committed operation"):
                historical(p.root, self._forged_correction(p, result, elsewhere))
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def _failed_then_withdrawn_test(self, p):
        """A genuine TESTING production_failure return, invalidated while still in TESTING; returns its route."""
        p.finalize_unit("TASK-001", "a-repair", p.source)
        p.finalize_unit("TASK-002", "b-repair", p.second_source)
        p.publish_advance(p.event, "TESTING")
        p.settle_tester("failed-test", success=False, advance=False)
        k = p.reload()["execution"]["project_knowledge"]
        latest = k["boundary_history"][-1]
        resolution = json.loads((p.root / latest["ref"]).read_bytes())
        self.assertEqual(resolution["outcome"], "failed", "fixture precondition")
        plan = json.loads((p.root / k["plan_check"]["ref"]).read_bytes())
        scope = {"resolution": latest, "intent": p.request["intent"], "unit_ids": ["TASK-001"],
                 "projection_digest": plan["execution_unit_projection"]["units_digest"]}
        result = self._correct(p.root, p.state_ref, p.workflow, "correct-failure", "evidence",
                               resolution["return"])
        self.assertEqual((result["rewind_to"], p.reload()["current_state"]), ("TESTING", "TESTING"))
        self.assertFalse(any(entry.get("successor") for entry in p.reload()["history"]))
        return scope

    def test_final_withdrawn_test_failure_authorizes_no_repair_and_is_retested(self):
        def probe(p):
            scope = self._failed_then_withdrawn_test(p)
            before = (p.root / p.state_ref).read_bytes()
            with self.assertRaisesRegex(CheckError, "Latest resolution does not belong to current stage slot"):
                p.publish_advance("production_failure", "IMPLEMENTATION", failure_scope=scope)
            self.assertEqual((p.root / p.state_ref).read_bytes(), before)
            p.reload()
            self._finish_completed(p, "after-withdrawn-failure")
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_final_history_refuses_an_exit_on_a_withdrawn_test_failure(self):
        def probe(p):
            import knowledge_transition_history
            scope = self._failed_then_withdrawn_test(p)
            # Publish what an unguarded host would have written; the audit below runs the real guard.
            with patch.object(_knowledge_transition, "current_delivery", lambda *a, **k: True), \
                    patch.object(knowledge_transition_history, "current_delivery", lambda *a, **k: True):
                p.publish_advance("production_failure", "IMPLEMENTATION", failure_scope=scope)
                cancelled = _submit_request(p.root, p.workflow, sha256((p.root / p.state_ref).read_bytes()),
                    f"{p.workflow}:withdrawn-exit-host-cancel", "cancel",
                    {"user_decision_ref": _user_decision(p.root, p.workflow, "withdrawn-exit")})
            self.assertEqual(cancelled["status"], "committed", cancelled)
            with self.assertRaisesRegex(
                    CheckError, "Historical transition exits on a withdrawn or earlier-entry delivery"):
                historical(p.root, p.reload())
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_final_withdrawn_review_findings_route_nothing_and_are_reviewed_again(self):
        def probe(p):
            p.finalize_unit("TASK-001", "a-repair", p.source)
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.publish_advance(p.event, "TESTING")
            p.settle_tester("passed-test", success=True)
            cycle = p.reload()["execution"]["review_cycle"]
            p.settle_review("blocked-review", success=False, advance=False, blocked=True)
            self.assertEqual(p.reload()["execution"]["review_cycle"], cycle + 1,
                             "a completed blocked review consumes exactly one cycle")
            p.settle_review("findings-review", success=False, advance=False)
            k = p.reload()["execution"]["project_knowledge"]
            resolution = json.loads((p.root / k["boundary_history"][-1]["ref"]).read_bytes())
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-findings", "evidence",
                                   resolution["return"])
            self.assertEqual((result["rewind_to"], p.reload()["current_state"]), ("CODE_REVIEW", "CODE_REVIEW"))
            self.assertFalse(any(entry.get("successor") for entry in p.reload()["history"]))
            target = next(e[3] for e in model(p.root, "wf_feature_development")[1]
                          if (e[0], e[1]) == ("CODE_REVIEW", "findings_found"))
            before = (p.root / p.state_ref).read_bytes()
            with self.assertRaisesRegex(CheckError, "Latest resolution does not belong to current stage slot"):
                p.publish_advance("findings_found", target)
            self.assertEqual((p.root / p.state_ref).read_bytes(), before)
            p.reload()
            self.admitted("fresh review and completion", lambda: p.settle_review("second-review"))
            persisted = p.reload()
            self.assertEqual(persisted["status"], "completed")
            k = persisted["execution"]["project_knowledge"]
            self.assertEqual(historical(p.root, persisted)["resolution_count"], len(k["boundary_history"]))
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_final_recorded_pre_skip_survives_testing_and_a_pre_rewind(self):
        first, second = "tests/test_refund.py", "tests/test_second.py"
        units = [self._unit("U1", [first]), self._unit("U2", [second], required=False)]
        skip = {}
        def before_exit(p):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            skip["ref"] = _user_decision(p.root, p.workflow, "skip-u2")
            p.stage_tool("skip-unit", "--unit-id", "U2", "--decision-ref", json.dumps(skip["ref"]))
            p.reload()
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
        def probe(p):
            from knowledge_execution_units import pre_effective
            def skip_rows(state):
                proofs = [json.loads((p.root / ref["ref"]).read_bytes())
                          for ref in state["execution"]["project_knowledge"]["transition_provenance"]]
                return [proof["pre_unit_aggregate"]["observations"][1]
                        for proof in proofs if proof.get("pre_unit_aggregate")]
            p.finalize_unit("TASK-001", "a-repair", p.source)
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.publish_advance(p.event, "TESTING")
            p.stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001", "--testing-source-state",
                         p.reload()["testing"]["source_state"], "--report",
                         p.reload()["artifacts"]["implementation_report"])
            delivery = p.reload()["execution"]["project_knowledge"]["boundary_history"][0]
            receipt = self._receipt_id(p, "pre_implement_testing-1-1")
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-u1", "delivery", delivery)
            self.assertEqual(result["rewind_to"], "PRE_IMPLEMENT_TESTING")
            self._keep(p, receipt, "correct-u1")
            persisted = p.reload()
            with self.subTest(control="changed declaration inherits no skip"):
                changed = [{**units[0], "selector": "another"}, units[1]]
                self.assertEqual(pre_effective(p.root, persisted, changed, {})[0]["skipped"], [])
                # No live ledger: the skip comes from the retained PRE exit, and only for its own declaration.
                self.assertEqual([row["decision_ref"] for row in
                                  pre_effective(p.root, persisted, units, None)[0]["skipped"]], [skip["ref"]])
                self.assertEqual(pre_effective(p.root, persisted, changed, None)[0]["skipped"], [])
            p.settle_pre(2, success=True, scope=[first], write=[], unit_id="U1")
            args = ["open", "--root", str(p.root), "--workflow-id", p.workflow,
                    "--case-id", "VP-001", "--requirement-id", "REQ-001"]
            before = (p.root / p.state_ref).read_bytes()
            code, stdout, stderr = run_tester_stage(args)
            self.assertNotEqual(code, 0, "the skipped unit must not be offered again: " + stdout + stderr)
            self.assertEqual((p.root / p.state_ref).read_bytes(), before)
            self.admitted("exit on the rerun unit and the recorded skip",
                          lambda: p.publish_advance("baseline_ready", "IMPLEMENTATION"))
            rows = skip_rows(p.reload())
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["skip"], skip["ref"])
            self.assertEqual(rows[1], rows[0])
            self._finish_cancelled(p, "recorded-skip")
        self.exercise_disabled_intent(named_pre=True, multi_unit=True, independent_units=True, host_attempts=True,
                                      unit_specs=units, pre_probe=before_exit, unit_probe=probe)

    def test_final_withdrawn_skip_decision_offers_the_optional_unit_again(self):
        first, second = "tests/test_refund.py", "tests/test_second.py"
        def probe(p):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            decision = _user_decision(p.root, p.workflow, "skip-u2")
            p.stage_tool("skip-unit", "--unit-id", "U2", "--decision-ref", json.dumps(decision))
            p.reload()
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-skip", "evidence", decision)
            self.assertEqual(result["rewind_to"], "PRE_IMPLEMENT_TESTING")
            p.reload()
            args = ["open", "--root", str(p.root), "--workflow-id", p.workflow,
                    "--case-id", "VP-001", "--requirement-id", "REQ-001", "--unit-id", "U2"]
            code, stdout, stderr = run_tester_stage(args)
            if code and "next is U1" in stdout:
                # The re-entered phase may first ask for U1 again.
                p.settle_pre(2, success=True, scope=[first], write=[], unit_id="U1")
                code, stdout, stderr = run_tester_stage(args)
            self.assertEqual(code, 0, "a withdrawn skip must offer U2 again: " + stdout + stderr)
            self.assertEqual(p.reload()["execution"]["dispatch_return"]["pre_unit"]["unit_id"], "U2")
        self._pre_probe_run([self._unit("U1", [first]), self._unit("U2", [second], required=False)], probe)

    # --- Pinned publication log, verified readers and withdrawn skips (CR-017..CR-019) ---

    def test_final_corrections_and_settlements_must_equal_the_committed_log(self):
        def probe(p):
            from knowledge_projection import SETTLEMENT_CONTRACT
            message = "Retained successor correction differs from its committed operation"
            state_path = p.root / p.state_ref
            scope = self._failed_then_withdrawn_test(p)
            delivery, _ = self._delivery(p.root, p.reload(), "b-repair")
            stray = p.save(p.folder + "stray-settlement.json", {"contract": SETTLEMENT_CONTRACT,
                "receipt_ref": self._receipt_id(p, "a-repair"), "kind": "delivered", "delivery_ref": delivery})
            def corrected(groups):
                return next(g for g in groups if any(f["kind"] == "successor" for f in g["facts"]))
            def removed(groups):
                corrected(groups)["facts"] = [f for f in corrected(groups)["facts"] if f["kind"] != "successor"]
            def relabelled(groups):
                next(f for f in corrected(groups)["facts"] if f["kind"] == "successor")["kind"] = "control"
            def settled(groups):
                corrected(groups)["facts"].append({"kind": "settlement", "ref": stray})
            def settled_elsewhere(groups):
                next(g for g in groups if not any(f["kind"] in ("successor", "settlement") for f in g["facts"])
                     )["facts"].append({"kind": "settlement", "ref": stray})
            changes = (("removed", removed), ("relabelled", relabelled), ("settlement in the correction", settled),
                       ("settlement in an ordinary group", settled_elsewhere))
            def forge(state, change):
                value = copy.deepcopy(state)
                change(value["execution"]["project_knowledge"]["publications"])
                return value
            genuine = state_path.read_bytes()
            for label, change in changes:
                forged = forge(json.loads(genuine), change)
                state_path.write_bytes(canonical_bytes(forged))
                try:
                    with self.subTest(audit="live", forged=label):
                        p.reload()
                        with self.assertRaisesRegex(CheckError, message):
                            p.publish_advance("production_failure", "IMPLEMENTATION", failure_scope=scope)
                        self.assertEqual(json.loads(state_path.read_bytes()), forged, "a refusal publishes nothing")
                finally:
                    state_path.write_bytes(genuine)
                    p.reload()
            terminal = self._finish_cancelled(p, "pinned-log")  # positive control: the genuine history verifies
            for label, change in changes:
                with self.subTest(audit="history", forged=label), self.assertRaisesRegex(CheckError, message):
                    historical(p.root, forge(terminal, change))
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_final_settlement_without_a_usable_postimage_is_refused(self):
        # No operation record at all, so nothing can have committed the settlement; no file is read.
        def state(kind):
            return {"workflow_id": "w", "execution": {"project_knowledge": {"publications": [
                {"publication_seq": 1, "facts": [{"kind": kind, "ref": {"ref": "absent.json", "sha256": "0" * 64}}]}]}}}
        _knowledge_core.verify_corrections(REPO_ROOT, state("proof"))  # control: no correction, nothing to pin
        with self.assertRaisesRegex(CheckError, "Retained successor correction differs from its committed operation"):
            _knowledge_core.verify_corrections(REPO_ROOT, state("settlement"))

    def _refused_on_forged_log(self, p, forged, label, call):
        """`call` on the forged state refuses by the correction check and publishes nothing."""
        state_path = p.root / p.state_ref
        genuine = state_path.read_bytes()
        state_path.write_bytes(forged)
        try:
            with self.subTest(reader=label):
                p.reload()
                with self.assertRaisesRegex((CheckError, _knowledge_operations.OperationError),
                                            "Retained successor correction differs from its committed operation"):
                    call()
                self.assertEqual(json.loads(state_path.read_bytes()), json.loads(forged),
                                 "a refusal publishes nothing")
        finally:
            state_path.write_bytes(genuine)
            p.reload()

    def _forged_retarget(self, p, result):
        """Genuine state whose retained baseline invalidation now names unrelated evidence."""
        other = p.save(p.folder + "unrelated-evidence.json", {"unrelated": True})
        def retarget(record):
            record["target"] = {"kind": "evidence", "ref": other}
            record["invalidated"][0] = record["target"]
        return canonical_bytes(self._forged_correction(p, result, retarget))

    def _cancel_over_forged(self, p, forged):
        state_path = p.root / p.state_ref
        consent = _user_decision(p.root, p.workflow, "forged-cancel")
        state_path.write_bytes(forged)
        with self.subTest(way_out="cancel"):
            response = self.admitted("cancel over the forged correction", lambda: _submit_request(
                p.root, p.workflow, sha256(forged), f"{p.workflow}:forged-cancel", "cancel",
                {"user_decision_ref": consent}))
            self.assertEqual(response["status"], "committed", response)
            self.assertEqual(p.reload()["current_state"], "CANCELLED")
        with self.subTest(audit="after cancel"), self.assertRaisesRegex(
                CheckError, "Retained successor correction differs from its committed operation"):
            historical(p.root, p.reload())

    def test_final_operation_over_a_tampered_log_never_becomes_its_reference(self):
        def probe(p):
            state_path = p.root / p.state_ref
            scope = self._failed_then_withdrawn_test(p)
            forged = p.reload()
            for group in forged["execution"]["project_knowledge"]["publications"]:
                group["facts"] = [f for f in group["facts"] if f["kind"] != "successor"]
            forged = canonical_bytes(forged)
            state_path.write_bytes(forged)
            # A refusal for an unrelated reason still commits its receipt over the tampered log.
            with self.assertRaises(_knowledge_operations.OperationError) as refused:
                _submit_request(p.root, p.workflow, sha256(forged), f"{p.workflow}:refused-over-forged",
                    "ordinary-publish", {"candidate": {"ref": p.folder + "absent.json", "sha256": "0" * 64}})
            self.assertNotEqual(refused.exception.code, "successor_correction_invalid", str(refused.exception))
            receipt = p.reload()
            head = json.loads((p.root / receipt["operation_head"]["ref"]).read_bytes())
            self.assertEqual((head["status"], head["request"]["operation_id"]),
                             ("refused", f"{p.workflow}:refused-over-forged"), "fixture precondition: a receipt")
            before = state_path.read_bytes()
            with self.subTest(reader="production_failure"):
                with self.assertRaisesRegex(
                        CheckError, "Retained successor correction differs from its committed operation"):
                    p.publish_advance("production_failure", "IMPLEMENTATION", failure_scope=scope)
                self.assertEqual(json.loads(state_path.read_bytes()), json.loads(before))
            state_path.write_bytes(before)
            p.reload()
            self._cancel_over_forged(p, before)
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_final_retargeted_baseline_invalidation_authorizes_no_bind_successor_or_settlement(self):
        first = "tests/test_refund.py"
        def probe(p):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            delivery = p.reload()["execution"]["project_knowledge"]["boundary_history"][0]
            receipt = self._receipt_id(p, "pre_implement_testing-1-1")
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-baseline", "evidence", p.baseline)
            self.assertEqual(result["rewind_to"], "PLAN_REVIEW")
            p.reload()
            p.publish_advance("changes_requested", "PLANNING")
            p.reload()
            p.recheck()
            p.publish_advance("plan_ready", "PLAN_REVIEW")
            p.reload()
            p.regrant()
            target = {"kind": "evidence", "ref": dict(p.request["intent"])}
            consents = {name: _user_decision(p.root, p.workflow, name) for name in ("new-successor", "settle-debt")}
            def successor(name, kind, named):
                return lambda: _submit_request(p.root, p.workflow, sha256((p.root / p.state_ref).read_bytes()),
                    f"{p.workflow}:{name}", "successor", {"kind": kind, "target": named,
                        "reason": "fixture forged", "user_decision_ref": consents[name]})
            forged = self._forged_retarget(p, result)
            self._refused_on_forged_log(p, forged, "bind", p.bind)
            self._refused_on_forged_log(p, forged, "successor",
                                        successor("new-successor", "invalidate", target))
            # The debt is created only now: a plan is not rechecked while integration debt is open.
            self._correct(p.root, p.state_ref, p.workflow, "correct-u1", "delivery", delivery)
            p.reload()
            settle = successor("settle-debt", "accept-as-is", {"kind": "receipt", "ref": receipt})
            forged = self._forged_retarget(p, result)
            self._refused_on_forged_log(p, forged, "debt settlement", settle)
            with self.subTest(control="genuine debt settlement"):
                self.assertEqual(self.admitted("settlement on the genuine log", settle)["status"], "committed")
            p.reload()
            self._cancel_over_forged(p, self._forged_retarget(p, result))
        # Host attempts: only they leave the integration receipt that a debt settlement needs.
        self._pre_probe_run([self._unit("U1", [first])], probe, host_attempts=True)

    def test_final_retargeted_baseline_invalidation_blocks_approval(self):
        first = "tests/test_refund.py"
        def probe(p):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            self._correct(p.root, p.state_ref, p.workflow, "correct-intent", "evidence", p.request["intent"])
            p.reload()
            p.publish_advance("changes_requested", "PLANNING")
            p.reload()
            p.recheck()
            p.publish_advance("plan_ready", "PLAN_REVIEW")
            p.reload()
            p.rebind()
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-baseline", "evidence", p.baseline)
            p.reload()
            forged = self._forged_retarget(p, result)
            self._refused_on_forged_log(p, forged, "approved",
                lambda: p.publish_advance("approved", "PRE_IMPLEMENT_TESTING"))
            self._cancel_over_forged(p, forged)
        self._pre_probe_run([self._unit("U1", [first])], probe)

    def test_final_quarantined_skip_decision_reopens_pre_after_testing_opened(self):
        first, second = "tests/test_refund.py", "tests/test_second.py"
        # U1 declares the production file the implementation writes, so only U1 goes stale.
        units = [self._unit("U1", [first], inputs=["src/refund/new.py"]),
                 self._unit("U2", [second], required=False)]
        for again in (False, True):
            skip = {}
            def before_exit(p):
                p.settle_pre(1, success=True, scope=[first], unit_id="U1")
                skip["ref"] = _user_decision(p.root, p.workflow, "skip-u2")
                p.stage_tool("skip-unit", "--unit-id", "U2", "--decision-ref", json.dumps(skip["ref"]))
                p.reload()
                p.publish_advance("baseline_ready", "IMPLEMENTATION")
            def probe(p):
                from knowledge_execution_units import pre_effective
                p.finalize_unit("TASK-001", "a-repair", p.source)
                p.finalize_unit("TASK-002", "b-repair", p.second_source)
                p.publish_advance(p.event, "TESTING")
                p.stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001", "--testing-source-state",
                             p.reload()["testing"]["source_state"], "--report",
                             p.reload()["artifacts"]["implementation_report"])
                damaged = p.root / skip["ref"]["ref"]
                damaged.write_bytes(damaged.read_bytes() + b"damaged\n")
                with self.subTest(control="damaged but not withdrawn"), self.assertRaisesRegex(
                        CheckError, "SHA-256 mismatch"):
                    pre_effective(p.root, p.reload(), units, None)
                result = self.admitted("quarantine of the damaged skip decision", lambda: self._correct(
                    p.root, p.state_ref, p.workflow, "quarantine-skip", "evidence", skip["ref"]))
                self.assertEqual(result["rewind_to"], "PRE_IMPLEMENT_TESTING")
                self.assertEqual([item["pointer"] for item in
                                  p.reload()["execution"]["project_knowledge"]["quarantine"]], [skip["ref"]])
                # The implementation changed U1's declared input, so the required unit runs again first.
                p.settle_pre(2, success=True, scope=[first], write=[], unit_id="U1")
                if again:
                    decision = _user_decision(p.root, p.workflow, "skip-u2-again")
                    p.stage_tool("skip-unit", "--unit-id", "U2", "--decision-ref", json.dumps(decision))
                    p.reload()
                else:
                    # Writing nothing leaves U1's input and file unchanged, so only U2 is left to run.
                    p.settle_pre(3, success=True, scope=[second], write=[], unit_id="U2")
                    latest = p.reload()["execution"]["project_knowledge"]["boundary_history"][-1]
                    boundary = json.loads((p.root / latest["ref"]).read_bytes())["boundary"]
                    self.assertEqual(json.loads((p.root / boundary["ref"]).read_bytes())["pre_unit"]["unit_id"], "U2")
                self.admitted("later exit", lambda: p.publish_advance("baseline_ready", "IMPLEMENTATION"))
                self._finish_cancelled(p, "quarantined-skip")
            with self.subTest(skipped_again=again):
                self.exercise_disabled_intent(named_pre=True, multi_unit=True, independent_units=True,
                    host_attempts=True, unit_specs=units, pre_probe=before_exit, unit_probe=probe)

    def test_final_damaged_skip_decision_without_withdrawal_blocks_the_exit(self):
        first, second = "tests/test_refund.py", "tests/test_second.py"
        def probe(p):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            decision = _user_decision(p.root, p.workflow, "skip-u2")
            p.stage_tool("skip-unit", "--unit-id", "U2", "--decision-ref", json.dumps(decision))
            p.reload()
            path = p.root / decision["ref"]
            original = path.read_bytes()
            path.write_bytes(original + b"damaged\n")
            before = (p.root / p.state_ref).read_bytes()
            with self.assertRaisesRegex(CheckError, "SHA-256 mismatch"):
                p.publish_advance("baseline_ready", "IMPLEMENTATION")
            self.assertEqual(json.loads((p.root / p.state_ref).read_bytes()), json.loads(before))
            path.write_bytes(original)
            p.reload()
            self.admitted("exit once the decision bytes are back",
                          lambda: p.publish_advance("baseline_ready", "IMPLEMENTATION"))
            self._finish_cancelled(p, "damaged-skip")
        self._pre_probe_run([self._unit("U1", [first]), self._unit("U2", [second], required=False)], probe)

    def test_final_pinned_earlier_evidence_rewind_cascades_to_implementation(self):
        def probe(p):
            p.finalize_unit("TASK-001", "a-repair", p.source)
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.publish_advance(p.event, "TESTING")
            # Sealed by the tester open, before the PRE arm, and pinned by the PRE delivery.
            pre_plan = {"ref": p.folder + "pre-plan.json",
                        "sha256": sha256((p.root / (p.folder + "pre-plan.json")).read_bytes())}
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-pre-plan", "evidence", pre_plan)
            self.assertEqual(result["rewind_to"], "PRE_IMPLEMENT_TESTING")
            self.assertEqual(p.reload()["current_state"], "PRE_IMPLEMENT_TESTING")
            # The latest result is an implementation unit, so its slot identity check refuses first.
            with self.subTest(control="withdrawn PRE exits nothing"), self.assertRaisesRegex(
                    CheckError, "Invalid explicit unit slot identity"):
                p.publish_advance("baseline_ready", "IMPLEMENTATION")
            p.reload()
            self._redeliver(p, 2, "second")
            self._finish_cancelled(p, "cascade")
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, host_attempts=True, unit_probe=probe)

    def test_final_shared_unstaged_rewind_carries_no_unit(self):
        def probe(p):
            from knowledge_execution_units import completion_record
            p.finalize_unit("TASK-001", "a-repair", p.source)
            p.finalize_unit("TASK-002", "b-repair", p.second_source)
            p.publish_advance(p.event, "TESTING")
            item, _ = self._delivery(p.root, p.reload(), "b-repair")
            self._correct(p.root, p.state_ref, p.workflow, "correct-b", "delivery", item)
            persisted = p.reload()
            self.assertEqual(persisted["current_state"], "IMPLEMENTATION")
            k = persisted["execution"]["project_knowledge"]
            records = closed(p.root, p.workflow, k)
            plan = json.loads((p.root / k["plan_check"]["ref"]).read_bytes())
            for uid in ("TASK-001", "TASK-002"):
                with self.subTest(carried=uid), self.assertRaisesRegex(
                        CheckError, "^Required execution unit is not satisfied: " + uid + "$"):
                    completion_record(persisted, plan, records, p.intent, uid)
            self.assertEqual(p.finalize_unit("TASK-001", "a2-repair", p.source)["attempt"], 2)
            with self.subTest(control="successor still open"), self.assertRaisesRegex(
                    CheckError, "Required execution unit is not satisfied|dependency evidence was superseded"):
                p.publish_advance(p.event, "TESTING")
            p.reload()
            self.assertEqual(p.finalize_unit("TASK-002", "b2-repair", p.second_source)["attempt"], 2)
            self.admitted("exit on both redelivered units", lambda: p.publish_advance(p.event, "TESTING"))
            self._finish_cancelled(p, "shared")
        # Direct publishers: a host attempt cannot arm a handover over an integrated (clean) baseline.
        self.exercise_disabled_intent(multi_unit=True, shared_handover=True, unit_probe=probe)

    def test_final_one_named_pre_unit_rewind_reopens_only_that_unit(self):
        first, second = "tests/test_refund.py", "tests/test_second.py"
        def probe(p):
            p.settle_pre(1, success=True, scope=[first], unit_id="U1")
            p.settle_pre(2, success=True, scope=[second], unit_id="U2")
            p.publish_advance("baseline_ready", "IMPLEMENTATION")
            delivery = p.reload()["execution"]["project_knowledge"]["boundary_history"][0]
            result = self._correct(p.root, p.state_ref, p.workflow, "correct-u1", "delivery", delivery)
            self.assertEqual(result["rewind_to"], "PRE_IMPLEMENT_TESTING")
            p.reload()
            with self.subTest(control="withdrawn unit blocks exit"), self.assertRaisesRegex(
                    CheckError, "Latest resolution does not belong to current stage slot"):
                p.publish_advance("baseline_ready", "IMPLEMENTATION")
            p.reload()
            code, stdout, stderr = run_tester_stage(["open", "--root", str(p.root), "--workflow-id", p.workflow,
                "--case-id", "VP-001", "--requirement-id", "REQ-001", "--unit-id", "U2"])
            self.assertNotEqual(code, 0, stdout + stderr)
            self.assertIn("not the next PRE unit in plan order", stdout)
            p.settle_pre(3, success=True, scope=[first], write=[], unit_id="U1")
            self.assertEqual(p.boundaries[2]["slot_id"], p.boundaries[0]["slot_id"])
            self.assertEqual(p.boundaries[2]["attempt"], 2)
            self.admitted("exit on the rerun unit and the fresh one",
                          lambda: p.publish_advance("baseline_ready", "IMPLEMENTATION"))
            self._finish_cancelled(p, "unit-rewind")
        inputs = ["docs/pre-input.md"]
        self._pre_probe_run([self._unit("U1", [first], inputs=inputs), self._unit("U2", [second], inputs=inputs)],
                            probe)

    def test_final_recovered_bind_still_dates_the_cross_intent_chain(self):
        def probe(run):
            k = run.state["execution"]["project_knowledge"]
            latest = json.loads((run.root / k["intent_provenance"][-1]["ref"]).read_bytes())
            group = next(g for g in k["publications"]
                         if {"kind": "intent", "ref": latest["intent"]} in g["facts"])
            self.assertNotEqual(group["operation_id"], latest["authorization"]["operation_id"],
                                "fixture precondition: a recovery operation committed the reserved bind")
            self._retry_frontier(run, 1)
        self.run_stages(lifecycle=True, active_v6=True, revision=True, planning_trace=True,
                        recover_bind=True, probe=probe)

    # --- Retry frontier of a changed intent (REQ-002) ---

    def _retry_frontier(self, run, steps):
        """The changed-intent retry is admitted only while every successor step is dated before its arm."""
        from knowledge_core import check_retry_predecessor, reopened_work
        from knowledge_projection import publication_frontier
        state, root = run.state, run.root
        k = state["execution"]["project_knowledge"]
        records = closed(root, run.workflow, k)
        chain = [json.loads((root / ref["ref"]).read_bytes()) for ref in k["intent_provenance"]]
        order = [row["intent"]["sha256"] for row in chain]
        pre = [i for i, (b, _) in enumerate(records) if b["state"] == "PRE_IMPLEMENT_TESTING"]
        current = next(i for i in pre if records[i][0]["intent_digest"] == order[steps])
        previous = next(i for i in pre if records[i][0]["intent_digest"] == order[0])
        boundary, prior = {**records[current][0], "attempt": 2}, [records[previous]]
        if steps == 1:
            boundary = records[current][0]
        def judge(value, candidate=boundary):
            check_retry_predecessor(candidate, prior,
                historical=True,
                reopened=lambda: reopened_work(root, value, candidate, records[:current], prior, historical=True))
        def altered(authorities, how=None):
            """`state` with each authority isolated in its own group, then one `how` applied to them."""
            value = copy.deepcopy(state)
            log = value["execution"]["project_knowledge"]
            rows, own = log["publications"], {}
            for name, (key, kinds) in authorities.items():
                at = next(i for i, g in enumerate(rows) if key in g["facts"])
                moved = [f for f in rows[at]["facts"] if f["kind"] in kinds]
                rest = [f for f in rows[at]["facts"] if f["kind"] not in kinds]
                own[name] = {**rows[at], "facts": moved}
                if rest:
                    rows[at] = {**rows[at], "operation_id": rows[at]["operation_id"] + ":rest", "facts": rest}
                    rows.insert(at + 1, own[name])
                else:
                    rows[at] = own[name]
            if how:
                how(rows, own)
            for number, group in enumerate(rows, k["publications"][0]["publication_seq"]):
                group["publication_seq"] = number
            log["publication_seq"] = rows[-1]["publication_seq"]
            return value
        with self.subTest(control="ordered chain"):
            self.admitted("retry over an ordered revision chain", lambda: judge(state))
        with self.subTest(control="same intent before the log"):
            self.admitted("same-intent retry without publications", lambda: check_retry_predecessor(
                {**boundary, "intent_digest": prior[-1][0]["intent_digest"]}, prior,
                historical=True))
            def position(groups, fact):
                return next(i for i, g in enumerate(groups) if fact in g["facts"])
        frontier = publication_frontier(k, boundary["dispatch"])
        def late(name):
            def apply(rows, own):
                rows.remove(own[name])
                at = next(i for i, g in enumerate(rows) if g["publication_seq"] == frontier)
                rows.insert(at + 1, own[name])
            return apply
        def reverse(rows, own):
            first, second = rows.index(own["bind"]), rows.index(own["transition"])
            rows[first], rows[second] = rows[second], rows[first]
        def missing(name, fact):
            def apply(rows, own):
                own[name]["facts"] = [f for f in own[name]["facts"] if f != fact]
                if not own[name]["facts"]:
                    rows.remove(own[name])
            return apply
        for step in range(1, steps + 1):
            row = chain[step]
            entry = next(e for e in state["history"][row["entry_sequence"]:]
                         if e.get("ordinary_decision") and (
                             e["ordinary_decision"] == row["revision_decision"] if row.get("revision_decision")
                             else e["event"] == "approved"))
            bind = {"kind": "intent", "ref": row["intent"]}
            transition = {"kind": "decision", "ref": entry["ordinary_decision"]}
            groups = k["publications"]
            arm = next(i for i, g in enumerate(groups) if g["publication_seq"] == frontier)
            self.assertLess(position(groups, bind), position(groups, transition))
            self.assertLess(position(groups, transition), arm)
            authorities = {"bind": (bind, ("plan_check", "intent", "baseline", "revision_decision")),
                           "transition": (transition, ("decision",))}
            with self.subTest(step=step, control="authorities isolated in place"):
                self.admitted("isolating each authority changes nothing", lambda: judge(altered(authorities)))
            for label, how in (("bind missing", missing("bind", bind)), ("bind late", late("bind")),
                    ("transition missing", missing("transition", transition)),
                    ("transition late", late("transition")), ("reversed", reverse)):
                value = altered(authorities, how)
                with self.subTest(step=step, fault=label):
                    try:
                        judge(value)
                    except CheckError as refused:
                        self.assertEqual(refused.code, "retry_predecessor_invalid", str(refused))
                    else:
                        self.fail(f"retry admitted with step {step} {label}")

    def test_pre_o_004_direct_revision_retry_needs_ordered_publications(self):
        self.run_stages(lifecycle=True, active_v6=True, revision=True, planning_trace=True,
                        probe=lambda run: self._retry_frontier(run, 1))

    def test_pre_o_005_explicit_reapproval_chain_dates_every_step(self):
        with self.subTest(chain="one explicit reapproval"):
            self.run_stages(lifecycle=True, active_v6=True, revision=True, unit_revision=True,
                            planning_trace=True, verification_reapproval=True,
                            probe=lambda run: self._retry_frontier(run, 1))
        with self.subTest(chain="two explicit reapprovals"):
            self.run_stages(lifecycle=True, active_v6=True, revision=True, unit_revision=True,
                            capture="greenfield", captured_units=True, capture_pre_revision=2,
                            probe=lambda run: self._retry_frontier(run, 2))

    def test_pre_o_011_direct_package_identity_is_rebuilt_from_checked_slots(self):
        def probe(run):
            import knowledge_provenance as provenance
            root, state = run.root, run.state
            count = historical(root, state)["resolution_count"]
            refs = state["execution"]["project_knowledge"]["intent_provenance"]
            self.assertEqual(len(refs), 3, "fixture precondition: two successive direct revisions")
            rows = [json.loads((root / ref["ref"]).read_bytes()) for ref in refs]
            self.assertTrue(all(row.get("revision_decision") for row in rows[1:]))
            sibling = state["artifacts"]["spec"]
            revised = {row["intent"]["sha256"] for row in rows[1:]}
            original_verify, original_pointer = provenance.verify, provenance.pointer
            def replay(change, *, plan_change=None, snapshots_only=False):
                """Replay with one substitution read through boundary and, unless `snapshots_only`, provenance records."""
                def pointer(where, workflow, ref, **kwargs):
                    value = original_pointer(where, workflow, ref, **kwargs)
                    if (not snapshots_only and isinstance(value, dict)
                            and value.get("contract") == "knowledge-core-intent-provenance/v1"):
                        value = copy.deepcopy(value)
                        change(value["approval"])
                    elif plan_change and isinstance(value, dict) and "planning_slots" in value and "scope_check" in value:
                        value = copy.deepcopy(value)
                        plan_change(value)
                    return value
                def verify(where, current, intents, intent_refs, ordered, records):
                    records = copy.deepcopy(records)
                    for boundary, _ in records:
                        if not snapshots_only or boundary["intent_digest"] in revised:
                            change(boundary["approval_snapshot"])
                    with patch.object(provenance, "pointer", pointer):
                        return original_verify(where, current, intents, intent_refs, ordered, records)
                with patch.object(provenance, "verify", verify):
                    return historical(root, state)
            def substitute(approval):
                for pin in approval.get("approved_plan_artifacts") or []:
                    if pin["path"] == sibling:
                        pin["sha256"] = "0" * 64
            with self.subTest(control="intact"):
                self.assertEqual(replay(lambda approval: None)["resolution_count"], count)
            with self.subTest(control="absent field, sole implementation plan"):
                self.assertEqual(replay(lambda approval: approval.pop("approved_plan_artifacts", None),
                    plan_change=lambda plan: plan.__setitem__("planning_slots",
                        {"implementation_plan": plan["planning_slots"]["implementation_plan"]}))["resolution_count"], count)
            message = "Historical direct revision manifest differs from its authorized digest"
            self._replay_case("post-bind-snapshot", message, lambda: replay(substitute, snapshots_only=True))
            for label, change in (("omitted-manifest", lambda approval: approval.pop("approved_plan_artifacts", None)),
                    ("explicit-null", lambda approval: approval.__setitem__("approved_plan_artifacts", None)),
                    ("substituted-sibling", substitute)):
                self._replay_case(label, message, lambda: replay(change))
        self.run_stages(lifecycle=True, active_v6=True, revision=True, direct_revisions=2, probe=probe)

    # --- Named failure scope, waits, cancellation (REQ-007, REQ-008) ---

    def test_pre_o_013_semantic_failure_scope_substitution_is_refused_on_replay(self):
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, post_repair="mutate",
                                      failure_scope=("TASK-001",))

    def _wait_verdicts(self, root, state_ref, folder, report_path, raw_report, token, stage_tool):
        """Each wait reports and persists the verdict of exactly the evidence present."""
        slots = [root / (folder + name) for name in ("pre-test-report.md", "test-report.json", "cycle-state.json")]
        saved = {path: path.read_bytes() for path in slots if path.exists()}
        other = next(path for path in slots[:2] if path != report_path)
        stale = b"superseded-fixture-token"
        sidecar = json.dumps({"cycle_token": token, "phase": "running",
                              "updated_at": datetime.now(timezone.utc).isoformat()}).encode()
        cases = (("superseded report", "stale_leftover", {report_path: raw_report.replace(token.encode(), stale)}),
                 ("current sidecar", "in_progress", {slots[2]: sidecar}),
                 ("no evidence", "not_started", {}),
                 ("other phase stale token", "stale_leftover", {other: (
                     json.dumps({"cycle_token": stale.decode()}).encode() if other == slots[1] else
                     b"```yaml\npre_test_report:\n  cycle_token: " + stale + b"\n```\n")}))
        try:
            for label, verdict, files in cases:
                for path in slots:
                    path.unlink(missing_ok=True)
                for path, raw in files.items():
                    path.write_bytes(raw)
                prior = json.loads((root / state_ref).read_bytes())
                with self.subTest(wait=label):
                    waiting = stage_tool("close", expected=3)
                    current = json.loads((root / state_ref).read_bytes())
                    self.assertEqual(waiting["stage_return"]["verdict"], verdict, waiting)
                    self.assertEqual(current["execution"]["dispatch_return"]["last_verdict"], verdict)
                    self.assertNotIn("delivered_report", current["execution"]["dispatch_return"])
                    self.assertEqual(current["execution"]["project_knowledge"]["publication_seq"],
                                     prior["execution"]["project_knowledge"]["publication_seq"] + 1)
                    self.assertEqual((current["current_state"], current["history"],
                                      current["metadata"]["raw_context"]["agent_outputs"]),
                                     (prior["current_state"], prior["history"],
                                      prior["metadata"]["raw_context"]["agent_outputs"]))
        finally:
            for path in slots:
                if path in saved:
                    path.write_bytes(saved[path])
                else:
                    path.unlink(missing_ok=True)
        return json.loads((root / state_ref).read_bytes())

    def test_pre_o_015_each_wait_persists_the_verdict_it_returns(self):
        self.run_stages(lifecycle=True, active_v6=True, tester_facade=True)

    def test_pre_o_016_host_cancel_refusals_name_their_cause(self):
        self.run_stages(lifecycle=True, active_v6=True, idle_cancel_stage="IMPLEMENTATION")

    # --- Registered host review publication (REQ-010) ---

    def test_pre_o_018_host_retained_review_settles_both_outcomes(self):
        refused = self.run_stages(lifecycle=True, active_v6=True, remediation="production", host_review="publish")
        self.assertIsNone(refused, "review slot publication must admit the retained host result: " + str(refused))

    def test_final_fenced_legacy_review_report_still_settles_both_outcomes(self):
        self.run_stages(lifecycle=True, active_v6=True, remediation="production", legacy_fenced_review=True)

    def test_pre_o_019_review_recovery_and_authority(self):
        refused = self.run_stages(lifecycle=True, active_v6=True, full_matrix=True, host_review="authority",
                                  probe=self._review_history_controls)
        self.assertIsNone(refused, "review slot publication must admit the retained host result: " + str(refused))

    def _review_history_controls(self, run):
        """History refuses a retained review snapshot that disagrees with its return or with its pointer digest."""
        root, state = run.root, run.state
        count = historical(root, state)["resolution_count"]
        for item in reversed(state["execution"]["project_knowledge"]["boundary_history"]):
            resolution = json.loads((root / item["ref"]).read_bytes())
            if resolution.get("review_report") and resolution["outcome"] == "accepted":
                break
        report = resolution["review_report"]
        snapshot = next(pair["snapshot"] for pair in resolution["artifact_snapshots"] if pair["original"] == report)
        result = json.loads((root / snapshot["ref"]).read_bytes())
        def retained(name, raw):
            digest = sha256(raw)
            (root / (run.folder + f"core-artifact-{digest}.bin")).write_bytes(raw)
            return {"ref": run.folder + f"core-artifact-{digest}.bin", "sha256": digest}
        def repinned(label, swaps):
            """Resolution and every citation re-pinned to the substituted pointers."""
            replaced = run.save(run.folder + label + "-resolution.json", _repinned(resolution, swaps))
            return _repinned(state, [*swaps, (item, replaced)])
        # A consistently named pointer and snapshot: only the content disagrees with the return.
        raw = canonical_bytes({**result, "review_summary": {"assessment": "substituted"}})
        other = retained("snapshot-other-result.bin", raw)
        renamed = {"ref": run.folder + f"core-input-review-report-{sha256(raw)}.json", "sha256": sha256(raw)}
        (root / renamed["ref"]).write_bytes(raw)
        self._replay_case("snapshot-differs-from-return", "^Persisted review report differs from actual structured return",
                          lambda: historical(root, repinned("review-return", [(snapshot, other), (report, renamed)])))
        # The same parsed result in other bytes, under the original name.
        spaced_raw = json.dumps(result, indent=4).encode()
        spaced = retained("snapshot-other-bytes.bin", spaced_raw)
        self._replay_case("snapshot-differs-from-filename-digest",
            "^Host review input must be the canonical object its name digests", lambda: historical(root, repinned(
            "review-filename", [(snapshot, spaced), (report, {**report, "sha256": spaced["sha256"]})])))
        self.assertEqual(historical(root, state)["resolution_count"], count)

    def _unauthorized_review_refs(self, root, state_ref, workflow, folder, save, persisted, result, report_ptr):
        """No other name, digest or slot gains the review exception; each refusal leaves state unchanged."""
        def retained(hint, content):
            return _host_request(root, "put-evidence",
                                 {"workflow_id": workflow, "name_hint": hint, "content": content})["result"]["ref"]
        wrong_digest = folder + "core-input-review-report-" + "0" * 64 + ".json"
        (root / wrong_digest).write_bytes((root / report_ptr["ref"]).read_bytes())
        # A real file with the right name and bytes, in another workflow's evidence.
        foreign = report_ptr["ref"].replace(workflow, workflow + "x")
        (root / foreign).parent.mkdir(parents=True, exist_ok=True)
        (root / foreign).write_bytes((root / report_ptr["ref"]).read_bytes())
        canonical = "^Preparation output must be canonical workflow artifact evidence"
        for label, slot, ref, reason in (
                ("hint", "review_report", retained("other-report", result), canonical),
                ("suffix digest", "review_report", wrong_digest,
                 "^Host review input must be the canonical object its name digests"),
                ("foreign workflow", "review_report", foreign, canonical),
                ("other protected slot", "test_report", report_ptr["ref"],
                 "^Outstanding dispatch cannot change artifact slot: test_report")):
            candidate = copy.deepcopy(persisted)
            candidate["artifacts"][slot] = ref
            before = (root / state_ref).read_bytes()
            with self.subTest(unauthorized=label):
                try:
                    with self.assertRaisesRegex(CheckError, reason):
                        publish_transition(root, state_ref, sha256(before),
                            {"candidate": save(folder + "unauthorized-review.json", candidate)}, update=True)
                finally:
                    leaked = (root / state_ref).read_bytes() != before
                    (root / state_ref).write_bytes(before)  # one admitted label never hides the next
                    self.assertFalse(leaked, "a refused publication must leave state unchanged")
        shutil.rmtree((root / foreign).parent)
        # Positive control: the exact retained pointer in its own slot is admitted.
        candidate = copy.deepcopy(persisted)
        candidate["artifacts"]["review_report"] = report_ptr["ref"]
        before = (root / state_ref).read_bytes()
        self.admitted("exact retained review input", lambda: publish_transition(root, state_ref, sha256(before),
            {"candidate": save(folder + "authorized-review.json", candidate)}, update=True))
        (root / state_ref).write_bytes(before)

_CORE_CAPTURES = {}

def core_lifecycle_captures():
    """DEC-003: real active-v6 core workspace snapshots, built once per process.

    One run_stages(lifecycle=True, active_v6=True) drive; the workspace is
    copied at each PRE/TESTING open (no transport yet, no outstanding boundary)
    and at each tester close point (open transport, claimed boundary, sealed
    report artifacts). Test classes copy a snapshot per test and mutate only
    their own copy; the lifecycle itself is never re-run per test.

    With CORE_LIFECYCLE_CAPTURES_DIR set, later processes reuse the set kept
    there; its manifest is written last, so a partial build is never loaded.
    """
    key = "core"
    if key in _CORE_CAPTURES:
        return _CORE_CAPTURES[key]["captures"]
    import atexit
    import tempfile
    from pathlib import Path
    # shortcut: no lock and no staleness check; sharers must run one after another on one source tree.
    shared = os.environ.get("CORE_LIFECYCLE_CAPTURES_DIR")
    shared = Path(shared).resolve() if shared else None
    if shared:
        shared.mkdir(parents=True, exist_ok=True)
        manifest = shared / "manifest.json"
        if manifest.is_file():
            holder = {name: shared / folder
                      for name, folder in json.loads(manifest.read_text(encoding="utf-8")).items()}
            if holder and all(path.is_dir() for path in holder.values()):
                _CORE_CAPTURES[key] = {"captures": holder}
                return holder
            manifest.unlink()
    class _LifecycleShell(unittest.TestCase):
        def runTest(self):
            pass
    shell = _LifecycleShell()
    holder = {}
    def open_capture(point, stage, root, extra=None):
        target = Path(tempfile.mkdtemp(prefix="core-lifecycle-", dir=shared))
        target.rmdir()
        shutil.copytree(root, target)
        holder[f"{point}_{stage.lower()}"] = target
    # The shell never runs, so its own Workspace cleanup never fires; sweep
    # it and any unshared snapshot copies at process exit (git object files are read-only).
    atexit.register(_discard_captures, shell, {} if shared else holder)
    CandidateIntegrationTests.run_stages(shell, lifecycle=True, active_v6=True,
                                        open_capture=open_capture)
    if shared:
        partial = shared / "manifest.json.tmp"
        partial.write_text(json.dumps({name: path.name for name, path in holder.items()}), encoding="utf-8")
        os.replace(partial, manifest)
    _CORE_CAPTURES[key] = {"captures": holder}
    return holder

def _discard_captures(shell, holder):
    shell.doCleanups()
    for path in holder.values():
        remove_git_dir(path)


def g1_shared_armed_capture(base):
    import hashlib
    base = Path(base)
    class _Shell(unittest.TestCase):
        def runTest(self):
            pass
    shell = _Shell()
    captured = []
    def open_capture(point, stage, root, extra=None):
        if point == "armed" and stage == "IMPLEMENTATION":
            target = base / f"armed-{len(captured)}"
            shutil.copytree(root, target)
            captured.append(target)
    try:
        CandidateIntegrationTests.run_stages(
            shell, lifecycle=True, active_v6=True, capture="greenfield",
            captured_units="shared", open_capture=open_capture)
    finally:
        shell.doCleanups()
    if not captured:
        raise AssertionError("shared units did not capture an armed implementation boundary")
    target = captured[-1]
    for candidate in reversed(captured):
        runtime = candidate / ".agents/orchestration/runtime"
        states = list(runtime.glob("*.json"))
        if len(states) != 1:
            continue
        state = json.loads(states[0].read_text(encoding="utf-8"))
        k = state["execution"]["project_knowledge"]
        active = k.get("outstanding_boundary") or k.get("expected_review")
        if not active:
            continue
        boundary = json.loads((candidate / active["ref"]).read_text(encoding="utf-8"))
        if len([path for path in boundary.get("allowed_paths", []) if path.startswith("src/")]) >= 2:
            target = candidate
            break
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgsign", "false")):
        subprocess.run(["git", "config", key, value], cwd=target, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A", "--", "."], cwd=target, check=True, capture_output=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=target).returncode != 0:
        subprocess.run(["git", "commit", "-qm", "Fixture clean armed baseline"],
                       cwd=target, check=True, capture_output=True)
    runtime = target / ".agents/orchestration/runtime"
    state_path = next(runtime.glob("*.json"))
    state = json.loads(state_path.read_text(encoding="utf-8"))
    k = state["execution"]["project_knowledge"]
    active = k.get("outstanding_boundary") or k.get("expected_review")
    boundary_ref = active["ref"]
    boundary = json.loads((target / boundary_ref).read_text(encoding="utf-8"))
    baseline_raw = canonical_bytes(capture_v2_baseline(target))
    baseline_ref = boundary["baseline"]["ref"]
    (target / baseline_ref).write_bytes(baseline_raw)
    boundary["baseline"] = {"ref": baseline_ref,
                            "sha256": hashlib.sha256(baseline_raw).hexdigest()}
    boundary_raw = canonical_bytes(boundary)
    (target / boundary_ref).write_bytes(boundary_raw)
    k["outstanding_boundary"] = {"ref": boundary_ref,
                                 "sha256": hashlib.sha256(boundary_raw).hexdigest()}
    state_path.write_bytes(canonical_bytes(state))
    return target


class SessionlessCandidateBaselineTests(unittest.TestCase):
    def test_p1_v003_operation_facade_inspects_workflow_revision_and_missing_lookup(self):
        import importlib
        import importlib.util
        self.assertIsNotNone(
            importlib.util.find_spec("knowledge_operations"),
            "planned_missing_contract: approved inspect/submit/operation facade is missing",
        )
        operations = importlib.import_module("knowledge_operations")
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, business_state_fingerprint)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        view = operations.inspect(root, workflow, host=host)
        self.assertEqual(view["workflow_id"], workflow)
        self.assertEqual(view["revision"], sha256((root / state_ref).read_bytes()))
        for key in ("phase", "attempts", "outstanding_attempt_ids", "blockers", "allowed_actions"):
            self.assertIn(key, view)
        business_before = business_state_fingerprint(root, state_ref)
        with self.assertRaises(operations.OperationError) as missing:
            operations.operation(root, f"{workflow}:missing", host=host)
        self.assertEqual(missing.exception.code, "operation_not_found")
        self.assertEqual(missing.exception.operation_id, f"{workflow}:missing")
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        after = operations.inspect(root, workflow, host=host)
        self.assertEqual(after["phase"], view["phase"])
        self.assertEqual(after["outstanding_attempt_ids"], view["outstanding_attempt_ids"])

    def test_p1_v011_completion_audit_is_independent_of_session_release_tool(self):
        self.assertTrue(callable(complete), "completion audit must remain available")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "g1-shared-build":
        print(json.dumps({"root": str(g1_shared_armed_capture(sys.argv[2]))}))
    elif len(sys.argv) > 1 and sys.argv[1] == "g1-armed-build":
        from test_runtime_state_publication import armed_operations_fixture
        class DummyCase:
            def addCleanup(self, *args, **kwargs):
                pass
            def assertEqual(self, first, second, *args, **kwargs):
                if first != second:
                    raise AssertionError(f"{first!r} != {second!r}")
        built_root, built_workflow, built_state = armed_operations_fixture(DummyCase())
        print(json.dumps({"root": str(built_root), "workflow": built_workflow,
                          "stateRef": built_state}))
    elif len(sys.argv) > 1 and sys.argv[1] == "testing-armed-build":
        base = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(tempfile.mkdtemp(prefix="testing-armed-"))
        phase = sys.argv[3] if len(sys.argv) > 3 else "TESTING"
        legacy = len(sys.argv) > 4 and sys.argv[4] == "legacy-v1"
        if phase not in ("PRE_IMPLEMENT_TESTING", "TESTING"):
            raise AssertionError("testing-armed-build phase must be PRE_IMPLEMENT_TESTING or TESTING")
        base.mkdir(parents=True, exist_ok=True)
        captures = core_lifecycle_captures()
        capture_name = "armed_pre_implement_testing" if phase == "PRE_IMPLEMENT_TESTING" else "armed_testing"
        source = captures.get(capture_name)
        if source is None:
            raise AssertionError(f"core lifecycle did not capture {capture_name}")
        target_name = "testing-armed" if len(sys.argv) <= 3 else (
            f"testing-armed-{phase.lower()}" + ("-legacy-v1" if legacy else ""))
        target = base / target_name
        if target.exists():
            remove_git_dir(target)
        shutil.copytree(source, target)
        runtime = target / ".agents/orchestration/runtime"
        state_path = next(path for path in runtime.glob("*.json")
                          if json.loads(path.read_text(encoding="utf-8")).get("execution", {})
                          .get("project_knowledge", {}).get("outstanding_boundary"))
        state = json.loads(state_path.read_text(encoding="utf-8"))
        workflow = state["workflow_id"]
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        knowledge = state["execution"]["project_knowledge"]
        active = knowledge.get("outstanding_boundary") or knowledge.get("expected_review")
        boundary = json.loads((target / active["ref"]).read_text(encoding="utf-8"))
        if legacy:
            boundary.pop("tester_cycle_token", None)
            allocation = boundary.get("artifact_allocation")
            if isinstance(allocation, dict):
                allocation = {**allocation,
                              "contract": "knowledge-core-dispatch-artifact-allocation/v1",
                              "exact_paths": [path for path in allocation.get("exact_paths", [])
                                              if not path.endswith("/cycle-state.json")]}
                boundary["artifact_allocation"] = allocation
            boundary_raw = canonical_bytes(boundary)
            (target / active["ref"]).write_bytes(boundary_raw)
            active = {**active, "sha256": sha256(boundary_raw)}
            if knowledge.get("outstanding_boundary") is not None:
                knowledge["outstanding_boundary"] = active
            if knowledge.get("expected_review") is not None:
                knowledge["expected_review"] = active
            state_path.write_bytes(canonical_bytes(state))
        claim_ref = f".agents/orchestration/runtime/{workflow}-evidence/{boundary['dispatch_id']}-armed-claim.json"
        claim_value = {"contract": CLAIM, "workflow_id": workflow, "boundary": active,
                       "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}
        claim_raw = canonical_bytes(claim_value)
        (target / claim_ref).write_bytes(claim_raw)
        claim_pointer = {"ref": claim_ref, "sha256": sha256(claim_raw)}
        print(json.dumps({
            "root": str(target), "workflow": workflow, "stateRef": state_ref,
            "phase": phase, "legacy_v1": legacy,
            "contract_profile": knowledge.get("contract_profile"),
            "role": boundary["role"], "dispatch": boundary["dispatch_id"],
            "boundary": active, "scope": boundary.get("allowed_paths", []),
            "artifact_allocation": boundary.get("artifact_allocation"),
            "tester_cycle_token_present": "tester_cycle_token" in boundary,
            "claim": claim_pointer, "payload": {"boundary": active, "claim": claim_pointer}}))
    else:
        unittest.main()
