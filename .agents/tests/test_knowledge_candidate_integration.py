"""Real Git/CLI candidate planning and intent publication, not installed OMP."""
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
    direct_plan_content_only, canonical_digest, RECONCILE_CONTRACT)
from knowledge_bootstrap import canonical_bytes, fragment
from knowledge_activation import plan_check, bind_checked, publish_update
from knowledge_core import (context, prepare, resolve, CLAIM, complete, completed_blocked_review,
    logical_slot, MUTATION, RESOLUTION)
from knowledge_transition import model, publish as publish_transition
from check_result_contract import build_report
from test_check_result_contract import build_dispatch, build_result, build_evidence, DATA_REL, GATE
from knowledge_recovery import (historical, recovery_status, interrupted, retained_parent,
    retained_writer, no_start, partial_mutation, admission_refusal, historical_stage)
from knowledge_lifecycle import lifecycle_ref, current_binding, for_resolution
from knowledge_recovery_control import retained_lock, orphan_arm, retained_binding, recover_binding
from runtime_state_publication import state_lock
from check_knowledge_targets import CheckError
import argparse


def remove_git_dir(path):
    """Remove a fixture .git directory; Git object files are read-only on Windows."""
    def writable(func, target, _error):
        os.chmod(target, stat.S_IWRITE)
        func(target)
    shutil.rmtree(path, onexc=writable)


class CandidateIntegrationTests(unittest.TestCase):
    def test_direct_revision_control_exception_is_content_only(self):
        plan=".agents/plans/fixture/implementation.md"
        base={"planned_paths":["src/a.py"],"plan_ref":plan,"plan_digest":"a"*64,"policy_digest":"b"*64,
              "staging_ref":None,"staging_digest":None,"staging_schedule":None,
              "controls":{plan:{"kind":"tracked_plan","entry":{"sha256":"a"*64,"mode":0o644},
                                "index_entry":"100644 "+"c"*40+" 0"}}}
        revised=copy.deepcopy(base)
        revised["plan_digest"]=revised["controls"][plan]["entry"]["sha256"]="d"*64
        self.assertTrue(direct_plan_content_only(base,revised))
        for key,value in (("planned_paths",["src/a.py","src/b.py"]),("staging_ref","new-schedule"),
                          ("staging_digest","e"*64),("staging_schedule",{"writer":"different"}),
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

    def test_vp015_unprofiled_index_refusal_preserves_state(self):
        diagnostic, before, after = self.run_stages(lifecycle=True, active_v6=True, index_refusal=True)
        self.assertEqual(after, before)
        self.assertIn("Protected indexing requires pinned B2 profile", diagnostic)

    def test_interrupted_native_execution_recovery_and_retry(self):
        self.exercise_disabled_intent(recovery=True)

    def test_claimed_native_veto_recovery_and_retry(self):
        self.exercise_disabled_intent(recovery=True,veto=True)

    def test_v20_initial_registry_conflict_survives_activation_adapter(self):
        self.exercise_disabled_intent(registry_conflict=True)

    def test_w04_sequential_explicit_units(self):
        self.exercise_disabled_intent(multi_unit=True)

    def test_w04b_pre_unit_mapping_revision_requires_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True)

    def test_w06_logical_pre_debt_migration_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging=True,capture_pre_revision=True)

    def test_w06_repeated_logical_pre_debt_migration(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging=True,capture_pre_revision=2)

    def test_w06_migrated_capture_then_settled_remediation(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging="skip_frontier",capture_pre_revision=2,
                        remediation="production",expand_scope=True,capture_post_revision=True)

    def test_w06_post_unit_remediation_reapproval_retains_aggregate(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True)

    def test_w06_enabled_no_capture_post_unit_remediation(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True,capture="no-capture")

    def test_w06_settled_capture_post_unit_remediation(self):
        for mode in (True,"skip_frontier"):
            with self.subTest(logical_staging=mode):
                self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                    expand_scope=True,capture="greenfield",logical_staging=mode,capture_post_revision=True)

    def test_w06_traced_post_unit_remediation_preserves_completed_ownership(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True,planning_trace=True)

    def test_w06_independent_unit_prepare_and_arm_exclusion(self):
        self.exercise_disabled_intent(multi_unit=True,independent_units=True)

    def test_w04c_ordered_handover_failed_successor_retry(self):
        self.exercise_disabled_intent(multi_unit=True,shared_handover=True)

    def test_w04b_post_repair_dependency_revalidation_lifecycle(self):
        for mode in ("mutate", "revalidate"):
            with self.subTest(mode=mode):
                self.exercise_disabled_intent(multi_unit=True, post_repair=mode)

    def test_w06_shared_post_repair_dependency_revalidation(self):
        self.exercise_disabled_intent(multi_unit=True,shared_handover=True,post_repair="revalidate")

    def test_w06_staged_post_repair_dependency_revalidation(self):
        for shared in (False,True):
            with self.subTest(shared=shared):
                self.exercise_disabled_intent(multi_unit=True,post_repair="revalidate",
                                              staged_repair=True,shared_handover=shared)

    def test_w06_migrated_logical_post_repair_dependency_revalidation(self):
        for shared in (False,True):
            with self.subTest(shared=shared):
                self.exercise_disabled_intent(multi_unit=True,post_repair="revalidate",
                    staged_repair=True,shared_handover=shared,migrated_repair=True)

    def exercise_disabled_intent(self, *, recovery=False,veto=False,registry_conflict=False,multi_unit=False,
                                 shared_handover=False,post_repair=None,independent_units=False,staged_repair=False,
                                 migrated_repair=False):
        if migrated_repair:
            self.assertTrue(staged_repair and post_repair)
        if staged_repair:
            self.assertTrue(multi_unit and post_repair and not independent_units)
        if independent_units:
            self.assertTrue(multi_unit and not shared_handover and not post_repair)
        for name in (("wf_feature_development",) if recovery or registry_conflict or multi_unit else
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
                reuse_path = "tests/existing_refund.py"
                knowledge_paths=[]
                staging_ref=None
                if staged_repair:
                    from test_check_knowledge_targets import INDEX,DOCS,REFUND,INDEX_HEAD,fence
                    from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT,UNIT_DEADLINE
                    doc=DOCS[REFUND]
                    knowledge_paths=[INDEX,doc]
                    sources="src/refund/**, tests/**"
                    plan_text+="\n"+fence("knowledge_bootstrap: true\nknowledge_targets:\n"
                        f"  - capability: {REFUND}\n    doc: {doc}\n"
                        "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-002]\n"
                        "knowledge_registry_changes:\n"
                        f"  - capability: {REFUND}\n    doc: {doc}\n"
                        f"    operation: register\n    sources: [{sources}]\n    tasks: [TASK-002]\n")
                    staging_ref=save(folder+"logical-staging.json",{"contract":UNIT_SCHEDULE_CONTRACT,
                        "writer_unit_id":"TASK-002","allowed_before_writer_units":["TASK-001"],
                        "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                        "must_reconcile_by":UNIT_DEADLINE})["ref"]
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
                                  + ("    allow_dependency_revalidation: true\n" if post_repair else "") + "```\n")
                    if independent_units:
                        plan_text=plan_text.replace("dependencies: [TASK-001]","dependencies: []")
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
                if not staged_repair:
                    ws.write(".agents/project-knowledge.json", '{"mode":"opt_in"}' if registry_conflict else '{"mode":"disabled"}')
                status = {}
                status_preview(root, argparse.Namespace(policy_snapshot=None), status)
                policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
                artifacts = {"implementation_plan": plan}
                approval = {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                            "approved_scope": ([source, second_source]+knowledge_paths) if multi_unit else [source],
                            "approved_verification_scope": [verification, reuse_path] if multi_unit else [verification]}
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
                    "obligations": [{"requirement_or_case_ids": ["REQ-001", "VP-001"], "expected_result": "fixture"}]})
                save(folder+"test-plan.json", {"selected_cases": {"direct": ["VP-001"], "impacted_regression": [], "conditional": []},
                    "unresolved_cases": [], "source_change_ref": template["artifacts"]["implementation_report"]})
                # Enter PLAN_REVIEW through the actual publishers, then bind the
                # checked plan under recorded ordinary approval (v6 C1 route).
                state = copy.deepcopy(template)
                state.update(current_state=planning)
                state["approval"].update(required=False, status="not_required")
                save(state_ref, state)
                scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                             approval["approved_scope"] + approval["approved_verification_scope"], artifacts, [plan], staging_ref))
                semantic = plan_check(root, state, {"scope_check": scope})
                self.assertEqual(semantic["outcome"], "passed" if staged_repair else "not_enabled",semantic)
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
                before = save(state_ref, state)
                publish_transition(root, state_ref, before["sha256"],
                    {"candidate": save(folder+"ordinary-approval.json", approved_state)}, update=True)
                state = json.loads((root / state_ref).read_text(encoding="utf-8"))
                baseline = save(folder+"aggregate.json", capture_v2_baseline(root))
                req = {"plan_check": checked, "baseline": baseline}
                intent = bind_checked(root, state, req)
                self.assertEqual(intent["outcome"], "passed" if staged_repair else "not_enabled",intent)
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
                        ("activation-intent", req, []),
                        ("activation-publish", req, ["--publish-operation", "bind",
                                                     "--expected-state-sha256", original["sha256"]])):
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
                def publish_advance(advance_event, target, *, recovery_resolution=None, completion=None):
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
                    if target=="PLAN_REVIEW":
                        decision["plan_check"]=checked
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"event": advance_event, "target": target,
                         "decision": save(folder + f"decision-{len(persisted['history'])+1}.json", decision),
                         **({"completion":completion} if completion is not None else {})})
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], target)
                def stage_tool(action, *args):
                    proc = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/tester_stage.py"),
                        action, "--root", str(root), "--workflow-id", workflow, *args],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    return json.loads(proc.stdout)
                def cancel_terminal(recovery_resolution):
                    # v6 historical audits require a complete ordinary chain to a
                    # real terminal; the explicit no-start/interrupted resolution
                    # drives the sanctioned BLOCKED -> CANCELLED cancellation.
                    nonlocal persisted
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
                    publish_advance("cancelled", "CANCELLED")
                publish_advance("approved", "PRE_IMPLEMENT_TESTING")
                pre_did="pre_implement_testing-1-1"
                def settle_pre(visit,*,success):
                    nonlocal persisted,pre_did
                    pre_prefix=folder+("pre-"+str(visit)+"-" if migrated_repair else "pre-")
                    opened = stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001")
                    token = opened["cycle_token"]
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_did = f"pre_implement_testing-{visit}-1"
                    pre_dispatch = build_dispatch(workflow_id=workflow, dispatch_id=pre_did,
                        current_state="PRE_IMPLEMENT_TESTING", agent="tester", variant="tester.pre",
                        allowed_events=["baseline_ready", "pre_testing_blocked", "spec_or_scope_change_required"] if migrated_repair else ["baseline_ready", "pre_testing_blocked"],
                        mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                                           "baseline_required": True})
                    pre_dispatch["agent_config"]["repository_root"] = str(root)
                    pre_dispatch_ref = save(pre_prefix+"dispatch.json", pre_dispatch)
                    pre_request = {"dispatch": pre_dispatch_ref, "allowed_paths": [verification]}
                    if multi_unit:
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
                            if migrated_repair and visit>1:
                                # First allocation under a migrated intent must
                                # preserve the predecessor workspace before the
                                # later global reuse-only delta guard can run.
                                self.assertEqual(denied.exception.code,"unit_staging_invalid")
                                self.assertIn("Logical migration preflight differs from retained predecessor debt and workspace",
                                              str(denied.exception))
                            else:
                                self.assertEqual(denied.exception.code,"reuse_only_mutation_forbidden")
                        finally:
                            reused.write_bytes(original_reuse)
                        self.assertEqual((root/state_ref).read_bytes(),original_state)
                    pre_proposal = prepare(root, persisted, pre_request)
                    pre_request["baseline"] = save(pre_prefix+"dispatch-baseline.json", pre_proposal["baseline"])
                    pre_request["preflight"] = save(pre_prefix+"dispatch-preflight.json", pre_proposal["preflight"])
                    pre_boundary = dict(pre_proposal["boundary"],
                        baseline=pre_request["baseline"], preflight=pre_request["preflight"])
                    pre_request["boundary"] = save(pre_prefix+"dispatch-boundary.json", pre_boundary)
                    pre_armed = publish_update(root, state_ref, save(state_ref, persisted)["sha256"], "arm", pre_request)
                    pre_claim = save(pre_prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                        "boundary": pre_request["boundary"], "dispatch_id": pre_did,
                        "intent_digest": req["intent"]["sha256"]})
                    publish_update(root, state_ref, pre_armed["state_sha256"], "claim",
                        {"boundary": pre_request["boundary"], "claim": pre_claim})
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_manifest = save(pre_prefix+"manifest.json", {"workflow_id": workflow,
                        "verification_plan_ref": persisted["artifacts"]["verification_plan"],
                        "source_snapshot_ref": folder+"pre-baseline.json",
                        "entries": [{"artifact_id": "A1", "requirement_or_case_ids": ["REQ-001", "VP-001"]}]})
                    # Tester close reads the canonical writable alias. The
                    # committed delivery retains immutable evidence per cycle.
                    pre_report_ref = folder+"pre-test-report.md"
                    ws.write(pre_report_ref, "\x60\x60\x60yaml\npre_test_report:\n  status: "+("ready" if success else "failed")+"\n  cycle_token: "+token+
                        "\n  pre_test_execution_plan_ref: "+folder+"pre-plan.json\n  manifest_ref: "+pre_manifest["ref"]+
                        "\n  source_snapshot_ref: "+folder+"pre-baseline.json\n  observations:\n"+
                        "    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed\n"+
                        "  blockers: "+("[]\n" if success else "\n    - classification: verification_plan_gap\n      detail: fixture requires explicit scope reapproval\n")+"\x60\x60\x60\n")
                    ws.write(verification, ("fixture verification visit "+str(visit)+"\n"
                                           if migrated_repair else "fixture disabled-policy verification\n"))
                    pre_payload = build_result(root, workflow_id=workflow, dispatch_id=pre_did, agent="tester",
                        executor_agent="tester", current_state="PRE_IMPLEMENT_TESTING", variant="tester.pre",
                        proposed_event="baseline_ready" if success else "spec_or_scope_change_required", changed_paths=[verification])
                    pre_payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/tester.md"
                    pre_payload["result"] = {"pre_test_report": {"status": "ready" if success else "failed", "cycle_token": token,
                        "report_ref": pre_report_ref, "manifest_ref": pre_manifest["ref"]}}
                    pre_ret = save(pre_prefix+"return.json", pre_payload)
                    pre_ordinary = save(pre_prefix+"ordinary.json", build_evidence(dispatch_id=pre_did,
                        baseline_ref=pre_request["baseline"]["ref"], actual_changed_paths=[verification],
                        gate_paths_read=[GATE]))
                    pre_code, pre_report, _ = build_report(argparse.Namespace(
                        dispatch=pre_dispatch_ref["ref"], result=pre_ret["ref"], boundary_evidence=pre_ordinary["ref"]), root)
                    self.assertEqual(pre_code, 0, pre_report)
                    pre_acceptance = save(pre_prefix+"acceptance.json", pre_report)
                    persisted["metadata"]["raw_context"]["agent_outputs"].append({
                        "result_contract": "result-contract/v1", "dispatch_id": pre_did, "agent": "tester",
                        "variant": "tester.pre", "result_ref": pre_ret["ref"],
                        "acceptance_ref": pre_acceptance["ref"]})
                    persisted["artifacts"]["pre_test_report"] = pre_report_ref
                    persisted["artifacts"]["base_spec_test_manifest"] = pre_manifest["ref"]
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"candidate": save(pre_prefix+"ordinary-update.json", persisted)}, update=True)
                    stage_tool("close")
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_resolution_request = {"return": pre_ret, "ordinary_evidence": pre_ordinary,
                                              "acceptance": pre_acceptance}
                    pre_resolved = resolve(root, persisted, pre_resolution_request)
                    pre_resolution_request["receipt"] = save(pre_prefix+"receipt.json", pre_resolved["receipt"])
                    pre_resolution = dict(pre_resolved["resolution"])
                    pre_resolution["receipt"] = pre_resolution_request["receipt"]
                    pre_resolution_request["resolution"] = save(pre_prefix+"resolution.json", pre_resolution)
                    before = save(state_ref, persisted)
                    pre_committed = publish_update(root, state_ref, before["sha256"], "commit", pre_resolution_request)
                    self.assertIs(pre_committed["ordinary_success"],success)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    return pre_resolution_request["receipt"]

                if migrated_repair:
                    predecessor=settle_pre(1,success=False)
                    publish_advance("spec_or_scope_change_required",planning)
                    old_intent=req["intent"]
                    old_checked=checked
                    ws.write(plan,plan_text.replace("change_ids: [CHG-001]","change_ids: [CHG-099]"))
                    revised_scope=save(folder+"migration-scope.json",make_scope_check(root,workflow,plan,policy["sha256"],
                        approval["approved_scope"]+approval["approved_verification_scope"],
                        persisted["artifacts"],[plan],staging_ref))
                    semantic=plan_check(root,persisted,{"scope_check":revised_scope})
                    self.assertEqual(semantic["outcome"],"passed",semantic)
                    proof=semantic["unit_revision"]
                    self.assertEqual(proof["previous_intent"],old_intent)
                    self.assertEqual(proof["previous_plan_check"],old_checked)
                    self.assertEqual(proof["previous_result"],predecessor)
                    self.assertTrue(proof["logical_debt_migration"]["pending"])
                    checked=save(folder+"migration-plan-check.json",semantic)
                    publish_advance(edge[1],"PLAN_REVIEW")
                    revised_req={"plan_check":checked,"baseline":baseline}
                    prior_approval=copy.deepcopy(persisted)
                    prior_approval["approval"].update(approval,required=True)
                    before=(root/state_ref).read_bytes()
                    with self.assertRaisesRegex(CheckError,"new explicit approval"):
                        bind_checked(root,prior_approval,revised_req)
                    self.assertEqual((root/state_ref).read_bytes(),before)
                    approved_state=copy.deepcopy(persisted)
                    approved_state["approval"].update(approval,required=True,
                        knowledge_approval_ref="fixture-logical-migration-approval")
                    publish_transition(root,state_ref,sha256(before),{"candidate":save(
                        folder+"migration-approval.json",approved_state)},update=True)
                    persisted=json.loads((root/state_ref).read_bytes())
                    intent=bind_checked(root,persisted,revised_req)
                    self.assertEqual(intent["outcome"],"passed",intent)
                    req={**revised_req,"intent":save(folder+"migration-intent.json",intent["knowledge_intent"])}
                    publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"bind",req)
                    persisted=json.loads((root/state_ref).read_bytes())
                    publish_advance("approved","PRE_IMPLEMENT_TESTING")
                    migrated=settle_pre(2,success=True)
                    value=json.loads((root/migrated["ref"]).read_bytes())
                    self.assertEqual(value["unit_debt"]["migration_digest"],canonical_digest(proof))
                    self.assertEqual(value["unit_debt"]["pending_before"],proof["logical_debt_migration"]["pending"])
                else:
                    settle_pre(1,success=True)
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
                    def finalize_unit(uid,did,path,*,success=True,mutate=True):
                        nonlocal persisted
                        scope=second_scope if uid=="TASK-002" else [path]
                        r=unit_request(uid,did,scope)
                        q=prepare(root,persisted,r)
                        r["baseline"]=save(folder+did+"-baseline.json",q["baseline"])
                        r["preflight"]=save(folder+did+"-preflight.json",q["preflight"])
                        r["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"baseline":r["baseline"],"preflight":r["preflight"]})
                        before=save(state_ref,persisted)
                        if staged_repair and did=="unit-first-repair":
                            alterations={"writer_receipt":{"ref":folder+"forged.json","sha256":"0"*64}}
                            if migrated_repair:
                                alterations["migration_digest"]="0"*64
                            state_bytes=(root/state_ref).read_bytes()
                            for field,value in alterations.items():
                                forged=copy.deepcopy(q["boundary"])
                                forged["unit_post_repair"][field]=value
                                forged.update(baseline=r["baseline"],preflight=r["preflight"])
                                bad={**r,"boundary":save(folder+"forged-repair-"+field+"-boundary.json",forged)}
                                with self.assertRaises(CheckError):
                                    publish_update(root,state_ref,before["sha256"],"arm",bad)
                                self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                        if independent_units and uid=="TASK-001":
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
                        armed=publish_update(root,state_ref,before["sha256"],"arm",r)
                        if independent_units and uid=="TASK-001":
                            armed_bytes=(root/state_ref).read_bytes()
                            armed_state=json.loads(armed_bytes)
                            with self.assertRaises(StateConflictError):
                                publish_update(root,state_ref,before["sha256"],"arm",other)
                            with self.assertRaisesRegex(CheckError,"Cannot arm another unresolved boundary"):
                                publish_update(root,state_ref,armed["state_sha256"],"arm",other)
                            with self.assertRaisesRegex(CheckError,"Outstanding boundary or dispatch claim"):
                                prepare(root,armed_state,other)
                            self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                            self.assertEqual(armed_state["execution"]["project_knowledge"]["outstanding_boundary"],r["boundary"])
                            wrong_claim=save(folder+"independent-race-claim.json",{"contract":CLAIM,
                                "workflow_id":workflow,"boundary":other["boundary"],
                                "dispatch_id":"independent-racing-unit","intent_digest":req["intent"]["sha256"]})
                            with self.assertRaisesRegex(CheckError,"Dispatch claim differs from armed role/state/intent"):
                                publish_update(root,state_ref,armed["state_sha256"],"claim",
                                               {"boundary":other["boundary"],"claim":wrong_claim})
                            self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":r["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        claimed=publish_update(root,state_ref,armed["state_sha256"],"claim",
                                               {"boundary":r["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if independent_units and uid=="TASK-001":
                            claimed_bytes=(root/state_ref).read_bytes()
                            with self.assertRaisesRegex(CheckError,"Exactly one unclaimed armed boundary required"):
                                publish_update(root,state_ref,claimed["state_sha256"],"claim",
                                               {"boundary":r["boundary"],"claim":claim})
                            self.assertEqual((root/state_ref).read_bytes(),claimed_bytes)
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request("TASK-002","parallel-forbidden",[second_source]))
                        changed=list(scope) if mutate else []
                        if staged_repair and not success:
                            # Failed original writer may mutate production but
                            # must leave actual pending capture for its retry.
                            changed=[path for path in changed if path not in knowledge_paths]
                        for item in changed:
                            if staged_repair and item==INDEX:
                                ws.write(INDEX,INDEX_HEAD+f"| {REFUND} | {doc} | {sources} |\n")
                            elif staged_repair and item==doc:
                                ws.write(doc,f"# Refund fixture\n\nChange {workflow}. [history](../../../.agents/plans/b07/)\n")
                            else:
                                ws.write(item,"fixture unit "+uid+" "+did+"\n")
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                                             changed_paths=changed,proposed_event=event if success else "compile_failed")
                        payload["result"]["compile_validation"]["result"]="passed" if success else "failed"
                        payload["result"]["impact_handoff"]["changed_files"]=changed
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(
                            dispatch_id=did,baseline_ref=r["baseline"]["ref"],actual_changed_paths=changed,
                            gate_paths_read=[GATE]))
                        final=publish_update(root,state_ref,claimed["state_sha256"],"finalize-return",
                                             {"boundary":r["boundary"],"return":ret,"ordinary_evidence":ordinary})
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
                        def settle_tester(did, *, success):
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
                            final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",
                                {"boundary":request["boundary"],"return":ret,"ordinary_evidence":ordinary})
                            self.assertIs(final["ordinary_success"],success)
                            persisted=json.loads((root/state_ref).read_bytes())
                            publish_advance(test_event,"CODE_REVIEW" if success else "IMPLEMENTATION")

                        settle_tester("w04-post-failure",success=False)
                        if staged_repair:
                            # A real new POST entry cannot reopen capture debt.
                            saved_doc=(root/doc).read_bytes()
                            state_bytes=(root/state_ref).read_bytes()
                            try:
                                (root/doc).unlink()
                                with self.assertRaises(CheckError):
                                    prepare(root,persisted,unit_request("TASK-001","reopen-debt",[source]))
                                self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            finally:
                                (root/doc).write_bytes(saved_doc)
                        prior_second_bytes=(root/second_source).read_bytes()
                        repaired=finalize_unit("TASK-001","unit-first-repair",source)
                        if staged_repair:
                            self.assertEqual(repaired["unit_post_repair"]["contract"],"knowledge-unit-post-repair/v1")
                            self.assertEqual(repaired["staging_slot"],"repair:unit:TASK-001")
                            from knowledge_staging_schedule import deferral_allowed
                            self.assertFalse(deferral_allowed(intent["knowledge_intent"]["staging_schedule"],repaired))
                            if migrated_repair:
                                self.assertEqual(repaired["unit_post_repair"]["migration_digest"],
                                                 canonical_digest(semantic["unit_revision"]))
                        self.assertEqual(repaired["attempt"],1)
                        self.assertEqual(repaired["intent_digest"],first["intent_digest"])
                        self.assertNotEqual(repaired["slot_id"],first["slot_id"])
                        with self.assertRaises(CheckError):
                            publish_advance(event,"TESTING")
                        refreshed=finalize_unit("TASK-002","unit-second-repair",second_source,
                                               mutate=post_repair=="mutate")
                        self.assertEqual(refreshed["attempt"],1)
                        self.assertNotEqual(refreshed["slot_id"],second["slot_id"])
                        self.assertNotEqual(refreshed["unit_dependency_receipts"],second["unit_dependency_receipts"])
                        k=persisted["execution"]["project_knowledge"]
                        final_receipt=json.loads((root/k["results"][-1]["evidence"]["ref"]).read_bytes())
                        completion=final_receipt["execution_unit_completion"]
                        if staged_repair:
                            self.assertEqual(refreshed["unit_post_repair"],repaired["unit_post_repair"])
                            self.assertEqual(final_receipt["unit_debt"]["disposition"],"reconciled")
                            self.assertEqual(final_receipt["unit_debt"]["pending_before"],[])
                            self.assertEqual(final_receipt["unit_debt"]["pending_after"],[])
                            self.assertEqual(completion["revalidation"]["post_repair"],repaired["unit_post_repair"])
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

                        did="w04-post-review"
                        envelope=build_dispatch(workflow_id=workflow,dispatch_id=did,current_state="CODE_REVIEW",
                            agent="code_reviewer",variant="reviewer.review",allowed_events=["review_accepted","blocked"],
                            mutation_boundary={"ownership":"review_reports","write_intent":"none","baseline_required":False})
                        envelope["agent_config"]["repository_root"]=str(root)
                        request={"dispatch":save(folder+did+"-dispatch.json",envelope)}
                        q=prepare(root,persisted,request,review=True)
                        request["readiness"]=save(folder+did+"-readiness.json",q["readiness"])
                        request["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"readiness":request["readiness"]})
                        armed=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"review-arm",request)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":request["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        publish_update(root,state_ref,armed["state_sha256"],"claim",
                            {"boundary":request["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_bytes())
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                            agent="code_reviewer",executor_agent="code_reviewer",variant="reviewer.review",
                            current_state="CODE_REVIEW",proposed_event="review_accepted",changed_paths=[])
                        payload["context_preflight"]["role_instruction"]=".agents/agent_instructions/code_reviewer.md"
                        payload["result"]={"review_summary":{"assessment":"no blocking findings"},
                            "review_findings":[],"documentation_comment_findings":[]}
                        report=save(folder+did+"-report.json",payload["result"])
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(dispatch_id=did,
                            method="tool_history",baseline_ref=None,mutation_observed=False,actual_changed_paths=[],
                            gate_paths_read=[GATE]))
                        candidate=copy.deepcopy(persisted)
                        candidate["artifacts"]["review_report"]=report["ref"]
                        publish_transition(root,state_ref,sha256((root/state_ref).read_bytes()),
                            {"candidate":save(folder+did+"-artifact-update.json",candidate)},update=True)
                        final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",
                            {"boundary":request["boundary"],"return":ret,"ordinary_evidence":ordinary,"review_report":report})
                        persisted=json.loads((root/state_ref).read_bytes())
                        publish_advance("review_accepted","COMPLETED",completion=save(folder+"completion.json",complete(root,persisted)))
                        self.assertEqual(persisted["status"],"completed")
                        count=(9 if shared_handover else 8)+int(migrated_repair)
                        self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        if migrated_repair:
                            original=root/semantic["unit_revision"]["previous_result"]["ref"]
                            original_bytes=original.read_bytes()
                            try:
                                original.write_bytes(original_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    historical(root,persisted)
                            finally:
                                original.write_bytes(original_bytes)
                            self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        if staged_repair:
                            proof=refreshed["unit_post_repair"]
                            target=root/proof["failure_transition"]["ref"]
                            raw=target.read_bytes()
                            try:
                                target.write_bytes(raw+b" ")
                                with self.assertRaises(CheckError):
                                    historical(root,persisted)
                            finally:
                                target.write_bytes(raw)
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
                    diag=save(folder+"w04-no-start.json",{"contract":"knowledge-core-no-start/v1",
                        "workflow_id":workflow,"boundary":test_request["boundary"],"dispatch_id":test_did,
                        "outcome":"not_started","source":"cooperating-dispatch-owner","reason":"fixture terminal"})
                    resolution=save(folder+"w04-cancel-resolution.json",
                                    no_start(root,persisted,{"diagnostic":diag})["resolution"])
                    publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"no-start",
                                   {"diagnostic":diag,"resolution":resolution})
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    cancel_terminal(resolution)
                    self.assertEqual(historical(root,persisted)["resolution_count"],5 if shared_handover else 4)
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root,persisted)["resolution_count"],5 if shared_handover else 4)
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
                if recovery and not veto:
                    # Simulate a process dying after acquiring the lease but
                    # before arm CAS; no claim or child authority exists.
                    with state_lock(root/state_ref,original["sha256"],operation="arm",boundary=request["boundary"]):
                        with self.assertRaises(FileExistsError):
                            retained_lock(root,persisted,{})
                    script=("import os,sys,json; from pathlib import Path; "
                            "sys.path.insert(0,sys.argv[1]); "
                            "from runtime_state_publication import state_lock; "
                                                        "root=Path(sys.argv[2]); target=root/sys.argv[3]; boundary=json.loads(sys.argv[5]); "
                            "lock=state_lock(target,sys.argv[4],operation='arm',boundary=boundary); "
                            "lock.__enter__(); os._exit(0)")
                    proc=subprocess.run([sys.executable,"-c",script,str(REPO_ROOT/".agents/scripts"),str(root),
                                         state_ref,original["sha256"],json.dumps(request["boundary"]),workflow],
                                        capture_output=True,text=True)
                    self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                    lock_diag=save(folder+"orphan-lock.json",retained_lock(root,persisted,{})["diagnostic"])
                    with self.assertRaises(FileExistsError):
                        publish_update(root,state_ref,original["sha256"],"arm",request)
                    self.assertTrue(list((root/folder).glob("core-publication-rejected-*.json")))
                    recovered_lock=publish_update(root,state_ref,original["sha256"],"recover-lock",{"diagnostic":lock_diag})
                    self.assertEqual(recovered_lock["outcome"],"publication_lock_recovered")
                    # The historical preflight has bool drift telemetry; only
                    # that field can differ from today's unobserved telemetry.
                    state_bytes=(root/state_ref).read_bytes()
                    saved_boundary=(root/request["boundary"]["ref"]).read_bytes()
                    self.assertEqual(orphan_arm(root,persisted,{"diagnostic":lock_diag})["boundary"],request["boundary"])
                    for slot,key,value in (
                        ("preflight","policy_drift","unknown"),
                        ("preflight","outcome","blocked"),
                        ("baseline","policy_drift",None),
                    ):
                        changed=copy.deepcopy(prepared)
                        changed[slot][key]=value
                        with self.subTest(orphan_evidence=slot,field=key), \
                                patch("knowledge_recovery_control.prepare",return_value=changed):
                            with self.assertRaisesRegex(CheckError,"Unpublished arm baseline/readiness changed"):
                                orphan_arm(root,persisted,{"diagnostic":lock_diag})
                            self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            self.assertEqual((root/request["boundary"]["ref"]).read_bytes(),saved_boundary)
                    recovered_arm=publish_update(root,state_ref,original["sha256"],"recover-orphan-arm",{"diagnostic":lock_diag})
                    self.assertEqual(recovered_arm["outcome"],"unpublished_arm_lease_recovered")
                armed = publish_update(root, state_ref, original["sha256"], "arm", request)
                claim = save(folder+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                             "boundary": request["boundary"], "dispatch_id": dispatch["dispatch_id"],
                             "intent_digest": req["intent"]["sha256"]})
                claim_req = save(folder+"claim-request.json", {"boundary": request["boundary"], "claim": claim})
                proc = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/knowledge_runtime.py"),
                    "--root", str(root), "--state", state_ref, "--phase", "activation-publish",
                    "--publish-operation", "claim", "--expected-state-sha256", armed["state_sha256"],
                    "--core-request", claim_req["ref"]], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(proc.returncode, 0, proc.stdout+proc.stderr)
                claimed = json.loads(proc.stdout)
                self.assertEqual(claimed["outcome"], "claimed")
                self.assertFalse(claimed["transition_authorized"])
                if recovery:
                    active=request["boundary"]
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    owner="a"*64
                    save(".agents/orchestration/runtime/.knowledge-core-session-binding.json",
                         {"contract":"knowledge-core-session-binding/v1","workflow_id":workflow,
                          "state_ref":state_ref,"workspace":str(root.resolve()),"session_sha256":owner})
                    self.assertEqual(current_binding(root,workflow)["session_sha256"],owner)
                    # W01b.2: actual CLI publisher fixture, observed claimed native
                    # uncertainty; a recovery classification never grants release.
                    unknown_status=recovery_status(root,persisted)
                    self.assertEqual(unknown_status["status"],"unknown")
                    self.assertEqual(unknown_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(unknown_status["stop_recovery_assessment"]["release_authorized"])
                    self.assertFalse(unknown_status["stop_recovery_assessment"]["successor_authorized"])
                    if veto:
                        with self.assertRaisesRegex(CheckError,"exact native pre-start veto"):
                            no_start(root,persisted,{})
                        save(lifecycle_ref(workflow,active,"vetoed"),
                             {"contract":"knowledge-core-native-veto/v1","workflow_id":workflow,
                              "boundary":active,"claim":claim,"dispatch_id":dispatch["dispatch_id"],
                              "role":"implementer","state":"IMPLEMENTATION","owner":owner,
                              "tool_call_id":"call","index":0,"reason":"verified pre-start veto"})
                        veto_status=recovery_status(root,persisted)
                        self.assertEqual(veto_status["stop_recovery_assessment"]["route"],
                                         "reconcile_exact_native_veto")
                        self.assertFalse(veto_status["stop_recovery_assessment"]["transition_authorized"])
                        diag=save(folder+"veto-diagnostic.json",no_start(root,persisted,{})["diagnostic"])
                        resolution=save(folder+"veto-resolution.json",no_start(root,persisted,{"diagnostic":diag})["resolution"])
                        before=save(state_ref,persisted)
                        result=publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":diag,"resolution":resolution})
                        self.assertFalse(result["ordinary_success"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        # Only the real PRE baseline result is recorded; the vetoed
                        # implementer dispatch itself must leave no result.
                        self.assertEqual([e["dispatch_id"] for e in
                            persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                        retry=copy.deepcopy(dispatch);retry["dispatch_id"]="impl-retry"
                        retry_ref=save(folder+"retry-dispatch.json",retry)
                        self.assertEqual(prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source]})["boundary"]["attempt"],2)
                        cancel_terminal(resolution)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],2)
                        continue
                    with self.assertRaisesRegex(CheckError,"native terminal lifecycle"):
                        for_resolution(root,workflow,active,boundary,claim)
                    admission=save(lifecycle_ref(workflow,active,"admitted"),
                        {"contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                         "boundary":active,"claim":claim,"dispatch_id":dispatch["dispatch_id"],
                         "role":"implementer","state":"IMPLEMENTATION","owner":owner,"tool_call_id":"call","index":0})
                    admitted_status=recovery_status(root,persisted)
                    self.assertEqual(admitted_status["status"],"admitted")
                    self.assertEqual(admitted_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(admitted_status["stop_recovery_assessment"]["release_authorized"])
                    start=save(lifecycle_ref(workflow,active,"started"),
                        {"contract":"knowledge-core-native-start/v1","admission":admission,
                         "child_id":"actual-child","session_sha256":"b"*64})
                    started_status=recovery_status(root,persisted)
                    self.assertEqual(started_status["status"],"started")
                    self.assertEqual(started_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(started_status["stop_recovery_assessment"]["retry_safe"])
                    with self.assertRaisesRegex(CheckError,"observed native terminal"):
                        interrupted(root,persisted,{})
                    terminal=save(lifecycle_ref(workflow,active,"terminal"),
                        {"contract":"knowledge-core-native-terminal/v1","admission":admission,"started":start,
                         "child_id":"actual-child","session_sha256":"b"*64,"status":"aborted"})
                    parent=save(folder+"core-parent-live.json",{"contract":"knowledge-core-parent/v1",
                         "workflow_id":workflow,"owner":owner,"state":"IMPLEMENTATION","role":"implementer",
                         "entry":"fixture","claim":claim,"boundary":active,"id":"actual-child",
                         "session_sha256":"b"*64,"call_id":"call"})
                    with self.assertRaisesRegex(CheckError,"lifecycle still live"):
                        interrupted(root,persisted,{})
                    writer_ref=folder+"core-delegated-writer-live.json"
                    writer_value={"contract":"knowledge-core-delegated-writer/v1","workflow_id":workflow,
                                  "parent_id":"actual-child","child_id":"actual-child.worker",
                                  "parent_tool_call_id":"nested-call","claim":claim,"allowed_paths":[source]}
                    writer=save(writer_ref,writer_value)
                    with self.assertRaises((CheckError,OSError)):
                        retained_writer(root,persisted,{})
                    save(folder+"core-writer-terminal-"+writer["sha256"]+".json",
                         {"contract":"knowledge-core-writer-terminal/v1","workflow_id":workflow,
                          "marker":writer,"reservation":writer_value,"status":"aborted"})
                    writer_diag=save(folder+"writer-recovery.json",retained_writer(root,persisted,{})["diagnostic"])
                    before=save(state_ref,persisted)
                    writer_recovered=publish_update(root,state_ref,before["sha256"],"recover-writer",{"diagnostic":writer_diag})
                    self.assertEqual(writer_recovered["outcome"],"writer_marker_recovered")
                    self.assertFalse((root/writer_ref).exists())
                    recovery_diag=save(folder+"parent-recovery.json",retained_parent(root,persisted,{})["diagnostic"])
                    before=save(state_ref,persisted)
                    recovered=publish_update(root,state_ref,before["sha256"],"recover-parent",{"diagnostic":recovery_diag})
                    self.assertEqual(recovered["outcome"],"parent_marker_recovered")
                    self.assertFalse((root/parent["ref"]).exists())
                    ws.write(source,"unreconciled partial mutation\n")
                    retained_status=recovery_status(root,persisted)
                    self.assertEqual(retained_status["unreconciled_paths"],[source])
                    self.assertEqual(retained_status["stop_recovery_assessment"]["route"],
                                     "reconcile_terminal_return_or_interrupted_delta")
                    self.assertEqual(retained_status["stop_recovery_assessment"]["observed_delta_paths"],[source])
                    self.assertFalse(retained_status["stop_recovery_assessment"]["release_authorized"])
                    with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                        interrupted(root,persisted,{})
                    partial=save(folder+"partial-mutation.json",partial_mutation(root,persisted,{})["diagnostic"])
                    result=publish_update(root,state_ref,before["sha256"],"record-partial",{"diagnostic":partial})
                    self.assertEqual(result["outcome"],"partial_mutation_recorded")
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    before=save(state_ref,persisted)
                    self.assertEqual(persisted["execution"]["project_knowledge"]["partial_recovery"],partial)
                    partial_status=recovery_status(root,persisted)
                    self.assertEqual(partial_status["stop_recovery_assessment"]["route"],
                                     "reconcile_recorded_partial_mutation")
                    self.assertFalse(partial_status["stop_recovery_assessment"]["successor_authorized"])
                    (root/source).unlink()
                    diag=save(folder+"interrupted.json",interrupted(root,persisted,{})["diagnostic"])
                    resolution=save(folder+"interrupted-resolution.json",interrupted(root,persisted,{"diagnostic":diag})["resolution"])
                    result=publish_update(root,state_ref,before["sha256"],"interrupted",{"diagnostic":diag,"resolution":resolution})
                    self.assertFalse(result["ordinary_success"])
                    self.assertFalse(result["transition_authorized"])
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"],"IMPLEMENTATION")
                    # Only the real PRE baseline result is recorded; the interrupted
                    # implementer dispatch itself must leave no result.
                    self.assertEqual([e["dispatch_id"] for e in
                        persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                    self.assertNotIn("partial_recovery",persisted["execution"]["project_knowledge"])
                    self.assertEqual(json.loads((root/resolution["ref"]).read_text(encoding="utf-8"))["partial_recovery"],partial)
                    retry=copy.deepcopy(dispatch);retry["dispatch_id"]="impl-retry"
                    retry_ref=save(folder+"retry-dispatch.json",retry)
                    self.assertEqual(prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source]})["boundary"]["attempt"],2)
                    cancel_terminal(resolution)
                    self.assertEqual(historical(root,persisted)["resolution_count"],2)
                    terminal_state=save(state_ref,persisted)
                    binding_diag=save(folder+"terminal-binding-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
                    released=publish_update(root,state_ref,terminal_state["sha256"],"recover-binding",{"diagnostic":binding_diag})
                    self.assertEqual(released["outcome"],"binding_recovered")
                    self.assertIsNone(current_binding(root,workflow))
                    residue=folder+".venv/recovery-cache.txt"
                    ws.write(residue,"disposable recovery residue")
                    protected={p["ref"]:(root/p["ref"]).read_bytes() for p in (partial,diag,resolution,binding_diag,terminal,recovery_diag)}
                    from runtime_state_publication import publication_guard
                    with publication_guard(root/state_ref):
                        concurrent=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/prune_runtime_artifacts.py"),
                            "--root",str(root),"--workflow-id",workflow,"--apply","--json"],
                            capture_output=True,text=True,encoding="utf-8")
                        self.assertEqual(concurrent.returncode,2,concurrent.stderr+concurrent.stdout)
                        self.assertTrue((root/residue).exists())
                    prune=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/prune_runtime_artifacts.py"),
                        "--root",str(root),"--workflow-id",workflow,"--apply","--json"],
                        capture_output=True,text=True,encoding="utf-8")
                    self.assertEqual(prune.returncode,0,prune.stderr+prune.stdout)
                    self.assertFalse((root/residue).exists())
                    for ref,raw in protected.items():
                        self.assertEqual((root/ref).read_bytes(),raw)
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root,persisted)["resolution_count"],2)
                    (root/terminal["ref"]).write_bytes(b"{}")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                    continue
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
                acceptance = save(folder+"acceptance.json", report)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                if name == "wf_feature_development":
                    # W03a: invalid candidates and pre-CAS failures must not
                    # expose an ordinary index or close the armed boundary.
                    from knowledge_core import pointer
                    before_bytes = (root/state_ref).read_bytes()
                    expected = sha256(before_bytes)
                    request = {"boundary": request["boundary"], "return": ret, "ordinary_evidence": ordinary}
                    malformed = save(folder+"malformed-return.json", {})
                    with self.assertRaises(CheckError):
                        publish_update(root,state_ref,expected,"finalize-return",{**request,"return":malformed})
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # RT-09: each content-addressed evidence store can fail
                    # before or after its immutable write. State is the only
                    # logical commit point; orphan evidence is never accepted.
                    import knowledge_provenance as closure_provenance
                    original_store=closure_provenance.store
                    for kind in ("finalization-acceptance","finalization-receipt",
                                 "finalization-journal","finalization-journaled-resolution"):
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
                    from knowledge_finalization import read_prepared, prepared_status
                    journal_ref, prepared = read_prepared(root,workflow,request["boundary"])
                    self.assertEqual(prepared["source_state_sha256"],expected)
                    self.assertEqual(prepared["request"],request)
                    self.assertEqual(prepared_status(root,persisted,request["boundary"])["status"],"prepared")
                    # W01b.5: immutable stop fencing must not overwrite the
                    # prepared journal's exact runtime-state preimage.
                    from knowledge_recovery import stop_fence_status
                    from check_knowledge_targets import canonical_digest as stop_history_digest
                    prepared_confirmation=save(folder+"prepared-stop-confirmation.json",{
                        "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                        "workflow_id":workflow,"decision":"cancel",
                        "from_state":"IMPLEMENTATION","state_sha256":expected,
                        "history_digest":stop_history_digest(persisted["history"]),
                        "intent":persisted["execution"]["project_knowledge"]["intent"],
                        "boundary":request["boundary"],
                        "claim":persisted["execution"]["project_knowledge"].get("dispatch_claim"),
                        "native_owner":boundary.get("native_owner"),
                        "owner_epoch":boundary.get("owner_epoch"),
                        "user_message":"User cancel; preserve prepared original return and journal"
                    })
                    prepared_stop_request={"boundary":request["boundary"],
                                           "confirmation":prepared_confirmation}
                    # This legacy unbound fixture must not bootstrap stop
                    # authority from an unsigned synthetic owner identity.
                    with self.assertRaisesRegex(CheckError,
                            "Stop requires verified bound owner, epoch and approved intent"):
                        publish_update(root,state_ref,expected,"request-stop",
                                       prepared_stop_request)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertIsNone(stop_fence_status(root,workflow))
                    self.assertEqual(prepared_status(root,persisted,request["boundary"])["status"],"prepared")
                    journal_bytes = (root/journal_ref["ref"]).read_bytes()
                    alias = save(folder+"return-alias.json",payload)
                    with self.assertRaisesRegex(CheckError,"original input or state preimage"):
                        publish_update(root,state_ref,expected,"finalize-return",{**request,"return":alias})
                    with self.assertRaisesRegex(CheckError,"Prepared finalization holds ordinary publication"):
                        publish_transition(root,state_ref,expected,{"candidate":save(folder+"prepared-ordinary.json",persisted)},update=True)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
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
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    # RT-10: mutate only disposable fixture evidence after
                    # staging. The original persisted state must not commit.
                    def corrupt_journal_after_stage(parent,raw):
                        temp=stage_temp(parent,raw)
                        (root/journal_ref["ref"]).write_bytes(b"{}")
                        return temp
                    try:
                        with patch("knowledge_activation._temporary",side_effect=corrupt_journal_after_stage):
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,expected,"finalize-return",request)
                    finally:
                        (root/journal_ref["ref"]).write_bytes(journal_bytes)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # Inject owner drift precisely at the pre-CAS validator,
                    # not during the initial proposal/finalization checks.
                    import knowledge_core as closure_core
                    original_verify=closure_core.verify_finalization_before_cas
                    def owner_drift_at_cas(*args,**kwargs):
                        with patch("knowledge_lifecycle.current_binding",
                                   return_value={"session_sha256":"e"*64}):
                            return original_verify(*args,**kwargs)
                    with patch.object(closure_core,"verify_finalization_before_cas",side_effect=owner_drift_at_cas):
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    with patch("knowledge_activation._sync_dir",side_effect=OSError("post-CAS fixture fault")):
                        with self.assertRaises(OSError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    committed_bytes=(root/state_ref).read_bytes()
                    current=sha256(committed_bytes)
                    self.assertNotEqual(current,expected)
                    request_ref = save(folder+"finalize-request.json",request)
                    proc = subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                        "--root",str(root),"--state",state_ref,"--phase","activation-publish",
                        "--publish-operation","finalize-return","--expected-state-sha256",current,
                        "--core-request",request_ref["ref"]],capture_output=True,text=True,encoding="utf-8")
                    self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                    committed = json.loads(proc.stdout)
                    self.assertEqual(committed["outcome"],"already_committed")
                    self.assertEqual(committed["state_sha256"],current)
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    with patch("knowledge_activation.replace_locked",side_effect=AssertionError("replay must not publish")):
                        replay=publish_update(root,state_ref,current,"finalize-return",request)
                    self.assertEqual(replay["resolution"],committed["resolution"])
                    with self.assertRaisesRegex(CheckError,"original input"):
                        publish_update(root,state_ref,current,"finalize-return",{**request,"return":alias})
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    with patch("knowledge_lifecycle.current_binding",return_value={"session_sha256":"e"*64}):
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,current,"finalize-return",request)
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    self.assertFalse(committed["retry_safe"])
                    acceptance = committed["acceptance"]
                    request.update(receipt=committed["receipt"],resolution=committed["resolution"])
                    resolution = pointer(root,workflow,request["resolution"])
                    self.assertEqual(committed["journal"],journal_ref)
                    self.assertEqual(resolution["finalization_journal"],journal_ref)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    proposal = {"receipt":pointer(root,workflow,request["receipt"])}
                    after = json.loads((root/state_ref).read_bytes())
                    self.assertEqual(len([e for e in after["metadata"]["raw_context"]["agent_outputs"]
                                          if e.get("dispatch_id")==dispatch["dispatch_id"]]),1)
                    self.assertEqual(len(after["execution"]["project_knowledge"]["boundary_history"]),
                                     len(persisted["execution"]["project_knowledge"]["boundary_history"])+1)
                else:
                    persisted["metadata"]["raw_context"]["agent_outputs"].append({
                        "result_contract": "result-contract/v1", "dispatch_id": dispatch["dispatch_id"],
                        "agent": dispatch["agent"], "variant": dispatch["variant"],
                        "result_ref": ret["ref"], "acceptance_ref": acceptance["ref"]})
                    before=save(state_ref,persisted)
                    if name=="wf_bug_resolving":
                        from knowledge_core import pointer
                        original_index=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        request={"boundary":request["boundary"],"return":ret,
                                 "ordinary_evidence":ordinary,"acceptance":acceptance}
                        raw_before=(root/state_ref).read_bytes()
                        hold_request={"boundary":request["boundary"],"reason":"Original checker input unavailable"}
                        # W01b.5: stop before legacy indexed reconciliation,
                        # retaining original evidence/index/owner until exact finalization.
                        from check_knowledge_targets import canonical_digest as stop_history_digest
                        old_indexed_bytes=(root/state_ref).read_bytes()
                        stop_confirm=save(folder+"indexed-stop-confirmation.json",{
                            "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                            "workflow_id":workflow,"decision":"cancel",
                            "from_state":"IMPLEMENTATION","state_sha256":sha256(old_indexed_bytes),
                            "history_digest":stop_history_digest(persisted["history"]),
                            "intent":persisted["execution"]["project_knowledge"]["intent"],
                            "boundary":request["boundary"],
                            "claim":persisted["execution"]["project_knowledge"].get("dispatch_claim"),
                            "native_owner":boundary.get("native_owner"),
                            "owner_epoch":boundary.get("owner_epoch"),
                            "user_message":"Explicit cancel; keep indexed unresolved return evidence"
                        })
                        # Preserve unbound legacy lane: no retroactive stop
                        # authority, no state/index/provenance rewrite.
                        with self.assertRaisesRegex(CheckError,
                                "Stop requires verified bound owner, epoch and approved intent"):
                            publish_update(root,state_ref,sha256(old_indexed_bytes),
                                "request-stop",{"boundary":request["boundary"],"confirmation":stop_confirm})
                        self.assertEqual((root/state_ref).read_bytes(),old_indexed_bytes)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],
                                         original_index)
                        # Exercise actual missing evidence, retaining the index.
                        original_ordinary=(root/ordinary["ref"]).read_bytes()
                        (root/ordinary["ref"]).unlink()
                        try:
                            with patch("knowledge_activation.replace_locked",side_effect=AssertionError("hold cannot replace state")):
                                hold=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                                repeat=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                            self.assertEqual(hold,repeat)
                            self.assertFalse(hold["retry_safe"])
                            self.assertFalse(hold["release_authorized"])
                            audit=pointer(root,workflow,hold["audit"])
                            self.assertFalse(audit["original_hashes_verified"])
                            self.assertEqual(audit["decision"],"retain_boundary_and_owner")
                            self.assertEqual(audit["index_rows"],[original_index[-1]])
                            self.assertIn(source,audit["retained_delta_paths"])
                            self.assertIsNone(audit["snapshot_error"])
                            self.assertEqual(audit["observed_snapshot"]["entries"][source]["sha256"],
                                             sha256((root/source).read_bytes()))
                            self.assertEqual(recovery_status(root,persisted)["indexed_hold"]["audit"],hold["audit"])
                            with self.assertRaisesRegex(CheckError,"retain original audit"):
                                publish_update(root,state_ref,before["sha256"],"record-indexed-hold",
                                    {**hold_request,"reason":"replace audit"})
                            changed=copy.deepcopy(persisted)
                            changed["metadata"]["raw_context"]["agent_outputs"].pop()
                            with self.assertRaisesRegex(CheckError,"must be retained"):
                                publish_transition(root,state_ref,before["sha256"],
                                    {"candidate":save(folder+"remove-index.json",changed)},update=True)
                            self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        finally:
                            (root/ordinary["ref"]).write_bytes(original_ordinary)
                        without_acceptance={k:v for k,v in request.items() if k!="acceptance"}
                        with self.assertRaisesRegex(CheckError,"original-evidence reconciliation"):
                            publish_update(root,state_ref,before["sha256"],"finalize-return",without_acceptance)
                        alias=save(folder+"acceptance-alias.json",report)
                        with self.assertRaisesRegex(CheckError,"exact supplied evidence"):
                            publish_update(root,state_ref,before["sha256"],"finalize-return",{**request,"acceptance":alias})
                        self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        with patch("knowledge_activation.replace_locked",side_effect=OSError("indexed pre-CAS fault")):
                            with self.assertRaises(OSError):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",request)
                        self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        committed=publish_update(root,state_ref,before["sha256"],"finalize-return",request)
                        after=(root/state_ref).read_bytes()
                        self.assertEqual(json.loads(after)["metadata"]["raw_context"]["agent_outputs"],original_index)
                        self.assertEqual(committed["acceptance"],acceptance)
                        self.assertEqual(pointer(root,workflow,committed["journal"])["indexed_hold"],hold["audit"])
                        replay=publish_update(root,state_ref,sha256(after),"finalize-return",request)
                        self.assertEqual(replay["outcome"],"already_committed")
                        self.assertEqual((root/state_ref).read_bytes(),after)
                        request.update(receipt=committed["receipt"],resolution=committed["resolution"])
                        resolution=pointer(root,workflow,request["resolution"])
                        proposal={"receipt":pointer(root,workflow,request["receipt"])}
                    else:
                        request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                        proposal = resolve(root, persisted, request)
                        request["receipt"] = save(folder+"receipt.json", proposal["receipt"])
                        resolution = {**proposal["resolution"], "receipt": request["receipt"]}
                        request["resolution"] = save(folder+"resolution.json", resolution)
                        committed = publish_update(root, state_ref, before["sha256"], "commit", request)
                self.assertTrue(committed["ordinary_success"])
                self.assertFalse(committed["transition_authorized"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                self.assertNotIn("dispatch_claim", persisted["execution"]["project_knowledge"])
                self.assertEqual(persisted["current_state"], "IMPLEMENTATION")

                # v6 requires a complete ordinary chain to a real terminal, so
                # the accepted disabled-policy commit advances to TESTING and an
                # explicit never-dispatched recovery cancels the workflow.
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
                cancel_diag = save(folder+"cancel-no-start.json", {
                    "contract": "knowledge-core-no-start/v1", "workflow_id": workflow,
                    "boundary": test_request["boundary"], "dispatch_id": test_did,
                    "outcome": "not_started", "source": "cooperating-dispatch-owner",
                    "reason": "fixture cancelled after verified disabled commit"})
                cancel_resolution = save(folder+"cancel-resolution.json",
                    no_start(root, persisted, {"diagnostic": cancel_diag})["resolution"])
                before = save(state_ref, persisted)
                publish_update(root, state_ref, before["sha256"], "no-start",
                    {"diagnostic": cancel_diag, "resolution": cancel_resolution})
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                cancel_terminal(cancel_resolution)
                # PRE baseline, the accepted disabled commit, and the explicit
                # cancellation recovery are the only recorded resolutions.
                self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                if name=="wf_bug_resolving":
                    audit_file=root/hold["audit"]["ref"]
                    original_audit=audit_file.read_bytes()
                    try:
                        audit_file.write_bytes(b"{}")
                        with self.assertRaisesRegex(CheckError,"SHA-256 mismatch"):
                            historical(root,persisted)
                    finally:
                        audit_file.write_bytes(original_audit)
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
                    expected_error=("Committed resolution differs from prepared finalization journal"
                                    if name in ("wf_feature_development","wf_bug_resolving") else "ordinary acceptance differs")
                    with self.assertRaisesRegex(CheckError,expected_error):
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
                    self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                    (root / claim["ref"]).write_bytes(b"{}")
                    with self.assertRaises(CheckError):
                        historical(root, persisted)
                    ws.write(residue, "must survive refusal")
                    refused = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(refused.returncode, 2, refused.stderr)
                    self.assertTrue((root / residue).exists())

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
        schedule = {"writer_dispatch_id": "writer-1",
                    "before_writer_dispatch_ids": ["pre-1"]}
        intent = {"approval_ref": "fixture-approval",
                  "planned_paths": [source, verification],
                  "enabled": False, "staging_schedule": schedule}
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
                "enabled": False, "findings": [], "staging_schedule": schedule,
                "staging_amendment": None, "latest_result_sha256": None,
                "outcome": "ready", "transition_authorized": False,
                "pending": [{"code": "target_doc_pending"}]}),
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
            "enabled": False, "findings": [], "staging_schedule": schedule,
            "staging_amendment": None, "latest_result_sha256": None,
            "outcome": "pending", "transition_authorized": False,
            "dispatch_id": "pre-1", "changed_paths": []})
        resolution = {"contract": RESOLUTION, "workflow_id": workflow,
                      "dispatch_id": "pre-1", "boundary": boundary_ref,
                      "outcome": "accepted", "diagnostic": diagnostic_ref,
                      "receipt": receipt_ref, "return": return_ref,
                      "acceptance": acceptance_ref}
        k = {"intent": intent_ref, "enabled": False, "staging_schedule": schedule,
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
        """VP-001 AC-001: absent boundary provenance rejects before schedule replay."""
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

    def test_w05a2b3_harness_normalized_lifecycle(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",harness_lifecycle=True,
                        closure_unindexed="default")

    def test_vp031_vp032_vp040_harness_full_correction_and_drain(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield", harness_lifecycle=True,
                        revision_debt_probe=True)

    def test_vp001_vp029_harness_real_post_retry_and_history(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_post_retry=True)

    def test_vp004_flex_post_retry_after_abandon_and_history(self):
        for mode in ("direct", "abandon", "reordered"):
            with self.subTest(mode=mode):
                self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                                flex_profile=True, flex_retry=mode)

    def test_vp002_vp004_harness_real_exhausted_admission_and_blocked(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_post_retry="exhausted")

    def test_vp033_harness_indexed_uncorrectable_retains_index_and_blocks(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_indexed_uncorrectable=True)

    def test_vp033_harness_receipt_violation_is_uncorrectable(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_indexed_uncorrectable="receipt")

    def test_vp034_harness_correction_exhaustion_real_recovery(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_correction_exhausted=True)


    def test_candidate_review_findings_and_production_remediation(self):
        self.run_stages(lifecycle=True, active_v6=True, remediation="production")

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

    def test_external_owner_retirement_partial_mutation_and_crash_cleanup(self):
        self.run_stages(lifecycle=True,preparation=True,owner_recovery="started",active_v6=True)

    def test_external_unknown_execution_and_idle_owner_transfer(self):
        self.run_stages(lifecycle=True,preparation=True,owner_recovery="unknown",active_v6=True)

    def test_vp007_harness_plan_check_requires_pinned_schedule_before_pre(self):
        self.check_pending_plan_reservation(harness=True)

    def test_w02_default_plan_check_requires_pinned_schedule_before_pre(self):
        self.check_pending_plan_reservation(harness=False)

    def test_w04d_logical_schedule_plan_check_is_non_authorizing(self):
        self.check_pending_plan_reservation(harness=False, logical=True)

    def test_w04_unsupported_shared_staged_plan_rejected_before_approval(self):
        for mode in ("shared","post_shared_doc"):
            with self.subTest(mode=mode):
                self.check_pending_plan_reservation(harness=False, logical=True, unsupported=mode)

    def test_w04_unsupported_profiled_units_rejected_before_approval(self):
        self.check_pending_plan_reservation(harness=True, logical=True, unsupported="profile")

    def check_pending_plan_reservation(self,*,harness,logical=False,unsupported=None):
        import knowledge_worktree as worktree
        from test_check_knowledge_targets import INDEX, DOCS, REFUND, fence
        ws = Workspace(self, index=False)
        main = ws.root
        with (main / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        root = ws.outside / "linked"
        subprocess.run(["git", "worktree", "add", "--detach", str(root)], cwd=main,
                       check=True, capture_output=True)
        ws.root = root
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        def save(ref, value):
            raw = canonical_bytes(value)
            ws.write(ref, raw.decode("utf-8"))
            return {"ref": ref, "sha256": sha256(raw)}
        plan = ".agents/plans/b07/implementation.md"
        verification_plan = ".agents/plans/b07/verification.md"
        source = "src/refund/new.py"
        verification = "tests/test_refund.py"
        doc = DOCS[REFUND]
        planned = [source, verification, INDEX, doc]
        ws.write(verification_plan, "# Verification plan\n\nVP-001 fixture acceptance.\n")
        ws.write(plan, "# fixture change\nREQ-001 VP-001 TASK-001\n" + fence(
            "knowledge_bootstrap: true\nknowledge_targets:\n"
            f"  - capability: {REFUND}\n    doc: {doc}\n"
            "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
            "knowledge_registry_changes:\n"
            f"  - capability: {REFUND}\n    doc: {doc}\n"
            f"    operation: register\n    sources: [src/refund/**, {verification}]\n    tasks: [TASK-001]\n"))
        if logical:
            ws.write(plan,(root/plan).read_text(encoding="utf-8")+"\n"+fence(
                "execution_units:\n"
                "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                f"    paths: [{source}, {INDEX}, {doc}]\n"))
        if unsupported in ("shared","post_shared_doc"):
            original=(root/plan).read_text(encoding="utf-8")
            # Overlap a knowledge target: the designated writer must remain
            # its exclusive owner even when production handover is supported.
            raw=original.rsplit("\x60\x60\x60yaml",1)
            self.assertEqual(len(raw),2)
            ws.write(plan,raw[0]+fence(
                "execution_units:\n"
                "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                + (f"    paths: [{source}, {INDEX}, {doc}]\n" if unsupported=="post_shared_doc"
                   else f"    paths: [{source}, {doc}]\n")
                + "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                  "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n"
                + (f"    paths: [{source}, {doc}]\n" if unsupported=="post_shared_doc"
                   else f"    paths: [{source}, {INDEX}, {doc}]\n")
                + f"    handover_paths: [{source}, {doc}]\n"))
        subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
        ws.commit("fixture plan")
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
        identity = worktree.identity_pointer(root, workflow)
        worktree.enroll(root, workflow, identity)
        state = {"workflow_id": workflow, "workflow_name": "wf_feature_development",
                 "workflow_definition_version": 6, "current_state": "PLAN_REVIEW",
                 "artifacts": {"implementation_plan": plan,
                               "verification_plan": verification_plan},
                 "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                              "approved_scope": [source, INDEX, doc], "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": fragment(policy, profile="knowledge-core/harness-v1", worktree_identity=identity)
                               if harness else fragment(policy)}}
        before = save(state_ref, state)
        def check(staging):
            scope = save(folder+("scheduled" if staging else "unscheduled")+"-scope.json",
                make_scope_check(root, workflow, plan, policy["sha256"], planned,
                                 state["artifacts"], [plan], staging))
            req = save(folder+"plan-request.json", {"scope_check": scope})
            p = subprocess.run([sys.executable, str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                "--root", str(root), "--state", state_ref, "--phase", "activation-plan",
                "--core-request", req["ref"]], capture_output=True, text=True, encoding="utf-8", timeout=30)
            self.assertEqual(sha256((root/state_ref).read_bytes()), before["sha256"])
            return p.returncode, json.loads(p.stdout)
        if logical:
            from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
            from check_knowledge_targets import read_staging_schedule
            schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-001",
                      "allowed_before_writer_units":[],
                      "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                      "must_reconcile_by":UNIT_DEADLINE}
            if unsupported=="shared":
                schedule.update(writer_unit_id="TASK-002",allowed_before_writer_units=["TASK-001"])
            ref=save(folder+"logical-staging.json",schedule)["ref"]
            code,result=check(ref)
            if unsupported:
                self.assertNotEqual(code,0,result)
                self.assertEqual(result["outcome"],"failed")
                self.assertIn("unit_staging_not_enabled",[f["code"] for f in result["findings"]])
                self.assertFalse(result["transition_authorized"])
                self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(state))
                return
            self.assertEqual(code,0,result)
            self.assertEqual(result["outcome"],"passed")
            self.assertEqual(result["findings"],[])
            self.assertFalse(result["unit_staging_candidate"]["activation_authorized"])
            self.assertEqual(result["unit_staging_candidate"]["required_writer_paths"],sorted([INDEX,doc]))
            self.assertFalse(result["transition_authorized"])
            with self.assertRaises(CheckError):
                read_staging_schedule(root,ref)
            wrong=save(folder+"wrong-logical-staging.json",{**schedule,"writer_unit_id":"TASK-999"})["ref"]
            code,result=check(wrong)
            self.assertNotEqual(code,0,result)
            self.assertIn("unit_staging_invalid",[f["code"] for f in result["findings"]])
            self.assertNotIn("unit_staging_candidate",result)
            return
        code, result = check(None)
        self.assertNotEqual(code, 0, result)
        self.assertIn("staging_schedule_required", [f["code"] for f in result["findings"]])
        self.assertEqual(result["operation_outcome"]["consequence"],"required")
        self.assertEqual(result["operation_outcome"]["failure_boundary"],"validation")
        self.assertEqual(result["operation_outcome"]["publication_outcome"],"not_required")
        self.assertFalse(result["operation_outcome"]["retry_safe"])
        self.assertFalse(result["transition_authorized"])
        empty=save(folder+"empty-staging.json",{"writer_dispatch_id":"implementation-1-1",
            "before_writer_dispatch_ids":[]})["ref"]
        code,result=check(empty)
        self.assertNotEqual(code,0,result)
        self.assertIn("staging_schedule_required",[f["code"] for f in result["findings"]])
        staging = save(folder+"staging.json", {"writer_dispatch_id": "implementation-1-1",
            "before_writer_dispatch_ids": ["pre_implement_testing-1-1"]})["ref"]
        code, result = check(staging)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["outcome"], "passed")
        self.assertFalse(result["transition_authorized"])

    def test_w04d_logical_writer_failed_result_retries_and_completes(self):
        for mode in (True,"shared","post_shared","skip_frontier"):
            with self.subTest(logical_staging=mode):
                self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",logical_staging=mode)

    def test_w06_same_side_logical_handover_and_aggregate_replay(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",logical_staging="same_side")

    def test_w06_cancel_accepted_pending_logical_pre(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",
                        logical_staging=True,idle_cancel_stage="PRE_IMPLEMENT_TESTING")

    def test_w06_traced_direct_pre_revision_preserves_approval_graph(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,planning_trace=True)

    def test_w06_traced_unit_pre_reapproval_retains_both_projections(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,planning_trace=True)

    def test_w06_traced_explicit_verification_revision_lifecycle(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        planning_trace=True,verification_reapproval=True)

    def test_scheduled_early_retry_reservation_and_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",schedule_retry=True)

    def test_scheduled_writer_retry_and_earlier_dispatch_after_writer_refusals(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",schedule_retry="writer")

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

    def test_local_operator_claimed_recovery_refusals_partial_cleanup_and_audit(self):
        self.run_stages(lifecycle=True,preparation=True,owner_recovery="started",active_v6=True,local_operator=True)

    def local_claimed_family(self,*,root,ws,save,workflow,folder,state_ref,active,claim,did,agent,stage,source,dispatch,status):
        """PRE-O-008/009/012 (REQ-006, REQ-011, VP-006/007/010): local operator recovery of one claimed boundary."""
        from test_knowledge_operator_recovery import ScriptedConsole, operator_module, session_digest
        from knowledge_owner_recovery import effective_owner
        import io
        from contextlib import redirect_stdout
        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
        old="a"*64
        # The v6 driver pre-records a completed native chain; this family needs a claimed boundary that only started.
        (root/lifecycle_ref(workflow,active,"terminal")).unlink()
        admission=save(lifecycle_ref(workflow,active,"admitted"),{"contract":"knowledge-core-native-admission/v1",
            "workflow_id":workflow,"boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,
            "owner":old,"tool_call_id":"call","index":0})
        started=save(lifecycle_ref(workflow,active,"started"),{"contract":"knowledge-core-native-start/v1",
            "admission":admission,"child_id":"child","session_sha256":"b"*64})
        parent=save(folder+"core-parent-live.json",{"contract":"knowledge-core-parent/v1","workflow_id":workflow,
            "owner":old,"state":stage,"role":agent,"entry":"fixture","claim":claim,"boundary":active,"id":"child",
            "session_sha256":"b"*64,"call_id":"call"})
        worker=save(folder+"core-delegated-writer-live.json",{"contract":"knowledge-core-delegated-writer/v1",
            "workflow_id":workflow,"parent_id":"child","child_id":"child.worker","parent_tool_call_id":"nested",
            "claim":claim,"allowed_paths":[source]})
        operator_module(self)
        new_session=root.parent/"local-new-main.jsonl"  # outside the workspace so it is no baseline delta
        new_session.write_text("{}\n")
        new_owner=session_digest(new_session)
        def run(console,*extra,command="recover"):
            module=operator_module(self)
            out=io.StringIO()
            with redirect_stdout(out):
                code=module.main([command,"--root",str(root),"--workflow",workflow,*extra],console=console)
            return code,out.getvalue()+"\n"+console.text
        def recover(**kw):
            return run(ScriptedConsole(workflow,**kw),"--new-owner",new_owner)
        def unchanged(label,expected_exit=1,pattern=None):
            before=(root/state_ref).read_bytes()
            code,output=recover()
            self.assertEqual(code,expected_exit,label+": "+output[-500:])
            if pattern: self.assertRegex(output,pattern,label)
            self.assertEqual((root/state_ref).read_bytes(),before,label)
        # Refusal variants: injected, asserted, then removed again.
        outputs=persisted["metadata"]["raw_context"]["agent_outputs"]
        persisted["metadata"]["raw_context"]["agent_outputs"]=outputs+[{"dispatch_id":did}]
        original=(root/state_ref).read_bytes()
        save(state_ref,persisted)
        unchanged("indexed return",pattern="indexed_return_requires_ordinary_reconciliation")
        (root/state_ref).write_bytes(original)
        lock=root/(".agents/orchestration/runtime/"+workflow+"-bootstrap.lock")
        lock.write_text("{}")
        unchanged("retained bootstrap lock",pattern="(?i)bootstrap lock")
        lock.unlink()
        k=persisted["execution"]["project_knowledge"]
        # The planner-window refusal needs a genuine B4-profiled state; this unprofiled staged fixture cannot reach it
        # without stubbing production gates, so it is reported as a gap, not asserted here.
        for field,pattern in (("partial_recovery","(?i)partial recovery"),):
            mutated=json.loads(original); mutated["execution"]["project_knowledge"][field]=claim
            save(state_ref,mutated)
            unchanged(field,pattern=pattern)
            (root/state_ref).write_bytes(original)
        foreign=json.loads((root/parent["ref"]).read_text(encoding="utf-8")); foreign["claim"]={"ref":"x","sha256":"c"*64}
        save(parent["ref"],foreign)
        unchanged("foreign marker",pattern="(?i)marker")
        (root/parent["ref"]).write_bytes(json.dumps({"contract":"knowledge-core-parent/v1","workflow_id":workflow,
            "owner":old,"state":stage,"role":agent,"entry":"fixture","claim":claim,"boundary":active,"id":"child",
            "session_sha256":"b"*64,"call_id":"call"},separators=(",",":")).encode())
        save(parent["ref"],json.loads((root/parent["ref"]).read_text(encoding="utf-8")))
        veto=save(lifecycle_ref(workflow,active,"vetoed"),{"contract":"knowledge-core-native-veto/v1","workflow_id":workflow,
            "boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,"owner":old,
            "tool_call_id":"call","index":0,"reason":"fixture veto"})
        # A known no-start is a claimed boundary with a veto and no admission/start; hide those records for this refusal only.
        hidden={r["ref"]:(root/r["ref"]).read_bytes() for r in (admission,started)}
        for ref in hidden: (root/ref).unlink()
        unchanged("known no-start",pattern="core-no-start")
        for ref,raw in hidden.items(): (root/ref).write_bytes(raw)
        (root/veto["ref"]).unlink()
        # Partial workspace delta: captured before restoration, exit 3, no state change; commit refused until restored.
        source_path=root/source
        baseline_bytes=source_path.read_bytes() if source_path.exists() else None
        ws.write(source,"abandoned partial mutation\n")
        before=(root/state_ref).read_bytes()
        code,output=recover()
        self.assertEqual(code,3,output[-600:])
        self.assertEqual((root/state_ref).read_bytes(),before)
        declarations=sorted((root/folder).glob("core-operator-*retirement*"))
        self.assertTrue(declarations,"declaration with the observed delta must be retained")
        declaration=declarations[-1]
        self.assertIn(source,declaration.read_text(encoding="utf-8"))
        ref={"ref":str(declaration.relative_to(root)).replace("\\","/"),"sha256":sha256(declaration.read_bytes())}
        commit_args=("--declaration",ref["ref"])
        code,output=run(ScriptedConsole(workflow),*commit_args,command="commit")
        self.assertEqual(code,1,"commit before restoration must be refused: "+output[-500:])
        self.assertEqual((root/state_ref).read_bytes(),before)
        if baseline_bytes is None: source_path.unlink()
        else: source_path.write_bytes(baseline_bytes)
        crash=patch("knowledge_owner_recovery.cleanup",side_effect=OSError("fixture crash"))
        with crash:
            code,output=run(ScriptedConsole(workflow),*commit_args,command="commit")
        self.assertEqual(code,0,"post-CAS cleanup crash must report committed: "+output[-500:])
        crash_result=[json.loads(line) for line in output.splitlines() if line.startswith("{") and "publication_status" in line]
        self.assertEqual(len(crash_result),1,output[-500:])
        self.assertEqual(crash_result[0]["publication_status"],"committed")
        self.assertTrue(crash_result[0]["cleanup_pending"])
        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
        k=persisted["execution"]["project_knowledge"]
        self.assertEqual(len(k["owner_transfers"]),1,"post-CAS crash must leave the transfer committed")
        self.assertIn(source,declaration.read_text(encoding="utf-8"),"declaration still retains the delta")
        resolution=json.loads((root/k["boundary_history"][-1]["ref"]).read_text(encoding="utf-8"))
        self.assertEqual(resolution["outcome"],"interrupted")
        self.assertEqual(resolution["operator_cessation"],k["owner_transfers"][-1])
        self.assertNotIn("external_cessation",[n for n,v in resolution.items() if v])
        self.assertIsNone(resolution["return"]); self.assertIsNone(resolution["acceptance"])
        self.assertEqual(k["results"],[])
        self.assertTrue((root/parent["ref"]).exists(),"cleanup crashed before removing recorded controls")
        before=save(state_ref,persisted)
        cleanup=publish_update(root,state_ref,before["sha256"],"recover-owner-cleanup",{"retirement":k["owner_transfers"][-1]})
        self.assertEqual(cleanup["outcome"],"owner_recovery_cleanup")
        self.assertFalse((root/parent["ref"]).exists()); self.assertFalse((root/worker["ref"]).exists())
        again=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"recover-owner-cleanup",{"retirement":k["owner_transfers"][-1]})
        self.assertEqual(again["outcome"],"owner_recovery_cleanup")
        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"],"replayed cleanup is a state-byte no-op")
        self.assertEqual(current_binding(root,workflow)["session_sha256"],new_owner)
        # VP-005: the next real prepared boundary after the local recovery carries owner_epoch 1 and the new owner.
        from knowledge_core import prepare
        retry=copy.deepcopy(dispatch); retry["dispatch_id"]="local-owner-retry"
        next_boundary=prepare(root,persisted,{"dispatch":save(folder+"local-retry-dispatch.json",retry),
                                              "allowed_paths":[source]})["boundary"]
        self.assertEqual(next_boundary["owner_epoch"],1)
        self.assertEqual(next_boundary["native_owner"],new_owner)
        return {"persisted":persisted,"resolution":k["boundary_history"][-1],"declaration":declaration,
                "commit_path":root/k["owner_transfers"][-1]["ref"]}

    def local_historical_audit(self,*,root,workflow,persisted,declaration,commit_path,active,historical):
        """VP-010: the retained local lineage audits clean at a real terminal state, and each tamper is refused."""
        self.assertEqual(historical(root,persisted)["resolution_count"],1)
        # Run the exact historical owner pass against real retained signed/
        # cooperative lineage, not synthetic receipt hashes.
        import knowledge_owner_recovery as owners
        from knowledge_core import closed
        records=closed(root,workflow,persisted["execution"]["project_knowledge"],historical=True)
        with patch.object(owners,"transfers",wraps=owners.transfers) as replay:
            owners.verify_historical_owner_epochs(root,persisted,records)
            self.assertEqual(replay.call_count,1)
        boundary_path=root/active["ref"]
        for label,target in (("declaration",declaration),("commit record",commit_path),("boundary owner_epoch",boundary_path)):
            original_bytes=target.read_bytes()
            if label=="boundary owner_epoch":
                tampered=json.loads(original_bytes); tampered["owner_epoch"]=tampered.get("owner_epoch",0)+1
                target.write_bytes(json.dumps(tampered).encode())
            else:
                target.write_bytes(original_bytes+b" ")
            with self.assertRaises(CheckError,msg="tampered "+label):
                historical(root,persisted)
            target.write_bytes(original_bytes)
        self.assertEqual(historical(root,persisted)["resolution_count"],1)

    def test_review_and_remediation_settled_cancellation_across_deliveries(self):
        for name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            for stage in ("CODE_REVIEW", "REMEDIATION"):
                with self.subTest(workflow=name, stage=stage):
                    result = self.run_stages(lifecycle=True, active_v6=True, workflow_name=name,
                                             remediation="production" if stage == "REMEDIATION" else None,
                                             idle_cancel_stage=stage)
                    self.assertEqual(result, "idle_cancelled")

    def test_recovered_no_start_can_block_and_cancel_without_fabricated_return(self):
        self.run_stages(lifecycle=True, active_v6=True, recovery_cancel=True)

    def test_candidate_blocked_implementation_resume(self):
        self.run_stages(lifecycle=True, active_v6=True, resume=True)

    def test_w01b_armed_stop_fence_no_start_then_cancel(self):
        self.run_stages(lifecycle=True, active_v6=True, recovery_cancel=True, stop_fence=True)

    def test_w01b_claimed_started_stop_retains_fence(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_claimed=True)

    def test_w01b_claimed_completed_stop_reconciles_without_new_execution(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_claimed=True,
                        stop_native_terminal=True)

    def test_w01b_bound_indexed_prepared_stop_reconciles_original(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_indexed=True,
                        idle_cancel_stage="IMPLEMENTATION")

    def test_w01b_stop_retains_partial_mutation_and_knowledge_debt(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        stop_claimed=True, stop_native_terminal=True, stop_partial=True)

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

    def run_stages(self, *, lifecycle, preparation=False, remediation=None, workflow_name="wf_feature_development", advisor_only=False,
                   resume=False, revision=False, expand_scope=False,recovery_cancel=False,owner_recovery=False,active_v6=False,supplied_plan=False,capture=None,b1_profile=False,b2_profile=False,reject_review=False,reject_mutation=False,reject_artifact=False,sealed_recovery=False,b3_infrastructure=False,b3_delivery=False,b4_planning=False,static_reuse=False,reuse_origin=None,shared_workspace=None,incident_close=False,local_operator=False,schedule_retry=False,blocker_preflight=False,index_refusal=False,foreign_scope=False,
                   harness_lifecycle=False,harness_post_retry=False,harness_indexed_uncorrectable=False,
                   harness_correction_exhausted=False,full_matrix=False,open_capture=None,implementation_refusal_stop=False,idle_cancel_stage=None,idle_operational_stage=None,revision_debt_probe=False,closure_unindexed=False,stop_fence=False,stop_claimed=False,stop_native_terminal=False,stop_indexed=False,stop_partial=False,logical_staging=False,unit_revision=False,tester_facade=False,legacy_tester_seal=False,planning_trace=False,trace_units=False,remediation_units=False,verification_reapproval=False,capture_post_revision=False,capture_pre_revision=False,flex_profile=False,flex_retry=None):
        b2_profile=b2_profile or b3_delivery or b4_planning
        if flex_profile:
            self.assertTrue(lifecycle and active_v6 and not (harness_lifecycle or b1_profile or b2_profile
                            or b3_infrastructure or preparation or remediation))
            self.assertTrue(not capture or (flex_retry and capture == "greenfield"))
        if flex_retry:
            self.assertTrue(flex_profile and capture == "greenfield")
            harness_post_retry = True
        if verification_reapproval:
            self.assertTrue(revision and unit_revision and planning_trace and not remediation_units)
        # Real Git and checker; fixture child returns (not installed agents).
        if full_matrix:
            # One real v6 lifecycle whose every core stage takes a verified
            # failed attempt before its successful one (original six-stage
            # success/failure matrix, driven through the actual publishers).
            self.assertTrue(lifecycle and active_v6 and not (resume or revision or expand_scope
                            or harness_lifecycle or b1_profile or b2_profile or b3_infrastructure
                            or b4_planning or capture or remediation not in (None,"production")
                            or workflow_name!="wf_feature_development"))
            preparation=True
            remediation="production"
        # This is not an authorized workflow transition or installed agent test.
        name = workflow_name
        ws = shared_workspace or Workspace(self, index=False)
        root = ws.root
        static_command="python .agents/scripts/validate_runtime_state.py"
        reuse_case="VP-002"
        if static_reuse:
            self.assertTrue(b4_planning and supplied_plan and lifecycle and active_v6)
            if shared_workspace is None:
                ws.write("src/refund/new.py","fixture unchanged source\n")
                ws.write("tests/test_refund.py","fixture unchanged verification\n")
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        if harness_lifecycle:
            from workflow_definition import HARNESS_ENROLLMENT_ENABLED
            from harness_evidence_fixture import NativeEvidenceFixture, MODEL
            import knowledge_worktree as harness_worktree
            from capture_context_observation import capture as capture_observation, selected_gate
            self.assertFalse(HARNESS_ENROLLMENT_ENABLED)
            self.assertTrue(active_v6 and capture=="greenfield")
            linked = ws.outside / "harness-linked"
            subprocess.run(["git", "worktree", "add", "--detach", str(linked)],
                           cwd=root, check=True, capture_output=True)
            root = ws.root = linked
            ws.write(".codex/AGENTS.md", "Fixture gate\n")
        workflow = "b4-reuse-consumer" if reuse_origin else WORKFLOW_ID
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
            self.assertTrue(capture=="greenfield" and logical_staging and revision and unit_revision
                            and (not remediation or capture_post_revision) and not planning_trace)
            self.assertIn(int(capture_pre_revision),(1,2))
        if capture_post_revision:
            self.assertTrue(capture=="greenfield" and logical_staging and remediation=="production"
                            and expand_scope and not remediation_units and not planning_trace)
        staged_sources=([expanded_source] if logical_staging else [])+([later_source] if logical_staging=="same_side" else [])
        verification = "tests/test_refund.py"
        plan_text="# fixture change\nREQ-001 VP-001 TASK-001\n"
        knowledge_paths=[]
        staging=None
        semantic_outcome="not_enabled"
        intent_outcome="not_enabled"
        if capture:
            # Exercise actual v2 policy/registry changes on the unmodified v6
            # implementation, while keeping synthetic runner evidence explicit.
            self.assertTrue(active_v6)
            self.assertFalse(preparation or (revision and not capture_pre_revision) or resume)
            if remediation:
                self.assertTrue((capture=="no-capture" and remediation_units and expand_scope)
                                or capture_post_revision)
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
                staging=save(folder+"staging.json",{"writer_dispatch_id":"implementation-1-1",
                    "before_writer_dispatch_ids":["pre_implement_testing-1-1"]+(
                        ["pre_implement_testing-1-2"] if schedule_retry else [])})["ref"]
                if logical_staging:
                    from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
                    plan_text=plan_text.replace("tasks: [TASK-001]", "tasks: [TASK-002]")
                    plan_text+="\n"+fence("execution_units:\n"
                        "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                        "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                        f"    paths: [{source}]\n"
                        "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                        + ("    required: true\n    dependencies: [TASK-003]\n    change_ids: [CHG-002]\n"
                           if logical_staging=="same_side" else
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n")
                        + f"    paths: [{expanded_source}, {INDEX}, {doc}"
                        + (f", {source}]\n    handover_paths: [{source}]\n" if logical_staging=="shared" else "]\n")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-002]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{expanded_source}]\n    handover_paths: [{expanded_source}]\n"
                           if logical_staging=="post_shared" else "")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{source}]\n    handover_paths: [{source}]\n"
                           if logical_staging=="skip_frontier" else "")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{source}]\n    handover_paths: [{source}]\n"
                           "  - unit_id: TASK-004\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-002]\n    change_ids: [CHG-004]\n"
                           f"    paths: [{later_source}]\n"
                           "  - unit_id: TASK-005\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-004]\n    change_ids: [CHG-005]\n"
                           f"    paths: [{later_source}]\n    handover_paths: [{later_source}]\n"
                           if logical_staging=="same_side" else ""))
                    staging=save(folder+"logical-staging.json",{"contract":UNIT_SCHEDULE_CONTRACT,
                        "writer_unit_id":"TASK-002","allowed_before_writer_units":["TASK-001","TASK-003"] if logical_staging=="same_side" else ["TASK-001"],
                        "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                        "must_reconcile_by":UNIT_DEADLINE})["ref"]
                semantic_outcome="passed"
            else:
                self.assertEqual(capture,"no-capture")
                plan_text+="\n"+fence("knowledge_bootstrap: false\nknowledge_targets: []\n"
                     "no_knowledge_rationale:\n  - capability: unmapped\n    code: no_capability\n"
                     f"    capture_class: mechanical\n    paths: [{source}, {verification}]\n    note: Mechanical fixture.\n")
                semantic_outcome="enabled_no_capture_required"
            intent_outcome="passed"
        if unit_revision and not capture_pre_revision:
            self.assertTrue(revision and not capture)
            plan_text+="\n```yaml\nexecution_units:\n"
            plan_text+=("  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                        "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                        f"    paths: [{source}]\n"
                        + ("    task_ids: [TASK-001]\n" if planning_trace else "") + "```\n")
        if preparation:
            plan_text+="\n\x60\x60\x60yaml\npreparation_targets:\n  - surface_id: fixture-surface\n    path: "+source+"\n    kind: file\n    signature: fixture surface\n    task_ids: [TASK-001]\n    obligation_ids: [VP-001]\n\x60\x60\x60\n"
        if trace_units or remediation_units:
            self.assertTrue((planning_trace if trace_units else expand_scope and remediation=="production")
                            and not unit_revision and not logical_staging)
            plan_text+="\n```yaml\nexecution_units:\n  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n    paths: ["+source+"]\n```\n"
        if planning_trace:
            def trace_doc(value):
                return "\n\x60\x60\x60json\n"+json.dumps({"planning_trace_version":1,**value})+"\n\x60\x60\x60\n"
            plan_text+=trace_doc({"change_map":[{"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[source]}]})
        if not b4_planning or supplied_plan:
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
                    {"id":"TASK-001","state":"IMPLEMENTATION","role":"implementer","paths":[source],
                     "change_refs":["CHG-001"],"verification_refs":[],"pre_obligation_refs":[]},
                    {"id":"TASK-002","state":"PRE_IMPLEMENT_TESTING","role":"tester","paths":[verification],
                     "change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001"]},
                    {"id":"TASK-003","state":"TESTING","role":"tester","paths":[verification],
                     "change_refs":[],"verification_refs":["VP-001"],"pre_obligation_refs":[]}]}))
                ws.write(".agents/plans/b07/verification_plan.md",trace_doc({"verification_plan":{"cases":[
                    {"id":"VP-001","mandatory":True,"requirement_refs":["REQ-001","REQ-002"]}],
                    "verification_mapping":[{"pre_obligation_id":"PRE-O-001",
                        "requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]}}))
            if b4_planning:
                declarations={"evidence_requirements":[
                    {"phase":"PRE_IMPLEMENT_TESTING","evidence_requirement":{"artifact_slot":"pre_test_report","binding":"current_cycle","case_id":"VP-001"}},
                    {"phase":"TESTING","evidence_requirement":{"artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"}}]}
                if static_reuse:
                    declarations["evidence_requirements"].append({"phase":"TESTING","evidence_requirement":{
                        "artifact_slot":"test_report","binding":"current_cycle","case_id":reuse_case}})
                    declarations["static_reuse"]=[{"case_id":reuse_case,"freshness_policy":"reuse_if_valid",
                                                   "command":static_command,"expectation":"Runtime schema validator exits zero"}]
                ws.write(".agents/plans/b07/verification_plan.md","REQ-001 VP-001 VP-002 TASK-001\n```json\n"+json.dumps(declarations)+"\n```\n")
            ws.write(".agents/plans/b07/implementation-report.md", "fixture actual implementation report\n")
        shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
        (root / GATE).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / GATE, root / GATE)
        if (not b4_planning or supplied_plan) and shared_workspace is None:
            subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
            ws.commit("plan fixture")
        if not capture:
            ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
        flex_knowledge = None
        if flex_profile:
            # Genuine creation: the exact pristine F fragment is published
            # through the real bootstrap before the delivery state exists.
            from knowledge_bootstrap import canonical_bytes as bootstrap_bytes, fragment as bootstrap_fragment, publish as bootstrap_publish
            from workflow_definition import FLEX_CONTRACT_PROFILE
            model_text = (root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
            pristine = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",model_text).group(1))
            pristine.update(workflow_id=workflow, workflow_definition_version=6)
            pristine["execution"]["project_knowledge"]=bootstrap_fragment(None,profile=FLEX_CONTRACT_PROFILE)
            pristine["metadata"]["updated_at"]="2026-10-24T12:00:00+00:00"
            pristine_ref = f".agents/orchestration/runtime/{workflow}.json"
            pristine_raw = bootstrap_bytes(pristine)
            ws.write(pristine_ref, pristine_raw.decode("utf-8"))
            created = bootstrap_publish(root, pristine_ref, sha256(pristine_raw))
            self.assertEqual(created["outcome"], "ready")
            flex_knowledge = created["project_knowledge"]
            policy = flex_knowledge["policy"]
        artifacts = {"implementation_plan": plan}
        state = {"workflow_id": workflow, "workflow_name": name, "workflow_definition_version": 6,
                 "current_state": "PLAN_REVIEW", "artifacts": artifacts,
                 "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                              "approved_scope": [source]+staged_sources+knowledge_paths, "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": flex_knowledge if flex_profile else fragment(policy)}}
        if harness_lifecycle:
            identity = harness_worktree.identity_pointer(root, workflow)
            harness_worktree.enroll(root, workflow, identity)
            state["execution"]["project_knowledge"] = fragment(policy,
                profile="knowledge-core/harness-v1", worktree_identity=identity)
        if b1_profile or b2_profile:
            from workflow_definition import B1_CONTRACT_PROFILE,B2_CONTRACT_PROFILE
            state["execution"]["project_knowledge"]["contract_profile"]=B2_CONTRACT_PROFILE if b2_profile else B1_CONTRACT_PROFILE
        if b3_infrastructure or b3_delivery or b4_planning:
            from workflow_definition import B3_CONTRACT_PROFILE,B4_CONTRACT_PROFILE
            from knowledge_retry_policy import pin
            from knowledge_bootstrap import retry_policy_ref
            retry=pin(workflow,name,policy,workflow_overrides={"max_execution_attempts":1} if b3_infrastructure else None)
            state["execution"]["project_knowledge"]=fragment(policy,profile=B4_CONTRACT_PROFILE if b4_planning else B3_CONTRACT_PROFILE,
                retry_policy=retry,retry_ref=save(retry_policy_ref(workflow),retry))
        if lifecycle:
            model_text = (root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
            template = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",model_text).group(1))
            template.update(workflow_id=workflow,workflow_definition_version=6,current_state="PLAN_REVIEW",
                            active_agent=model(root,name)[0]["PLAN_REVIEW"][0],status="running")
            template["approval"].update(state["approval"],required=True)
            template["execution"].update(state["execution"])
            template["metadata"]["updated_at"]="2026-10-24T12:00:00+00:00"
            template["artifacts"].update(artifacts)
            for slot in ("spec","tasks","verification_plan"):
                template["artifacts"][slot]=f".agents/plans/b07/{slot}.md"
            template["artifacts"]["implementation_report"]=".agents/plans/b07/implementation-report.md"
            template["artifacts"]["pre_test_execution_plan"]=folder+"pre-plan.json"
            template["artifacts"]["test_execution_plan"]=folder+"test-plan.json"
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
            if b4_planning:
                pre_plan=json.loads((root/template["artifacts"]["pre_test_execution_plan"]).read_text(encoding="utf-8"))
                pre_plan["obligations"][0]["evidence_requirement"]={
                    "artifact_slot":"pre_test_report","binding":"current_cycle","case_id":"VP-001"}
                save(template["artifacts"]["pre_test_execution_plan"],pre_plan)
            state=template
            artifacts=state["artifacts"]
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        if active_v6:
            self.assertTrue(lifecycle)
            from knowledge_lifecycle import BINDING
            # Explicit fixture binding; never represent this as a real OMP session.
            owner="a"*64
            approved=copy.deepcopy(state["approval"])
            planning={"wf_feature_development":"PLANNING","wf_bug_resolving":"FIX_PLANNING","wf_quick_update":"QUICK_PLANNING"}[name]
            if supplied_plan:
                planning={"wf_feature_development":"CODEBASE_EXPLORATION","wf_bug_resolving":"COMPLEXITY_ASSESSMENT"}[name]
            state.update(current_state=planning,active_agent=model(root,name)[0][planning][0])
            state["approval"].update(required=False,status="not_required")
            save(state_ref,state)
            save(BINDING,{"contract":"knowledge-core-session-binding/v1","workflow_id":workflow,
                          "state_ref":state_ref,"workspace":str(root.resolve()),"session_sha256":owner})
            if local_operator:
                from test_knowledge_operator_recovery import operator_module
                operator_module(self)  # readiness: approved operator surface must exist
                # Fresh keyless local enrollment through the real API, before any transition (DEC-002).
                choice=save(folder+"local-trust-choice.json",{"answer":{"recovery_mode":"local_operator_cooperative"},
                            "accepted_assurance_limit":"cooperative limit"})
                enrolled=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),
                    "enroll-recovery-authority",{"mode":"local_operator_cooperative","trust_choice":choice})
                self.assertEqual(enrolled["outcome"],"recovery_authority_pinned")
                state=json.loads((root/state_ref).read_text(encoding="utf-8"))
            if owner_recovery=="sealed" or b3_infrastructure or (owner_recovery and not local_operator):
                from knowledge_owner_recovery import observe
                keys=json.loads(subprocess.run(["node","-e",
                    "const c=require('node:crypto');const k=c.generateKeyPairSync('ed25519');process.stdout.write(JSON.stringify({pub:k.publicKey.export({format:'der',type:'spki'}).toString('base64'),priv:k.privateKey.export({format:'der',type:'pkcs8'}).toString('base64')}));"],
                    capture_output=True,text=True,check=True).stdout)
                save(BINDING,{"contract":"knowledge-core-session-binding/v1","workflow_id":workflow,
                    "state_ref":state_ref,"workspace":str(root.resolve()),"session_sha256":owner,
                    "recovery_public_key_sha256":sha256(keys["pub"].encode("utf-8"))})
                signed_recovery=bool(owner_recovery) and owner_recovery!="sealed"
                if signed_recovery:
                    # Signed in-stage recovery: pin fresh before any transition or intent; refusals checked here.
                    with self.assertRaises(CheckError):
                        observe(root,state,{"new_owner":"e"*64})
                    with self.assertRaisesRegex(CheckError,"operator-provisioned"):
                        publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"enroll-recovery-authority",{"public_key":"invalid"})
                enrolled=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),
                    "enroll-recovery-authority",{"public_key":keys["pub"]})
                self.assertEqual(enrolled["outcome"],"recovery_authority_pinned")
                state=json.loads((root/state_ref).read_text(encoding="utf-8"))
                if signed_recovery:
                    with self.assertRaises(CheckError):
                        publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"enroll-recovery-authority",{"public_key":keys["pub"]})
            if supplied_plan and name=="wf_bug_resolving":
                updated=copy.deepcopy(state)
                updated["planning"].update(mode="full",complexity="complex",risk_level="high")
                before=save(state_ref,state)
                publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"bug-classification.json",updated)},update=True)
                state=json.loads((root/state_ref).read_text(encoding="utf-8"))
                self.assertEqual(state["planning"]["mode"],"full")
        def register_b4_plan(st, text, did, paths, *, supplied=False):
            from knowledge_plan_controls import native_ref,identity,current_registration
            from check_knowledge_targets import canonical_digest
            request={"dispatch_id":did,"planned_paths":paths,"control_paths":[plan],
                     "baseline":save(folder+did+"-baseline.json",capture_v2_baseline(root))}
            def publish(op,req):
                return publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),op,req)
            if supplied:
                request["review"]=save(folder+did+"-review.json",{"contract":"knowledge-plan-supplied-review/v1",
                    "workflow_id":workflow,"dispatch_id":did,"state":st["current_state"],
                    "history_digest":canonical_digest(st["history"]),"planned_paths":sorted(paths),
                    "baseline":request["baseline"],"controls":{plan:identity(root,plan)},
                    "no_write":True,"rationale":"fixture reviewed tracked supplied plan"})
                publish("register-supplied-plan",request)
            else:
                window=publish("declare-plan-controls",request)["window"]
                ws.write(plan,text)
                def event(phase,value):
                    return save(native_ref(workflow,window,phase),value)
                admission=event("admitted",{"contract":"knowledge-plan-control-admission/v1",
                    "workflow_id":workflow,"window":window,"dispatch_id":did,"owner":owner,
                    "state":st["current_state"],"role":"planner","tool_call_id":did,"index":0})
                started=event("started",{"contract":"knowledge-plan-control-start/v1",
                    "admission":admission,"child_id":did,"session_sha256":"b"*64})
                event("terminal",{"contract":"knowledge-plan-control-terminal/v1","admission":admission,
                    "started":started,"child_id":did,"session_sha256":"b"*64,"status":"completed"})
                publish("register-plan-controls",{"window":window})
            st=json.loads((root/state_ref).read_text(encoding="utf-8"))
            return st,current_registration(root,st)
        registration=None
        if b4_planning:
            state,registration=register_b4_plan(state,plan_text,"planner-initial",[source,verification]+knowledge_paths,supplied=supplied_plan)
        if preparation and active_v6:
            # Use a newly captured scope for the malformed plan so the refusal
            # exercises preparation semantics, not merely a stale plan hash.
            ws.write(plan,plan_text.replace("signature: fixture surface","signature: >-"))
            try:
                malformed_scope=save(folder+"malformed-preparation-scope.json",make_scope_check(
                    root,workflow,plan,policy["sha256"],[source,verification]+knowledge_paths,
                    artifacts,[plan],staging))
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
                        artifacts,[plan],staging,registration=registration)
        # Remediation may revise the exact tasks control only if it was
        # already pinned as a planning control at original approval.
        plan_controls=[plan]+([artifacts["tasks"]] if planning_trace and (remediation_units or verification_reapproval) else [])
        scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                     [source, verification]+staged_sources+knowledge_paths,
                     artifacts, plan_controls, staging,registration=registration))
        semantic = plan_check(root, state, {"scope_check": scope})
        self.assertEqual(semantic["outcome"], semantic_outcome)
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
                if not trace_units and not b2_profile:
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
                        root,workflow,plan,policy["sha256"],[source,verification],artifacts,[plan],staging))
                    wrong=plan_check(root,state,{"scope_check":wrong_scope})
                    self.assertEqual(wrong["outcome"],"failed")
                    self.assertTrue(any(f["code"]=="planning_trace_invalid" for f in wrong["findings"]),wrong)
                finally:
                    plan_path.write_bytes(original_plan)
                self.assertEqual(plan_check(root,state,{"scope_check":scope}),semantic)
        if b1_profile:
            self.assertEqual(semantic["contract"],"knowledge-plan-check/v3")
            self.assertEqual(semantic["preparation"]["declaration"]["kind"],"targets" if preparation else "absent")
        if b4_planning:
            self.assertEqual(semantic["contract"],"knowledge-plan-check/v4")
            self.assertEqual(semantic["verification_plan"]["original"]["ref"],artifacts["verification_plan"])
            self.assertFalse((root/semantic["verification_plan"]["snapshot"]["ref"]).exists())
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
        if b4_planning:
            verification_path=root/artifacts["verification_plan"]
            verification_bytes=verification_path.read_bytes()
            verification_path.write_bytes(verification_bytes+b"\npost-review edit\n")
            try:
                with self.assertRaisesRegex(CheckError,"Semantic plan receipt is stale"):
                    bind_checked(root,state,req)
            finally:
                verification_path.write_bytes(verification_bytes)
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
        if b4_planning:
            pinned=semantic["verification_plan"]
            self.assertEqual((root/pinned["snapshot"]["ref"]).read_bytes(),verification_bytes)
            verification_path.write_bytes(verification_bytes+b"\npost-approval edit\n")
            try:
                with self.assertRaisesRegex(CheckError,"verification plan differs|Approved verification bytes or mode changed"):
                    context(root,persisted)
            finally:
                verification_path.write_bytes(verification_bytes)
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
        def advance(event,target,completion=None,advisor_check=None,revision_decision=None,recovery_resolution=None,admission_refusal=None,cancel_confirmation=None,operational_blocker=None,*,probe_stale_aggregate=False):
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
            if (b2_profile or closure_unindexed=="default") and source_state in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","IMPLEMENTATION","TESTING","REMEDIATION","CODE_REVIEW") and recovery_resolution is None:
                refs=persisted["execution"]["project_knowledge"]["boundary_history"]
                if refs:
                    selected=json.loads((root/refs[-1]["ref"]).read_text(encoding="utf-8"))
                    if selected.get("result_candidate") or (closure_unindexed=="default" and selected.get("finalization_journal")):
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
            if advisor_check is not None:
                check=save(folder+"advisor-check.json",advisor_check)
                decision_value.update(advisor_check=check,advisor_concern_ids=advisor_check["outstanding"])
                decision_value["evidence"].append(check)
            decision=revision_decision or save(folder+f"decision-{len(persisted['history'])+1}.json",decision_value)
            request={"event":event,"target":target,"decision":decision}
            if completion is not None:
                request["completion"]=completion
            before=save(state_ref,persisted)
            if b1_profile and event=="approved" and source_state=="PLAN_REVIEW":
                fields={key:decision_value[key] for key in ("rationale","evidence","approval_ref")}
                build_ref=save(folder+"build-approval-request.json",
                    {"fields":{"event":event,"target":target},"decision_fields":fields})
                built=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                    "--root",str(root),"--state",state_ref,"--phase","core-request-build",
                    "--preflight-operation","transition-publish","--core-request",build_ref["ref"],
                    "--expected-state-sha256",before["sha256"]],
                    cwd=root,capture_output=True,text=True,encoding="utf-8")
                self.assertEqual(built.returncode,0,built.stdout+built.stderr)
                draft=json.loads(built.stdout)
                self.assertEqual(draft["decision_draft"],decision_value)
                self.assertFalse(draft["request_complete"])
                self.assertFalse(draft["transition_authorized"])
                self.assertNotIn("decision",draft["request"])
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                req_ref=save(folder+"preflight-approval-request.json",request)
                run=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                    "--root",str(root),"--state",state_ref,"--phase","core-request-preflight",
                    "--preflight-operation","transition-publish","--core-request",req_ref["ref"],
                    "--expected-state-sha256",before["sha256"]],
                    cwd=root,capture_output=True,text=True,encoding="utf-8")
                self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                preview=json.loads(run.stdout)
                self.assertEqual(preview["proposed_state"],target)
                self.assertTrue(preview["preflight_only"])
                self.assertFalse(preview["transition_authorized"])
                self.assertFalse(preview["state_mutated"])
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                stale=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                    "--root",str(root),"--state",state_ref,"--phase","transition-publish",
                    "--core-request",req_ref["ref"],"--expected-state-sha256","0"*64],
                    cwd=root,capture_output=True,text=True,encoding="utf-8")
                self.assertNotEqual(stale.returncode,0,stale.stdout+stale.stderr)
                refused=json.loads(stale.stdout)
                self.assertEqual(refused["findings"][0]["code"],"state_precondition_mismatch")
                self.assertTrue(refused["findings"][0]["retryable"])
                self.assertEqual(refused["findings"][0]["expected_state_sha256"],"0"*64)
                self.assertEqual(refused["findings"][0]["observed_state_sha256"],before["sha256"])
                self.assertEqual(refused["operation_outcome"]["conflict_kind"],"state_cas")
                self.assertFalse(refused["transition_authorized"])
                self.assertFalse(refused["state_mutated"])
                self.assertEqual(refused["operation_outcome"]["failure_boundary"],"precondition")
                self.assertEqual(refused["operation_outcome"]["publication_outcome"],"not_committed")
                self.assertEqual(refused["operation_outcome"]["execution_outcome"],"unknown")
                self.assertFalse(refused["operation_outcome"]["retry_safe"])
                self.assertEqual(refused["operation_outcome"]["action"],"hold_and_reconcile")
                self.assertEqual(refused["publication_retry_stop"],"original_preimage_unavailable")
                self.assertFalse(refused["operation_outcome"]["retry_budget_verified"])
                info=refused["diagnostics"][0]
                self.assertEqual(info["code"],"state_precondition_mismatch")
                self.assertEqual(info["action"],"hold_and_reconcile")
                self.assertEqual(info["retry_type"],"hold_and_reconcile")
                self.assertFalse(info["retry_safe"])
                self.assertFalse(info["transition_authorized"])
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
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
            if b1_profile and event=="approved" and source_state=="PLAN_REVIEW":
                import knowledge_transition as publisher
                actual_replace=publisher.replace_locked
                calls=[]
                def race_once(staged,target,expected):
                    calls.append(expected)
                    if len(calls)==1:
                        # Simulate a semantically identical concurrent serialization.
                        target.write_bytes(target.read_bytes()+b"\n")
                    return actual_replace(staged,target,expected)
                from runtime_state_publication import StateConflictError
                with patch.object(publisher,"replace_locked",side_effect=race_once):
                    with self.assertRaises(StateConflictError) as stopped:
                        publish_transition(root,state_ref,before["sha256"],request)
                self.assertEqual(len(calls),1)
                self.assertEqual(stopped.exception.publication_retry_count,0)
                self.assertEqual(stopped.exception.publication_retry_stop,"durable_retry_budget_unverified")
                self.assertEqual(json.loads((root/state_ref).read_text(encoding="utf-8")),persisted)
                # Explicit fixture reconciliation: prove exact original state,
                # then exercise the independent normal publisher. No auto-retry.
                reconciled=(root/state_ref).read_bytes()
                self.assertEqual(json.loads(reconciled),persisted)
                result=publish_transition(root,state_ref,sha256(reconciled),request)
                published=json.loads((root/state_ref).read_text(encoding="utf-8"))
                self.assertEqual(len(published["history"]),len(persisted["history"])+1)
                self.assertEqual(published["history"][-1]["ordinary_decision"],request["decision"])
            elif (full_matrix or logical_staging=="same_side") and source_state=="IMPLEMENTATION" and event=="implementation_ready":
                if probe_stale_aggregate:
                    self.assertEqual(logical_staging,"same_side")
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
            else:
                result=publish_transition(root,state_ref,before["sha256"],request)
            self.assertEqual(result["publication_status"],"committed")
            self.assertEqual(result["state_sha256"],sha256((root/state_ref).read_bytes()))
            self.assertFalse(result["transition_authorized"])
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(persisted["current_state"],target)
        def rebind(*, expanded=False):
            nonlocal persisted, req, checked, intent
            previous=req["intent"]
            migration_step=len(persisted["execution"]["project_knowledge"]["intent_provenance"])
            pre_migrating=bool(capture_pre_revision and not expanded)
            suffix="-"+str(migration_step) if capture_pre_revision else ""
            prior_check=req["plan_check"]
            paths=[source,verification]+staged_sources+knowledge_paths+([remediation_source] if expanded else [])
            registration=None
            if b4_planning:
                persisted,registration=register_b4_plan(persisted,plan_text+"\n# Revised fixture plan\n","planner-revision",paths)
            else:
                revised_text=plan_text+"\n# Revised fixture plan\n"
                if pre_migrating:
                    revised_text=revised_text.replace("change_ids: [CHG-001]",
                                                      f"change_ids: [CHG-{100-migration_step:03d}]")
                elif capture_pre_revision and expanded:
                    revised_text=(root/plan).read_text(encoding="utf-8")+"\n# Settled remediation revision\n"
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
                    old_change={"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[source]}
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
                        revised_controls,None,verification_revision=forged_revision,revision_state=persisted)
                self.assertEqual((root/state_ref).read_bytes(),before)
                revision_request={"verification_revision":approved_revision}
            scope=save(folder+"revised-scope"+suffix+".json",make_scope_check(root,workflow,plan,policy["sha256"],
                paths,persisted["artifacts"],revised_controls,staging if pre_migrating else None,registration=registration,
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
                                 ({"TASK-001","TASK-002","TASK-003"} if logical_staging=="skip_frontier"
                                  else {"TASK-001","TASK-002"}) if capture_post_revision else {"TASK-001"})
                if capture_post_revision:
                    self.assertEqual(proof["settled_capture"]["fulfilled_docs"],[doc])
                    self.assertTrue(proof["aggregate"]["knowledge_writer_receipt"])
                original=(root/plan).read_bytes()
                before=(root/state_ref).read_bytes()
                try:
                    first_change=(f"CHG-{101-migration_step:03d}" if capture_pre_revision else "CHG-001")
                    changed=original.replace(f"change_ids: [{first_change}]".encode(),b"change_ids: [CHG-097]")
                    self.assertNotEqual(changed,original)
                    (root/plan).write_bytes(changed)
                    wrong_scope=save(folder+"wrong-remediation-unit-scope.json",make_scope_check(
                        root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],plan_controls,None))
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
                            root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],plan_controls,None))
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
                revised_scope=pointer(root,workflow,scope)
                records=closed(root,workflow,k)
                def retained_revision():
                    return post_unit_revision(root,persisted,previous,prior_plan_ref,
                        prior_intent,prior_plan,semantic,revised_scope,records,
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
                approved["approval"]["remediation_plan_check"]=checked
                ordinary_update(approved,"checked-remediation-approval")
                substitute=save(folder+"substitute-remediation-check.json",semantic)
                with self.assertRaisesRegex(CheckError,"exact presented plan check"):
                    bind_checked(root,persisted,{**req,"plan_check":substitute})
            if unit_revision and not expanded:
                self.assertIn("unit_revision",semantic)
                proof=semantic["unit_revision"]
                self.assertEqual(proof["previous_intent"],previous)
                self.assertNotEqual(proof["prior_projection_digest"],proof["projection_digest"])
                if pre_migrating:
                    anchor=proof["logical_debt_migration"]
                    self.assertTrue(anchor["pending"])
                    self.assertEqual(anchor["fulfilled_docs"],[])
                    if migration_step>1:
                        old_proof=json.loads((root/prior_check["ref"]).read_bytes())["unit_revision"]
                        self.assertEqual(proof["previous_migration_digest"],canonical_digest(old_proof))
                        self.assertGreater(proof["closed_count"],old_proof["closed_count"])
                    else:
                        self.assertNotIn("previous_migration_digest",proof)
                advance("plan_ready","PLAN_REVIEW")
                stale_approval=copy.deepcopy(persisted)
                stale_approval["approval"].update(status="approved",required=True,
                    knowledge_approval_ref=json.loads((root/previous["ref"]).read_bytes())["approval_ref"])
                with self.assertRaisesRegex(CheckError,"new explicit approval"):
                    bind_checked(root,stale_approval,req)
                approved=copy.deepcopy(persisted)
                approved["approval"].update(status="approved",required=True,
                    knowledge_approval_ref="fixture-unit-reapproval"+suffix)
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
                stale=save(folder+"stale-revision-decision.json",{**revision_value,"entry_sequence":0})
                with self.assertRaisesRegex(CheckError,"exact ordinary revision decision"):
                    bind_checked(root,persisted,{**req,"revision_decision":stale})
                req["revision_decision"]=save(folder+"direct-revision-decision.json",revision_value)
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
                            root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],[plan],None))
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
            publish_update(root,state_ref,before["sha256"],"bind",req)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(context(root,persisted)[1],intent["knowledge_intent"])
            if pre_migrating:
                self.assertEqual(intent["knowledge_intent"]["staging_schedule"],
                                 json.loads((root/staging).read_bytes()))
                self.assertEqual(intent["knowledge_intent"]["previous_result_digest"],proof["previous_result"]["sha256"])
                from knowledge_staging_schedule import logical_migration,validate_migration,verify_migration_preflight
                anchor=validate_migration(intent["knowledge_intent"],intent["knowledge_intent"]["staging_schedule"],
                                          logical_migration(semantic))
                from knowledge_core import reconcile
                k=persisted["execution"]["project_knowledge"]
                observed=reconcile(root,workflow,k,intent["knowledge_intent"],"preflight",state=persisted)
                verify_migration_preflight(anchor,observed)
                with self.assertRaises(CheckError):
                    verify_migration_preflight(anchor,{**observed,"pending":[]})
                forged=copy.deepcopy(semantic["unit_revision"])
                forged["previous_result"]["sha256"]="0"*64
                with self.assertRaises(CheckError):
                    validate_migration(intent["knowledge_intent"],intent["knowledge_intent"]["staging_schedule"],forged)
                from knowledge_staging_schedule import verify_migration_baseline
                from check_knowledge_targets import scope_matches_intent
                controls=scope_matches_intent(root,intent["knowledge_intent"],current=True)["controls"]
                current=capture_v2_baseline(root,controls=controls)
                verify_migration_baseline(anchor,observed,current,intent["knowledge_intent"])
                with self.assertRaises(CheckError):
                    verify_migration_baseline({**anchor,"snapshot_digest":"0"*64},observed,current,intent["knowledge_intent"])
            if expanded and (remediation_units or capture_post_revision):
                self.assertEqual(intent["knowledge_intent"]["baseline_digest"],baseline["sha256"])
                self.assertEqual(intent["knowledge_intent"]["previous_result_digest"],proof["previous_result"]["sha256"])
                if capture_post_revision:
                    self.assertIsNone(intent["knowledge_intent"]["staging_schedule"])
                    self.assertEqual(intent["knowledge_intent"]["fulfilled_docs"],[doc])
                    self.assertEqual(intent["knowledge_intent"]["declaration"],prior_intent["declaration"])
                    from knowledge_execution_units import verify_post_unit_intent
                    forged=copy.deepcopy(intent["knowledge_intent"])
                    forged["fulfilled_docs"]=[]
                    with self.assertRaisesRegex(CheckError,"preserve fulfilled obligations"):
                        verify_post_unit_intent(prior_intent,forged,semantic)

        def ordinary_update(candidate,label):
            nonlocal persisted
            before=save(state_ref,persisted)
            publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+label+".json",candidate)},update=True)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))

        def stage_tool(action, *args, expected=0):
            scripts=REPO_ROOT/".agents/scripts"
            # Enable the staged writer only in an isolated fixture source copy.
            # Subprocesses cannot inherit a Python mock of the release switch.
            if b3_delivery or b4_planning:
                scripts=root/".agents/scripts"
                if not scripts.exists():
                    shutil.copytree(REPO_ROOT/".agents/scripts",scripts)
                    definition=scripts/"workflow_definition.py"
                    raw=definition.read_text(encoding="utf-8")
                    switch="B4" if b4_planning else "B3"
                    definition.write_text(raw.replace(switch+"_PROFILE_WRITER_ENABLED = False",switch+"_PROFILE_WRITER_ENABLED = True"),encoding="utf-8")
                    # Fixture scripts are not production workspace mutations.
                    with (root/".git/info/exclude").open("a",encoding="utf-8") as handle:
                        handle.write("\n.agents/scripts/\n")
            proc=subprocess.run([sys.executable,str(scripts/"tester_stage.py"),action,
                    "--root",str(root),"--workflow-id",workflow,*(() if active_v6 else ("--candidate-v6",)),*args],
                    capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(proc.returncode,expected,proc.stdout+proc.stderr)
            return json.loads(proc.stdout)
        if lifecycle:
            rem_stage=next(stage for stage in stages if stage[0]=="REMEDIATION")
            test_stage=next(stage for stage in stages if stage[0]=="TESTING")
            review_stage=next(stage for stage in stages if stage[0]=="CODE_REVIEW")
            stages=[stage for stage in stages if stage[0]!="REMEDIATION" and (preparation or stage[0]!="PREPARE_CODEBASE")]
            if remediation:
                if not advisor_only:
                    stages[-1]=("CODE_REVIEW","code_reviewer","reviewer.review","findings_found","blocked")
                stages+=([rem_stage] if remediation=="production" else [])+[test_stage,review_stage]
            if harness_post_retry:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="TESTING")
                stages.insert(idx,("TESTING","tester","tester.verify","testing_blocked","testing_blocked"))
                if harness_post_retry=="exhausted":
                    stages[idx+1]=("TESTING","tester","tester.verify","testing_blocked","testing_blocked")
                    stages=stages[:idx+2]
            if resume:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="IMPLEMENTATION")
                stages.insert(idx,("IMPLEMENTATION","implementer","implementer.change","blocked","compile_failed"))
            if revision:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="PRE_IMPLEMENT_TESTING")
                stages[idx:idx]=[("PRE_IMPLEMENT_TESTING","tester","tester.pre",
                    "spec_or_scope_change_required","pre_testing_blocked")] * (int(capture_pre_revision) or 1)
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
        def harness_native(active, boundary, claim, action="write", action_path=None, *, late=False, terminal_status="completed"):
            # Synthetic OMP session records; the actual capture parser and native
            # lifecycle checks run on the retained session bytes.
            did = boundary["dispatch_id"]
            session = ws.outside / (did + ".jsonl")
            transcript = NativeEvidenceFixture.transcript(action=action, action_path=action_path, late=late)
            gate = selected_gate(root, MODEL)
            transcript = transcript.replace(b".codex/AGENTS.md", gate.encode())
            session.write_bytes(transcript)
            session_sha = sha256(str(session.resolve()).encode())
            admission = save(lifecycle_ref(workflow,active,"admitted"), {
                "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                "boundary":active,"claim":claim,"dispatch_id":did,"role":boundary["role"],
                "state":boundary["state"],"owner":owner,"tool_call_id":did,"index":0})
            started = save(lifecycle_ref(workflow,active,"started"), {
                "contract":"knowledge-core-native-start/v1","admission":admission,
                "child_id":did,"session_sha256":session_sha})
            save(lifecycle_ref(workflow,active,"terminal"),{
                "contract":"knowledge-core-native-terminal/v1","admission":admission,
                "started":started,"child_id":did,"session_sha256":session_sha,"status":terminal_status})
            if terminal_status!="completed":
                return None
            observed=capture_observation(root,workflow,active,session)
            self.assertEqual(observed["verdict"],"violated" if late else "evidenced",observed)
            if late:
                self.assertEqual(observed["reason"],"gate_read_after_work")
            return save(folder+did+"-context.json",observed)

        def harness_correction(parent, parent_claim, parent_observation, artifact, corrected, original_bytes, *, ordinary=None, original=None):
            nonlocal persisted
            import knowledge_return_correction as correction
            parent_did=parent["dispatch_id"]
            dispatch = save(folder+parent_did+"-correction-dispatch.json",{
                "dispatch_id":parent_did+"-c1","workflow_id":workflow,
                "agent":parent["role"],"current_state":parent["state"],"receipt_policy":"model-gate/v1",
                "agent_config":{"model":MODEL}})
            request={"dispatch":dispatch,"context_observation":parent_observation}
            if ordinary is not None:
                request.update(raw_return=original,ordinary_evidence=ordinary)
            if parent["state"]=="PRE_IMPLEMENT_TESTING":
                before=(root/state_ref).read_bytes()
                refusal=stage_tool("close",expected=1)
                self.assertFalse(refusal["runtime_updated"])
                recovery=refusal["preseal_recovery"]
                self.assertEqual(recovery["action"],"inspect_harness_correction",recovery)
                self.assertEqual(recovery["claim"],parent_claim)
                self.assertEqual(recovery["dispatch_id"],parent_did)
                self.assertEqual(recovery["cycle_token"],persisted["execution"]["dispatch_return"]["cycle_token"])
                self.assertFalse(recovery["transition_authorized"])
                self.assertFalse(recovery["retry_safe"])
                self.assertEqual((root/state_ref).read_bytes(),before)
                self.assertEqual((root/recovery["originals"][0]["snapshot"]["ref"]).read_bytes(),original_bytes)
                request["preseal_originals"]=recovery["originals"]
                forged=copy.deepcopy(request)
                forged["preseal_originals"][0]["original"]["sha256"]="0"*64
                with self.assertRaisesRegex(CheckError,"retained failed-close originals"):
                    correction.prepare(root,persisted,forged)
            proposal=correction.prepare(root,persisted,request)["boundary"]
            if "preseal_originals" in request:
                self.assertEqual(proposal["originals"],request["preseal_originals"])
            ptr=save(folder+parent_did+"-correction-boundary.json",proposal)
            def publish(operation, request):
                nonlocal persisted
                result=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),operation,request)
                persisted=json.loads((root/state_ref).read_bytes())
                return result
            self.assertEqual(publish("correction-arm",{"boundary":ptr})["outcome"],"correction_armed")
            claim=save(folder+parent_did+"-correction-claim.json",{"contract":CLAIM,
                "workflow_id":workflow,"boundary":ptr,"dispatch_id":proposal["dispatch_id"],
                "intent_digest":proposal["intent_digest"]})
            self.assertEqual(publish("correction-claim",{"boundary":ptr,"claim":claim})["outcome"],"claimed")
            if parent["role"]=="tester":
                before=(root/state_ref).read_bytes()
                refusal=stage_tool("close",expected=2)
                self.assertFalse(refusal["runtime_updated"])
                self.assertEqual((root/state_ref).read_bytes(),before)
                self.assertIn("correction",str(refusal).lower())
            (root/artifact).write_bytes(corrected)
            observation=harness_native(ptr,proposal,claim,action_path=artifact)
            settlement=correction.resolve(root,persisted,{"context_observation":observation})["resolution"]
            self.assertEqual(settlement["outcome"],"corrected",settlement)
            resolution=save(folder+parent_did+"-correction-resolution.json",settlement)
            self.assertEqual(publish("correction-commit",{"context_observation":observation,
                "resolution":resolution})["outcome"],"correction_committed")
            k=persisted["execution"]["project_knowledge"]
            self.assertEqual(k["outstanding_boundary"],proposal["parent_boundary"])
            self.assertEqual(k["dispatch_claim"],parent_claim)
            self.assertNotIn("correction_boundary",k)
            self.assertEqual(k["correction_lineage"][parent_did][0]["resolution"],resolution)
            self.assertEqual((root/proposal["originals"][0]["snapshot"]["ref"]).read_bytes(),
                             original_bytes)

        def exhaust_pre_corrections(parent, parent_claim, parent_observation, artifact, malformed):
            nonlocal persisted
            import knowledge_return_correction as correction
            parent_did=parent["dispatch_id"]
            initial=copy.deepcopy(persisted["execution"]["project_knowledge"])
            active=initial["outstanding_boundary"]
            initial_token=persisted["execution"]["dispatch_return"]["cycle_token"]
            retained=[]
            def publish(operation, req):
                nonlocal persisted
                result=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),operation,req)
                persisted=json.loads((root/state_ref).read_bytes())
                return result
            def request(index):
                return {"dispatch":save(folder+parent_did+f"-exhaust-c{index}-dispatch.json",{
                    "dispatch_id":parent_did+f"-c{index}","workflow_id":workflow,
                    "agent":parent["role"],"current_state":parent["state"],"receipt_policy":"model-gate/v1",
                    "agent_config":{"model":MODEL}}),"context_observation":parent_observation}
            for index in (1,2):
                proposal=correction.prepare(root,persisted,request(index))["boundary"]
                ptr=save(folder+parent_did+f"-exhaust-c{index}-boundary.json",proposal)
                self.assertEqual(publish("correction-arm",{"boundary":ptr})["outcome"],"correction_armed")
                claim=save(folder+parent_did+f"-exhaust-c{index}-claim.json",{"contract":CLAIM,
                    "workflow_id":workflow,"boundary":ptr,"dispatch_id":proposal["dispatch_id"],
                    "intent_digest":proposal["intent_digest"]})
                publish("correction-claim",{"boundary":ptr,"claim":claim})
                # A fixture child rewrites only the canonical report. Grammar
                # remains invalid; the second child aborts after a bounded write.
                attempted=malformed+b"\n"*index
                (root/artifact).write_bytes(attempted)
                child_observation=harness_native(ptr,proposal,claim,action_path=artifact,
                    terminal_status="completed" if index==1 else "aborted")
                settle_request={"context_observation":child_observation} if child_observation else {}
                settlement=correction.resolve(root,persisted,settle_request)["resolution"]
                self.assertEqual(settlement["outcome"],"correction_failed",settlement)
                if index==2:
                    self.assertEqual(settlement["diagnostic"]["code"],"correction_native_failed")
                self.assertEqual((root/settlement["attempt_snapshots"][0]["snapshot"]["ref"]).read_bytes(),attempted)
                resolution=save(folder+parent_did+f"-exhaust-c{index}-resolution.json",settlement)
                settle_request["resolution"]=resolution
                self.assertEqual(publish("correction-commit",settle_request)["outcome"],"correction_committed")
                retained.append({"index":index,"boundary":ptr,"resolution":resolution})
                before=(root/state_ref).read_bytes()
                self.assertEqual(publish("correction-arm",{"boundary":ptr})["outcome"],"correction_already_armed")
                self.assertEqual((root/state_ref).read_bytes(),before)
                self.assertEqual(publish("correction-commit",settle_request)["outcome"],"correction_already_committed")
                self.assertEqual((root/state_ref).read_bytes(),before)
                k=persisted["execution"]["project_knowledge"]
                self.assertEqual(k["outstanding_boundary"],active)
                self.assertEqual(k["dispatch_claim"],parent_claim)
                self.assertEqual(k["correction_lineage"][parent_did],retained)
                self.assertEqual(k.get("boundary_history",[]),initial.get("boundary_history",[]))
                self.assertEqual(persisted["execution"]["dispatch_return"]["cycle_token"],initial_token)
                self.assertEqual((root/proposal["originals"][0]["snapshot"]["ref"]).read_bytes(),malformed)
            denied=request(3)
            before=(root/state_ref).read_bytes()
            with self.assertRaises(CheckError) as caught:
                correction.prepare(root,persisted,denied)
            self.assertEqual(caught.exception.code,"correction_limit_exhausted")
            probe=save(folder+parent_did+"-exhaust-c3-request.json",denied)
            run=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                "--root",str(root),"--state",state_ref,"--phase","core-correction-prepare","--core-request",probe["ref"]],
                capture_output=True,text=True,encoding="utf-8",timeout=60)
            self.assertNotEqual(run.returncode,0,run.stdout)
            self.assertIn("correction_limit_exhausted",run.stdout)
            self.assertEqual((root/state_ref).read_bytes(),before)
            # VP-034(h) cannot legally transition an unresolved parent.
            # Assert the existing guard instead of introducing a bypass.
            with self.assertRaisesRegex(CheckError,"outstanding core work"):
                advance("pre_testing_blocked","BLOCKED")
            self.assertEqual((root/state_ref).read_bytes(),before)
            request_value={"reason":"fixture correction budget exhausted"}
            proposal=correction.uncorrectable(root,persisted,request_value)
            resolution=save(folder+parent_did+"-exhaust-uncorrectable.json",proposal["resolution"])
            self.assertEqual(proposal["resolution"]["correction_lineage"],retained)
            self.assertFalse(publish("uncorrectable",{**request_value,"resolution":resolution})["ordinary_success"])
            k=persisted["execution"]["project_knowledge"]
            self.assertIsNone(k["outstanding_boundary"])
            self.assertEqual(k["correction_lineage"][parent_did],retained)
            self.assertEqual(k.get("results",[]),initial.get("results",[]))
            candidate=copy.deepcopy(persisted)
            candidate["execution"]["blocker"]={"resume_target":"PRE_IMPLEMENT_TESTING","reason":request_value["reason"]}
            ordinary_update(candidate,"pre-exhausted-blocker")
            advance("pre_testing_blocked","BLOCKED",recovery_resolution=resolution)
            self.assertEqual(persisted["testing"]["pre_implementation"]["status"],"blocked")
            advance("resume_pre_testing","PRE_IMPLEMENT_TESTING")
            self.assertEqual(persisted["execution"]["project_knowledge"]["correction_lineage"][parent_did],retained)
            with self.assertRaisesRegex(CheckError,"active mutation boundary"):
                correction.prepare(root,persisted,denied)
            candidate=copy.deepcopy(persisted)
            candidate["execution"]["blocker"]={"resume_target":"PRE_IMPLEMENT_TESTING","reason":"fixture exhausted original parent"}
            ordinary_update(candidate,"pre-exhausted-resume-blocker")
            advance("pre_testing_blocked","BLOCKED",recovery_resolution=resolution)
            advance("cancelled","CANCELLED")
            self.assertEqual(historical(root,persisted)["resolution_count"],1)
            expected=sha256((root/state_ref).read_bytes())
            diagnostic=save(folder+"pre-exhaust-terminal-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
            self.assertEqual(recover_binding(root,state_ref,expected,{"diagnostic":diagnostic})["outcome"],"binding_recovered")
            self.assertIsNone(harness_worktree.occupant_pointer(root))
            self.assertEqual(sha256((root/state_ref).read_bytes()),expected)
            self.assertEqual(historical(root,persisted)["resolution_count"],1)

        visits={}
        first_post=None
        explicit_pre=None
        explicit_final=None
        for stage, agent, variant, passed_event, failed_event in stages:
            if flex_retry and persisted["current_state"] != stage:
                return
            visits[stage]=visits.get(stage,0)+1
            with self.subTest(stage=stage):
                review = agent == "code_reviewer"
                if not lifecycle:
                    persisted.update(current_state=stage, active_agent=agent)
                    persisted["history"].append({"sequence": len(persisted["history"])+1,
                                                 "from_state": previous, "to_state": stage})
                    previous = stage
                else:
                    self.assertEqual(persisted["current_state"],stage)
                if blocker_preflight and stage == "TESTING":
                    self.assertIsNone(persisted["execution"].get("blocker"))
                    original = (root / state_ref).read_bytes()
                    try:
                        advance("testing_blocked", "BLOCKED")
                    except CheckError as error:
                        return str(error), original, (root / state_ref).read_bytes()
                    self.fail("testing_blocked published without a blocker")
                attempts=(1,2) if full_matrix else ((1,2,3) if b3_infrastructure and stage=="PREPARE_CODEBASE" else ((2,) if lifecycle and resume and stage=="IMPLEMENTATION" and visits[stage]==2 else ((1,) if lifecycle else (1,2))))
                if logical_staging and stage=="IMPLEMENTATION":
                    attempts=((0,-1,-2,1,2,3,5,6) if logical_staging=="same_side" else
                              (0,1,2,3,4) if logical_staging in ("post_shared","skip_frontier") else (0,1,2))
                for attempt in attempts:
                    early_unit=logical_staging and stage=="IMPLEMENTATION" and attempt==0
                    early_peer=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt in (-1,-2)
                    later_first=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt==3
                    later_peer=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt in (5,6)
                    post_unit=stage=="IMPLEMENTATION" and (later_first or later_peer or
                        logical_staging in ("post_shared","skip_frontier") and attempt in (3,4))
                    if early_unit or later_first:
                        attempt=1
                    elif early_peer:
                        attempt=-attempt
                    elif later_peer:
                        attempt-=4
                    elif post_unit:
                        attempt-=2
                    success = early_unit or later_first or ((attempt == 2) if full_matrix or (logical_staging and stage=="IMPLEMENTATION") else (lifecycle or attempt == 2))
                    if harness_post_retry and stage=="TESTING":
                        attempt=visits[stage]
                    unit_prefix=("early-" if early_unit else "early-peer-" if early_peer else
                                 "later-first-" if later_first else "post-" if post_unit else "")
                    did = f"{stage.lower()}-{visits[stage]}-{unit_prefix}{attempt}"
                    prefix = folder+did+"-"
                    event = passed_event if success else failed_event
                    if lifecycle and event in ("blocked","spec_or_scope_change_required"):
                        success=False
                    if harness_post_retry and event=="testing_blocked":
                        success=False
                    dispatch = build_dispatch(workflow_id=workflow, dispatch_id=did, current_state=stage,
                        agent=agent, variant=variant, allowed_events=[passed_event, failed_event],
                        mutation_boundary={"ownership": "review_reports" if review else "test_only" if agent == "tester" else "approved_production",
                            "write_intent": "none" if review else "test_artifacts" if agent == "tester" else "production",
                            "baseline_required": not review})
                    dispatch["agent_config"]["repository_root"] = str(root)
                    if logical_staging and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]=("TASK-001" if early_unit else "TASK-003" if early_peer else
                            "TASK-004" if later_first else "TASK-005" if later_peer else "TASK-003" if post_unit else "TASK-002")
                    if unit_revision and not capture_pre_revision and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]="UNIT-002" if planning_trace else "TASK-002"
                    if (trace_units or remediation_units) and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]="TASK-001"
                    if harness_lifecycle:
                        dispatch["receipt_policy"]="model-gate/v1"
                        dispatch["agent_config"]["model"]=MODEL
                        dispatch["allowed_events"]=list(dict.fromkeys(dispatch["allowed_events"]))
                    dispatch_ref = save(prefix+"dispatch.json", dispatch)
                    request = {"dispatch": dispatch_ref}
                    if not review:
                        request["allowed_paths"] = [verification if agent == "tester" else (
                            remediation_source if expand_scope and stage=="REMEDIATION" else source)]
                        if logical_staging and stage=="IMPLEMENTATION" and not (early_unit or early_peer):
                            request["allowed_paths"]=[later_source if later_first or later_peer else
                                 source if logical_staging=="skip_frontier" and post_unit else expanded_source]+([source] if logical_staging=="shared" else [])
                        if capture=="greenfield" and stage=="IMPLEMENTATION" and not (early_unit or early_peer or post_unit):
                            request["allowed_paths"]+=knowledge_paths
                            # Real prepare uses actual pending registry/doc debt.
                            # Keep the same dispatch identity and omit one path.
                            if visits[stage]==1:
                                before=(root/state_ref).read_bytes()
                                denied={**request,"allowed_paths":request["allowed_paths"][:-1]}
                                with self.assertRaises(CheckError) as failure:
                                    prepare(root,persisted,denied)
                                self.assertEqual(failure.exception.code,"execution_unit_projection_invalid" if logical_staging else "pending_writer_scope_incomplete")
                                if not logical_staging:
                                    self.assertIn(knowledge_paths[-1],str(failure.exception))
                                self.assertEqual((root/state_ref).read_bytes(),before)
                    if harness_post_retry=="exhausted" and agent=="tester" and visits[stage]==1:
                        # VP-005: refuse before opening a new transport. PRE is
                        # pending but this dispatch has no reserved earlier ID;
                        # TESTING's deliberately out-of-scope path is refused.
                        denied_dispatch=copy.deepcopy(dispatch)
                        denied_dispatch["dispatch_id"]=did+"-before-open"
                        denied={"dispatch":save(prefix+"before-open-dispatch.json",denied_dispatch),
                                "allowed_paths":[verification if stage=="PRE_IMPLEMENT_TESTING" else source]}
                        expected_code=("pending_schedule_missing" if stage=="PRE_IMPLEMENT_TESTING"
                                       else "scope_exceeds_approval")
                        candidate=copy.deepcopy(persisted)
                        candidate["execution"]["blocker"]={"resume_target":stage,"reason":"fixture pre-open admission refusal"}
                        ordinary_update(candidate,prefix.rsplit("/",1)[-1]+"before-open-blocker")
                        before=copy.deepcopy(persisted)
                        names=set(p.name for p in (root/folder).iterdir())
                        refusal=admission_refusal(root,persisted,denied)
                        self.assertEqual(refusal["code"],expected_code)
                        observation_pointer=save(prefix+"before-open-observation.json",
                            {"contract":"knowledge-core-admission-observation/v1","observation":refusal["observation"]})
                        refusal["observation_pointer"]=observation_pointer
                        refusal_ref=save(prefix+"before-open-refusal.json",refusal)
                        advance("pre_testing_blocked" if stage=="PRE_IMPLEMENT_TESTING" else "testing_blocked",
                                "BLOCKED",admission_refusal=refusal_ref)
                        added=set(p.name for p in (root/folder).iterdir())-names
                        self.assertEqual(len(added),4,added)
                        self.assertEqual(persisted["execution"]["project_knowledge"].get("boundary_history"),
                                         before["execution"]["project_knowledge"].get("boundary_history"))
                        for field in ("dispatch_return","stage_clock"):
                            self.assertEqual(field in persisted["execution"],field in before["execution"])
                            self.assertEqual(persisted["execution"].get(field),before["execution"].get(field))
                        self.assertEqual(persisted["testing"]["cycle"],before["testing"]["cycle"])
                        if stage=="PRE_IMPLEMENT_TESTING":
                            self.assertEqual(persisted["testing"]["pre_implementation"]["status"],"blocked")
                        advance("resume_pre_testing" if stage=="PRE_IMPLEMENT_TESTING" else "resume_testing",stage)
                    token=did
                    if agent == "tester":
                        if lifecycle:
                            if b4_planning and stage=="TESTING":
                                from impact_handoff_normalization import authoritative_source,normalize,ImpactError
                                source_state=persisted["testing"]["source_state"]
                                state_digest=save(state_ref,persisted)["sha256"]
                                source_ref=persisted["artifacts"]["implementation_report"]
                                observed=authoritative_source(root,state_ref,state_digest,source_state,source_ref)
                                # The marker is a refusal fixture only; never
                                # fabricate a trusted delegated completion.
                                live=root/(folder+"core-delegated-writer-live.json")
                                live.write_bytes(b"unresolved fixture marker")
                                try:
                                    with self.assertRaisesRegex(ImpactError,"delegated writer lifecycle"):
                                        authoritative_source(root,state_ref,state_digest,source_state,source_ref)
                                finally:
                                    live.unlink()
                                if source_state=="TEST_REMEDIATION":
                                    self.assertIsNone(observed["baseline"])
                                    self.assertEqual(normalize(root,{"structural_completeness":"complete"},[],source=observed)["structural_completeness"]["effective"],"partial")
                                else:
                                    self.assertEqual(observed["identity"]["adapter"],"settled_implementer_parent")
                                    self.assertEqual(observed["changed_paths"],[] if static_reuse else [source])
                                    if not static_reuse:
                                        from knowledge_reuse_freshness import no_change_lineage
                                        from knowledge_core import closed
                                        records=closed(root,workflow,persisted["execution"]["project_knowledge"],historical=True)
                                        # Current post digest alone cannot certify a prior
                                        # check across a known nonempty committed mutation.
                                        with self.assertRaisesRegex(CheckError,"Intervening mutation"):
                                            no_change_lineage(root,workflow,records[-1:],
                                                observed["identity"]["mutation_delta"]["post_workspace_digest"])
                                    target=root/source
                                    original=target.read_bytes()
                                    try:
                                        target.write_bytes(original+b"same-path drift")
                                        with self.assertRaisesRegex(ImpactError,"drifted"):
                                            authoritative_source(root,state_ref,state_digest,source_state,source_ref)
                                    finally:
                                        target.write_bytes(original)
                                    report_path=root/source_ref
                                    original_report=report_path.read_bytes()
                                    try:
                                        report_path.write_bytes(original_report+b"stale report")
                                        with self.assertRaisesRegex(ImpactError,"drifted"):
                                            authoritative_source(root,state_ref,state_digest,source_state,source_ref)
                                    finally:
                                        report_path.write_bytes(original_report)
                                    with self.assertRaisesRegex(ImpactError,"Declared changed paths differ"):
                                        normalize(root,{"changed_files":[verification]},[],source=observed)
                                if remediation and not static_reuse:
                                    # Use the actual settled runtime source, not an invented
                                    # authoritative dictionary. Builder remains advisory.
                                    from build_test_execution_plan import build,build_parser,BuilderError
                                    from test_check_knowledge_targets import SRC_A
                                    vp=persisted["artifacts"]["verification_plan"]
                                    projection={"source":{"path":vp,"sha256":sha256((root/vp).read_bytes())},
                                        "verification_plan":{"cases":[
                                            {"id":"VP-001","selection_policy":"always"},
                                            {"id":"FX-CONSUMER","selection_policy":"impact_based","impact_paths":[SRC_A]},
                                            {"id":"FX-UNRELATED","selection_policy":"impact_based","impact_paths":["never/**"]},
                                            {"id":"FX-TRIGGER","selection_policy":"trigger_based","triggers":["risk"]}]}}
                                    projection_ref=save(prefix+"c7-projection.json",projection)["ref"]
                                    triggers=save(prefix+"c7-triggers.json",{"risk":True})["ref"]
                                    handoff={"structural_completeness":"complete",
                                             "verified_consumer_symbols":["Fixture.print"],
                                             "semantic_selector":{"mode":"disabled","excluded_cases":["VP-001","FX-TRIGGER"]}}
                                    if observed["identity"]:
                                        raw_file=(root/SRC_A).read_bytes()
                                        mapping={"contract":"impact-symbol-evidence/v1","producer":"explorer",
                                            "source_change_digest":canonical_digest(observed["identity"]),"symbol":"Fixture.print",
                                            "path":SRC_A,"file_sha256":sha256(raw_file),"line":1,
                                            "line_sha256":sha256(raw_file.splitlines()[0])}
                                        mapping_ref=save(prefix+"c7-mapping.json",mapping)
                                        handoff["symbol_mappings"]=[{"symbol":"Fixture.print","evidence":mapping_ref}]
                                    handoff_ref=save(prefix+"c7-handoff.json",handoff)["ref"]
                                    args=build_parser().parse_args(["--plan",projection_ref,
                                        "--source-change-ref",source_ref,"--testing-source-state",source_state,
                                        "--runtime-state",state_ref,"--runtime-state-sha256",state_digest,
                                        "--impact-handoff",handoff_ref,"--trigger-evaluation",triggers])
                                    draft=build(args,root)
                                    impact=draft["builder"]["inputs"]["impact"]
                                    self.assertTrue(draft["draft"])
                                    self.assertEqual(draft["selected_cases"]["direct"],["VP-001"])
                                    self.assertEqual(draft["selected_cases"]["conditional"],["FX-TRIGGER"])
                                    self.assertEqual(impact["mutation_lineage"],observed["mutation_lineage"])
                                    self.assertEqual(impact["changed_paths"],observed["changed_paths"] or [])
                                    if observed["identity"]:
                                        self.assertEqual(impact["verified_consumer_paths"],[SRC_A])
                                        self.assertNotIn(SRC_A,impact["changed_paths"])
                                        self.assertEqual(draft["selected_cases"]["impacted_regression"],["FX-CONSUMER"])
                                        foreign=save(".agents/orchestration/runtime/foreign-evidence/c7-mapping.json",mapping)
                                        handoff["symbol_mappings"][0]["evidence"]=foreign
                                        degraded=normalize(root,handoff,[],source=observed)
                                        self.assertEqual(degraded["verified_consumer_paths"],[])
                                        self.assertEqual(degraded["structural_completeness"]["effective"],"partial")
                                    else:
                                        self.assertEqual(impact["structural_completeness"]["effective"],"partial")
                                        self.assertIn("FX-UNRELATED",[x["case_id"] for x in draft["unresolved_cases"]])
                                    # Identical bytes at another path are not an approved revision.
                                    other=prefix+"c7-other-verification.md"
                                    (root/other).write_bytes((root/vp).read_bytes())
                                    projection["source"]["path"]=other
                                    save(projection_ref,projection)
                                    with self.assertRaisesRegex(BuilderError,"runtime approved verification revision"):
                                        build(args,root)
                                self.assertIsNotNone(explicit_pre)
                                plan_path=persisted["artifacts"]["test_execution_plan"]
                                test_plan=json.loads((root/plan_path).read_text(encoding="utf-8"))
                                test_plan["decisions"]=[{"case_id":"VP-001","mode":"execute",
                                                        "evidence_requirement":{"artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"},
                                                        "historical_input":explicit_pre}]
                                if static_reuse:
                                    test_plan["selected_cases"]["impacted_regression"]=[reuse_case]
                                    static_decision={"case_id":reuse_case,"mode":"reuse" if reuse_origin else "execute",
                                        "evidence_requirement":{"artifact_slot":"test_report","binding":"current_cycle","case_id":reuse_case}}
                                    if reuse_origin:
                                        static_decision.update(historical_input=reuse_origin["reference"],
                                            validity_assessment="Exact approved static check and unchanged full lineage")
                                    test_plan["decisions"].append(static_decision)
                                save(plan_path,test_plan)
                                if reuse_origin:
                                    from knowledge_reuse_freshness import validate_explicit_reuse
                                    proof=validate_explicit_reuse(root,persisted,test_plan,static_decision)
                                    self.assertEqual(proof["origin"],reuse_origin["log"])
                                    # Same current selection cannot justify stale original bytes.
                                    current=root/source
                                    original=current.read_bytes()
                                    try:
                                        current.write_bytes(original+b"reuse stale probe")
                                        with self.assertRaisesRegex(CheckError,"fresh execution required"):
                                            validate_explicit_reuse(root,persisted,test_plan,static_decision)
                                    finally:
                                        current.write_bytes(original)
                                    with self.assertRaises(CheckError):
                                        validate_explicit_reuse(root,persisted,test_plan,{**static_decision,
                                            "historical_input":{**reuse_origin["reference"],"source":{
                                                **reuse_origin["reference"]["source"],"cycle_token":"foreign-cycle"}}})
                            save(state_ref,persisted)
                            extra=["--testing-source-state",persisted["testing"]["source_state"],"--report",persisted["artifacts"]["implementation_report"]] if stage=="TESTING" else []
                            if b4_planning:
                                from knowledge_stage_evidence import tester_inputs
                                slot="pre_test_execution_plan" if stage=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
                                plan_ref=persisted["artifacts"][slot]
                                plan_raw=(root/plan_ref).read_bytes()
                                omitted=json.loads(plan_raw)
                                omitted["obligations" if stage=="PRE_IMPLEMENT_TESTING" else "decisions"][0].pop("evidence_requirement")
                                save(plan_ref,omitted)
                                try:
                                    with self.assertRaisesRegex(CheckError,"omits or changes approved"):
                                        tester_inputs(root,persisted)
                                finally:
                                    (root/plan_ref).write_bytes(plan_raw)
                            if static_reuse and stage=="TESTING":
                                extra+=["--case-id",reuse_case]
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
                            if flex_retry and stage == "TESTING" and visits[stage] == 2:
                                from knowledge_delivery_revision import flatten
                                from tester_stage import validate_abandonments
                                def observe(label):
                                    import base64
                                    raw = (root/state_ref).read_bytes()
                                    current = json.loads(raw)
                                    returned = current["execution"].get("dispatch_return", {})
                                    rows = current["execution"]["project_knowledge"].get("tester_abandonments", [])
                                    retained = []
                                    for row in rows:
                                        for pair in row["input_snapshots"]:
                                            pointer = pair["snapshot"]
                                            snapshot_raw = (root / pointer["ref"]).read_bytes()
                                            retained.append({"original": pair["original"], "snapshot": pointer,
                                                             "observed_sha256": sha256(snapshot_raw),
                                                             "bytes_base64": base64.b64encode(snapshot_raw).decode("ascii")})
                                    print("VP004", json.dumps({"mode": flex_retry, "step": label,
                                        "state_sha256": sha256(raw), "state_bytes_base64": base64.b64encode(raw).decode("ascii"),
                                        "token": returned.get("cycle_token"),
                                        "input_keys": list(returned.get("inputs", {})),
                                        "pins": list(flatten({"plan": returned["plan"], "inputs": returned["inputs"]})) if returned else [],
                                        "retirements": rows, "retained_bytes": retained}, sort_keys=False), flush=True)
                                    return current
                                observe("waiting")
                                if flex_retry != "direct":
                                    if flex_retry == "reordered":
                                        persisted["execution"]["dispatch_return"]["inputs"] = dict(
                                            reversed(list(persisted["execution"]["dispatch_return"]["inputs"].items())))
                                        (root/state_ref).write_text(json.dumps(persisted, indent=2) + "\n", encoding="utf-8")
                                    observe("before_abandon")
                                    stage_tool("abandon", "--cycle-token", token, "--expected-state-sha256",
                                               sha256((root/state_ref).read_bytes()))
                                    persisted = observe("retired")
                                    validate_abandonments(root, persisted)
                                    row = persisted["execution"]["project_knowledge"]["tester_abandonments"][-1]
                                    target = root / row["input_snapshots"][0]["snapshot"]["ref"]
                                    saved = target.read_bytes()
                                    try:
                                        for replacement in (None, b"corrupt snapshot"):
                                            if replacement is None:
                                                target.unlink()
                                            else:
                                                target.write_bytes(replacement)
                                            with self.assertRaises((CheckError, ValueError, OSError)):
                                                validate_abandonments(root, persisted)
                                    finally:
                                        target.write_bytes(saved)
                                    opened = stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001", *extra)
                                    self.assertNotEqual(opened["cycle_token"], token)
                                    token = opened["cycle_token"]
                                    persisted = observe("reopened")
                            if b4_planning:
                                envelope=json.loads((root/opened["envelope_path"]).read_text(encoding="utf-8"))
                                bindings=envelope["artifact_bindings"]
                                self.assertEqual(bindings["cycle_token"],token)
                                self.assertEqual(bindings["inputs"]["verification_plan"]["pointer"],
                                                 persisted["execution"]["dispatch_return"]["inputs"]["verification_plan"])
                                self.assertEqual(bindings["inputs"]["implementation_plan"]["binding"],"approved_revision")
                                if stage=="TESTING":
                                    logical=persisted["execution"]["dispatch_return"]["inputs"]["logical_inputs"]
                                    self.assertIn(explicit_pre["source"]["pointer"],logical)
                                    if reuse_origin:
                                        self.assertIn(reuse_origin["log"],logical)
                                        self.assertIn(reuse_origin["reference"]["source"]["pointer"],logical)
                                    else:
                                        self.assertEqual(logical,[explicit_pre["source"]["pointer"]])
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
                    if lifecycle and review:
                        exhausted=copy.deepcopy(persisted)
                        exhausted["execution"]["review_cycle"]=exhausted["execution"]["max_review_cycles"]
                        with self.assertRaisesRegex(CheckError,"Review cycle limit exhausted"):
                            prepare(root,exhausted,request,review=True)
                    if logical_staging and early_unit:
                        writer_dispatch={**dispatch,"dispatch_id":did+"-premature-writer","execution_unit_id":"TASK-002"}
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,{"dispatch":save(prefix+"premature-writer.json",writer_dispatch),
                                                   "allowed_paths":[expanded_source]+knowledge_paths+([source] if logical_staging=="shared" else [])})
                        if logical_staging=="post_shared":
                            before_post=(root/state_ref).read_bytes()
                            later_dispatch={**dispatch,"dispatch_id":did+"-premature-post","execution_unit_id":"TASK-003"}
                            with self.assertRaises(CheckError):
                                prepare(root,persisted,{"dispatch":save(prefix+"premature-post.json",later_dispatch),
                                                       "allowed_paths":[expanded_source]})
                            self.assertEqual((root/state_ref).read_bytes(),before_post)
                    if logical_staging=="skip_frontier" and stage=="IMPLEMENTATION":
                        before_skip=(root/state_ref).read_bytes()
                        if not early_unit and not post_unit:
                            # The successor depends directly on TASK-001, not the
                            # writer. Debt still blocks it before either writer attempt.
                            later_dispatch={**dispatch,"dispatch_id":did+"-premature-post","execution_unit_id":"TASK-003"}
                            with self.assertRaisesRegex(CheckError,"lacks approved logical deferral or writer authority") as failure:
                                prepare(root,persisted,{"dispatch":save(prefix+"premature-post.json",later_dispatch),
                                                       "allowed_paths":[source]})
                            self.assertEqual(failure.exception.code,"pending_schedule_missing")
                            self.assertEqual((root/state_ref).read_bytes(),before_skip)
                        if post_unit and attempt==1:
                            # Writer is accepted, but a stale retained owner cannot
                            # be handed off. Restore exact bytes before normal prepare.
                            path=root/source
                            original=path.read_bytes()
                            try:
                                path.write_bytes(original+b"stale")
                                with self.assertRaisesRegex(CheckError,"Accepted execution unit evidence is stale: TASK-001") as failure:
                                    prepare(root,persisted,request)
                                self.assertEqual(failure.exception.code,"execution_unit_projection_invalid")
                                self.assertEqual((root/state_ref).read_bytes(),before_skip)
                            finally:
                                path.write_bytes(original)
                    if planning_trace and not review:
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
                        with self.assertRaisesRegex(CheckError,"dispatch scope exceeds declared task ownership") as failure:
                            prepare(root,persisted,denied)
                        self.assertEqual(failure.exception.code,"planning_trace_invalid")
                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                    proposal = prepare(root, persisted, request, review=review)
                    if flex_retry and stage == "TESTING" and visits[stage] == 2:
                        observe("prepared")
                    self.assertEqual(proposal["boundary"]["attempt"], attempt)
                    if (trace_units or remediation_units) and stage=="IMPLEMENTATION":
                        self.assertEqual(proposal["boundary"]["execution_unit_id"],"TASK-001")
                    if logical_staging and stage=="IMPLEMENTATION":
                        if early_unit:
                            early_slot=proposal["boundary"]["slot_id"]
                        elif early_peer:
                            if attempt==1:
                                early_peer_slot=proposal["boundary"]["slot_id"]
                                self.assertNotEqual(early_peer_slot,early_slot)
                            else:
                                self.assertEqual(proposal["boundary"]["slot_id"],early_peer_slot)
                            self.assertTrue(proposal["preflight"]["pending"])
                            self.assertEqual(proposal["boundary"]["staging_slot"],"unit:TASK-003")
                        elif later_first:
                            later_first_slot=proposal["boundary"]["slot_id"]
                            self.assertNotIn(later_first_slot,(early_slot,early_peer_slot,writer_slot))
                            self.assertIsNone(proposal["boundary"]["staging_slot"])
                            self.assertEqual(proposal["preflight"]["pending"],[])
                        elif post_unit:
                            if attempt==1:
                                post_slot=proposal["boundary"]["slot_id"]
                                self.assertNotIn(post_slot,(early_slot,writer_slot))
                                if later_peer:
                                    self.assertNotIn(post_slot,(later_first_slot,early_peer_slot))
                            else:
                                self.assertEqual(proposal["boundary"]["slot_id"],post_slot)
                            self.assertIsNone(proposal["boundary"]["staging_slot"])
                            self.assertEqual(proposal["preflight"]["pending"],[])
                        elif attempt==1:
                            writer_slot=proposal["boundary"]["slot_id"]
                            self.assertNotEqual(writer_slot,early_slot)
                        else:
                            self.assertEqual(proposal["boundary"]["slot_id"],writer_slot)
                    if harness_post_retry and stage=="TESTING":
                        if attempt==1:
                            first_post=(proposal["boundary"]["slot_id"],persisted["testing"]["cycle"])
                        else:
                            self.assertEqual((proposal["boundary"]["slot_id"],persisted["testing"]["cycle"]),first_post)
                            self.assertIsNone(proposal["boundary"]["staging_slot"])
                            # A clean interpreter must independently reproduce
                            # the exact retry proposal before arm.
                            probe=save(prefix+"prepare-request.json",request)
                            proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                                "--root",str(root),"--state",state_ref,"--phase","core-prepare",
                                "--core-request",probe["ref"]],capture_output=True,text=True,timeout=60)
                            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                            self.assertEqual(json.loads(proc.stdout)["boundary"],proposal["boundary"])
                    for key in ("readiness",) if review else ("baseline", "preflight"):
                        request[key] = save(prefix+key+".json", proposal[key])
                    boundary = dict(proposal["boundary"])
                    boundary.update({key: request[key] for key in ("readiness",) if review})
                    if not review:
                        boundary.update(baseline=request["baseline"], preflight=request["preflight"])
                    active = save(prefix+"boundary.json", boundary)
                    request["boundary"] = active
                    armed = publish_update(root, state_ref, before["sha256"], "review-arm" if review else "arm", request)
                    if flex_retry and stage == "TESTING" and visits[stage] == 2:
                        observe("armed")
                    if index_refusal:
                        original = (root / state_ref).read_bytes()
                        try:
                            publish_update(root, state_ref, sha256(original), "index-result", {})
                        except CheckError as error:
                            return str(error), original, (root / state_ref).read_bytes()
                        self.fail("protected indexing accepted an unprofiled boundary")
                    if schedule_retry and stage==("PRE_IMPLEMENT_TESTING" if schedule_retry is True else "IMPLEMENTATION"):
                        # PRE-O-015 (REQ-012, VP-013): ordered reserved early retry; unprofiled (B3 off) staged workflow.
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        claim=save(prefix+"claim.json",{"contract": CLAIM,"workflow_id":workflow,"boundary":active,
                                   "dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        publish_update(root,state_ref,armed["state_sha256"],"claim",{"boundary":active,"claim":claim})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        save(lifecycle_ref(workflow,active,"vetoed"),{"contract":"knowledge-core-native-veto/v1",
                            "workflow_id":workflow,"boundary":active,"claim":claim,"dispatch_id":did,"role":agent,
                            "state":stage,"owner":owner,"tool_call_id":"call","index":0,"reason":"fixture E unsuccessful"})
                        d=save(prefix+"veto-diagnostic.json",no_start(root,persisted,{})["diagnostic"])
                        r=save(prefix+"veto-resolution.json",no_start(root,persisted,{"diagnostic":d})["resolution"])
                        before=save(state_ref,persisted)
                        publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":d,"resolution":r})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        def attempt_of(dispatch_id):
                            copy_dispatch=copy.deepcopy(dispatch);copy_dispatch["dispatch_id"]=dispatch_id
                            return prepare(root,persisted,{"dispatch":save(folder+dispatch_id+"-dispatch.json",copy_dispatch),
                                                           "allowed_paths":request["allowed_paths"]})["boundary"]
                        if schedule_retry=="writer":
                            # VP-013: W resolved unsuccessfully; a W retry and an earlier dispatch after W are refused.
                            with self.assertRaisesRegex(CheckError,"Scheduled retry requires reserved earlier ID or explicit reapproval"):
                                attempt_of("implementation-1-2")
                            with self.assertRaisesRegex(CheckError,"Earlier dispatch after writer deadline"):
                                attempt_of("pre_implement_testing-1-2")
                            return
                        reserved=attempt_of("pre_implement_testing-1-2")
                        self.assertEqual(reserved["attempt"],2)
                        self.assertNotIn("retry_reservation",reserved)
                        with self.assertRaisesRegex(CheckError,"Scheduled retry requires reserved earlier ID or explicit reapproval|has no reservation; reserve PRE retries"):
                            attempt_of("pre_implement_testing-unreserved-retry")
                        return
                    if recovery_cancel and stage=="IMPLEMENTATION":
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if stop_fence:
                            from knowledge_recovery import stop_fence_ref
                            from check_knowledge_targets import canonical_digest as stop_history_digest
                            snapshot=(root/state_ref).read_bytes()
                            kstop=persisted["execution"]["project_knowledge"]
                            confirmation=save(prefix+"user-stop-confirmation.json",{
                                "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                                "workflow_id":workflow,"decision":"cancel",
                                "from_state":"IMPLEMENTATION","state_sha256":sha256(snapshot),
                                "history_digest":stop_history_digest(persisted["history"]),
                                "intent":kstop["intent"],"boundary":active,"claim":None,
                                "native_owner":owner,"owner_epoch":boundary.get("owner_epoch"),
                                "user_message":"User explicitly requests cancellation and retained mutation review"})
                            stop_request={"boundary":active,"confirmation":confirmation}
                            stopped=publish_update(root,state_ref,sha256(snapshot),"request-stop",stop_request)
                            self.assertEqual(stopped["outcome"],"stop_fenced")
                            self.assertFalse(stopped["release_authorized"])
                            self.assertEqual((root/state_ref).read_bytes(),snapshot)
                            self.assertEqual(stopped["stop_fence"]["ref"],stop_fence_ref(workflow))
                            self.assertEqual(recovery_status(root,persisted)["stop_fence"],stopped["stop_fence"])
                            repeated=publish_update(root,state_ref,sha256(snapshot),"request-stop",stop_request)
                            self.assertEqual(repeated["outcome"],"already_fenced")
                            changed=save(prefix+"changed-stop-confirmation.json",{
                                **json.loads((root/confirmation["ref"]).read_text(encoding="utf-8")),
                                "user_message":"Conflicting stop declaration"})
                            with self.assertRaisesRegex(CheckError,"Conflicting immutable stop fence"):
                                publish_update(root,state_ref,sha256(snapshot),"request-stop",
                                               {"boundary":active,"confirmation":changed})
                        diag=save(prefix+"no-start.json",{"contract":"knowledge-core-no-start/v1","workflow_id":workflow,
                            "boundary":active,"dispatch_id":did,"outcome":"not_started","source":"cooperating-dispatch-owner","reason":"fixture never dispatched"})
                        recovery=no_start(root,persisted,{"diagnostic":diag})["resolution"]
                        if b2_profile:
                            self.assertEqual(recovery["contract"],"knowledge-core-resolution/v2")
                            self.assertEqual(recovery["return_disposition"],"not_delivered")
                        resolution=save(prefix+"recovery-resolution.json",recovery)
                        before=save(state_ref,persisted)
                        publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":diag,"resolution":resolution})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":"verified no-start fixture"}
                        ordinary_update(ordinary,"recovery-blocker")
                        with self.assertRaises(CheckError):
                            advance("blocked","BLOCKED")
                        if stop_fence:
                            replay=copy.deepcopy(dispatch)
                            replay["dispatch_id"]=did+"-forbidden-retry"
                            retry_ref=save(prefix+"forbidden-retry-dispatch.json",replay)
                            with self.assertRaisesRegex(CheckError,"stop fence"):
                                prepare(root,persisted,{"dispatch":retry_ref,
                                                        "allowed_paths":request["allowed_paths"]})
                        advance("blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(historical(root,persisted)["resolution_count"],2)
                        return
                    claim = save(prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                        "boundary": active, "dispatch_id": did, "intent_digest": req["intent"]["sha256"]})
                    publish_update(root, state_ref, armed["state_sha256"], "claim", {"boundary": active, "claim": claim})
                    if stop_claimed and stage=="IMPLEMENTATION":
                        from knowledge_recovery import stop_fence_ref
                        from check_knowledge_targets import canonical_digest as stop_history_digest
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        original=(root/state_ref).read_bytes()
                        kstop=persisted["execution"]["project_knowledge"]
                        fields={
                            "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                            "workflow_id":workflow,"decision":"cancel",
                            "from_state":stage,"state_sha256":sha256(original),
                            "history_digest":stop_history_digest(persisted["history"]),
                            "intent":kstop["intent"],"boundary":active,
                            "claim":claim,"native_owner":owner,
                            "owner_epoch":boundary.get("owner_epoch"),
                            "user_message":"Explicit user cancellation; retain claimed active execution"
                        }
                        for label,overrides in (("stale-state",{"state_sha256":"0"*64}),
                                                ("stale-epoch",{"owner_epoch":-1})):
                            invalid=save(prefix+label+"-stop.json",{**fields,**overrides})
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,sha256(original),"request-stop",
                                               {"boundary":active,"confirmation":invalid})
                            self.assertEqual((root/state_ref).read_bytes(),original)
                        wrong=save(prefix+"wrong-owner-stop.json",{**fields,"native_owner":"f"*64})
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,sha256(original),"request-stop",
                                           {"boundary":active,"confirmation":wrong})
                        self.assertEqual((root/state_ref).read_bytes(),original)
                        confirmation=save(prefix+"claimed-stop-confirmation.json",fields)
                        def recover_crashed_stop_lock(label):
                            script=("import os,sys,json; from pathlib import Path; "
                                    "sys.path.insert(0,sys.argv[1]); "
                                    "from runtime_state_publication import state_lock; "
                                    "lock=state_lock(Path(sys.argv[2])/sys.argv[3],sys.argv[4],"
                                    "operation='request-stop',boundary=json.loads(sys.argv[5])); "
                                    "lock.__enter__(); os._exit(0)")
                            child=subprocess.run([sys.executable,"-c",script,str(REPO_ROOT/".agents/scripts"),
                                str(root),state_ref,sha256(original),json.dumps(active)],
                                capture_output=True,text=True)
                            self.assertEqual(child.returncode,0,child.stdout+child.stderr)
                            evidence=save(prefix+label+"-stop-lock.json",retained_lock(root,persisted,{})["diagnostic"])
                            recovered=publish_update(root,state_ref,sha256(original),"recover-lock",{"diagnostic":evidence})
                            self.assertEqual(recovered["outcome"],"publication_lock_recovered")
                            self.assertEqual((root/state_ref).read_bytes(),original)
                        recover_crashed_stop_lock("before")
                        self.assertFalse((root/stop_fence_ref(workflow)).exists())
                        stop_request=save(prefix+"claimed-stop-request.json",
                                          {"boundary":active,"confirmation":confirmation})
                        proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                            "--root",str(root),"--state",state_ref,"--phase","activation-publish",
                            "--publish-operation","request-stop",
                            "--expected-state-sha256",sha256(original),
                            "--core-request",stop_request["ref"]],
                            capture_output=True,text=True,encoding="utf-8")
                        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                        stopped=json.loads(proc.stdout)
                        self.assertEqual(stopped["outcome"],"stop_fenced")
                        self.assertEqual(stopped["stop_fence"]["ref"],stop_fence_ref(workflow))
                        self.assertFalse(stopped["release_authorized"])
                        self.assertFalse(stopped["successor_authorized"])
                        self.assertEqual((root/state_ref).read_bytes(),original)
                        same=publish_update(root,state_ref,sha256(original),"request-stop",
                                            {"boundary":active,"confirmation":confirmation})
                        self.assertEqual(same["outcome"],"already_fenced")
                        fence_bytes=(root/stopped["stop_fence"]["ref"]).read_bytes()
                        recover_crashed_stop_lock("after")
                        self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                        self.assertEqual(recovery_status(root,persisted)["status"],"unknown")
                        admission=save(lifecycle_ref(workflow,active,"admitted"),{
                            "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                            "boundary":active,"claim":claim,"dispatch_id":did,
                            "role":agent,"state":stage,"owner":owner,
                            "tool_call_id":did,"index":0})
                        start=save(lifecycle_ref(workflow,active,"started"),{
                            "contract":"knowledge-core-native-start/v1","admission":admission,
                            "child_id":did,"session_sha256":"b"*64})
                        native=recovery_status(root,persisted)
                        self.assertEqual(native["status"],"started")
                        self.assertEqual(native["stop_recovery_assessment"]["route"],
                                         "retain_fence_until_verified_cessation")
                        self.assertEqual(native["stop_fence"],stopped["stop_fence"])
                        replay=publish_update(root,state_ref,sha256(original),"request-stop",
                                              {"boundary":active,"confirmation":confirmation})
                        self.assertEqual(replay["outcome"],"already_fenced")
                        self.assertEqual(replay["stop_fence"],stopped["stop_fence"])
                        self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                        self.assertFalse(native["stop_recovery_assessment"]["release_authorized"])
                        self.assertFalse(native["stop_recovery_assessment"]["successor_authorized"])
                        if stop_native_terminal:
                            # A signed cooperating terminal and exact unchanged
                            # Git baseline make an interrupted resolution possible.
                            # Stop authority still cannot bypass W03 reconciliation
                            # or turn partial work into accepted delivery.
                            terminal=save(lifecycle_ref(workflow,active,"terminal"),{
                                "contract":"knowledge-core-native-terminal/v1",
                                "admission":admission,"started":start,"child_id":did,
                                "session_sha256":"b"*64,"status":"aborted"})
                            observed=recovery_status(root,persisted)
                            self.assertEqual(observed["status"],"aborted")
                            self.assertEqual(observed["stop_fence"],stopped["stop_fence"])
                            replay=publish_update(root,state_ref,sha256(original),"request-stop",
                                                  {"boundary":active,"confirmation":confirmation})
                            self.assertEqual(replay["outcome"],"already_fenced")
                            self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                            with self.assertRaises(CheckError):
                                advance("implementation_ready","TESTING")
                            # The original cancel intent remains fenced even
                            # after native terminal; no inferred release.
                            self.assertEqual(kstop["outstanding_boundary"],active)
                            self.assertEqual(kstop["dispatch_claim"],claim)
                            self.assertEqual((root/state_ref).read_bytes(),original)
                            # Exercise the actual interrupted publisher before terminal
                            # cancellation. No ordinary delivery may be manufactured.
                            with self.assertRaises(CheckError):
                                retained_binding(root,persisted,{})
                            outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                            if stop_partial:
                                from knowledge_core import pointer as debt_pointer
                                intent_value=debt_pointer(root,workflow,kstop["intent"])
                                source_path=root/source
                                ws.write(source,"retained partial stop mutation")
                                changed_bytes=source_path.read_bytes()
                                with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                                    interrupted(root,persisted,{})
                                partial=save(prefix+"stop-partial.json",partial_mutation(root,persisted,{})["diagnostic"])
                                recorded=publish_update(root,state_ref,sha256(original),"record-partial",{"diagnostic":partial})
                                self.assertEqual(recorded["outcome"],"partial_mutation_recorded")
                                persisted=json.loads((root/state_ref).read_bytes())
                                held_bytes=(root/state_ref).read_bytes()
                                observed=recovery_status(root,persisted)
                                self.assertEqual(observed["partial_recovery"],partial)
                                self.assertEqual(observed["stop_fence"],stopped["stop_fence"])
                                self.assertEqual(observed["stop_recovery_assessment"]["route"],"reconcile_recorded_partial_mutation")
                                self.assertFalse(observed["stop_recovery_assessment"]["release_authorized"])
                                self.assertFalse(observed["stop_recovery_assessment"]["successor_authorized"])
                                self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                                self.assertEqual(persisted["execution"]["project_knowledge"]["intent"],kstop["intent"])
                                self.assertTrue(intent_value["enabled"])
                                self.assertTrue(knowledge_paths)
                                for path in knowledge_paths:
                                    self.assertNotIn(path,json.loads((root/partial["ref"]).read_bytes())["changed_paths"])
                                with self.assertRaises(CheckError):
                                    interrupted(root,persisted,{"retained_disposition":{"ref":"invalid","sha256":"0"*64}})
                                with self.assertRaises(CheckError):
                                    retained_binding(root,persisted,{})
                                with self.assertRaises(CheckError):
                                    advance("cancelled","CANCELLED")
                                self.assertEqual((root/state_ref).read_bytes(),held_bytes)
                                retained=save(prefix+"stop-retained-disposition.json",
                                    interrupted(root,persisted,{})["retained_disposition"])
                                diagnostic=save(prefix+"stop-retained-interrupted.json",
                                    interrupted(root,persisted,{"retained_disposition":retained})["diagnostic"])
                                resolved=save(prefix+"stop-retained-resolution.json",
                                    interrupted(root,persisted,{"diagnostic":diagnostic,
                                                               "retained_disposition":retained})["resolution"])
                                request={"diagnostic":diagnostic,"resolution":resolved,
                                         "retained_disposition":retained}
                                committed=publish_update(root,state_ref,sha256(held_bytes),"interrupted",request)
                                self.assertFalse(committed["ordinary_success"])
                                persisted=json.loads((root/state_ref).read_bytes())
                                self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                                self.assertEqual(source_path.read_bytes(),changed_bytes)
                                self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                                ordinary=copy.deepcopy(persisted)
                                ordinary["execution"]["blocker"]={"resume_target":stage,
                                    "reason":"retained partial cancellation fixture"}
                                ordinary_update(ordinary,"stop-retained-blocker")
                                advance("blocked","BLOCKED",recovery_resolution=resolved)
                                advance("cancelled","CANCELLED")
                                self.assertEqual(persisted["status"],"cancelled")
                                self.assertEqual(historical(root,persisted)["resolution_count"],2)
                                terminal_bytes=(root/state_ref).read_bytes()
                                release=save(prefix+"stop-retained-release.json",
                                    retained_binding(root,persisted,{})["diagnostic"])
                                ws.write(source,"changed after retained disposition")
                                with self.assertRaisesRegex(CheckError,"Retained workspace changed"):
                                    retained_binding(root,persisted,{})
                                self.assertEqual((root/state_ref).read_bytes(),terminal_bytes)
                                source_path.write_bytes(changed_bytes)
                                self.assertEqual(retained_binding(root,persisted,{})["diagnostic"],
                                                 json.loads((root/release["ref"]).read_bytes()))
                                for outcome in ("binding_recovered","binding_already_recovered"):
                                    self.assertEqual(recover_binding(root,state_ref,sha256(terminal_bytes),
                                        {"diagnostic":release})["outcome"],outcome)
                                self.assertEqual((root/state_ref).read_bytes(),terminal_bytes)
                                self.assertIsNone(current_binding(root,workflow))
                                self.assertEqual(source_path.read_bytes(),changed_bytes)
                                # CR-02: release does not authorize a new baseline
                                # in this worktree, even after binding cleanup.
                                from knowledge_worktree import require_no_retained_cancellation
                                with self.assertRaisesRegex(CheckError,"Worktree quarantined by retained cancellation"):
                                    require_no_retained_cancellation(root,"successor")
                                self.assertEqual((root/state_ref).read_bytes(),terminal_bytes)
                                self.assertEqual(source_path.read_bytes(),changed_bytes)
                                return
                            diagnostic=save(prefix+"stop-interrupted.json",interrupted(root,persisted,{})["diagnostic"])
                            resolved=save(prefix+"stop-resolution.json",interrupted(root,persisted,{"diagnostic":diagnostic})["resolution"])
                            recovery_request={"diagnostic":diagnostic,"resolution":resolved}
                            committed=publish_update(root,state_ref,sha256(original),"interrupted",recovery_request)
                            self.assertFalse(committed["ordinary_success"])
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                            self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,sha256(original),"interrupted",recovery_request)
                            ordinary=copy.deepcopy(persisted)
                            ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"verified interrupted stop fixture"}
                            ordinary_update(ordinary,"stop-interrupted-blocker")
                            advance("blocked","BLOCKED",recovery_resolution=resolved)
                            advance("cancelled","CANCELLED")
                            self.assertEqual(persisted["status"],"cancelled")
                            self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                            self.assertEqual(historical(root,persisted)["resolution_count"],2)
                            terminal_bytes=(root/state_ref).read_bytes()
                            release=save(prefix+"stop-terminal-release.json",retained_binding(root,persisted,{})["diagnostic"])
                            for outcome in ("binding_recovered","binding_already_recovered"):
                                self.assertEqual(recover_binding(root,state_ref,sha256(terminal_bytes),{"diagnostic":release})["outcome"],outcome)
                                self.assertEqual((root/state_ref).read_bytes(),terminal_bytes)
                            self.assertIsNone(current_binding(root,workflow))
                            return
                        with self.assertRaisesRegex(CheckError,"observed native terminal"):
                            interrupted(root,persisted,{})
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING")
                        # No native terminal, no core resolution or owner retirement.
                        self.assertEqual((root/state_ref).read_bytes(),original)
                        self.assertEqual(kstop["outstanding_boundary"],active)
                        self.assertEqual(kstop["dispatch_claim"],claim)
                        return
                    # Signed recovery modes stage their own unknown/started native chain below; a pre-recorded completed chain would hide it.
                    observation=None
                    if harness_lifecycle:
                        observation=harness_native(active,boundary,claim,
                            action="read" if review else "write",
                            action_path=verification if agent=="tester" else source,
                            late=harness_indexed_uncorrectable=="receipt" and stage=="IMPLEMENTATION")
                    elif active_v6 and not (owner_recovery and owner_recovery!="sealed" and not local_operator):
                        admission=save(lifecycle_ref(workflow,active,"admitted"),{
                            "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                            "boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,
                            "owner":owner,"tool_call_id":did,"index":0})
                        started=save(lifecycle_ref(workflow,active,"started"),{
                            "contract":"knowledge-core-native-start/v1","admission":admission,
                            "child_id":did,"session_sha256":"b"*64})
                        if not (owner_recovery=="sealed" and stage=="TESTING"):
                            save(lifecycle_ref(workflow,active,"terminal"),{
                                "contract":"knowledge-core-native-terminal/v1","admission":admission,
                                "started":started,"child_id":did,"session_sha256":"b"*64,"status":"failed" if (b3_infrastructure or (full_matrix and not success and review)) else "completed"})
                    if b3_infrastructure:
                        from knowledge_retry_policy import verified_state_view
                        from knowledge_infrastructure_evidence import CONTRACT
                        from knowledge_core import closed
                        from knowledge_retry_extension import CONTRACT as EXT, CONFIRMATION
                        import base64
                        self.assertEqual(stage,"PREPARE_CODEBASE")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        k=persisted["execution"]["project_knowledge"]
                        pending=verified_state_view(root,persisted)
                        self.assertEqual(pending["slots"][boundary["slot_id"]]["reserved"],1)
                        self.assertEqual(boundary["retry_reservation"]["category"],"initial" if attempt==1 else "infrastructure" if attempt==2 else "task_retry")
                        req_interrupt={}
                        if attempt==1:
                            observed=save(prefix+"infra-source.json",{"fixture":"independent provider outage before task work"})
                            statement={"contract":CONTRACT,"workflow_id":workflow,"authority":k["recovery_authority"],
                                "boundary":active,"claim":claim,"dispatch_id":did,"intent_digest":boundary["intent_digest"],
                                "native_owner":owner,"native_lifecycle":recovery_status(root,persisted)["native_lifecycle"],
                                "baseline":boundary["baseline"],"cause":"provider_unavailable","source_evidence":[observed],
                                "task_execution_absent":True,"workspace_unchanged":True,"transient":True}
                            def sign_infra(v):
                                encoded=base64.b64encode(canonical_bytes(v)).decode("ascii")
                                proc=subprocess.run(["node","-e",
                                    "const c=require('node:crypto'),fs=require('node:fs');const v=JSON.parse(fs.readFileSync(0,'utf8'));const key=c.createPrivateKey({key:Buffer.from(v.key,'base64'),format:'der',type:'pkcs8'});process.stdout.write(c.sign(null,Buffer.from(v.statement,'base64'),key).toString('base64'));"],
                                    input=json.dumps({"key":keys["priv"],"statement":encoded}),capture_output=True,text=True,check=True)
                                return {"statement":encoded,"signature":proc.stdout}
                            foreign=save(prefix+"foreign-infra.json",sign_infra({**statement,"dispatch_id":"foreign"}))
                            with self.assertRaises(CheckError):
                                interrupted(root,persisted,{"infrastructure_evidence":foreign})
                            proof=save(prefix+"infra.json",sign_infra(statement))
                            req_interrupt["infrastructure_evidence"]=proof
                            source_file=root/source
                            existed=source_file.exists()
                            original_source=source_file.read_bytes() if existed else None
                            ws.write(source,"unreconciled fixture mutation")
                            try:
                                with self.assertRaisesRegex(CheckError,"workspace delta"):
                                    interrupted(root,persisted,req_interrupt)
                            finally:
                                if existed:
                                    source_file.write_bytes(original_source)
                                else:
                                    source_file.unlink()
                        proposed=interrupted(root,persisted,req_interrupt)
                        req_interrupt["diagnostic"]=save(prefix+"interrupted.json",proposed["diagnostic"])
                        resolved=interrupted(root,persisted,req_interrupt)["resolution"]
                        resolution=save(prefix+"resolution.json",resolved)
                        req_interrupt["resolution"]=resolution
                        before=save(state_ref,persisted)
                        publish_update(root,state_ref,before["sha256"],"interrupted",req_interrupt)
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"interrupted",req_interrupt)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        view=verified_state_view(root,persisted)
                        slot=boundary["slot_id"]
                        self.assertEqual(view["slots"][slot]["executions"],attempt-1)
                        self.assertEqual(view["slots"][slot]["reserved"],0)
                        if attempt==1:
                            continue
                        if attempt==2:
                            k=persisted["execution"]["project_knowledge"]
                            records=closed(root,workflow,k)
                            retry=copy.deepcopy(dispatch);retry["dispatch_id"]="prep-third"
                            next_req={"dispatch":save(prefix+"third-dispatch.json",retry),"allowed_paths":[source]}
                            with self.assertRaisesRegex(CheckError,"max_execution_attempts"):
                                prepare(root,persisted,next_req)
                            ext={"contract":EXT,"workflow_id":workflow,"policy_digest":canonical_digest(k["retry_policy"]),
                                 "after":len(records),"history_digest":canonical_digest(records),"slot_id":slot,
                                 "role":agent,"intent_digest":boundary["intent_digest"],"dispatch_id":did,
                                 "previous_extension":None,"changes":{"max_execution_attempts":{"old":1,"new":2}},
                                 "reason":"synthetic explicit operator confirmation"}
                            ext["confirmation"]=save(prefix+"confirmation.json",{"contract":CONFIRMATION,"confirmed":True,"extension":copy.deepcopy(ext)})
                            ext_ref=save(prefix+"extension.json",ext)
                            before=save(state_ref,persisted)
                            publish_update(root,state_ref,before["sha256"],"extend-retry-budget",{"extension":ext_ref})
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,before["sha256"],"extend-retry-budget",{"extension":ext_ref})
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertEqual(verified_state_view(root,persisted)["slots"][slot]["executions"],1)
                            self.assertEqual(prepare(root,persisted,next_req)["boundary"]["attempt"],3)
                            continue
                        self.assertEqual(view["slots"][slot]["dispatches"],3)
                        self.assertEqual(view["slots"][slot]["executions"],2)
                        self.assertEqual(view["workflow_recovery"],2)
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"synthetic B3 recovery"}
                        ordinary_update(ordinary,"b3-recovery-blocker")
                        advance("preparation_blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],3)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],3)
                        (root/proof["ref"]).write_bytes(b"{}")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                        return
                    if owner_recovery and owner_recovery!="sealed" and local_operator:
                        self.assertEqual(stage,"PREPARE_CODEBASE")
                        family=self.local_claimed_family(root=root,ws=ws,save=save,workflow=workflow,folder=folder,
                            state_ref=state_ref,active=active,claim=claim,did=did,agent=agent,stage=stage,
                            source=source,dispatch=dispatch,status=owner_recovery)
                        persisted=family["persisted"]
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"local operator recovery fixture"}
                        ordinary_update(ordinary,"local-owner-recovery-blocker")
                        advance("preparation_blocked","BLOCKED",recovery_resolution=family["resolution"])
                        advance("cancelled","CANCELLED")
                        self.local_historical_audit(root=root,workflow=workflow,persisted=persisted,active=active,
                            declaration=family["declaration"],commit_path=family["commit_path"],historical=historical)
                        return
                    if owner_recovery and owner_recovery!="sealed":
                        self.assertEqual(stage,"PREPARE_CODEBASE")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(recovery_status(root,persisted)["status"],"unknown")
                        with self.assertRaisesRegex(CheckError,"observed native terminal"):
                            interrupted(root,persisted,{})
                        old="a"*64
                        parent=worker=None
                        if owner_recovery=="started":
                            admission=save(lifecycle_ref(workflow,active,"admitted"),{
                                "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                                "boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,
                                "owner":old,"tool_call_id":"call","index":0})
                            started=save(lifecycle_ref(workflow,active,"started"),{
                                "contract":"knowledge-core-native-start/v1","admission":admission,
                                "child_id":"child","session_sha256":"b"*64})
                            parent=save(folder+"core-parent-live.json",{"contract":"knowledge-core-parent/v1",
                                "workflow_id":workflow,"owner":old,"state":stage,"role":agent,"entry":"fixture",
                                "claim":claim,"boundary":active,"id":"child","session_sha256":"b"*64,"call_id":"call"})
                            worker=save(folder+"core-delegated-writer-live.json",{"contract":"knowledge-core-delegated-writer/v1",
                                "workflow_id":workflow,"parent_id":"child","child_id":"child.worker","parent_tool_call_id":"nested",
                                "claim":claim,"allowed_paths":[source]})
                        ws.write(source,"abandoned partial mutation\n")
                        observation=observe(root,persisted,{"new_owner":"e"*64})
                        self.assertEqual(observation["native_lifecycle"]["status"],owner_recovery)
                        self.assertEqual(len(observation["markers"]),2 if parent else 0)
                        external=save(folder+"supervisor-evidence.json",{"fixture":"independent cessation source"})
                        statement={**observation,"reason":"fixture supervisor retired original execution",
                                   "cessation_evidence":[external],"all_execution_stopped":True,"restart_prevented":True}
                        def sign(v):
                            import base64
                            encoded=base64.b64encode(canonical_bytes(v)).decode("ascii")
                            proc=subprocess.run(["node","-e",
                                "const c=require('node:crypto'),fs=require('node:fs');const v=JSON.parse(fs.readFileSync(0,'utf8'));const key=c.createPrivateKey({key:Buffer.from(v.key,'base64'),format:'der',type:'pkcs8'});process.stdout.write(c.sign(null,Buffer.from(v.statement,'base64'),key).toString('base64'));"],
                                input=json.dumps({"key":keys["priv"],"statement":encoded}),capture_output=True,text=True,check=True)
                            return {"statement":encoded,"signature":proc.stdout}
                        proof_value=sign(statement)
                        proof=save(folder+"retirement.json",proof_value)
                        before=save(state_ref,persisted)
                        with self.assertRaisesRegex(CheckError,"baseline restoration"):
                            publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":proof})
                        (root/source).unlink()
                        bad=save(folder+"bad-signature.json",{**proof_value,"signature":"A"*86+"=="})
                        with self.assertRaisesRegex(CheckError,"signature rejected"):
                            publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":bad})
                        wrong=save(folder+"wrong-signed.json",sign({**statement,"old_owner":"c"*64}))
                        with self.assertRaisesRegex(CheckError,"differs from actual"):
                            publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":wrong})
                        self.assertEqual(current_binding(root,workflow)["session_sha256"],old)
                        with patch("knowledge_owner_recovery.cleanup",side_effect=OSError("fixture crash")):
                            # Post-CAS cleanup crash is committed and reported as cleanup_pending (baseline publish contract).
                            crashed=publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":proof})
                        self.assertEqual(crashed["outcome"],"owner_recovered")
                        self.assertTrue(crashed["cleanup_pending"])
                        self.assertEqual(crashed["publication_status"],"committed")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(current_binding(root,workflow)["session_sha256"],"e"*64)
                        self.assertEqual(current_binding(root,workflow,raw=True)["session_sha256"],old)
                        if parent:
                            self.assertTrue((root/parent["ref"]).exists())
                        before=save(state_ref,persisted)
                        published=publish_update(root,state_ref,before["sha256"],"recover-owner-cleanup",{"retirement":proof})
                        self.assertEqual(published["outcome"],"owner_recovery_cleanup")
                        if parent:
                            self.assertFalse((root/parent["ref"]).exists())
                            self.assertFalse((root/worker["ref"]).exists())
                        self.assertFalse((root/lifecycle_ref(workflow,active,"terminal")).exists())
                        k=persisted["execution"]["project_knowledge"]
                        resolution=k["boundary_history"][-1]
                        value=json.loads((root/resolution["ref"]).read_text(encoding="utf-8"))
                        self.assertEqual(value["native_lifecycle"]["status"],owner_recovery)
                        self.assertEqual(value["external_cessation"],proof)
                        self.assertIsNone(value["return"])
                        self.assertEqual(k["results"],[])
                        idle={**observe(root,persisted,{"new_owner":"f"*64}),"reason":"fixture idle owner retirement",
                              "cessation_evidence":[external],"all_execution_stopped":True,"restart_prevented":True}
                        recycled=save(folder+"recycled-owner.json",sign({**idle,"new_owner":old}))
                        before=save(state_ref,persisted)
                        with self.assertRaisesRegex(CheckError,"Expected distinct actual new main session path digest"):
                            publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":recycled})
                        idle_proof=save(folder+"idle-retirement.json",sign(idle))
                        self.assertEqual(publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":idle_proof})["outcome"],"owner_recovered")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(current_binding(root,workflow)["session_sha256"],"f"*64)
                        retry=copy.deepcopy(dispatch);retry["dispatch_id"]="prep-retry"
                        retry_ref=save(folder+"retry-dispatch.json",retry)
                        attempt=prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source]})["boundary"]
                        self.assertEqual(attempt["attempt"],2)
                        self.assertEqual(attempt["native_owner"],"f"*64)
                        self.assertEqual(attempt["owner_epoch"],2)
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"signed retirement fixture"}
                        ordinary_update(ordinary,"owner-recovery-blocker")
                        advance("preparation_blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],1)
                        terminal_state=save(state_ref,persisted)
                        diag=save(folder+"retired-binding.json",retained_binding(root,persisted,{})["diagnostic"])
                        self.assertEqual(publish_update(root,state_ref,terminal_state["sha256"],"recover-binding",{"diagnostic":diag})["outcome"],"binding_recovered")
                        # CR-001: this signed branch returns early, so the end-of-run full CLI never runs for it.
                        # Run the actual full validator and knowledge verify on this valid signed CANCELLED
                        # terminal state before the destructive tamper assertions below.
                        terminal_validator=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/validate_runtime_state.py"),"--root",str(root),"--state",state_ref],capture_output=True,text=True)
                        self.assertEqual(terminal_validator.returncode,0,terminal_validator.stdout+terminal_validator.stderr)
                        terminal_verify=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),"--root",str(root),"--state",state_ref,"--phase","verify"],capture_output=True,text=True)
                        self.assertEqual(terminal_verify.returncode,0,terminal_verify.stdout+terminal_verify.stderr)
                        print("SIGNED_TERMINAL_CLI owner_recovery=%s validate_exit=%d verify_exit=%d validate_out=%r verify_out=%r"%(
                            owner_recovery,terminal_validator.returncode,terminal_verify.returncode,
                            terminal_validator.stdout.strip()[-200:],terminal_verify.stdout.strip()[-200:]),file=sys.stderr)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],1)
                        from knowledge_owner_recovery import snapshot_ref
                        authority_ref=persisted["execution"]["project_knowledge"]["recovery_authority"]
                        authority_value=json.loads((root/authority_ref["ref"]).read_text(encoding="utf-8"))
                        for kind,digest in (("binding",authority_value["binding_sha256"]),
                                            ("state",statement["state_sha256"]),
                                            ("state",idle["state_sha256"])):
                            target=root/snapshot_ref(workflow,kind,digest)["ref"]
                            original_bytes=target.read_bytes()
                            target.write_bytes(b"{}")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                            target.write_bytes(original_bytes)
                            self.assertEqual(historical(root,persisted)["resolution_count"],1)
                        (root/proof["ref"]).write_bytes(b"{}")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                        return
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
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"index-result",{"return":raw,"ordinary_evidence":ordinary,"acceptance":checker_ref})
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
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],4 if review else 2)
                        return
                    changed = []
                    if success and not review and not static_reuse and not (stage=="TESTING" and (reject_artifact in (True,"dependency","projection") or sealed_recovery or owner_recovery=="sealed")):
                        target = verification if agent == "tester" else (
                            remediation_source if expand_scope and stage=="REMEDIATION" else source)
                        if logical_staging and stage=="IMPLEMENTATION" and not (early_unit or early_peer):
                            target=(later_source if later_first or later_peer else
                                    source if logical_staging=="skip_frontier" and post_unit else expanded_source)
                        ws.write(target, did+"\n")
                        changed = [target]
                        if capture=="greenfield" and stage=="IMPLEMENTATION" and not (early_unit or early_peer or post_unit):
                            ws.write(INDEX,INDEX_HEAD+f"| {REFUND} | {doc} | {sources} |\n")
                            ws.write(doc,f"# Refund fixture\n\nChange {workflow}. [history](../../../.agents/plans/b07/)\n")
                            changed+=knowledge_paths
                    if logical_staging=="shared" and stage=="IMPLEMENTATION" and not early_unit:
                        # Failed and successful writers both advance the shared file.
                        ws.write(source,did+" shared\n")
                        changed.append(source)
                    if (post_unit or early_peer) and not success:
                        # Failed successor changes actual shared bytes but
                        # cannot complete the unit or enlarge debt authority.
                        shared_path=(source if early_peer or logical_staging=="skip_frontier" else
                                     later_source if later_peer else expanded_source)
                        ws.write(shared_path,did+" failed shared\n")
                        changed.append(shared_path)
                    payload = build_result(root, workflow_id=workflow, dispatch_id=did, agent=agent,
                        executor_agent=agent, current_state=stage, variant=variant, proposed_event=event, changed_paths=changed)
                    payload["context_preflight"]["role_instruction"] = f".agents/agent_instructions/{agent}.md"
                    if harness_lifecycle:
                        payload["context_preflight"].update(resolved_model=MODEL,authoritative_gate=selected_gate(root,MODEL))
                    if variant == "implementer.prepare":
                        manifest = save(prefix+"manifest.json", {"targets": []}) if success else None
                        payload["result"] = {"codebase_preparation_manifest_ref": manifest["ref"] if manifest else None,
                            "compile_validation": {"commands": ["fixture compile"] if success else [],
                                                   "result": "passed" if success else "blocked", "mode": "executed"}}
                        if lifecycle and success:
                            compile=save(prefix+"compile.json",payload["result"]["compile_validation"])
                            identity={"path":plan,"sha256":intent["knowledge_intent"]["plan_digest"]}
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,"implementation_plan_ref":identity,
                                "entries":[{"surface_id":"fixture-surface","path":source,"signature":"fixture surface"}],"gaps":[],
                                "compile_validation_ref":{"path":compile["ref"],"plan_snapshot_ref":identity}})
                            payload["result"]["codebase_preparation_manifest_ref"]=manifest["ref"]
                    elif variant == "tester.pre":
                        manifest = save(prefix+"manifest.json", {"entries": []}) if success else None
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
                            report = save(prefix+"pre-report.json", {"status": "ready"}) if success else None
                        payload["result"] = {"pre_test_report": {"status": "ready" if success else ("failed" if lifecycle else "blocked"),
                            "cycle_token": token, "report_ref": report["ref"] if report else None,
                            "manifest_ref": manifest["ref"] if manifest else None}}
                    elif variant == "tester.verify":
                        # Non-lifecycle compatibility fixtures intentionally have no
                        # canonical implementation report or final report case rows.
                        case_results=[{"case_id":"VP-001","result":"passed","evidence_mode":"executed",
                                       "evidence_refs":[persisted["artifacts"]["implementation_report"]]}] if lifecycle else []
                        if tester_facade and success:
                            # Separate case evidence from the input/source-change
                            # pin, so POST probes exercise output dependencies.
                            post_case_evidence=save(prefix+"case-evidence.json",{"case_id":"VP-001","result":"passed"})
                            case_results[0]["evidence_refs"]=[post_case_evidence["ref"]]
                        if static_reuse:
                            if reuse_origin:
                                log=reuse_origin["log"]["ref"]
                                case_results.append({"case_id":reuse_case,"result":"passed","evidence_mode":"reused",
                                    "evidence_refs":[log],"origin_evidence_ref":log,
                                    "validity_rationale":"Verified exact original static execution"})
                            else:
                                run=subprocess.run([sys.executable,str(root/".agents/scripts/run_cached_check.py"),"--root",str(root),
                                    "--workflow-id",workflow,"--command",static_command,"--evidence-case-id",reuse_case,
                                    "--cycle-token",token,"--json"],capture_output=True,text=True,encoding="utf-8")
                                self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                                verdict=json.loads(run.stdout)
                                self.assertEqual(verdict["status"],"executed")
                                case_results.append({"case_id":reuse_case,"result":"passed","evidence_mode":"executed",
                                    "evidence_refs":[verdict["log_path"],verdict["execution_witness_ref"]]})
                        report = save(folder+"test-report.json",{"status":"passed","cycle_token":token,
                            "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                            "test_execution_plan_ref":folder+"test-plan.json",
                            "source_change_ref":persisted["artifacts"]["implementation_report"],
                            "testing_source_state":persisted["testing"]["source_state"],
                            "case_results":case_results,
                            "conclusion":{"result":"passed","blocking_failures":[]},"failures":[]}) if lifecycle else (
                                save(prefix+"test-report.json", {"status": "passed"}) if success else None)
                        if (harness_post_retry or full_matrix) and not success:
                            value=json.loads((root/report["ref"]).read_bytes())
                            value.update(status="blocked",case_results=[],
                                conclusion={"result":"blocked","blocking_failures":["fixture runner unavailable"]},
                                failures=[{"classification":"environment_or_tooling","probable_cause":"fixture runner unavailable"}])
                            report=save(report["ref"],value)
                        payload["result"] = {"test_report": {"status": "passed" if success else "blocked",
                            "cycle_token": token, "report_ref": report["ref"] if report else None}}
                    elif review:
                        payload["result"] = {"review_summary": {"assessment": "no blocking findings" if success else "block"},
                            "review_findings": [], "documentation_comment_findings": []}
                        if event=="findings_found":
                            payload["result"]["review_summary"]["assessment"]="needs changes"
                            payload["result"]["review_findings"]=[{"id":"CR-001","level":"High","title":"Fixture finding",
                                "issue_description":"fixture issue","side_effect":"fixture", "position":verification if remediation=="test" else (remediation_source if expand_scope else source),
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
                    if harness_indexed_uncorrectable and stage=="IMPLEMENTATION":
                        import knowledge_return_correction as correction
                        receipt_violation=harness_indexed_uncorrectable=="receipt"
                        if not receipt_violation:
                            malformed=copy.deepcopy(payload)
                            malformed.pop("executor_agent")
                            ret=save(ret["ref"],malformed)
                        code, checker, _=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],
                            result=ret["ref"],boundary_evidence=ordinary["ref"],context_observation=observation["ref"]),root)
                        self.assertNotEqual(code,0,checker)
                        self.assertEqual(checker["schema"]["outcome"],"valid" if receipt_violation else "invalid")
                        if receipt_violation:
                            self.assertIn("gate_read_after_work",str(checker))
                        acceptance=save(prefix+"invalid-acceptance.json",checker)
                        persisted=json.loads((root/state_ref).read_bytes())
                        indexed={"result_contract":"result-contract/v1","dispatch_id":did,"agent":agent,
                                 "variant":variant,"result_ref":ret["ref"],"acceptance_ref":acceptance["ref"]}
                        if not receipt_violation:
                            candidate=copy.deepcopy(persisted)
                            candidate["metadata"]["raw_context"]["agent_outputs"].append(indexed)
                            ordinary_update(candidate,"indexed-malformed-return")
                        request={"raw_return":ret,"ordinary_evidence":ordinary,
                            "context_observation":observation,"reason":"fixture receipt violation" if receipt_violation else "fixture indexed malformed return"}
                        before=(root/state_ref).read_bytes()
                        with self.assertRaises(CheckError) as refused:
                            correction.prepare(root,persisted,request)
                        self.assertEqual(refused.exception.code,
                            "correction_preflight_invalid" if receipt_violation else "correction_ineligible")
                        self.assertEqual((root/state_ref).read_bytes(),before)
                        proposal=correction.uncorrectable(root,persisted,request)
                        if receipt_violation:
                            self.assertNotIn("indexed_return",proposal["diagnostic"])
                        else:
                            self.assertEqual(proposal["diagnostic"]["indexed_return"]["entry"],indexed)
                        resolution=save(prefix+"uncorrectable-resolution.json",proposal["resolution"])
                        result=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),
                            "uncorrectable",{**request,"resolution":resolution})
                        self.assertFalse(result["ordinary_success"])
                        persisted=json.loads((root/state_ref).read_bytes())
                        if receipt_violation:
                            self.assertFalse(any(row.get("dispatch_id")==did for row in persisted["metadata"]["raw_context"]["agent_outputs"]))
                        else:
                            self.assertIn(indexed,persisted["metadata"]["raw_context"]["agent_outputs"])
                        self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                        candidate=copy.deepcopy(persisted)
                        candidate["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":request["reason"]}
                        ordinary_update(candidate,"uncorrectable-blocker")
                        advance("blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],2)
                        altered=copy.deepcopy(persisted)
                        if receipt_violation:
                            altered["metadata"]["raw_context"]["agent_outputs"].append(indexed)
                        else:
                            altered["metadata"]["raw_context"]["agent_outputs"][-1]["acceptance_ref"]=ret["ref"]
                        with self.assertRaisesRegex(CheckError,"Historical recovery contradicts ordinary result index"):
                            historical(root,altered)
                        expected=sha256((root/state_ref).read_bytes())
                        diagnostic=save(prefix+"terminal-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
                        self.assertEqual(recover_binding(root,state_ref,expected,{"diagnostic":diagnostic})["outcome"],"binding_recovered")
                        self.assertIsNone(harness_worktree.occupant_pointer(root))
                        return
                    if harness_lifecycle and not harness_post_retry and closure_unindexed!="default" and stage=="IMPLEMENTATION":
                        malformed=copy.deepcopy(payload)
                        malformed.pop("executor_agent")
                        original=save(ret["ref"],malformed)
                        persisted=json.loads((root/state_ref).read_bytes())
                        harness_correction(boundary,claim,observation,ret["ref"],canonical_bytes(payload),
                            (root/ret["ref"]).read_bytes(),ordinary=ordinary,original=original)
                        ret={"ref":ret["ref"],"sha256":sha256((root/ret["ref"]).read_bytes())}
                    code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                        boundary_evidence=ordinary["ref"],context_observation=observation["ref"] if observation else None), root)
                    self.assertEqual(code, 0, report)
                    acceptance = save(prefix+"acceptance.json", report)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    index_entry={"result_contract":"result-contract/v1","dispatch_id":did,"agent":agent,
                                 "variant":variant,"result_ref":ret["ref"],"acceptance_ref":acceptance["ref"]}
                    if harness_lifecycle and not harness_post_retry and not harness_indexed_uncorrectable and closure_unindexed!="default" and stage=="PRE_IMPLEMENT_TESTING":
                        # Artifact slots are orchestrator-owned; publish them
                        # before correction but do not index the ordinary return.
                        candidate=copy.deepcopy(persisted)
                        candidate["artifacts"]["pre_test_report"]=payload["result"]["pre_test_report"]["report_ref"]
                        candidate["artifacts"]["base_spec_test_manifest"]=payload["result"]["pre_test_report"]["manifest_ref"]
                        ordinary_update(candidate,"pre-correction-artifact-slots")
                        artifact=persisted["artifacts"]["pre_test_report"]
                        correct=(root/artifact).read_bytes()
                        malformed=correct.replace(b"    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed",
                            b"    - {artifact_id: A1, requirement_or_case_ids: [REQ-001, VP-001], observation: passed}")
                        self.assertNotEqual(malformed,correct)
                        (root/artifact).write_bytes(malformed)
                        if harness_correction_exhausted:
                            exhaust_pre_corrections(boundary,claim,observation,artifact,malformed)
                            return
                        harness_correction(boundary,claim,observation,artifact,correct,malformed)
                        # Both values are valid PRE observations. A valid
                        # grammar is insufficient after correction settlement.
                        tampered=correct.replace(b"observation: passed",b"observation: expected_red")
                        self.assertNotEqual(tampered,correct)
                        (root/artifact).write_bytes(tampered)
                        try:
                            before=(root/state_ref).read_bytes()
                            refused=stage_tool("close",expected=1)
                            self.assertIn("settled correction artifact identity",str(refused))
                            self.assertEqual((root/state_ref).read_bytes(),before)
                        finally:
                            (root/artifact).write_bytes(correct)
                    # Exercise unindexed positive tester settlement without a
                    # preliminary ordinary index CAS; failed returns stay indexed.
                    unindexed_b2=(closure_unindexed and b2_profile and success
                                  and (stage=="IMPLEMENTATION" or closure_unindexed=="all"))
                    unindexed_plain=(closure_unindexed=="default" and not b2_profile and success)
                    shortened_lane=unindexed_b2 or unindexed_plain
                    unindexed_finalization=(full_matrix and (agent=="tester" or review) and success) or shortened_lane
                    if not b2_profile and not unindexed_finalization:
                        persisted["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                    resolution_request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                    if observation:
                        resolution_request["context_observation"]=observation
                    if success and variant == "implementer.prepare":
                        persisted["artifacts"]["codebase_preparation_manifest"] = payload["result"]["codebase_preparation_manifest_ref"]
                    elif (success or lifecycle) and variant == "tester.pre":
                        persisted["artifacts"]["pre_test_report"] = payload["result"]["pre_test_report"]["report_ref"]
                        persisted["artifacts"]["base_spec_test_manifest"] = payload["result"]["pre_test_report"]["manifest_ref"]
                    elif (success or ((harness_post_retry or full_matrix) and stage=="TESTING")) and variant == "tester.verify":
                        persisted["artifacts"]["test_report"] = payload["result"]["test_report"]["report_ref"]
                    if agent == "tester" and success:
                        wrong_token = {**persisted, "execution": {**persisted["execution"],
                                       "dispatch_return": {"cycle_token": "superseded"}}}
                        # Missing native terminal must take precedence over the
                        # cycle-token check in the sealed owner-retirement lane.
                        expected_error=("Actual native terminal lifecycle is not established"
                                        if owner_recovery=="sealed" and stage=="TESTING"
                                        else "cycle token|Armed F token differs from open cycle"
                                        if flex_profile
                                        else "B3 pending tester cycle differs from allocated boundary"
                                        if b3_delivery or b4_planning else "cycle token")
                        with self.assertRaisesRegex((CheckError, ValueError), expected_error):
                            resolve(root, wrong_token, resolution_request)
                    if review and event!="blocked":
                        report_ptr = save(prefix+"review-report.json", payload["result"])
                        persisted["artifacts"]["review_report"] = report_ptr["ref"]
                        resolution_request["review_report"] = report_ptr
                    if active_v6:
                        # Publish ordinary index and artifact changes under the live CAS.
                        original_bytes=(root/state_ref).read_bytes()
                        if stage=="PREPARE_CODEBASE":
                            invalid=copy.deepcopy(persisted)
                            invalid["artifacts"]["test_report"]=prefix+"foreign-stage-output.json"
                            with self.assertRaisesRegex(CheckError,"cannot change artifact slot"):
                                publish_transition(root,state_ref,sha256(original_bytes),
                                    {"candidate":save(prefix+"wrong-stage-artifact.json",invalid)},update=True)
                            self.assertEqual((root/state_ref).read_bytes(),original_bytes)
                        publish_transition(root,state_ref,sha256(original_bytes),{"candidate":save(prefix+"ordinary-update.json",persisted)},update=True)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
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
                                original_knowledge=copy.deepcopy(persisted["execution"]["project_knowledge"])
                                original_outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                                for missing in (True,False):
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
                                        self.assertEqual(persisted["execution"]["project_knowledge"],original_knowledge)
                                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],original_outputs)
                                        self.assertNotIn("delivered_report",persisted["execution"]["dispatch_return"])
                                    finally:
                                        report_path.write_bytes(raw_report)
                                before=save(state_ref,persisted)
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
                            import io as close_io
                            from contextlib import redirect_stdout as close_stdout
                            def actual_close():
                                buffer=close_io.StringIO()
                                with close_stdout(buffer):
                                    code=close_impl.main(["close","--root",str(root),"--workflow-id",workflow,
                                        *(() if active_v6 else ("--candidate-v6",))])
                                return code,json.loads(buffer.getvalue())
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
                            self.assertEqual(committed_close["execution"]["project_knowledge"],original_knowledge)
                            self.assertEqual(committed_close["execution"]["dispatch_return"]["last_verdict"],"delivered")
                            close_pin=copy.deepcopy(committed_close["execution"]["dispatch_return"])
                            returned_at=committed_close["execution"]["stage_clock"]["returned_at"]
                        closed_stage=stage_tool("close")
                        self.assertTrue(closed_stage["delivered"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if tester_facade:
                            delivery=persisted["execution"]["dispatch_return"]
                            if b2_profile:
                                self.assertIn("delivery_revision",delivery)
                                self.assertNotIn("delivery_dependencies",delivery)
                            else:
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
                            self.assertFalse(b2_profile)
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
                        if harness_lifecycle:
                            # VP-026: real close telemetry must append exactly one
                            # record per transport token without affecting the seal.
                            self.assertTrue(closed_stage["telemetry"]["written"],closed_stage)
                            metrics=root/closed_stage["telemetry"]["path"]
                            metrics_bytes=metrics.read_bytes()
                            records=[json.loads(line) for line in metrics_bytes.splitlines()]
                            selected=[row for row in records if row["cycle_token"]==token]
                            self.assertEqual(len(selected),1)
                            self.assertEqual(selected[0]["phase"],stage)
                            self.assertEqual(selected[0]["outcome"],"delivered")
                            returned=persisted["execution"]["stage_clock"]["returned_at"]
                            seal=copy.deepcopy(persisted["execution"]["dispatch_return"]["delivered_report"])
                            repeated=stage_tool("close")
                            self.assertTrue(repeated["delivered"])
                            self.assertFalse(repeated["telemetry"]["written"])
                            self.assertEqual(metrics.read_bytes(),metrics_bytes)
                            persisted=json.loads((root/state_ref).read_bytes())
                            self.assertEqual(persisted["execution"]["stage_clock"]["returned_at"],returned)
                            self.assertEqual(persisted["execution"]["dispatch_return"]["delivered_report"],seal)
                            before_summary=(root/state_ref).read_bytes()
                            summary=stage_tool("summary")
                            self.assertEqual(summary["records"],len(records))
                            self.assertEqual(summary["invalid_lines"],0)
                            self.assertEqual((root/state_ref).read_bytes(),before_summary)
                        if b3_delivery:
                            summary=stage_tool("summary")
                            projection=summary["retry_accounting"][workflow]
                            current=next(x for x in projection["attempts"] if x["cycle_token"]==token)
                            self.assertEqual(current["dispatch_ordinal"],attempt)
                            self.assertEqual(current["settlement_category"],"pending")
                        sealed=persisted["execution"]["dispatch_return"]["delivered_report"]
                        self.assertEqual(sealed["sha256"],sha256((root/sealed["ref"]).read_bytes()))
                        self.assertEqual((root/(folder+"core-artifact-"+sealed["sha256"]+".bin")).read_bytes(),(root/sealed["ref"]).read_bytes())
                        before=save(state_ref,persisted)
                    if b2_profile and stage=="TESTING" and (sealed_recovery or owner_recovery=="sealed"):
                        block=persisted["execution"]["dispatch_return"]
                        revision=block["delivery_revision"]
                        from knowledge_delivery_revision import chain
                        original=chain(root,workflow,boundary,revision)[-1][1]
                        original_report=(root/original["snapshot"]["ref"]).read_bytes()
                        # No ordinary return has been delivered in this fixture.
                        for absent in (ret,ordinary,acceptance):
                            (root/absent["ref"]).unlink()
                        with self.assertRaisesRegex(CheckError,"contradicts no-start"):
                            no_start(root,persisted,{})
                        if owner_recovery=="sealed":
                            from knowledge_owner_recovery import observe
                            observation=observe(root,persisted,{"new_owner":"e"*64})
                            self.assertEqual(observation["native_lifecycle"]["status"],"started")
                            with self.assertRaisesRegex(CheckError,"observed native terminal"):
                                interrupted(root,persisted,{})
                            external=save(prefix+"cessation.json",{"fixture":"independent cessation"})
                            statement={**observation,"reason":"fixture owner retired before ordinary result",
                                "cessation_evidence":[external],"all_execution_stopped":True,"restart_prevented":True}
                            import base64
                            encoded=base64.b64encode(canonical_bytes(statement)).decode("ascii")
                            proc=subprocess.run(["node","-e",
                                "const c=require('node:crypto'),fs=require('node:fs');const v=JSON.parse(fs.readFileSync(0,'utf8'));const key=c.createPrivateKey({key:Buffer.from(v.key,'base64'),format:'der',type:'pkcs8'});process.stdout.write(c.sign(null,Buffer.from(v.statement,'base64'),key).toString('base64'));"],
                                input=json.dumps({"key":keys["priv"],"statement":encoded}),capture_output=True,text=True,check=True)
                            proof=save(prefix+"sealed-retirement.json",{"statement":encoded,"signature":proc.stdout})
                            with patch("knowledge_owner_recovery.cleanup",side_effect=OSError("fixture crash")):
                                # Post-CAS cleanup crash is committed and reported as cleanup_pending (baseline publish contract).
                                crashed=publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":proof})
                            self.assertEqual(crashed["outcome"],"owner_recovered")
                            self.assertTrue(crashed["cleanup_pending"])
                            self.assertEqual(crashed["publication_status"],"committed")
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            resolution=persisted["execution"]["project_knowledge"]["boundary_history"][-1]
                            before=save(state_ref,persisted)
                            for _ in range(2):
                                self.assertEqual(publish_update(root,state_ref,before["sha256"],"recover-owner-cleanup",
                                    {"retirement":proof})["outcome"],"owner_recovery_cleanup")
                            self.assertEqual(current_binding(root,workflow)["session_sha256"],"e"*64)
                        else:
                            with self.assertRaisesRegex(CheckError,"explicit ordinary return unavailability"):
                                interrupted(root,persisted,{})
                            recovery={"return_unavailable_reason":"fixture sealed report but ordinary result unavailable"}
                            terminal_path=root/lifecycle_ref(workflow,active,"terminal")
                            terminal_bytes=terminal_path.read_bytes()
                            terminal_path.unlink()
                            try:
                                with self.assertRaises(CheckError):
                                    interrupted(root,persisted,recovery)
                            finally:
                                terminal_path.write_bytes(terminal_bytes)
                            original_test=(root/verification).read_bytes()
                            try:
                                (root/verification).write_bytes(original_test+b"\nfixture delta")
                                with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                                    interrupted(root,persisted,recovery)
                            finally:
                                (root/verification).write_bytes(original_test)
                            recovery["diagnostic"]=save(prefix+"sealed-interrupted.json",interrupted(root,persisted,recovery)["diagnostic"])
                            resolution=save(prefix+"sealed-resolution.json",interrupted(root,persisted,recovery)["resolution"])
                            recovery["resolution"]=resolution
                            publish_update(root,state_ref,before["sha256"],"interrupted",recovery)
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            before=save(state_ref,persisted)
                            self.assertEqual(publish_update(root,state_ref,before["sha256"],"recover-lease",{"boundary":active})["outcome"],"lease_already_released")
                        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                        value=json.loads((root/resolution["ref"]).read_text(encoding="utf-8"))
                        self.assertEqual(value["return_disposition"],"not_delivered")
                        self.assertEqual(value["delivery_revision"],revision)
                        self.assertIsNone(value["return"])
                        self.assertEqual((root/original["snapshot"]["ref"]).read_bytes(),original_report)
                        ordinary_state=copy.deepcopy(persisted)
                        ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"sealed delivery recovery fixture"}
                        ordinary_update(ordinary_state,"sealed-recovery-blocker")
                        advance("testing_blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],3)
                        return
                    if b2_profile and stage=="TESTING" and reject_artifact=="projection":
                        from knowledge_return_rejection import proposal as reject_proposal
                        wrong=copy.deepcopy(payload)
                        wrong["result"]["test_report"]["report_ref"]=prefix+"wrong-report.json"
                        wrong_raw=save(prefix+"wrong-projection.json",wrong)
                        code,checker,_=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],result=wrong_raw["ref"],boundary_evidence=ordinary["ref"]),root)
                        self.assertEqual(code,0,checker)
                        wrong_checker=save(prefix+"wrong-projection-checker.json",checker)
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"index-result",{"return":wrong_raw,"ordinary_evidence":ordinary,"acceptance":wrong_checker})
                        rejection={"raw_return":wrong_raw,"ordinary_evidence":ordinary,"checker":wrong_checker,
                                   "correction_unavailable_reason":"fixture return references wrong report"}
                        diagnostic=reject_proposal(root,persisted,rejection)["diagnostic"]
                        self.assertEqual(diagnostic["code"],"tester_return_projection_mismatch")
                        self.assertEqual(diagnostic["projection_mismatches"][0]["field"],"report_ref")
                        rejection["diagnostic"]=save(prefix+"wrong-projection-diagnostic.json",diagnostic)
                        rejection["resolution"]=save(prefix+"wrong-projection-resolution.json",reject_proposal(root,persisted,rejection)["resolution"])
                        publish_update(root,state_ref,before["sha256"],"reject-return",rejection)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        ordinary_state=copy.deepcopy(persisted)
                        ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"fixture return projection mismatch"}
                        ordinary_update(ordinary_state,"wrong-projection-blocker")
                        advance("testing_blocked","BLOCKED",recovery_resolution=rejection["resolution"])
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],3)
                        return
                    if b2_profile and not unindexed_b2:
                        invalid=copy.deepcopy(persisted)
                        invalid["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                        with self.assertRaisesRegex(CheckError,"protected core result index"):
                            publish_transition(root,state_ref,before["sha256"],{"candidate":save(prefix+"forged-index.json",invalid)},update=True)
                        # Ordinary nested/direct worker records remain outside the core index.
                        noncore=copy.deepcopy(persisted)
                        worker={**index_entry,"dispatch_id":"worker-"+did,"agent":"worker","variant":"implementer.change"}
                        noncore["metadata"]["raw_context"]["agent_outputs"].append(worker)
                        publish_transition(root,state_ref,before["sha256"],{"candidate":save(prefix+"worker-index.json",noncore)},update=True)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                        noncore=copy.deepcopy(persisted)
                        noncore["metadata"]["raw_context"]["agent_outputs"].remove(worker)
                        publish_transition(root,state_ref,before["sha256"],{"candidate":save(prefix+"remove-worker-index.json",noncore)},update=True)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                        indexed=publish_update(root,state_ref,before["sha256"],"index-result",resolution_request)
                        self.assertEqual(indexed["outcome"],"result_indexed")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                        self.assertEqual(publish_update(root,state_ref,before["sha256"],"index-result",resolution_request)["outcome"],"result_already_indexed")
                        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                        if review and reject_artifact=="review":
                            from knowledge_return_rejection import proposal as reject_proposal
                            rejection={"raw_return":ret,"ordinary_evidence":ordinary,"checker":acceptance,
                                       "candidate":indexed["candidate"],"correction_unavailable_reason":"fixture review report mismatch"}
                            with self.assertRaisesRegex(CheckError,"No deterministic review artifact mismatch"):
                                reject_proposal(root,persisted,rejection)
                            (root/report_ptr["ref"]).write_bytes(canonical_bytes({"review_findings":[]}))
                            diagnostic=reject_proposal(root,persisted,rejection)["diagnostic"]
                            self.assertEqual(diagnostic["code"],"review_report_projection_mismatch")
                            self.assertEqual(diagnostic["rejected_candidate"],indexed["candidate"])
                            rejection["diagnostic"]=save(prefix+"review-artifact-diagnostic.json",diagnostic)
                            rejection["resolution"]=save(prefix+"review-artifact-resolution.json",reject_proposal(root,persisted,rejection)["resolution"])
                            old_cycle=persisted["execution"]["review_cycle"]
                            publish_update(root,state_ref,before["sha256"],"reject-return",rejection)
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertEqual(persisted["execution"]["review_cycle"],old_cycle)
                            ordinary_state=copy.deepcopy(persisted)
                            ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"fixture reviewer artifact mismatch"}
                            ordinary_update(ordinary_state,"review-artifact-blocker")
                            advance("blocked","BLOCKED",recovery_resolution=rejection["resolution"])
                            advance("cancelled","CANCELLED")
                            self.assertEqual(historical(root,persisted)["resolution_count"],4)
                            return
                        if stage=="TESTING" and reject_artifact in (True,"dependency"):
                            from knowledge_return_rejection import proposal as reject_proposal
                            block=persisted["execution"]["dispatch_return"]
                            original=block["delivery_revision"]
                            report_path=root/block["delivered_report"]["ref"]
                            original_raw=report_path.read_bytes()
                            req_reject={"raw_return":ret,"ordinary_evidence":ordinary,"checker":acceptance,
                                "candidate":indexed["candidate"],"correction_unavailable_reason":"fixture sealed artifact mismatch"}
                            with self.assertRaisesRegex(CheckError,"No deterministic sealed artifact mismatch"):
                                reject_proposal(root,persisted,req_reject)
                            report_path.write_bytes(original_raw+b" ")
                            with self.assertRaisesRegex(CheckError,"Mechanical correction remains available"):
                                reject_proposal(root,persisted,req_reject)
                            report_path.write_bytes(original_raw)
                            stale_proposal=resolve(root,persisted,resolution_request)
                            stale_request={**resolution_request,"receipt":save(prefix+"reject-race-receipt.json",stale_proposal["receipt"])}
                            stale_request["resolution"]=save(prefix+"reject-race-resolution.json",{**stale_proposal["resolution"],"receipt":stale_request["receipt"]})
                            stale_sha=before["sha256"]
                            if reject_artifact=="dependency":
                                dependency_path=root/persisted["artifacts"]["test_execution_plan"]
                                dependency_path.write_bytes(dependency_path.read_bytes()+b" ")
                            else:
                                altered=json.loads(original_raw)
                                altered["status"]="failed"
                                report_path.write_bytes(canonical_bytes(altered))
                            with self.assertRaisesRegex(CheckError,"exact current provisional candidate"):
                                reject_proposal(root,persisted,{key:value for key,value in req_reject.items() if key!="candidate"})
                            diagnostic=reject_proposal(root,persisted,req_reject)["diagnostic"]
                            self.assertEqual(diagnostic["category"],"artifact_mismatch")
                            self.assertEqual(diagnostic["rejected_candidate"],indexed["candidate"])
                            self.assertTrue(diagnostic["artifact_mismatches"])
                            req_reject["diagnostic"]=save(prefix+"artifact-rejection.json",diagnostic)
                            req_reject["resolution"]=save(prefix+"artifact-resolution.json",reject_proposal(root,persisted,req_reject)["resolution"])
                            result=publish_update(root,state_ref,stale_sha,"reject-return",req_reject)
                            self.assertEqual(result["outcome"],"return_rejected")
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertFalse(any(isinstance(e,dict) and e.get("dispatch_id")==did for e in persisted["metadata"]["raw_context"]["agent_outputs"]))
                            winner_sha=sha256((root/state_ref).read_bytes())
                            with self.assertRaises((CheckError,OSError)):
                                publish_update(root,state_ref,stale_sha,"commit",stale_request)
                            with self.assertRaises(CheckError):
                                reject_proposal(root,persisted,req_reject)
                            self.assertEqual(sha256((root/state_ref).read_bytes()),winner_sha)
                            # Retained rejection evidence, not mutable original aliases, is historical authority.
                            (root/ret["ref"]).write_bytes(b"overwritten ordinary alias")
                            ordinary_state=copy.deepcopy(persisted)
                            ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"fixture artifact rejection"}
                            ordinary_update(ordinary_state,"artifact-rejection-blocker")
                            advance("testing_blocked","BLOCKED",recovery_resolution=req_reject["resolution"])
                            advance("cancelled","CANCELLED")
                            self.assertEqual(historical(root,persisted)["resolution_count"],3)
                            return
                        if stage=="TESTING":
                            block=persisted["execution"]["dispatch_return"]
                            original=block["delivery_revision"]
                            report_path=root/block["delivered_report"]["ref"]
                            original_raw=report_path.read_bytes()
                            from knowledge_delivery_revision import chain
                            old=chain(root,workflow,json.loads((root/active["ref"]).read_text(encoding="utf-8")),original)[-1][1]
                            stale_proposal=resolve(root,persisted,resolution_request)
                            stale_request={**resolution_request,"receipt":save(prefix+"stale-receipt.json",stale_proposal["receipt"])}
                            stale_request["resolution"]=save(prefix+"stale-resolution.json",{**stale_proposal["resolution"],"receipt":stale_request["receipt"]})
                            stale_sha=before["sha256"]
                            # Ensure distinct bytes without changing the JSON projection.
                            report_path.write_bytes(original_raw+b" ")
                            revised={"ref":block["delivered_report"]["ref"],"sha256":sha256(report_path.read_bytes())}
                            correction={"report":revised,"supersedes":original,"correction_reason":"format normalization fixture"}
                            # A missing original snapshot or stale state must fail without changing eligibility.
                            snapshot_path=root/old["snapshot"]["ref"]
                            snapshot_path.unlink()
                            try:
                                with self.assertRaises((CheckError,OSError)):
                                    publish_update(root,state_ref,before["sha256"],"redeliver",correction)
                                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                            finally:
                                snapshot_path.write_bytes(original_raw)
                            with self.assertRaises((CheckError,OSError)):
                                publish_update(root,state_ref,"0"*64,"redeliver",correction)
                            result=publish_update(root,state_ref,before["sha256"],"redeliver",correction)
                            self.assertEqual(result["outcome"],"delivery_revised")
                            winner_sha=sha256((root/state_ref).read_bytes())
                            with self.assertRaises((CheckError,OSError)):
                                publish_update(root,state_ref,stale_sha,"commit",stale_request)
                            self.assertEqual(sha256((root/state_ref).read_bytes()),winner_sha)
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertEqual(persisted["execution"]["dispatch_return"]["cycle_token"],token)
                            self.assertEqual((root/old["snapshot"]["ref"]).read_bytes(),original_raw)
                            self.assertFalse(any(e.get("dispatch_id")==did for e in persisted["metadata"]["raw_context"]["agent_outputs"]))
                            before=save(state_ref,persisted)
                            self.assertEqual(publish_update(root,state_ref,before["sha256"],"redeliver",correction)["outcome"],"delivery_already_current")
                            self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            before=save(state_ref,persisted)
                            with self.assertRaises(CheckError):
                                resolve(root,persisted,resolution_request)
                            publish_update(root,state_ref,before["sha256"],"index-result",resolution_request)
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            before=save(state_ref,persisted)
                            second=persisted["execution"]["dispatch_return"]["delivery_revision"]
                            report_path.write_bytes(original_raw+b"  ")
                            second_request={"report":{"ref":revised["ref"],"sha256":sha256(report_path.read_bytes())},
                                            "supersedes":second,"correction_reason":"second format fixture"}
                            self.assertEqual(publish_update(root,state_ref,before["sha256"],"redeliver",second_request)["outcome"],"delivery_revised")
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            before=save(state_ref,persisted)
                            third=persisted["execution"]["dispatch_return"]["delivery_revision"]
                            report_path.write_bytes(original_raw+b"   ")
                            third_request={"report":{"ref":revised["ref"],"sha256":sha256(report_path.read_bytes())},
                                           "supersedes":third,"correction_reason":"excess correction fixture"}
                            try:
                                with self.assertRaisesRegex(CheckError,"correction budget exhausted"):
                                    publish_update(root,state_ref,before["sha256"],"redeliver",third_request)
                                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                            finally:
                                report_path.write_bytes(original_raw+b"  ")
                            publish_update(root,state_ref,before["sha256"],"index-result",resolution_request)
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            before=save(state_ref,persisted)
                        for replacement in ([],[{"result_contract":"result-contract/v1",**index_entry,"result_ref":"forged"}]):
                            invalid=copy.deepcopy(persisted)
                            invalid["metadata"]["raw_context"]["agent_outputs"]=replacement
                            with self.assertRaisesRegex(CheckError,"protected core result index"):
                                publish_transition(root,state_ref,before["sha256"],{"candidate":save(prefix+"mutated-index.json",invalid)},update=True)
                    if lifecycle and review and event!="blocked":
                        bad=save(prefix+"wrong-review-report.json",{"review_findings":[]})
                        wrong=copy.deepcopy(persisted)
                        if unindexed_finalization:
                            # Isolate the report-projection guard on a private
                            # comparison state; never publish this index.
                            if unindexed_b2:
                                from knowledge_result_lineage import ingest
                                wrong["metadata"]["raw_context"]["agent_outputs"]=ingest(root,persisted,resolution_request)["agent_outputs"]
                            else:
                                wrong["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                        review_comparison=copy.deepcopy(wrong)
                        wrong["artifacts"]["review_report"]=bad["ref"]
                        expected_error=("Reviewer report slot changed after provisional indexing"
                                        if b2_profile else "differs from actual structured return")
                        with self.assertRaisesRegex(CheckError,expected_error):
                            resolve(root,wrong,{**resolution_request,"review_report":bad},review=True)
                        if b2_profile:
                            # The original slot must still independently reject
                            # changed report bytes, not just a substituted path.
                            original_path=root/report_ptr["ref"]
                            original_raw=original_path.read_bytes()
                            try:
                                original_path.write_bytes((root/bad["ref"]).read_bytes())
                                bad_same_slot={"ref":report_ptr["ref"],"sha256":sha256(original_path.read_bytes())}
                                with self.assertRaisesRegex(CheckError,"differs from actual structured return"):
                                    resolve(root,review_comparison,{**resolution_request,"review_report":bad_same_slot},review=True)
                            finally:
                                original_path.write_bytes(original_raw)
                    if foreign_scope and stage=="IMPLEMENTATION":
                        foreign=root/"src/foreign.py"
                        foreign.parent.mkdir(parents=True,exist_ok=True)
                        foreign.write_bytes(b"foreign\n")
                        original=(root/state_ref).read_bytes()
                        try:
                            resolve(root,persisted,resolution_request,review=review)
                        except CheckError as error:
                            self.assertEqual(foreign.read_bytes(),b"foreign\n")
                            return str(error),original,(root/state_ref).read_bytes()
                        self.fail("settlement accepted a foreign out-of-scope change")
                    # Resolve a provisional copy solely for fixture comparison.
                    # Actual finalization must create its own checker/index.
                    comparison_state=persisted
                    if unindexed_finalization:
                        comparison_state=copy.deepcopy(persisted)
                        if unindexed_b2:
                            from knowledge_result_lineage import ingest as closure_ingest
                            projection=closure_ingest(root,persisted,resolution_request)
                            comparison_state["metadata"]["raw_context"]["agent_outputs"]=projection["agent_outputs"]
                        else:
                            comparison_state["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                    resolved = resolve(root, comparison_state, resolution_request, review=review)
                    if b2_profile and agent=="tester" and persisted["execution"]["dispatch_return"].get("delivery_revision"):
                        from knowledge_delivery_revision import chain
                        revision=chain(root,workflow,boundary,persisted["execution"]["dispatch_return"]["delivery_revision"])[-1][1]
                        self.assertEqual(resolved["receipt"]["stage_dependencies"],revision["dependencies"])
                        self.assertEqual(resolved["resolution"]["delivery_revision"],persisted["execution"]["dispatch_return"]["delivery_revision"])
                    resolution = dict(resolved["resolution"])
                    if not review:
                        resolution_request["receipt"] = save(prefix+"receipt.json", resolved["receipt"])
                        resolution["receipt"] = resolution_request["receipt"]
                    resolution_request["resolution"] = save(prefix+"resolution.json", resolution)
                    old_cycle=persisted["execution"]["review_cycle"]
                    profile_finalization=(success and stage=="IMPLEMENTATION"
                                          and (b1_profile or b2_profile or harness_lifecycle))
                    if shortened_lane or (full_matrix and (agent=="tester" or review)) or profile_finalization or (advisor_only and review) or (stop_indexed and stage=="IMPLEMENTATION"):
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
                                context_observation=observation["ref"] if observation else None),root)
                            self.assertNotEqual(legacy_code,0)
                            state_before=(root/state_ref).read_bytes()
                            if unindexed_b2:
                                with self.assertRaises(CheckError):
                                    publish_update(root,state_ref,before["sha256"],"index-result",
                                                   {"return":ret,"ordinary_evidence":ordinary,"acceptance":acceptance})
                                self.assertEqual((root/state_ref).read_bytes(),state_before)
                                from knowledge_return_rejection import checked_rejection
                                legacy_ref=save(prefix+"strict-shortened-checker.json",legacy_report)
                                with self.assertRaisesRegex(CheckError,"valid normalized schema"):
                                    checked_rejection(root,workflow,boundary,ret,ordinary,legacy_ref,fresh_normalized=True)
                                self.assertEqual((root/state_ref).read_bytes(),state_before)
                            if stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default"):
                                # W05b: raw reference only, exact canonical compile
                                # facts from the approved manifest; no inline duplicate.
                                shortened["result"]={k:v for k,v in shortened["result"].items()
                                                     if k!="compile_validation"}
                                shortened["result"]["compile_validation_ref"]=compile
                                ret=save(ret["ref"],shortened)
                        final_request={"boundary":active,"return":ret,"ordinary_evidence":ordinary}
                        if not unindexed_finalization:
                            final_request["acceptance"]=acceptance
                        if review and "review_report" in resolution_request:
                            final_request["review_report"]=resolution_request["review_report"]
                        if "context_observation" in resolution_request:
                            final_request["context_observation"]=resolution_request["context_observation"]
                        original_state=(root/state_ref).read_bytes()
                        original_index=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        # Before the first resolution the history key is absent;
                        # preparation may also precede any tester delivery.
                        original_history=copy.deepcopy(persisted["execution"]["project_knowledge"].get("boundary_history",[]))
                        original_delivery_present="dispatch_return" in persisted["execution"]
                        original_delivery=copy.deepcopy(persisted["execution"].get("dispatch_return"))
                        original_advisor=copy.deepcopy(persisted["execution"].get("advisor_reconciliation"))
                        if unindexed_finalization:
                            self.assertFalse(any(e.get("dispatch_id")==did for e in original_index))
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
                                from knowledge_finalization import journal_ref
                                self.assertFalse((root/journal_ref(workflow,active)).exists())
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
                            # RT-25: manifest repair must happen before journal
                            # preparation, under the same original claim and CAS.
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
                            from knowledge_finalization import journal_ref
                            self.assertFalse((root/journal_ref(workflow,active)).exists())
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,"0"*64,"finalize-return",final_request)
                        self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if shortened_lane and stage=="IMPLEMENTATION":
                            from knowledge_finalization import journal_ref, CONTRACT_V2, CONTRACT_V4
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("normalized return pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            normalized_journal_path=root/journal_ref(workflow,active)
                            normalized_journal_bytes=normalized_journal_path.read_bytes()
                            self.assertEqual(json.loads(normalized_journal_bytes)["contract"],CONTRACT_V2 if b2_profile else CONTRACT_V4)
                            self.assertEqual(recovery_status(root,persisted)["finalization"]["status"],"prepared")
                        if stop_indexed and stage=="IMPLEMENTATION":
                            from knowledge_finalization import journal_ref
                            from check_knowledge_targets import canonical_digest as indexed_stop_digest
                            self.assertTrue(active_v6 and not unindexed_finalization)
                            self.assertTrue(any(e.get("dispatch_id")==did for e in original_index))
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("bound indexed pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            journal_path=root/journal_ref(workflow,active)
                            journal_bytes=journal_path.read_bytes()
                            observed=recovery_status(root,persisted)
                            self.assertEqual(observed["finalization"]["status"],"prepared")
                            self.assertIsNotNone(observed["indexed_return_recovery"])
                            kstop=persisted["execution"]["project_knowledge"]
                            confirmation=save(prefix+"indexed-stop-confirmation.json",{
                                "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                                "workflow_id":workflow,"decision":"cancel","from_state":stage,
                                "state_sha256":before["sha256"],
                                "history_digest":indexed_stop_digest(persisted["history"]),
                                "intent":kstop["intent"],"boundary":active,"claim":claim,
                                "native_owner":owner,"owner_epoch":boundary.get("owner_epoch"),
                                "user_message":"Explicit fixture stop with original indexed return"})
                            stopped=publish_update(root,state_ref,before["sha256"],"request-stop",
                                                   {"boundary":active,"confirmation":confirmation})
                            self.assertEqual(stopped["outcome"],"stop_fenced")
                            self.assertFalse(stopped["release_authorized"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            self.assertEqual(journal_path.read_bytes(),journal_bytes)
                            self.assertEqual(recovery_status(root,persisted)["stop_fence"],stopped["stop_fence"])
                            with self.assertRaises(CheckError):
                                retained_binding(root,persisted,{})
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if stage=="PRE_IMPLEMENT_TESTING" and success:
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("tester pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            self.assertEqual(recovery_status(root,persisted)["finalization"]["status"],"prepared")
                            hold_request={"boundary":active,"reason":"fixture prepared publication interrupted"}
                            held=publish_update(root,state_ref,before["sha256"],"record-finalization-hold",hold_request)
                            self.assertFalse(held["release_authorized"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            held_value=json.loads((root/held["audit"]["ref"]).read_bytes())
                            self.assertEqual(held_value["index_rows"],[])
                            self.assertEqual(held_value["prepared_finalization"]["status"],"prepared")
                            self.assertEqual(publish_update(root,state_ref,before["sha256"],"record-finalization-hold",hold_request),held)
                            for competing in ("commit","index-result","redeliver","record-partial","interrupted"):
                                with self.assertRaisesRegex(CheckError,"Prepared finalization blocks"):
                                    publish_update(root,state_ref,before["sha256"],competing,resolution_request)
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
                        if review and event=="blocked":
                            hold_request={"boundary":active,"reason":"fixture indexed reviewer interrupted"}
                            held=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                            self.assertFalse(held["release_authorized"])
                            held_value=json.loads((root/held["audit"]["ref"]).read_bytes())
                            self.assertEqual(held_value["review_readiness"],boundary["readiness"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if review and event!="blocked":
                            without_report={k:v for k,v in final_request.items() if k!="review_report"}
                            with self.assertRaisesRegex(CheckError,"exact review report pointer"):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",without_report)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            # Simulate lost acknowledgment after atomic reviewer
                            # cycle/index/history replacement.
                            with patch("knowledge_activation._sync_dir",side_effect=OSError("review post-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            committed_bytes=(root/state_ref).read_bytes()
                            self.assertNotEqual(committed_bytes,original_state)
                            result=publish_update(root,state_ref,sha256(committed_bytes),"finalize-return",final_request)
                            self.assertEqual(result["outcome"],"already_committed")
                        else:
                            result=publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                        after=(root/state_ref).read_bytes()
                        published=json.loads(after)
                        new_entry={**index_entry,"acceptance_ref":result["acceptance"]["ref"]}
                        if unindexed_b2:
                            new_entry["candidate"]=json.loads((root/result["journal"]["ref"]).read_bytes())["index_entry"]["candidate"]
                        expected_index=original_index+([new_entry] if unindexed_finalization else [])
                        self.assertEqual(published["metadata"]["raw_context"]["agent_outputs"],expected_index)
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
                        if unindexed_finalization:
                            self.assertEqual(json.loads((root/result["acceptance"]["ref"]).read_bytes()),report)
                        else:
                            self.assertEqual(result["acceptance"],acceptance)
                        self.assertFalse(result["retry_safe"])
                        with patch("knowledge_activation.replace_locked",side_effect=AssertionError("finalization replay cannot replace state")):
                            replay=publish_update(root,state_ref,sha256(after),"finalize-return",final_request)
                        self.assertEqual(replay["outcome"],"already_committed")
                        self.assertEqual(replay["resolution"],result["resolution"])
                        self.assertEqual((root/state_ref).read_bytes(),after)
                        resolution_request.update(acceptance=result["acceptance"],receipt=result["receipt"],resolution=result["resolution"])
                        resolution_request["return"]=final_request["return"]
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
                        if profile_finalization:
                            journal=json.loads((root/result["journal"]["ref"]).read_bytes())
                            self.assertEqual(journal["contract_profile"],persisted["execution"]["project_knowledge"]["contract_profile"])
                            if b2_profile:
                                self.assertEqual(journal["index_entry"]["candidate"],resolution["result_candidate"])
                            if harness_lifecycle:
                                self.assertEqual(journal["request"]["context_observation"],resolution["context_observation"])
                        journal=json.loads((root/result["journal"]["ref"]).read_bytes())
                        # W05a.2a: actual fresh protected finalization and
                        # replay retain deterministic metadata, not new facts.
                        from knowledge_finalization import CONTRACT, CONTRACT_V2, CONTRACT_V3, CONTRACT_V4, verify_committed
                        if (b2_profile and unindexed_finalization) or unindexed_plain:
                            from check_result_contract import extract_payload
                            from knowledge_core import pointer as original_pointer
                            from knowledge_delivery_revision import snapshot_ref
                            raw_snapshot=snapshot_ref(workflow,resolution["return"]["sha256"])
                            if b2_profile:
                                candidate_record=original_pointer(root,workflow,resolution["result_candidate"])
                                self.assertEqual(candidate_record["raw_snapshot"],raw_snapshot)
                            saved_raw=original_pointer(root,workflow,raw_snapshot,json=False)
                            raw_payload,raw_errors=extract_payload(saved_raw.decode("utf-8-sig"))
                            self.assertFalse(raw_errors)
                            ref_only=shortened_lane and stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default")
                            self.assertEqual(journal["contract"],CONTRACT_V4 if unindexed_plain else CONTRACT_V3 if ref_only else CONTRACT_V2)
                            if shortened_lane and stage=="IMPLEMENTATION":
                                self.assertEqual(normalized_journal_path.read_bytes(),normalized_journal_bytes)
                            expected_projection={
                                "contract":"knowledge-normalized-return/v3" if unindexed_plain else "knowledge-normalized-return/v2" if ref_only else "knowledge-normalized-return/v1",
                                "dispatch":boundary["dispatch"],
                                "claim":resolution["claim"],"raw_return":resolution["return"],
                                "raw_snapshot":raw_snapshot,
                                "envelope":{**(payload if shortened_lane else raw_payload),"executor_agent":dispatch["agent"]}}
                            if unindexed_plain:
                                expected_projection.update(ordinary_snapshot=snapshot_ref(workflow,resolution["diagnostic"]["sha256"]),
                                                           acceptance_snapshot=snapshot_ref(workflow,resolution["acceptance"]["sha256"]))
                            if ref_only:
                                expected_projection["compile_evidence"]={"original":compile,"snapshot":snapshot_ref(workflow,compile["sha256"])}
                            self.assertEqual(journal["normalized_return"],expected_projection)
                            if shortened_lane:
                                self.assertEqual(raw_payload,shortened)
                                self.assertNotIn("dispatch_id",raw_payload)
                                self.assertEqual(journal["normalized_return"]["envelope"]["dispatch_id"],did)
                            self.assertEqual((root/final_request["return"]["ref"]).read_bytes(),saved_raw)
                            self.assertEqual(verify_committed(root,workflow,boundary,resolution,historical=True),journal)
                            forged=copy.deepcopy(journal)
                            forged["normalized_return"]["envelope"]["dispatch_id"]="forged"
                            def forged_pointer(*args,**kwargs):
                                if args[2]==resolution["finalization_journal"]:
                                    return forged
                                return original_pointer(*args,**kwargs)
                            with patch("knowledge_core.pointer",side_effect=forged_pointer):
                                with self.assertRaisesRegex(CheckError,"differs from prepared finalization journal"):
                                    verify_committed(root,workflow,boundary,resolution,historical=True)
                            self.assertEqual((root/state_ref).read_bytes(),after)
                        else:
                            self.assertEqual(journal["contract"],CONTRACT)
                            self.assertNotIn("normalized_return",journal)
                    else:
                        result = publish_update(root, state_ref, before["sha256"],
                            "review-commit" if review else "commit", resolution_request)
                    self.assertIs(result["ordinary_success"], success and event!="findings_found")
                    self.assertFalse(result["transition_authorized"])
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], stage)
                    if logical_staging and not review and intent["knowledge_intent"]["staging_schedule"] is not None:
                        committed=json.loads((root/resolution_request["receipt"]["ref"]).read_bytes())
                        self.assertIn("unit_debt",committed)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                            self.assertTrue(committed["pending"])
                            if capture_pre_revision and visits[stage]>1:
                                migrated=json.loads((root/req["plan_check"]["ref"]).read_bytes())["unit_revision"]
                                self.assertEqual(committed["unit_debt"]["migration_digest"],canonical_digest(migrated))
                                self.assertEqual(committed["unit_debt"]["pending_before"],
                                                 migrated["logical_debt_migration"]["pending"])
                        elif stage=="IMPLEMENTATION":
                            if early_unit:
                                self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                                self.assertTrue(committed["pending"])
                                self.assertIn("execution_unit_completion",committed)
                                if logical_staging is True:
                                    from knowledge_execution_units import partial_unit_frontier
                                    state_bytes=(root/state_ref).read_bytes()
                                    frontier=partial_unit_frontier(root,persisted)
                                    self.assertFalse(frontier["revision_authorized"])
                                    self.assertFalse(frontier["transition_authorized"])
                                    self.assertEqual(frontier["accepted_unit_receipts"],{"TASK-001":resolution_request["receipt"]})
                                    self.assertEqual(frontier["unfinished_required_units"],["TASK-002"])
                                    self.assertEqual(frontier["unit_attempts"]["TASK-001"]["remaining_original_attempts"],0)
                                    self.assertEqual(frontier["unit_attempts"]["TASK-002"]["consumed_attempts"],0)
                                    self.assertEqual(frontier["pending"],committed["unit_debt"]["pending_after"])
                                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                    path=root/source
                                    original=path.read_bytes()
                                    try:
                                        path.write_bytes(original+b"# uncommitted frontier drift")
                                        with self.assertRaises(CheckError):
                                            partial_unit_frontier(root,persisted)
                                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                    finally:
                                        path.write_bytes(original)
                                if logical_staging=="skip_frontier":
                                    skip_predecessor=resolution_request["receipt"]
                                    skip_identity=committed["execution_unit_completion"]["snapshot"][source]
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
                                self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                                self.assertTrue(committed["pending"])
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
                            self.assertEqual(committed["unit_debt"]["disposition"],
                                             "reconciled" if success or post_unit else "writer_failed_pending")
                            self.assertEqual(bool(committed["pending"]),not success and not post_unit)
                            if logical_staging=="shared" or post_unit and not later_first:
                                self.assertIn("unit_handover",committed)
                            if logical_staging=="skip_frontier":
                                if post_unit:
                                    handover=committed["unit_handover"]
                                    self.assertEqual(handover["predecessors"],{source:skip_predecessor})
                                    self.assertEqual(handover["before"],{source:skip_identity})
                                    self.assertNotEqual(handover["after"],handover["before"])
                                    skip_identity=handover["after"][source]
                                else:
                                    from knowledge_execution_units import unit_snapshot
                                    self.assertNotIn("unit_handover",committed)
                                    self.assertEqual(unit_snapshot(root,[source]),{source:skip_identity})
                            if not success:
                                self.assertNotIn("execution_unit_completion",committed)
                                before=(root/state_ref).read_bytes()
                                if logical_staging is True:
                                    from knowledge_execution_units import partial_unit_frontier
                                    frontier=partial_unit_frontier(root,persisted)
                                    writer=frontier["unit_attempts"]["TASK-002"]
                                    self.assertEqual(writer["status"],"failed")
                                    self.assertEqual(writer["consumed_attempts"],1)
                                    self.assertEqual(writer["remaining_original_attempts"],1)
                                    self.assertEqual(writer["attempts"][-1]["receipt"],resolution_request["receipt"])
                                    self.assertEqual(frontier["pending"],committed["unit_debt"]["pending_after"])
                                    self.assertEqual((root/state_ref).read_bytes(),before)
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                            self.assertIn("execution_unit_completion",committed)
                            if (logical_staging in ("post_shared","skip_frontier") and not post_unit
                                    or logical_staging=="same_side" and not later_peer):
                                # Accepted writer or first later owner does not
                                # settle remaining mandatory production work.
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                    if revision_debt_probe and success and stage in ("PRE_IMPLEMENT_TESTING","IMPLEMENTATION"):
                        # Exercise the real candidate preflight on the same
                        # aggregate baseline, before and after knowledge writer.
                        # This is read-only and does not rebind/approve a plan.
                        from knowledge_activation import revision_feasibility
                        from knowledge_core import pointer as revision_pointer
                        current_intent=revision_pointer(root,workflow,persisted["execution"]["project_knowledge"]["intent"])
                        before=(root/state_ref).read_bytes()
                        findings=revision_feasibility(root,persisted,current_intent)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            self.assertEqual([x["code"] for x in findings],["staging_schedule_required"])
                            self.assertIn("insufficient unused",findings[0]["detail"])
                        else:
                            self.assertEqual(findings,[])
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    if idle_operational_stage==stage:
                        from check_knowledge_targets import canonical_digest as operational_digest
                        import knowledge_worktree as operational_worktree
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
                        lease=root/operational_worktree.REF
                        self.assertFalse(lease.exists())
                        lease.write_bytes(b"{}")
                        try:
                            with self.assertRaisesRegex(CheckError,"no retained worktree lease"):
                                advance("blocked","BLOCKED",operational_blocker=proof)
                            self.assertEqual((root/state_ref).read_bytes(),before)
                        finally:
                            lease.unlink()
                        advance("blocked","BLOCKED",operational_blocker=proof)
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        with self.assertRaisesRegex(CheckError,"Live binding"):
                            retained_binding(root,persisted,{})
                        advance("resume_implementation","IMPLEMENTATION")
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        # Normal readiness and final completion still use the
                        # original accepted return and existing full gates.
                    if idle_cancel_stage==stage:
                        import knowledge_worktree as worktree
                        from knowledge_transition import proposal
                        from check_knowledge_targets import canonical_digest as cancel_history_digest
                        k=persisted["execution"]["project_knowledge"]
                        before=(root/state_ref).read_bytes()
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        boundaries=copy.deepcopy(k["boundary_history"])
                        testing=copy.deepcopy(persisted["testing"])
                        debt_receipt=None
                        if logical_staging:
                            self.assertEqual(stage,"PRE_IMPLEMENT_TESTING")
                            debt_receipt=resolution_request["receipt"]
                            debt_raw=(root/debt_receipt["ref"]).read_bytes()
                            debt_value=json.loads(debt_raw)
                            self.assertTrue(debt_value["pending"])
                            self.assertEqual(debt_value["unit_debt"]["disposition"],"deferred")
                            self.assertFalse((root/INDEX).exists())
                            self.assertFalse((root/doc).exists())
                            retained_test=(root/verification).read_bytes()
                        value={"contract":"knowledge-core-user-cancellation/v1","workflow_id":workflow,
                               "from_state":stage,"decision":"cancel","state_sha256":sha256(before),
                               "history_digest":cancel_history_digest(persisted["history"]),"intent":k["intent"],
                               "boundary_history_tail":boundaries[-1:],"user_message":"Fixture user explicitly requests cancellation"}
                        proof=save(prefix+"cancel-confirmation.json",value)
                        with self.assertRaisesRegex(CheckError,"requires explicit cancellation confirmation"):
                            advance("cancelled","CANCELLED")
                        stale=save(prefix+"stale-cancel-confirmation.json",{**value,"state_sha256":"0"*64})
                        with self.assertRaisesRegex(CheckError,"differs from exact idle frontier"):
                            advance("cancelled","CANCELLED",cancel_confirmation=stale)
                        with self.assertRaisesRegex(CheckError,"Live binding"):
                            retained_binding(root,persisted,{})
                        # A retained lease or parent marker must block even with
                        # a fresh user confirmation. The attempted cancellation
                        # never changes the original state bytes.
                        for marker in (worktree.REF,folder+"core-parent-live.json"):
                            path=root/marker
                            self.assertFalse(path.exists())
                            path.write_bytes(b"{}")
                            try:
                                with self.assertRaises(CheckError):
                                    advance("cancelled","CANCELLED",cancel_confirmation=proof)
                                self.assertEqual((root/state_ref).read_bytes(),before)
                            finally:
                                path.unlink()
                        # Simulate an outstanding core boundary at the proposal
                        # layer; the real publisher also validates persisted state.
                        invalid=copy.deepcopy(persisted)
                        invalid["execution"]["project_knowledge"]["outstanding_boundary"]=active
                        with self.assertRaisesRegex(CheckError,"Resolve outstanding core work"):
                            proposal(root,invalid,{})
                        advance("cancelled","CANCELLED",cancel_confirmation=proof)
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(persisted["testing"],testing)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(historical(root,persisted)["resolution_count"],len(boundaries))
                        terminal=(root/state_ref).read_bytes()
                        # The original user evidence is immutable.
                        raw=(root/proof["ref"]).read_bytes()
                        try:
                            (root/proof["ref"]).write_bytes(b"{}")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            (root/proof["ref"]).write_bytes(raw)
                        diagnostic=retained_binding(root,persisted,{})["diagnostic"]
                        wrong=save(prefix+"wrong-owner-release.json",{**diagnostic,"owner":"e"*64})
                        with self.assertRaises(CheckError):
                            recover_binding(root,state_ref,sha256(terminal),{"diagnostic":wrong})
                        self.assertIsNotNone(current_binding(root,workflow))
                        release=save(prefix+"terminal-release.json",diagnostic)
                        for outcome in ("binding_recovered","binding_already_recovered"):
                            self.assertEqual(recover_binding(root,state_ref,sha256(terminal),{"diagnostic":release})["outcome"],outcome)
                            self.assertEqual((root/state_ref).read_bytes(),terminal)
                        self.assertIsNone(current_binding(root,workflow))
                        if debt_receipt:
                            self.assertEqual((root/debt_receipt["ref"]).read_bytes(),debt_raw)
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
                        advance("cancelled","CANCELLED")
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],history)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        self.assertEqual(historical(root,persisted)["resolution_count"],len(history))
                        return
                    if b4_planning and stage=="TESTING" and success:
                        from impact_handoff_normalization import authoritative_source
                        observed=authoritative_source(root,state_ref,sha256((root/state_ref).read_bytes()),
                            persisted["testing"]["source_state"],persisted["artifacts"]["implementation_report"])
                        self.assertEqual(observed["identity"]["adapter"],"settled_tester_mutation")
                        self.assertEqual(observed["changed_paths"],[] if static_reuse else [verification])
                        self.assertEqual(observed["mutation_lineage"][-1]["changed_paths"],[] if static_reuse else [verification])
                    if (b4_planning or b3_delivery) and agent=="tester" and success:
                        from knowledge_artifact_history import resolve_explicit_report
                        from knowledge_delivery_revision import chain
                        ref={"artifact_slot":"pre_test_report" if stage=="PRE_IMPLEMENT_TESTING" else "test_report",
                             "binding":"explicit_evidence","source":{"workflow_id":workflow,"dispatch_id":did,
                             "cycle_token":token,"delivery_revision":revision["revision"],"pointer":revision["snapshot"]}}
                        ref["case_id"]="VP-001"
                        if b4_planning:
                            if stage=="TESTING":
                                explicit_final=copy.deepcopy(ref)
                                if static_reuse:
                                    explicit_final["case_id"]=reuse_case
                                    if not reuse_origin:
                                        origin_log=next(p["snapshot"] for p in revision["dependency_snapshots"]
                                                        if p["original"]["ref"]==verdict["log_path"])
                            else:
                                explicit_pre=copy.deepcopy(ref)
                        alias=root/revision["report"]["ref"]
                        raw=alias.read_bytes()
                        try:
                            alias.write_bytes(b"later canonical report")
                            self.assertEqual(resolve_explicit_report(root,persisted,ref)["raw"],raw)
                            for _,older,older_raw in chain(root,workflow,boundary,resolved["resolution"]["delivery_revision"],historical=True):
                                older_ref={**ref,"source":{**ref["source"],"delivery_revision":older["revision"],
                                                          "pointer":older["snapshot"]}}
                                self.assertEqual(resolve_explicit_report(root,persisted,older_ref)["raw"],older_raw)
                            for invalid in ({"dispatch_id":"foreign-dispatch"},{"cycle_token":"superseded"},
                                            {"delivery_revision":revision["revision"]+1}):
                                with self.assertRaises(CheckError):
                                    resolve_explicit_report(root,persisted,{**ref,"source":{**ref["source"],**invalid}})
                        finally:
                            alias.write_bytes(raw)
                    if b3_delivery and agent=="tester":
                        from knowledge_retry_policy import tester_telemetry
                        current=next(x for x in tester_telemetry(root,persisted)["attempts"] if x["cycle_token"]==token)
                        self.assertEqual(current["settlement_category"],"execution")
                        self.assertEqual(current["slot_counts_as_of_state"]["reserved"],0)
                        if stage=="TESTING":
                            self.assertEqual(current["slot_counts_as_of_state"]["corrections"],2)
                    if review:
                        self.assertEqual(persisted["execution"]["review_cycle"],old_cycle+(1 if event!="blocked" else 0))
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"review-commit",resolution_request)
                if lifecycle:
                    if flex_retry and stage == "TESTING" and visits[stage] == 2:
                        from knowledge_core import closed
                        persisted = observe("resolved")
                        records = closed(root, workflow, persisted["execution"]["project_knowledge"], historical=True)
                        tests = [(b, e) for b, e in records if b["state"] == "TESTING"]
                        self.assertEqual([b["attempt"] for b, e in tests], [1, 2])
                        self.assertEqual([e["outcome"] for b, e in tests], ["failed", "accepted"])
                        self.assertEqual(tests[0][0]["slot_id"], tests[1][0]["slot_id"])
                        # Probe a genuinely opened third transport without consuming
                        # the accepted report needed by the enclosing lifecycle.
                        state_bytes = (root/state_ref).read_bytes()
                        try:
                            third = stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001", *extra)
                            self.assertNotEqual(third["cycle_token"], token)
                            third_state = json.loads((root/state_ref).read_bytes())
                            third_dispatch = dict(dispatch, dispatch_id=did+"-third")
                            third_request = {"dispatch": save(prefix+"third-dispatch.json", third_dispatch),
                                             "allowed_paths": request["allowed_paths"]}
                            with self.assertRaises(CheckError) as refused:
                                prepare(root, third_state, third_request)
                            self.assertEqual(refused.exception.code, "slot_attempts_exhausted")
                        finally:
                            (root/state_ref).write_bytes(state_bytes)
                    targets={"PREPARE_CODEBASE":"PRE_IMPLEMENT_TESTING","PRE_IMPLEMENT_TESTING":"IMPLEMENTATION","IMPLEMENTATION":"TESTING","TESTING":"CODE_REVIEW","CODE_REVIEW":"COMPLETED","REMEDIATION":"TESTING"}
                    target=targets[stage]
                    if harness_post_retry and stage=="TESTING" and passed_event=="testing_blocked":
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"TESTING","reason":"fixture runner unavailable"}
                        ordinary_update(ordinary,"record-post-blocker")
                        advance("testing_blocked","BLOCKED")
                        advance("resume_testing","TESTING")
                        self.assertEqual(persisted["testing"]["cycle"],first_post[1])
                        if harness_post_retry=="exhausted" and visits[stage]==2:
                            from knowledge_core import closed
                            # Both attempts are genuinely settled; open a fresh
                            # transport token, but do not charge a logical attempt.
                            opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",
                                "--testing-source-state",persisted["testing"]["source_state"],
                                "--report",persisted["artifacts"]["implementation_report"])
                            self.assertTrue(opened["valid"])
                            persisted=json.loads((root/state_ref).read_bytes())
                            k=persisted["execution"]["project_knowledge"]
                            before_history=copy.deepcopy(k["boundary_history"])
                            before_outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                            records=closed(root,workflow,k)
                            self.assertEqual([e["outcome"] for b,e in records if b["state"]=="TESTING"],["failed","failed"])
                            exhausted=copy.deepcopy(dispatch)
                            exhausted["dispatch_id"]="testing-exhausted-3"
                            denied={"dispatch":save(folder+"exhausted-dispatch.json",exhausted),"allowed_paths":[verification]}
                            before=(root/state_ref).read_bytes()
                            with self.assertRaises(CheckError) as caught:
                                prepare(root,persisted,denied)
                            self.assertEqual(caught.exception.code,"slot_attempts_exhausted")
                            self.assertEqual((root/state_ref).read_bytes(),before)
                            for index in (1,2):
                                if index==2:
                                    exhausted["dispatch_id"]="testing-exhausted-4"
                                    denied["dispatch"]=save(folder+"exhausted-dispatch-4.json",exhausted)
                                candidate=copy.deepcopy(persisted)
                                candidate["execution"]["blocker"]={"resume_target":"TESTING","reason":"fixture attempt budget exhausted"}
                                ordinary_update(candidate,"exhausted-blocker-"+str(index))
                                # Exclude only the exact proposal, observation,
                                # and decision pointers. Assert evidence delta.
                                evidence_dir=root/folder
                                names=set(p.name for p in evidence_dir.iterdir())
                                proposal=admission_refusal(root,persisted,denied)
                                self.assertEqual(proposal["code"],"slot_attempts_exhausted")
                                observation=save(folder+"exhausted-observation-"+str(index)+".json",
                                    {"contract":"knowledge-core-admission-observation/v1","observation":proposal["observation"]})
                                proposal["observation_pointer"]=observation
                                refusal=save(folder+"exhausted-refusal-"+str(index)+".json",proposal)
                                advance("testing_blocked","BLOCKED",admission_refusal=refusal)
                                added=set(p.name for p in evidence_dir.iterdir())-names
                                self.assertEqual(len(added),4,added)
                                self.assertTrue(any("transition-provenance" in name for name in added),added)
                                knowledge=persisted["execution"]["project_knowledge"]
                                self.assertEqual(knowledge["boundary_history"],before_history)
                                self.assertIsNone(knowledge.get("outstanding_boundary"))
                                self.assertIsNone(knowledge.get("dispatch_claim"))
                                self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],before_outputs)
                                self.assertEqual(persisted["testing"]["cycle"],first_post[1])
                                if index==1:
                                    advance("resume_testing","TESTING")
                                    with self.assertRaises(CheckError) as caught:
                                        prepare(root,persisted,denied)
                                    self.assertEqual(caught.exception.code,"slot_attempts_exhausted")
                            advance("cancelled","CANCELLED")
                            self.assertEqual(historical(root,persisted)["resolution_count"],4)
                            expected=sha256((root/state_ref).read_bytes())
                            diagnostic=save(folder+"exhausted-terminal-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
                            self.assertEqual(recover_binding(root,state_ref,expected,{"diagnostic":diagnostic})["outcome"],"binding_recovered")
                            self.assertIsNone(harness_worktree.occupant_pointer(root))
                            self.assertEqual(sha256((root/state_ref).read_bytes()),expected)
                            self.assertEqual(historical(root,persisted)["resolution_count"],4)
                            return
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
                        target="REMEDIATION_APPROVAL" if expand_scope else ("REMEDIATION" if remediation=="production" else "TESTING")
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
                    elif review:
                        completion=save(folder+"completion.json",complete(root,persisted))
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
                        if logical_staging=="same_side" and stage=="IMPLEMENTATION":
                            self.assertTrue(later_peer and success)
                            advance(passed_event,target,probe_stale_aggregate=True)
                        else:
                            advance(passed_event,target)
        expected_count=2*len(stages) if full_matrix else (len(stages) if lifecycle else 12)
        if logical_staging:
            expected_count+=7 if logical_staging=="same_side" else 4 if logical_staging in ("post_shared","skip_frontier") else 2
        self.assertEqual(len(persisted["execution"]["project_knowledge"]["boundary_history"]),expected_count)
        self.assertIsNotNone(persisted["execution"]["project_knowledge"]["review"])
        if lifecycle:
            self.assertEqual(persisted["status"],"completed")
            self.assertEqual(persisted["current_state"],"COMPLETED")
            self.assertEqual(persisted["execution"]["project_knowledge"]["completion"],completion)
            self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if flex_retry:
                observe("historical_replay")
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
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
            if logical_staging:
                # The terminal reader must accept the exact approved v2
                # schedule, but not a later edit to the immutable schedule.
                schedule_path=root/staging
                original_schedule=schedule_path.read_bytes()
                altered_schedule=json.loads(original_schedule)
                altered_schedule["writer_unit_id"]="TASK-001"
                try:
                    schedule_path.write_bytes(canonical_bytes(altered_schedule))
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    schedule_path.write_bytes(original_schedule)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if b4_planning:
                from knowledge_artifact_history import resolve_explicit_report
                self.assertIsNotNone(explicit_final)
                # New consumer instance may read an exact verified source;
                # this returns bytes, not a reuse decision or authorization.
                consumer={"workflow_id":"new-consumer"}
                self.assertEqual(resolve_explicit_report(root,consumer,explicit_final)["pointer"],
                                 explicit_final["source"]["pointer"])
                from knowledge_stage_evidence import logical_requirements
                pre_consumer={**consumer,"current_state":"PRE_IMPLEMENT_TESTING"}
                pre_plan={"obligations":[{"requirement_or_case_ids":[explicit_final["case_id"]],"mode":"execute",
                                          "historical_input":explicit_final}]}
                self.assertEqual(logical_requirements(root,pre_consumer,pre_plan,"PRE_IMPLEMENT_TESTING"),
                                 [explicit_final["source"]["pointer"]])
                original=(root/state_ref).read_bytes()
                try:
                    (root/state_ref).write_bytes(canonical_bytes({**persisted,"current_state":"CANCELLED","status":"cancelled"}))
                    with self.assertRaisesRegex(CheckError,"completed workflow"):
                        resolve_explicit_report(root,consumer,explicit_final)
                finally:
                    (root/state_ref).write_bytes(original)
            if b1_profile:
                altered=copy.deepcopy(persisted)
                altered["execution"]["project_knowledge"].pop("contract_profile")
                with self.assertRaises(CheckError):
                    historical(root,altered)
            history=persisted["execution"]["project_knowledge"]["boundary_history"]
            snapshots=[]
            for ptr in history:
                item=json.loads((root/ptr["ref"]).read_text(encoding="utf-8"))
                snapshots.extend(item.get("artifact_snapshots",[]))
            self.assertTrue(snapshots)
            if b2_profile or closure_unindexed=="default":
                # All committed raw inputs must remain verifiable without
                # original aliases, including pointers in ordinary decisions.
                records=[json.loads((root/ptr["ref"]).read_text(encoding="utf-8")) for ptr in history]
                candidate=(json.loads((root/records[0]["result_candidate"]["ref"]).read_text(encoding="utf-8"))
                           if b2_profile else json.loads((root/records[0]["finalization_journal"]["ref"]).read_text(encoding="utf-8"))["normalized_return"])
                aliases={}
                for item in records:
                    for field in ("return","acceptance","diagnostic"):
                        original=root/item[field]["ref"]
                        aliases[original]=original.read_bytes()
                compile_snapshots=[]
                if closure_unindexed in ("all","default") and preparation:
                    for item in records:
                        j=json.loads((root/item["finalization_journal"]["ref"]).read_bytes())
                        compile_evidence=j.get("normalized_return",{}).get("compile_evidence")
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
            with self.assertRaises((CheckError, ValueError) if flex_profile else CheckError):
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
                with self.assertRaises((CheckError, ValueError) if flex_profile else CheckError):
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
            self.assertEqual(persisted["execution"]["review_cycle"],(2 if remediation else 1) if active_v6 else (3 if remediation else 2))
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
            if harness_lifecycle:
                from knowledge_core import closed
                records=closed(root,workflow,persisted["execution"]["project_knowledge"],historical=True)
                if harness_post_retry:
                    tests=[(b,e) for b,e in records if b["state"]=="TESTING"]
                    self.assertEqual([b["attempt"] for b,e in tests],[1,2])
                    self.assertEqual([e["outcome"] for b,e in tests],["failed","accepted"])
                    self.assertEqual(tests[0][0]["slot_id"],tests[1][0]["slot_id"])
                    # A content-addressed replacement of the writer resolution
                    # must not create an apparently valid retry lineage.
                    altered=copy.deepcopy(persisted)
                    knowledge=altered["execution"]["project_knowledge"]
                    index=next(i for i,(b,e) in enumerate(records) if b["state"]=="IMPLEMENTATION")
                    writer=copy.deepcopy(records[index][1])
                    writer_receipt=json.loads((root/writer["receipt"]["ref"]).read_bytes())
                    writer_receipt["ordinary_success"]=False
                    writer["receipt"]=save(folder+"tampered-writer-receipt.json",writer_receipt)
                    writer["outcome"]="failed"
                    knowledge["boundary_history"][index]=save(folder+"tampered-writer-resolution.json",writer)
                    for entry in knowledge["results"]:
                        if entry["dispatch_id"]==writer["dispatch_id"]:
                            entry["evidence"]=writer["receipt"]
                    with self.assertRaises(CheckError):
                        historical(root,altered)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                else:
                    self.assertEqual([len(e.get("correction_lineage",[])) for b,e in records],
                                     [0]*len(records) if closure_unindexed=="default" else [1,1,0,0])
                expected=sha256((root/state_ref).read_bytes())
                if harness_post_retry:
                    diagnostic=save(folder+"terminal-binding-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
                    result=recover_binding(root,state_ref,expected,{"diagnostic":diagnostic})
                    self.assertEqual(result["outcome"],"binding_recovered")
                else:
                    # Rehearse a terminal instance with binding already absent
                    # but exact occupant retained. The state was completed by
                    # actual transition CAS, not by changing a status label.
                    from knowledge_lifecycle import binding_ref
                    (root/binding_ref(root,workflow)).unlink()
                    owned=(root/harness_worktree.OCCUPANT).read_bytes()
                    def occupant_cli(phase, request, *, publish=False):
                        args=[sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                              "--root",str(root),"--state",state_ref,"--phase",phase,
                              "--core-request",request["ref"]]
                        if publish:
                            args+=["--publish-operation","recover-occupant",
                                   "--expected-state-sha256",expected]
                        proc=subprocess.run(args,capture_output=True,text=True,encoding="utf-8",timeout=60)
                        return proc.returncode,json.loads(proc.stdout)
                    preview=save(folder+"terminal-occupant-preview.json",{})
                    code,value=occupant_cli("core-recover-occupant",preview)
                    self.assertEqual(code,0,value)
                    diagnostic=save(folder+"terminal-occupant-diagnostic.json",value["diagnostic"])
                    request=save(folder+"terminal-occupant-request.json",{"diagnostic":diagnostic})
                    # Audit again at publication, not just at preview.
                    proof=root/persisted["execution"]["project_knowledge"]["transition_provenance"][-1]["ref"]
                    proof_bytes=proof.read_bytes()
                    try:
                        proof.write_bytes(b"tampered terminal provenance")
                        self.assertNotEqual(occupant_cli("activation-publish",request,publish=True)[0],0)
                        self.assertEqual((root/harness_worktree.OCCUPANT).read_bytes(),owned)
                    finally:
                        proof.write_bytes(proof_bytes)
                    try:
                        foreign=harness_worktree.occupant_bytes("foreign",persisted["execution"]["project_knowledge"]["worktree_identity"])
                        (root/harness_worktree.OCCUPANT).write_bytes(foreign)
                        self.assertNotEqual(occupant_cli("activation-publish",request,publish=True)[0],0)
                        self.assertEqual((root/harness_worktree.OCCUPANT).read_bytes(),foreign)
                    finally:
                        (root/harness_worktree.OCCUPANT).write_bytes(owned)
                    for outcome in ("occupant_recovered","occupant_already_recovered"):
                        code,value=occupant_cli("activation-publish",request,publish=True)
                        self.assertEqual(code,0,value)
                        self.assertEqual(value["outcome"],outcome)
                        self.assertFalse(value["transition_authorized"])
                        self.assertEqual(sha256((root/state_ref).read_bytes()),expected)
                self.assertIsNone(current_binding(root,workflow))
                self.assertIsNone(harness_worktree.occupant_pointer(root))
                self.assertEqual(sha256((root/state_ref).read_bytes()),expected)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if static_reuse and not reuse_origin:
                # Two actual staged lifecycle runs in the same unchanged Git
                # workspace; source returns remain synthetic fixtures except
                # the static check, which actually runs via its wrapper.
                CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,
                    supplied_plan=True,b4_planning=True,static_reuse=True,
                    shared_workspace=ws,reuse_origin={"reference":explicit_final,"log":origin_log})

_CORE_CAPTURES = {}

def core_lifecycle_captures(flex=False):
    """DEC-003: real active-v6 core workspace snapshots, built once per process.

    One run_stages(lifecycle=True, active_v6=True) drive; the workspace is
    copied at each PRE/TESTING open (no transport yet, no outstanding boundary)
    and at each tester close point (open transport, claimed boundary, sealed
    report artifacts). Test classes copy a snapshot per test and mutate only
    their own copy; the lifecycle itself is never re-run per test.

    ``flex=True`` drives the same lifecycle from a genuinely bootstrapped F
    delivery (exact pristine fragment published through knowledge_bootstrap),
    naming its captures with a ``flex_`` prefix.
    """
    key = "flex" if flex else "core"
    if key in _CORE_CAPTURES:
        return _CORE_CAPTURES[key]["captures"]
    import atexit
    import tempfile
    from pathlib import Path
    class _LifecycleShell(unittest.TestCase):
        def runTest(self):
            pass
    shell = _LifecycleShell()
    holder = {}
    def open_capture(point, stage, root):
        target = Path(tempfile.mkdtemp(prefix="core-lifecycle-"))
        target.rmdir()
        shutil.copytree(root, target)
        holder[("flex_" if flex else "") + f"{point}_{stage.lower()}"] = target
    # The shell never runs, so its own Workspace cleanup never fires; sweep
    # the snapshot copies at process exit (git object files are read-only).
    atexit.register(_discard_captures, key, holder)
    CandidateIntegrationTests.run_stages(shell, lifecycle=True, active_v6=True,
                                        open_capture=open_capture, flex_profile=flex)
    _CORE_CAPTURES[key] = {"captures": holder, "shell": shell}
    return holder

def _discard_captures(key, holder):
    shell = _CORE_CAPTURES.get(key, {}).get("shell")
    if shell is not None:
        shell.doCleanups()
    for path in holder.values():
        remove_git_dir(path)


if __name__ == "__main__":
    unittest.main()
