"""B03 staged core guard fixtures; no installed runtime claims."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_core as core
from check_knowledge_targets import CheckError


class NormalizedFinalizationCompatibilityTests(unittest.TestCase):
    def test_w05a2b3_nonprotected_only_omission_or_reference_changes_journal(self):
        import json
        from knowledge_core import finalization_normalizes, MUTATION
        from knowledge_finalization import CONTRACT, CONTRACT_V4
        dispatch={"result_contract":"result-contract/v1","variant":"implementer.change",
                  "invocation_kind":"workflow","dispatch_id":"fixture","agent":"implementer",
                  "workflow_id":"wf-fixture","current_state":"IMPLEMENTATION"}
        full={**dispatch,"executor_agent":"implementer","result":{}}
        short={"result":{}}
        boundary={"contract":MUTATION,"state":"IMPLEMENTATION","role":"implementer","dispatch":{},"dispatch_id":"fixture"}
        request={"return":{}}
        k={}
        def decide(raw,prepared=None,knowledge=k,req=request):
            with patch("knowledge_core.pointer",side_effect=lambda *args,**kwargs:json.dumps(raw).encode() if kwargs.get("json") is False else dispatch):
                return finalization_normalizes(Path("."),"wf-fixture",knowledge,boundary,req,prepared)
        self.assertFalse(decide(full))
        self.assertTrue(decide(short))
        self.assertFalse(decide(short,({},{"contract":CONTRACT})))
        self.assertTrue(decide(short,({},{"contract":CONTRACT_V4})))
        self.assertFalse(decide(short,req={**request,"acceptance":{}}))
        self.assertFalse(decide({**short,"dispatch_id":"foreign"}))

    def test_w05b_preparation_approved_shape_and_compile_consistency(self):
        from knowledge_stage_evidence import verify_preparation
        state={"execution":{"project_knowledge":{}}}
        manifest_ref={"ref":"manifest","sha256":"a"*64}
        compile_ref={"ref":"compile","sha256":"b"*64}
        targets={"surface":{"path":"src/a.py","approved_shape":"expected shape"}}
        actual={"commands":["compile"],"result":"passed","mode":"executed"}
        payload={"result":{"compile_validation":actual}}
        manifest={"entries":[{"surface_id":"surface","path":"src/a.py","signature":"expected shape"}],"gaps":[]}
        with patch("knowledge_stage_evidence.preparation_targets",return_value=targets), \
                patch("knowledge_stage_evidence.preparation_inputs",return_value=(manifest_ref,manifest,compile_ref,actual)), \
                patch("knowledge_stage_evidence.evidence_bytes",return_value=b"source"):
            self.assertEqual(verify_preparation(Path("."),state,payload),{"manifest":manifest_ref,"compile":compile_ref})
            manifest["entries"][0]["signature"]="different shape"
            with self.assertRaisesRegex(CheckError,"Prepared signature differs.*surface.*expected shape"):
                verify_preparation(Path("."),state,payload)
            manifest["entries"][0]["signature"]="expected shape"
            manifest["gaps"].append({"surface_id":"surface","reason":"duplicate"})
            with self.assertRaisesRegex(CheckError,r"duplicate surface_id.*entries\[0\].*gaps\[0\]"):
                verify_preparation(Path("."),state,payload)
            manifest["gaps"].clear()
            with self.assertRaisesRegex(CheckError,"differing fields commands"):
                verify_preparation(Path("."),state,{"result":{"compile_validation":{**actual,"commands":["other"]}}})
            self.assertEqual(verify_preparation(Path("."),state,payload),{"manifest":manifest_ref,"compile":compile_ref})

    def test_w05a2a_prepared_v1_replay_preserves_original_encoding(self):
        from knowledge_finalization import CONTRACT, record, prepare
        workflow="wf-fixture"
        active={"ref":"boundary","sha256":"a"*64}
        boundary={"intent_digest":"b"*64, "attempt_id":"e"*64}
        source="c"*64
        resolution={"boundary":active,"claim":{"ref":"claim","sha256":"d"*64},
                    "return":{"ref":"return","sha256":"e"*64},
                    "diagnostic":{"ref":"ordinary","sha256":"f"*64},
                    "receipt":{"ref":"receipt","sha256":"1"*64},
                    "native_lifecycle":{"status":"completed"},
                    "result_candidate":{"ref":"candidate","sha256":"2"*64}}
        entry={"candidate":resolution["result_candidate"]}
        old=record(workflow,boundary,resolution,entry,source)
        self.assertEqual(old["contract"],CONTRACT)
        self.assertNotIn("normalized_return",old)
        original_pointer={"ref":"journal","sha256":"3"*64}
        with patch("runtime_state_publication.read_expected_state"), \
                patch("knowledge_finalization.check_prepared",return_value=(original_pointer,old)), \
                patch("knowledge_finalization.normalized_return_v1",side_effect=AssertionError("v1 cannot be rewritten")), \
                patch("knowledge_provenance.store",return_value=original_pointer) as store:
            result=prepare(Path("."),workflow,boundary,old["request"],resolution,entry,source)
        self.assertEqual(result,original_pointer)
        store.assert_called_once_with(Path("."),workflow,"finalization-journal",old,identity=active["sha256"])


class CanonicalStateModelTests(unittest.TestCase):
    def test_four_models_match_runtime_and_contract_readers(self):
        from knowledge_transition import model, transition_edge
        import validate_runtime_state as runtime
        import validate_workflow_contracts as contracts
        root = Path(__file__).resolve().parents[2]
        paths = sorted((root / ".agents/orchestration").glob("wf_*/state-model.md"))
        self.assertEqual(len(paths), 4)
        for path in paths:
            with self.subTest(workflow=path.parent.name):
                name, states, template = runtime.parse_state_model(path)
                checked = contracts.parse_state_model(path)
                self.assertEqual(name, path.parent.name)
                self.assertEqual(template, checked.runtime_template)
                expected_states = {s: (row.agent, row.approval, row.terminal)
                                   for s, row in checked.state_table.items()}
                expected_edges = [(e.source, e.event, e.guard, e.target)
                                  for e in checked.transitions]
                self.assertEqual(states, expected_states)
                self.assertEqual(model(root, name), (expected_states, expected_edges))
                for source, event, guard, target in expected_edges:
                    state = {"workflow_name": name, "current_state": source}
                    matches = [edge for edge in expected_edges
                               if (edge[0], edge[1], edge[3]) == (source, event, target)]
                    if len(matches) == 1:
                        self.assertEqual(transition_edge(root, state, event, target), (states, guard))
                    else:
                        with self.assertRaisesRegex(CheckError, "not uniquely defined"):
                            transition_edge(root, state, event, target)
                with self.assertRaisesRegex(CheckError, "not uniquely defined"):
                    transition_edge(root, {"workflow_name": name,
                        "current_state": next(iter(states))}, "invalid-event", "COMPLETED")

    def test_example_rows_do_not_become_live_roles_or_edges(self):
        import tempfile
        from knowledge_transition import model, transition_edge
        root = Path(__file__).resolve().parents[2]
        name = "wf_quick_update"
        relative = Path(".agents/orchestration") / name / "state-model.md"
        text = (root / relative).read_text(encoding="utf-8")
        states, edges = model(root, name)
        row = "| " + " | ".join("`" + v + "`" for v in edges[0]) + " |"
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            path = folder / relative
            path.parent.mkdir(parents=True)
            # An example after the runtime template is not authoritative.
            path.write_bytes((text + "\n| `QUICK_ANALYSIS` | `foreign` | yes | yes |\n"
                              + row + "\n").replace("\n", "\r\n").encode("utf-8"))
            self.assertEqual(model(folder, name), (states, edges))
            path.write_text(text.replace(row, row + "\n" + row, 1), encoding="utf-8")
            with self.assertRaisesRegex(CheckError, "not uniquely defined"):
                transition_edge(folder, {"workflow_name": name, "current_state": edges[0][0]},
                                edges[0][1], edges[0][3])
            path.write_text(text.replace("## Transitions", "## Removed transitions", 1), encoding="utf-8")
            with self.assertRaisesRegex(CheckError, "topology unavailable"):
                model(folder, name)


class OutstandingStopAssessmentTests(unittest.TestCase):
    def test_w01b_stop_routing_never_grants_release_or_successor(self):
        from knowledge_recovery import stop_recovery_assessment
        cases={
            "unknown":"retain_fence_until_verified_cessation",
            "admitted":"retain_fence_until_verified_cessation",
            "started":"retain_fence_until_verified_cessation",
            "unclaimed":"verify_explicit_no_start_and_unchanged_baseline",
            "vetoed":"reconcile_exact_native_veto",
            "completed":"reconcile_terminal_return_or_interrupted_delta",
            "failed":"reconcile_terminal_return_or_interrupted_delta",
            "aborted":"reconcile_terminal_return_or_interrupted_delta",
        }
        for phase,route in cases.items():
            with self.subTest(phase=phase):
                observed=stop_recovery_assessment({"status":phase,"boundary":{"ref":"b"},
                     "claim":{"ref":"c"},"unreconciled_paths":None})
                self.assertEqual(observed["route"],route)
                self.assertFalse(observed["delta_observation_complete"])
                for field in ("retry_safe","transition_authorized","release_authorized","successor_authorized"):
                    self.assertIs(observed[field],False)

    def test_w01b_nonterminal_native_overrides_index_journal_and_partial(self):
        from knowledge_recovery import stop_recovery_assessment
        for phase in ("unknown","admitted","started"):
            with self.subTest(phase=phase):
                observed=stop_recovery_assessment({"status":phase,
                    "indexed_return_recovery":{"action":"reconcile_indexed_return"},
                    "finalization":{"status":"prepared"},
                    "partial_recovery":{"ref":"observed-only"},
                    "unreconciled_paths":["src/retained.py"]})
                self.assertEqual(observed["route"],"retain_fence_until_verified_cessation")
                self.assertFalse(observed["release_authorized"])
                self.assertFalse(observed["successor_authorized"])

    def test_w01b_indexed_prepared_and_partial_are_never_resolution(self):
        from knowledge_recovery import stop_recovery_assessment
        for extra,route in (
            ({"indexed_return_recovery":{"action":"reconcile_indexed_return"}},
             "reconcile_original_indexed_return_or_retain"),
            ({"finalization":{"status":"prepared"}},"replay_exact_finalization_or_retain"),
            ({"partial_recovery":{"ref":"partial"}},"reconcile_recorded_partial_mutation"),
        ):
            with self.subTest(route=route):
                observed=stop_recovery_assessment({"status":"completed",
                    "unreconciled_paths":["src/retained.py"],
                    "retained_markers":[{"ref":"marker"}],**extra})
                self.assertEqual(observed["route"],route)
                self.assertEqual(observed["observed_delta_paths"],["src/retained.py"])
                self.assertTrue(observed["delta_observation_complete"])
                self.assertFalse(observed["release_authorized"])
                self.assertFalse(observed["successor_authorized"])


class CoreBoundaryTests(unittest.TestCase):
    def test_outstanding_blocks_new_dispatch(self):
        for key in ("outstanding_boundary", "expected_review"):
            k = {key: {"ref": "x"}}
            state = {"workflow_id": "w", "execution": {"project_knowledge": k}}
            with self.subTest(key=key), patch.object(core, "context", return_value=(k, {}, "w")):
                with self.assertRaisesRegex(CheckError, "Outstanding boundary or dispatch claim"):
                    core.prepare(Path("."), state, {})

    def test_history_cannot_drop_accepted_result(self):
        with self.assertRaises(CheckError):
            core.closed(Path("."), "w", {"results": [{"dispatch_id": "d", "evidence": {}}]})

    def test_no_dispatch_cannot_complete(self):
        with patch.object(core, "context", return_value=({"results": []}, {}, "w")):
            with self.assertRaises(CheckError):
                core.complete(Path("."), {"current_state": "CODE_REVIEW"})

    def test_p1_v011_completion_requires_current_review_evidence_without_release(self):
        state = {"current_state": "CODE_REVIEW",
                 "execution": {"review_cycle": 1, "project_knowledge": {"results": []}}}
        with patch.object(core, "context", return_value=({"results": []}, {}, "w")):
            with self.assertRaisesRegex(CheckError, "Completion requires|Outstanding|review"):
                core.complete(Path("."), state)

    def test_p1_v011_completion_requires_pre_and_final_testing_gates(self):
        boundary = {"contract": "knowledge-core-review-boundary/v1", "workflow_id": "w",
                    "cycle": 0, "role": "code_reviewer"}
        k = {"results": [],
             "review": {"cycle": 0, "boundary": boundary,
                        "evidence": {"ref": ".agents/orchestration/runtime/w-evidence/review.json",
                                     "sha256": "a" * 64},
                        "report_ref": ".agents/orchestration/runtime/w-evidence/review.md",
                        "report_sha256": "b" * 64}}
        state = {"workflow_id": "w", "current_state": "CODE_REVIEW",
                 "execution": {"review_cycle": 0, "project_knowledge": k}}
        records = [({"contract": "knowledge-core-review-boundary/v1", "cycle": 0,
                     "role": "code_reviewer"},
                    {"outcome": "accepted", "boundary": boundary})]
        with patch.object(core, "context", return_value=(k, {}, "w")), \
                patch.object(core, "closed", return_value=records), \
                patch.object(core, "evidence_bytes", return_value=b"{}"), \
                patch.object(core, "reconcile", return_value={"outcome": "passed"}):
            with self.assertRaises(CheckError):
                core.complete(Path("."), state)

    def test_vp002_retired_profile_retry_and_correction_surface_is_absent(self):
        """VP-002 / REQ-001: S and Harness retry authority and the correction/retry modules are not part of v6."""
        import importlib.util
        for name in ("s_post_retry_eligible", "s_retry_authority", "s_deferred_gate"):
            with self.subTest(core_symbol=name):
                self.assertFalse(hasattr(core, name), name + " must be retired from knowledge_core")
        for module in ("knowledge_retry_policy", "knowledge_retry_extension", "knowledge_correction_lineage",
                       "knowledge_return_correction", "knowledge_infrastructure_evidence",
                       "knowledge_owner_recovery"):
            with self.subTest(module=module):
                self.assertIsNone(importlib.util.find_spec(module), module + " must be deleted")

    def test_vp002_retry_predecessor_rejects_substituted_attempt_role_and_state(self):
        """VP-002 (generic part of the retired Harness admission suite): the retry ordinal and its
        predecessor are derived from the closed slot history, never chosen by the caller."""
        intent = "a" * 64
        first = {"dispatch_id": "t-01", "attempt": 1, "state": "TESTING", "role": "tester",
                 "intent_digest": intent, "slot_id": "slot"}
        second = {**first, "dispatch_id": "t-02", "attempt": 2}
        failed = [(first, {"outcome": "failed"})]
        for historical in (False, True):
            with self.subTest(historical=historical):
                core.check_retry_predecessor({}, second, failed, historical=historical)
                for name, boundary, prior in (
                        ("boolean ordinal", {**second, "attempt": True}, failed),
                        ("ordinal without a predecessor", second, []),
                        ("skipped ordinal", {**second, "attempt": 3}, failed),
                        ("predecessor under another role", {**second, "role": "implementer"}, failed),
                        ("predecessor in another state", {**second, "state": "REMEDIATION"}, failed)):
                    with self.assertRaises(CheckError, msg=name) as caught:
                        core.check_retry_predecessor({}, boundary, prior, historical=historical)
                    self.assertEqual(caught.exception.code, "retry_predecessor_invalid", name)

    def test_vp002_dispatch_schedule_order_and_writer_role_do_not_depend_on_a_profile(self):
        """VP-002 (generic part of the retired Harness admission suite): approved schedule order, the
        writer deadline and the designated writer role hold live and historically with no profile pin."""
        schedule = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["P1", "P2"]}
        intent = "a" * 64
        def boundary(did, role="tester", state="PRE_IMPLEMENT_TESTING"):
            return {"dispatch_id": did, "role": role, "state": state, "attempt": 1,
                    "intent_digest": intent, "slot_id": "slot-" + did}
        p1, p2 = boundary("P1"), boundary("P2")
        writer = boundary("W", "implementer", "IMPLEMENTATION")
        done = {"outcome": "accepted"}
        for historical in (False, True):
            with self.subTest(historical=historical):
                core.check_dispatch_schedule({}, schedule, p1, [], [], historical=historical)
                core.check_dispatch_schedule({}, schedule, p2, [(p1, done)], [], historical=historical)
                core.check_dispatch_schedule({}, schedule, writer, [(p1, done)], [], historical=historical)
                for code, candidate, records in (
                        ("schedule_order_violation", p1, [(p2, done)]),
                        ("earlier_after_writer_deadline", p2, [(writer, done)]),
                        ("writer_role_invalid", boundary("W", "tester", "TESTING"), [])):
                    with self.assertRaises(CheckError, msg=code) as caught:
                        core.check_dispatch_schedule({}, schedule, candidate, records, [],
                                                     historical=historical)
                    self.assertEqual(caught.exception.code, code)

    def test_vp002_case_evidence_refs_must_be_existing_regular_workspace_files(self):
        """VP-002 (strict pinned evidence retained from the retired correction suite): a final report
        is delivered only when every case evidence reference is an existing regular workspace file."""
        import tempfile
        from knowledge_stage_evidence import verify_final_report
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source.md").write_text("fixture source", encoding="utf-8")
            (root / "evidence.log").write_text("fixture output", encoding="utf-8")
            (root / "occupied-dir").mkdir()
            state = {"artifacts": {"verification_plan": "verification.md", "test_execution_plan": "plan.json"},
                     "testing": {"source_state": "IMPLEMENTATION"}}
            plan = {"source_change_ref": "source.md", "selected_cases": {"required": ["VP1"]}}
            def report(ref):
                return {"status": "failed", "verification_plan_ref": "verification.md",
                        "test_execution_plan_ref": "plan.json", "source_change_ref": "source.md",
                        "testing_source_state": "IMPLEMENTATION",
                        "case_results": [{"case_id": "VP1", "result": "failed", "evidence_mode": "executed",
                                          "evidence_refs": [ref]}],
                        "failures": [{"case_id": "VP1", "classification": "production_code",
                                      "probable_cause": "assertion failed"}],
                        "conclusion": {"result": "failed", "blocking_failures": ["VP1"]}}
            self.assertEqual(verify_final_report(root, state, plan, report("evidence.log"),
                                                 require_success=False), {"production_code"})
            for name, ref in (("absent", "missing.log"), ("absolute", "/abs/evidence.log"),
                              ("backslash", "evidence\\log"), ("directory", "occupied-dir"),
                              ("line_suffix", "evidence.log:12")):
                with self.subTest(ref=name), self.assertRaises(CheckError):
                    verify_final_report(root, state, plan, report(ref), require_success=False)

    def test_duplicate_dispatch_rejected(self):
        k = {"results": []}
        state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                 "execution": {"project_knowledge": k}}
        with patch.object(core, "context", return_value=(k, {}, "w")), \
                patch.object(core, "closed", return_value=[({"dispatch_id": "d"}, {})]), \
                patch.object(core, "dispatch_identity", return_value=({"dispatch_id": "d"}, "implementer", "approved_production")):
            with self.assertRaisesRegex(CheckError, "Dispatch identity already used"):
                core.prepare(Path("."), state, {})

    def test_result_without_boundary_rejected(self):
        k = {"results": []}
        state = {"workflow_id": "w", "execution": {"project_knowledge": k}}
        with patch.object(core, "context", return_value=(k, {}, "w")):
            with self.assertRaisesRegex(CheckError, "No outstanding boundary"):
                core.resolve(Path("."), state, {})

    def test_reconciliation_comparison_excludes_only_unobserved_drift(self):
        current = {"policy_drift": None, "outcome": "ready", "findings": [],
                   "intent_digest": "a"*64, "pending": [], "snapshot_digest": "b"*64}
        for drift in (True, False, None):
            self.assertTrue(core.same_reconciliation(current, {**current, "policy_drift": drift}))
        for key, value in (("intent_digest", "c"*64), ("outcome", "passed"),
                           ("findings", [{"code": "scope"}]), ("pending", [{"code": "doc"}]),
                           ("snapshot_digest", None), ("policy_drift", 0)):
            self.assertFalse(core.same_reconciliation(current, {**current, key: value}))
        self.assertFalse(core.same_reconciliation(current, {k:v for k,v in current.items() if k!="policy_drift"}))
        self.assertFalse(core.same_reconciliation({**current, "policy_drift": True}, current))

    def test_invalid_pointer_rejected(self):
        with self.assertRaises(CheckError):
            core.pointer(Path("."), "w", {"ref": "elsewhere.json", "sha256": "a"*64})

class LogicalArtifactBindingTests(unittest.TestCase):
    def test_typed_slot_mode_and_shape(self):
        from knowledge_stage_evidence import logical_reference
        self.assertEqual(logical_reference({"artifact_slot":"verification_plan","binding":"approved_revision"}),
                         ("verification_plan","approved_revision"))
        for value in (
            {"artifact_slot":"unknown","binding":"current_cycle"},
            {"artifact_slot":"test_report","binding":"latest"},
            {"artifact_slot":"verification_plan","binding":"current_cycle"},
            {"artifact_slot":"test_execution_plan","binding":"approved_revision"},
            {"artifact_slot":"test_report","binding":"current_cycle","target":"caller-chosen"},
            {"artifact_slot":"test_report","binding":"explicit_evidence"},
            {"artifact_slot":[],"binding":"current_cycle"},
        ):
            with self.subTest(value=value), self.assertRaises(CheckError):
                logical_reference(value)

    def test_explicit_reference_requires_exact_retained_identity(self):
        from knowledge_stage_evidence import logical_reference
        digest="a"*64
        value={"artifact_slot":"test_report","binding":"explicit_evidence","source":{
            "workflow_id":"w","dispatch_id":"d","cycle_token":"test-x","delivery_revision":1,
            "pointer":{"ref":f".agents/orchestration/runtime/w-evidence/core-artifact-{digest}.bin","sha256":digest}}}
        self.assertEqual(logical_reference(value),("test_report","explicit_evidence"))
        value["source"]["delivery_revision"]=True
        with self.assertRaises(CheckError):
            logical_reference(value)
        value["source"]["delivery_revision"]=1
        value["source"]["pointer"]["ref"]=".agents/orchestration/runtime/w-evidence/test-report.json"
        with self.assertRaises(CheckError):
            logical_reference(value)

    def test_approved_declaration_parser_is_standalone_and_confers_no_runtime_reuse(self):
        import json
        from knowledge_stage_evidence import approved_evidence_requirements
        pre={"artifact_slot":"pre_test_report","binding":"current_cycle","case_id":"VP-001"}
        final={"artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"}
        rows=[{"phase":"PRE_IMPLEMENT_TESTING","evidence_requirement":pre},
              {"phase":"TESTING","evidence_requirement":final}]
        def block(rows):
            return ("```json\n"+json.dumps({"evidence_requirements":rows})+"\n```\n").encode()
        for raw in (b"\xff",b"static_reuse: invalid",block([{"phase":[],"evidence_requirement":pre}])):
            with self.assertRaises(CheckError):
                approved_evidence_requirements(raw)
        self.assertTrue(approved_evidence_requirements(block(rows)))
        self.assertEqual(approved_evidence_requirements(b"# Legacy VP-001"),{})
        for raw in (block(rows+rows),block(rows)[:-4],b"evidence_requirement: invalid",b"```yaml\nevidence_requirement: invalid\n```"):
            with self.assertRaises(CheckError):
                approved_evidence_requirements(raw)

    def test_current_cycle_absent_output_missing_input_and_instance_isolation(self):
        import json
        import subprocess
        import tempfile
        from knowledge_stage_evidence import tester_cycle_bindings
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            subprocess.run(["git","init","-q",str(root)],check=True)
            (root/".gitignore").write_text(".agents/orchestration/runtime/\n",encoding="utf-8")
            for workflow in ("w1","w2"):
                for phase,plan,report,filename in (
                    ("PRE_IMPLEMENT_TESTING","pre_test_execution_plan","pre_test_report","pre-test-report.md"),
                    ("TESTING","test_execution_plan","test_report","test-report.json"),
                ):
                    with self.subTest(workflow=workflow,phase=phase):
                        prefix=f".agents/orchestration/runtime/{workflow}-evidence/"
                        plan_ref=prefix+plan+".json"
                        state={"workflow_id":workflow,"current_state":phase,"artifacts":{plan:plan_ref,report:None}}
                        (root/plan_ref).parent.mkdir(parents=True,exist_ok=True)
                        with self.assertRaises(CheckError):
                            tester_cycle_bindings(root,state,"cycle")
                        (root/plan_ref).write_text(json.dumps({"case":"VP-001"}),encoding="utf-8")
                        value=tester_cycle_bindings(root,state,"cycle")
                        self.assertEqual(value["inputs"][plan]["pointer"]["ref"],plan_ref)
                        self.assertEqual(value["outputs"][report]["target"],prefix+filename)
                        self.assertFalse((root/(prefix+filename)).exists())
                        state["artifacts"][report]=".agents/orchestration/runtime/foreign-evidence/"+filename
                        with self.assertRaises(CheckError):
                            tester_cycle_bindings(root,state,"cycle")



class Incident20261208CharacterizationTests(unittest.TestCase):
    """W00 baseline probes; replace defect assertions with fix acceptance tests.

    These minimized synthetic cases intentionally reproduce the existing v6
    guards. They do not claim a full replay of the original private workflow.
    """

    def test_w02_pending_reservation_matches_stage_and_result_deferral(self):
        preflight={"outcome":"ready","pending":[{"code":"registry_operation_pending"},
                                                   {"code":"target_doc_pending"}]}
        schedule={"writer_dispatch_id":"impl-03","before_writer_dispatch_ids":["prep-01","pre-01"]}
        for k in ({},):
            for stage,did in (("PREPARE_CODEBASE","prep-01"),("PRE_IMPLEMENT_TESTING","pre-01")):
                with self.subTest(profile=k,stage=stage):
                    for missing,denied in ((None,did),(schedule,"unreserved"),(schedule,"impl-03")):
                        with self.assertRaises(CheckError) as failure:
                            core.require_pending_reservation(k,missing,preflight,denied,stage)
                        self.assertEqual(failure.exception.code,"pending_schedule_missing")
                    core.require_pending_reservation(k,schedule,preflight,did,stage)
                    core.require_pending_reservation(k,None,{"outcome":"ready","pending":[]},did,stage)
            for did in ("impl-03","pre-01","post-01"):
                with self.assertRaises(CheckError) as failure:
                    core.require_pending_reservation(k,schedule,preflight,did,"TESTING")
                self.assertEqual(failure.exception.code,"pending_schedule_missing")
            core.require_pending_reservation(k,None,preflight,"impl-03","IMPLEMENTATION")

    def test_w02_plan_reservation_requires_pre_for_targets_or_registry_changes(self):
        from knowledge_staging_schedule import plan_reservation_issue
        schedule={"writer_dispatch_id":"writer","before_writer_dispatch_ids":["pre"]}
        for targets,changes in (({"cap":{}},{}),({},{"cap":{}}),({"cap":{}},{"cap":{}})):
            self.assertIsNotNone(plan_reservation_issue(targets,changes,None,fresh=True))
            self.assertIsNotNone(plan_reservation_issue(targets,changes,{**schedule,"before_writer_dispatch_ids":[]},fresh=True))
            self.assertIsNone(plan_reservation_issue(targets,changes,schedule,fresh=True))
        self.assertIsNone(plan_reservation_issue({}, {}, None, fresh=True))
        self.assertIsNone(plan_reservation_issue({"fulfilled":{}}, {}, None, fresh=False))
        self.assertIsNotNone(plan_reservation_issue({"cap":{}},{},schedule,fresh=True,before_writer_count=2))
        self.assertIsNone(plan_reservation_issue({"cap":{}},{},
            {**schedule,"before_writer_dispatch_ids":["prep","pre"]},fresh=True,before_writer_count=2))

    def test_w02_revision_reservation_uses_unconsumed_ordered_capacity(self):
        from knowledge_staging_schedule import revision_reservation_issue
        schedule={"writer_dispatch_id":"writer","before_writer_dispatch_ids":["p1","p2","p3"]}
        debt=[{"code":"target_doc_pending","path":".agents/domain/cap.md"}]
        self.assertIsNone(revision_reservation_issue(None,[],["writer"],before_writer_count=2))
        self.assertIsNotNone(revision_reservation_issue(None,debt,[],before_writer_count=1))
        self.assertIsNone(revision_reservation_issue(None,debt,[],before_writer_count=0))
        self.assertIsNotNone(revision_reservation_issue(schedule,debt,["writer"],before_writer_count=0))
        self.assertIsNotNone(revision_reservation_issue(schedule,debt,["p2"],before_writer_count=2))
        self.assertIsNone(revision_reservation_issue(schedule,debt,["p2"],before_writer_count=1))
        self.assertIsNone(revision_reservation_issue(schedule,debt,[],before_writer_count=2))

    def test_w02_stage_artifact_projection_cannot_repoint_inputs_or_other_outputs(self):
        import copy
        from knowledge_stage_evidence import verify_stage_artifact_update
        state={"workflow_id":"fixture","current_state":"PREPARE_CODEBASE","active_agent":"implementer",
               "artifacts":{"implementation_plan":"plan.md","codebase_preparation_manifest":None,
                            "test_report":None,"verification_plan":"verify.md"}}
        boundary={"state":"PREPARE_CODEBASE","role":"implementer"}
        for slot in ("implementation_plan","verification_plan","test_report"):
            changed=copy.deepcopy(state)
            changed["artifacts"][slot]="foreign.json"
            with self.assertRaisesRegex(CheckError,"cannot change artifact slot"):
                verify_stage_artifact_update(Path("."),state,changed,boundary)
        changed=copy.deepcopy(state)
        changed["artifacts"]["codebase_preparation_manifest"]="plan.md"
        with patch("knowledge_stage_evidence.preparation_artifact_pointer"):
            with self.assertRaisesRegex(CheckError,"aliases another protected slot"):
                verify_stage_artifact_update(Path("."),state,changed,boundary)
            changed["artifacts"]["codebase_preparation_manifest"]="fixture-manifest.json"
            verify_stage_artifact_update(Path("."),state,changed,boundary)
        with self.assertRaisesRegex(CheckError,"outstanding dispatch identity"):
            verify_stage_artifact_update(Path("."),state,changed,{**boundary,"role":"tester"})

    def test_w02_writer_must_cover_all_actual_pending_paths(self):
        pending={"outcome":"ready","pending":[
            {"code":"registry_operation_pending","path":".agents/domain/index.md"},
            {"code":"target_doc_pending","path":".agents/domain/cap.md"}]}
        schedule={"writer_dispatch_id":"writer","before_writer_dispatch_ids":["early"]}
        complete=[".agents/domain/index.md",".agents/domain/cap.md"]
        for stage in ("IMPLEMENTATION","REMEDIATION"):
            for current_schedule,did in ((schedule,"writer"),(None,"immediate"),(schedule,"other")):
                with self.subTest(stage=stage,did=did):
                    with self.assertRaises(CheckError) as failure:
                        core.require_writer_scope(current_schedule,pending,did,stage,complete[:1])
                    self.assertEqual(failure.exception.code,"pending_writer_scope_incomplete")
                    self.assertIn(complete[1],str(failure.exception))
                    core.require_writer_scope(current_schedule,pending,did,stage,complete)
            core.require_writer_scope(schedule,pending,"early",stage,[])
        core.require_writer_scope(None,{"outcome":"ready","pending":[]},"writer","IMPLEMENTATION",[])
        with self.assertRaises(CheckError):
            core.require_writer_scope(None,{"outcome":"ready","pending":[{}]},"writer","IMPLEMENTATION",complete)

    def test_w00_second_successful_unit_is_treated_as_retry(self):
        state = {"workflow_id": "synthetic-w00", "current_state": "IMPLEMENTATION",
                 "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING",
                              "to_state": "IMPLEMENTATION"}]}
        intent = "a" * 64
        first = {"dispatch_id": "impl-01", "attempt": 1,
                 "state": "IMPLEMENTATION", "role": "implementer",
                 "intent_digest": intent, "slot_id": core.logical_slot(state, intent)}
        second = {**first, "dispatch_id": "impl-02", "attempt": 2}
        core.check_retry_predecessor({}, first, [])
        with self.assertRaises(CheckError) as failure:
            core.check_retry_predecessor({}, second, [(first, {"outcome": "accepted"})])
        self.assertEqual(failure.exception.code, "retry_predecessor_invalid")
        # A genuine retry must remain possible, and only after failure.
        core.check_retry_predecessor({}, second, [(first, {"outcome": "failed"})])

    def test_w00_operational_blocker_is_compared_to_agent_event(self):
        import knowledge_transition as transition
        k = {"intent": {"sha256": "a" * 64}}
        state = {"current_state": "IMPLEMENTATION", "history": [], "execution": {"project_knowledge": k}}
        boundary = {"slot_id": "slot", "state": "IMPLEMENTATION",
                    "intent_digest": "a" * 64, "dispatch_id": "impl-01"}
        resolution = {"outcome": "accepted"}
        payload = {"dispatch_id": "impl-01", "proposed_event": "implementation_ready"}
        acceptance = {"schema": {"outcome": "valid"},
                      "dispatch_boundary": {"outcome": "verified"},
                      "transition": {"in_allowed_events": True}}
        with patch.object(transition, "context", return_value=(k, {}, "synthetic-w00")), \
                patch.object(transition, "closed", return_value=[(boundary, resolution)]), \
                patch.object(transition, "logical_slot", return_value="slot"), \
                patch("knowledge_result_lineage.committed_pointer", return_value="acceptance") as committed_pointer, \
                patch.object(transition, "pointer", return_value=acceptance) as read_acceptance, \
                patch("knowledge_result_lineage.committed_payload", return_value=(payload, [])) as committed_payload:
            self.assertEqual(transition.current_return(Path("."), state, "implementation_ready")[1], resolution)
            with self.assertRaisesRegex(CheckError, "Ordinary accepted return differs from proposed event"):
                transition.current_return(Path("."), state, "blocked")
            self.assertEqual(committed_payload.call_count, 2)
            committed_payload.assert_called_with(Path("."), "synthetic-w00", boundary, resolution)
            self.assertEqual(committed_pointer.call_count, 2)
            committed_pointer.assert_called_with(Path("."), "synthetic-w00", boundary, resolution, "acceptance")
            self.assertEqual(read_acceptance.call_count, 2)
            read_acceptance.assert_called_with(Path("."), "synthetic-w00", "acceptance")

    def test_w01a_core_cancellation_edges_are_user_only(self):
        from knowledge_transition import transition_edge, CORE
        root = Path(__file__).resolve().parents[2]
        for name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            for phase in CORE:
                with self.subTest(workflow=name, phase=phase):
                    _, guard = transition_edge(root, {"workflow_name":name,"current_state":phase},
                                               "cancelled", "CANCELLED")
                    self.assertEqual(guard,"user_cancelled_at_idle_frontier")
        state={"workflow_name":"wf_feature_development","current_state":"BLOCKED"}
        _, guard = transition_edge(root,state,"cancelled","CANCELLED")
        self.assertEqual(guard,"user_cancelled")

    def test_w00_git_delta_distinguishes_ignored_and_tracked_evidence(self):
        import subprocess
        import tempfile
        from check_knowledge_targets import strict_candidates

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def git(*args):
                return subprocess.run(["git", *args], cwd=root, check=True,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()

            git("init", "-q")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "Synthetic fixture")
            (root / ".gitignore").write_text("/runtime/\n", encoding="utf-8")
            git("add", ".gitignore")
            git("commit", "-qm", "baseline")
            head = git("rev-parse", "HEAD")
            (root / "runtime").mkdir()
            ref = "runtime/preparation.json"
            (root / ref).write_text("{}", encoding="utf-8")
            self.assertNotIn(ref, strict_candidates(root, head))
            # A tracked path remains a mutation even if its name looks like
            # an evidence artifact. Never exclude it solely by path prefix.
            git("add", "-f", ref)
            self.assertIn(ref, strict_candidates(root, head))


    def test_w02_capture_and_finalization_classifier_membership_parity(self):
        """RT-05/06 partial: ignored is not write authority or invisible delivery."""
        import json
        import subprocess
        import tempfile
        from check_knowledge_targets import (
            strict_candidates, capture_v2_baseline, changed_paths_v2, ignored_runtime_ref,
        )
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            def git(*args):
                return subprocess.run(["git", *args], cwd=root, check=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()
            def put(ref,content):
                dest=root/ref
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_text(content,encoding="utf-8")
            git("init","-q")
            git("config","user.email","fixture@example.invalid")
            git("config","user.name","Synthetic classifier fixture")
            put(".gitignore","/.agents/orchestration/runtime/\n")
            for path in ("src/changed.py","src/deleted.py","src/renamed.py"):
                put(path,"original")
            tracked=".agents/orchestration/runtime/w-evidence/tracked.json"
            ignored=".agents/orchestration/runtime/w-evidence/ignored.json"
            baseline_ref=".agents/orchestration/runtime/w-evidence/baseline.json"
            put(tracked,'{"tracked":true}')
            git("add",".gitignore","src/changed.py","src/deleted.py","src/renamed.py")
            git("add","-f",tracked)
            git("commit","-qm","baseline")
            head=git("rev-parse","HEAD")
            put("src/changed.py","modified")
            (root/"src/deleted.py").unlink()
            (root/"src/renamed.py").rename(root/"src/renamed-new.py")
            put("src/untracked.py","untracked original")
            put(tracked,'{"tracked":false}')
            put(ignored,'{"ignored":true}')
            expected={"src/changed.py","src/deleted.py","src/renamed.py",
                      "src/renamed-new.py","src/untracked.py",tracked}
            self.assertEqual(strict_candidates(root,head),expected)
            snapshot=capture_v2_baseline(root)
            self.assertEqual(set(snapshot["entries"]),expected)
            self.assertIsNone(snapshot["entries"]["src/deleted.py"])
            self.assertIsNone(snapshot["entries"]["src/renamed.py"])
            put(baseline_ref,json.dumps(snapshot))
            self.assertEqual(changed_paths_v2(root,baseline_ref),set())
            ignored_runtime_ref(root,"w",ignored)
            with self.assertRaises(CheckError):
                ignored_runtime_ref(root,"w",tracked)
            with self.assertRaises(CheckError):
                ignored_runtime_ref(root,"different-workflow",ignored)
            # Baseline comparison and mutation detection use the same
            # candidates, including tracked files inside ignored evidence.
            put(ignored,'{"ignored":"changed"}')
            self.assertEqual(changed_paths_v2(root,baseline_ref),set())
            put(tracked,'{"tracked":"changed again"}')
            put("src/untracked.py","untracked modified")
            put("src/deleted.py","original")
            put("src/after-capture.py","new")
            changed=changed_paths_v2(root,baseline_ref)
            self.assertEqual(changed,{tracked,"src/untracked.py",
                                      "src/deleted.py","src/after-capture.py"})
            self.assertNotIn(ignored,changed)


class W04ExecutionUnitProjectionTests(unittest.TestCase):
    def declaration(self):
        return """```yaml
execution_units:
  - unit_id: TASK-002
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: [TASK-001]
    change_ids: [CHG-002]
    paths: [src/B.java]
  - unit_id: TASK-001
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: []
    change_ids: [CHG-001]
    paths: [src/A.java]
```
"""

    def test_w04a_projection_is_deterministic_and_legacy_absent(self):
        from knowledge_execution_units import projection, require_legacy_execution
        from check_knowledge_targets import canonical_digest, digest_bytes
        raw = self.declaration().encode()
        paths = ["src/A.java", "src/B.java", "test/Test.java"]
        value = projection(raw, paths)
        self.assertEqual(value, projection(raw, list(reversed(paths))))
        self.assertEqual(value["plan_digest"], digest_bytes(raw))
        self.assertEqual(value["units_digest"], canonical_digest(value["units"]))
        self.assertEqual([u["unit_id"] for u in value["units"]], ["TASK-001", "TASK-002"])
        self.assertEqual(value["units"][1]["dependencies"], ["TASK-001"])
        self.assertEqual(value["units"][1]["paths"], ["src/B.java"])
        self.assertIsNone(projection(b"# Legacy plan\nNo structured declaration.", paths))
        require_legacy_execution({})
        with self.assertRaises(CheckError) as failure:
            require_legacy_execution({"execution_unit_projection": value})
        self.assertEqual(failure.exception.code, "execution_units_not_enabled")

    def test_w04a_invalid_declaration_fails_closed(self):
        from knowledge_execution_units import projection
        valid = self.declaration()
        paths = ["src/A.java", "src/B.java"]
        cases = [
            valid.replace("dependencies: [TASK-001]", "dependencies: [TASK-999]"),
            valid.replace("dependencies: []", "dependencies: [TASK-002]"),
            valid.replace("unit_id: TASK-001", "unit_id: TASK-002"),
            valid.replace("unit_id: TASK-001", "unit_id: task-002"),
            valid.replace("paths: [src/B.java]", "paths: [src/C.java]"),
            valid.replace("paths: [src/B.java]", "paths: [src/A.java]"),
            valid.replace("paths: [src/B.java]", "paths: [src/../B.java]"),
            valid.replace("role: implementer", "role: tester"),
            valid.replace("state: IMPLEMENTATION", "state: TESTING"),
            valid.replace("required: true", "required: false"),
            valid.replace("required: true", "required: maybe"),
            valid.replace("change_ids: [CHG-001]", "change_ids: []"),
            valid.replace("change_ids: [CHG-001]", "change_ids: [CHG-002]"),
            valid.replace("change_ids: [CHG-001]", "change_ids: [chg-002]"),
            valid.replace("required: true", "required: true\n    required: false"),
            valid + valid,
            valid.rsplit("```", 1)[0],
            "```yaml\nexecution_units: []\n```\n",
        ]
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(CheckError) as failure:
                projection(raw.encode(), paths)
            self.assertEqual(failure.exception.code, "execution_unit_projection_invalid")


    def test_w04c_reuse_only_paths_are_global_read_only(self):
        from knowledge_execution_units import projection, dispatch_fields, verify_writable_paths
        valid = self.declaration()
        raw = valid.replace("paths: [src/A.java]",
                            "paths: [src/A.java]\n    reuse_only_paths: [test/Existing.java]")
        paths = ["src/A.java", "src/B.java", "test/Existing.java"]
        value = projection(raw.encode(), paths)
        plan = {"execution_unit_projection": value}
        self.assertEqual(value["units"][0]["reuse_only_paths"], ["test/Existing.java"])
        self.assertNotIn("reuse_only_paths", projection(valid.encode(),paths)["units"][0])
        for candidate in (
            raw.replace("test/Existing.java]", "src/B.java]"),
            raw.replace("test/Existing.java]", "SRC/B.java]"),
            raw.replace("test/Existing.java]", "test/*.java]"),
            raw.replace("test/Existing.java]", "test/../Existing.java]"),
            raw.replace("test/Existing.java]", "test/Existing.java, TEST/Existing.java]"),
        ):
            with self.subTest(candidate=candidate), self.assertRaises(CheckError):
                projection(candidate.encode(), paths)
        for stage,role in (("PREPARE_CODEBASE","implementer"),("PRE_IMPLEMENT_TESTING","tester"),
                           ("IMPLEMENTATION","implementer"),("TESTING","tester"),
                           ("REMEDIATION","implementer")):
            for historical in (False, True):
                with self.subTest(stage=stage,historical=historical), self.assertRaises(CheckError) as error:
                    dispatch_fields(Path("."), {"current_state":stage}, plan, {"agent":role},
                                    ["test/Existing.java"], [], "a"*64, historical=historical)
                self.assertEqual(error.exception.code,"reuse_only_mutation_forbidden")
        verify_writable_paths(plan, ["src/A.java", "src/B.java"])
        with self.assertRaises(CheckError):
            verify_writable_paths(plan, ["TEST/Existing.java"])
        with self.assertRaises(CheckError):
            verify_writable_paths(plan, None)
        # Unchanged legacy declarations do not impose new read-only semantics.
        verify_writable_paths({"execution_unit_projection":projection(valid.encode(),paths)},None)

    def test_w04c_explicit_handover_and_accountable_task_groups(self):
        from knowledge_execution_units import projection, handover_owners
        valid=self.declaration()
        paths=["src/A.java","src/B.java"]
        shared=valid.replace("paths: [src/B.java]",
                             "paths: [src/A.java, src/B.java]\n    handover_paths: [src/A.java]")
        value=projection(shared.encode(),paths)
        self.assertEqual(handover_owners({"execution_unit_projection":value}),
                         {"src/A.java":("TASK-001","TASK-002")})
        for invalid in (
            shared.replace("    handover_paths: [src/A.java]\n",""),
            shared.replace("dependencies: [TASK-001]","dependencies: []"),
            shared.replace("handover_paths: [src/A.java]","handover_paths: [src/B.java]"),
            shared.replace("paths: [src/A.java]\n","paths: [src/A.java]\n    handover_paths: [src/A.java]\n",1),
            shared.replace("required: true","required: false",1),
            valid.replace("paths: [src/A.java]","paths: [src/A.java]\n    handover_paths: [src/A.java]"),
            valid.replace("change_ids: [CHG-001]","change_ids: [CHG-001]\n    task_ids: [TASK-001, TASK-002]"),
            valid.replace("change_ids: [CHG-001]","change_ids: [CHG-001]\n    task_ids: [TASK-003]"),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(CheckError):
                projection(invalid.encode(),paths)
        grouped=valid.replace("unit_id: TASK-002","unit_id: GROUP-002").replace(
            "change_ids: [CHG-002]","change_ids: [CHG-002]\n    task_ids: [TASK-002, TASK-003]")
        self.assertEqual(projection(grouped.encode(),paths)["units"][0]["task_ids"],["TASK-002","TASK-003"])

    def test_w04b_post_failure_entry_carries_only_current_dependency_receipts(self):
        from knowledge_execution_units import (projection,completion_record,verify_dependency_lineage,
                                                by_id,dependency_closure)
        digest="a"*64
        plan={"execution_unit_projection":projection(self.declaration().encode(),["src/A.java","src/B.java"])}
        history=[{"sequence":1,"from_state":"PRE_IMPLEMENT_TESTING","to_state":"IMPLEMENTATION","event":"baseline_ready"},
                 {"sequence":2,"from_state":"IMPLEMENTATION","to_state":"TESTING","event":"implementation_ready"},
                 {"sequence":3,"from_state":"TESTING","to_state":"IMPLEMENTATION","event":"production_failure"}]
        state={"workflow_id":"w","current_state":"IMPLEMENTATION","history":history}
        def record(uid,entry,outcome,receipt,deps):
            old={**state,"history":history[:entry]}
            b={"execution_unit_id":uid,"state":"IMPLEMENTATION","role":"implementer",
               "intent_digest":digest,"entry_sequence":entry,
               "slot_id":core.logical_slot(old,digest,execution_unit_id=uid,role="implementer"),
               "unit_dependency_receipts":deps}
            return b,{"outcome":outcome,"receipt":receipt}
        a1=record("TASK-001",1,"accepted",{"ref":"a1"}, {})
        b1=record("TASK-002",1,"accepted",{"ref":"b1"},{"TASK-001":a1[1]["receipt"]})
        records=[a1,b1]
        self.assertEqual(completion_record(state,plan,records,digest,"TASK-001"),a1)
        self.assertEqual(completion_record(state,plan,records,digest,"TASK-002"),b1)
        units=by_id(plan)
        self.assertEqual(dependency_closure(units,["TASK-002"]),{"TASK-001","TASK-002"})
        self.assertEqual(dependency_closure(units,[]),set())
        verify_dependency_lineage(units,{"TASK-001":a1[0],"TASK-002":b1[0]},
                                  {"TASK-001":a1[1]["receipt"],"TASK-002":b1[1]["receipt"]})
        failed=record("TASK-001",3,"failed",{"ref":"failed"}, {})
        with self.assertRaises(CheckError):
            completion_record(state,plan,records+[failed],digest,"TASK-001")
        a2=record("TASK-001",3,"accepted",{"ref":"a2"}, {})
        # VP-005: re-entry keeps the same work; the later accepted record supersedes via ordering.
        self.assertEqual(a1[0]["slot_id"],a2[0]["slot_id"])
        self.assertEqual(completion_record(state,plan,records+[failed,a2],digest,"TASK-001"),a2)
        with self.assertRaisesRegex(CheckError,"dependency evidence was superseded"):
            verify_dependency_lineage(units,{"TASK-001":a2[0],"TASK-002":b1[0]},
                                      {"TASK-001":a2[1]["receipt"],"TASK-002":b1[1]["receipt"]})
        b2=record("TASK-002",3,"accepted",{"ref":"b2"},{"TASK-001":a2[1]["receipt"]})
        verify_dependency_lineage(units,{"TASK-001":a2[0],"TASK-002":b2[0]},
                                  {"TASK-001":a2[1]["receipt"],"TASK-002":b2[1]["receipt"]})
        for unsupported in ({**plan,"unit_staging_candidate":{"diagnostic":True}},
            {"execution_unit_projection":projection(self.declaration().replace("paths: [src/B.java]",
                "paths: [src/A.java, src/B.java]\n    handover_paths: [src/A.java]").encode(),
                ["src/A.java","src/B.java"])}):
            with self.assertRaises(CheckError):
                completion_record(state,unsupported,records,digest,"TASK-001")
        with self.assertRaises(CheckError):
            completion_record(state,plan,records,"b"*64,"TASK-001")
        wrong_route={**state,"history":[*history[:2],{**history[2],"event":"unapproved"}]}
        with self.assertRaises(CheckError):
            completion_record(wrong_route,plan,records,digest,"TASK-001")

    def test_w04b_dependency_revalidation_requires_prior_approved_snapshot(self):
        from knowledge_execution_units import (projection, dependency_revalidation,
                                                verify_completion, by_id)
        from check_knowledge_targets import canonical_digest
        raw=self.declaration().replace("paths: [src/B.java]",
                                      "paths: [src/B.java]\n    allow_dependency_revalidation: true")
        plan={"execution_unit_projection":projection(raw.encode(),["src/A.java","src/B.java"])}
        history=[{"sequence":1,"from_state":"PRE_IMPLEMENT_TESTING","to_state":"IMPLEMENTATION","event":"baseline_ready"},
                 {"sequence":2,"from_state":"IMPLEMENTATION","to_state":"TESTING","event":"implementation_ready"},
                 {"sequence":3,"from_state":"TESTING","to_state":"IMPLEMENTATION","event":"production_failure"}]
        state={"workflow_id":"w","current_state":"IMPLEMENTATION","history":history}
        digest="a"*64
        uid="TASK-002"
        paths=by_id(plan)[uid]["paths"]
        snapshot={paths[0]:{"sha256":"b"*64,"mode":420}}
        base={"workflow_id":"w","execution_unit_id":uid,"state":"IMPLEMENTATION","role":"implementer",
              "intent_digest":digest,"allowed_paths":paths,
              "execution_unit_projection_digest":plan["execution_unit_projection"]["units_digest"],
              "execution_unit_scope_digest":canonical_digest(paths)}
        def boundary(entry, deps):
            return {**base,"entry_sequence":entry,"slot_id":core.logical_slot(
                {**state,"history":history[:entry]},digest,execution_unit_id=uid,role="implementer"),
                "unit_dependency_receipts":{"TASK-001":{"ref":deps}},"baseline":{"ref":"baseline"}}
        old=boundary(1,"a1")
        new=boundary(3,"a2")
        previous={"ref":"previous"}
        records=[(old,{"outcome":"accepted","receipt":previous})]
        completion={"unit_id":uid,"scope_digest":base["execution_unit_scope_digest"],
                    "projection_digest":base["execution_unit_projection_digest"],
                    "actual_paths":paths,"snapshot":snapshot}
        prior={"intent_digest":digest,"ordinary_success":True,"pending":[],"findings":[],
               "staging_schedule":None,"execution_unit_completion":completion}
        evidence={"previous":prior,"baseline":{"entries":snapshot}}
        def read(root, workflow, ref, **kwargs):
            return evidence[ref["ref"]]
        with patch("knowledge_core.pointer",side_effect=read):
            proof=dependency_revalidation(Path("."),state,plan,records,new,snapshot,historical=True)
            receipt={**prior,"outcome":"not_enabled","execution_unit_completion":
                     {**completion,"actual_paths":[],"revalidation":proof}}
            payload={"result":{"compile_validation":{"result":"passed"}},"gaps":[]}
            self.assertEqual(verify_completion(Path("."),new,receipt,payload,[],historical=True,
                                              state=state,plan=plan,records=records)["revalidation"],proof)
            for invalid_state,invalid_plan,invalid_records,invalid_boundary,invalid_snapshot in (
                ({**state,"history":history[:1]},plan,records,old,snapshot),
                (state,{"execution_unit_projection":projection(self.declaration().encode(),
                    ["src/A.java","src/B.java"])},records,new,snapshot),
                (state,plan,[],new,snapshot),
                (state,plan,records,boundary(3,"a1"),snapshot),
                (state,plan,records,new,{paths[0]:{"sha256":"c"*64,"mode":420}})):
                with self.assertRaises(CheckError):
                    dependency_revalidation(Path("."),invalid_state,invalid_plan,invalid_records,
                                            invalid_boundary,invalid_snapshot,historical=True)
            with self.assertRaises(CheckError):
                verify_completion(Path("."),new,{**receipt,"execution_unit_completion":
                    {**receipt["execution_unit_completion"],"revalidation":{}}},payload,[],
                    historical=True,state=state,plan=plan,records=records)
            evidence["baseline"]={"entries":{}}
            with self.assertRaises(CheckError):
                dependency_revalidation(Path("."),state,plan,records,new,snapshot,historical=True)

    def test_w06_rt17_accepted_unit_requires_compile_and_no_blocking_gap(self):
        """RT17: an accepted receipt alone cannot satisfy the unit gate."""
        from knowledge_execution_units import verify_completion
        from check_knowledge_targets import canonical_digest
        paths = ["src/A.java"]
        snapshot = {paths[0]: {"sha256": "b" * 64, "mode": 420}}
        boundary = {"execution_unit_id": "TASK-001", "allowed_paths": paths,
                    "execution_unit_scope_digest": canonical_digest(paths),
                    "execution_unit_projection_digest": "a" * 64}
        completion = {"unit_id": boundary["execution_unit_id"],
                      "scope_digest": boundary["execution_unit_scope_digest"],
                      "projection_digest": boundary["execution_unit_projection_digest"],
                      "actual_paths": paths, "snapshot": snapshot}
        receipt = {"outcome": "not_enabled", "ordinary_success": True,
                   "pending": [], "findings": [], "staging_schedule": None,
                   "execution_unit_completion": completion}
        payload = {"result": {"compile_validation": {"result": "passed"}},
                   "gaps": [{"blocking": False}]}
        for historical in (False, True):
            with self.subTest(historical=historical), \
                    patch("knowledge_execution_units.unit_snapshot", return_value=snapshot):
                self.assertEqual(verify_completion(Path("."), boundary, receipt, payload,
                                                   paths, historical=historical), completion)
                for invalid in ({**payload, "gaps": [{"blocking": True}]},
                                {**payload, "result": {"compile_validation": {"result": "failed"}}}):
                    with self.assertRaisesRegex(CheckError, "Unit completion lacks substantive"):
                        verify_completion(Path("."), boundary, receipt, invalid, paths,
                                          historical=historical)

    def test_w04_unsupported_revalidation_and_allocated_revision_admission(self):
        from knowledge_execution_units import (projection, require_supported_execution,
                                                pre_unit_revision, make_completion)
        from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
        paths=["src/A.java","src/B.java"]
        raw=self.declaration().replace("paths: [src/B.java]",
            "paths: [src/B.java]\n    allow_dependency_revalidation: true")
        plan={"workflow_id":"w","plan_digest":"a"*64,"outcome":"not_enabled",
              "previous_intent_digest":None,"execution_unit_projection":projection(raw.encode(),paths)}
        require_supported_execution({},plan,{"staging_schedule":None})
        schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-002",
                  "allowed_before_writer_units":["TASK-001"],
                  "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                  "must_reconcile_by":UNIT_DEADLINE}
        shared={**plan,"execution_unit_projection":projection(raw.replace(
            "paths: [src/B.java]","paths: [src/A.java, src/B.java]\n    handover_paths: [src/A.java]").encode(),paths)}
        require_supported_execution({},shared,{"staging_schedule":None})
        for k,p,scope,code in (
            ({},plan,{"staging_schedule":schedule},"execution_unit_revalidation_unsupported"),
            ({},shared,{"staging_schedule":schedule},"execution_unit_revalidation_unsupported")):
            with self.subTest(code=code),self.assertRaises(CheckError) as failure:
                require_supported_execution(k,p,scope)
            self.assertEqual(failure.exception.code,code)
        prior={"sha256":"b"*64,"ref":"old-intent"}
        revised={**plan,"previous_intent_digest":prior["sha256"]}
        # Explicit revisions after allocation cannot create retry credit or
        # silently migrate a previously accepted completion.
        with self.assertRaises(CheckError) as failure:
            pre_unit_revision(Path("."),"w",prior,{"ref":"old-plan"},
                {"plan_digest":plan["plan_digest"],"staging_schedule":None},plan,revised,
                {"staging_schedule":None},[({"state":"IMPLEMENTATION","execution_unit_id":"TASK-001"},
                                            {"outcome":"accepted"})])
        self.assertEqual(failure.exception.code,"execution_unit_revision_unsupported")
        with patch("knowledge_execution_units.unit_snapshot",return_value={}):
            with self.assertRaises(CheckError):
                make_completion(Path("."),{"allowed_paths":paths},[])

    def test_vp002_unprofiled_shared_lane_admits_exactly_two_owners(self):
        """VP-002 (generic part of the retired S chain suite): with no profile a shared path has two
        owners and one handover successor; a third owner is refused."""
        from knowledge_execution_units import projection
        row = ("  - unit_id: %s\n    state: IMPLEMENTATION\n    role: implementer\n    required: true\n"
               "    dependencies: [%s]\n    change_ids: [CHG-00%s]\n    paths: [src/P.py]\n%s")
        handover = "    handover_paths: [src/P.py]\n"
        def declaration(*owners):
            rows = [row % (uid, owners[index - 1] if index else "", uid[-1], handover if index else "")
                    for index, uid in enumerate(owners)]
            return ("```yaml\nexecution_units:\n" + "".join(rows) + "```\n").encode()
        two = projection(declaration("TASK-001", "TASK-002"), ["src/P.py"])
        self.assertEqual([unit["unit_id"] for unit in two["units"]], ["TASK-001", "TASK-002"])
        with self.assertRaises(CheckError) as caught:
            projection(declaration("TASK-001", "TASK-002", "TASK-003"), ["src/P.py"])
        self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")
        self.assertIn("exactly two owners", str(caught.exception))

    def test_w04c_handover_requires_pinned_regular_file_baseline(self):
        from knowledge_execution_units import projection,verify_handover_baseline
        raw=self.declaration().replace("paths: [src/B.java]",
            "paths: [src/A.java, src/B.java]\n    handover_paths: [src/A.java]")
        plan={"execution_unit_projection":projection(raw.encode(),["src/A.java","src/B.java"])}
        boundary={"execution_unit_id":"TASK-002"}
        for invalid in ({},{"src/A.java":None},{"src/A.java":{"sha256":"bad","mode":420}}):
            with self.assertRaises(CheckError):
                verify_handover_baseline(plan,boundary,{"entries":invalid})
        verify_handover_baseline(plan,boundary,{"entries":{"src/A.java":{"sha256":"a"*64,"mode":420}}})
        verify_handover_baseline(plan,{"execution_unit_id":"TASK-001"},{"entries":{}})

    def test_w04a_review_and_retained_source_identity(self):
        from copy import deepcopy
        from knowledge_execution_units import (projection_receipt, verify_identity,
            verify_source, verify_approved_scope, retain_source, verify_retained)
        raw = self.declaration().encode()
        paths = ["src/A.java", "src/B.java", "test/Test.java"]
        value = projection_receipt(raw, paths, "w")
        plan = {"workflow_id": "w", "plan_digest": value["plan_digest"],
                "plan_ref": "plan.md", "planned_paths": paths,
                "execution_unit_projection": value}
        scope = {k: plan[k] for k in ("workflow_id", "plan_digest", "planned_paths")}
        approval = {"approved_scope": paths[:2], "approved_verification_scope": paths[2:]}
        self.assertEqual(verify_identity(plan, scope), value)
        self.assertEqual(verify_source(plan, raw), value)
        verify_approved_scope(value, approval)
        with self.assertRaises(CheckError):
            verify_approved_scope(value, {"approved_scope": paths[:1],
                                          "approved_verification_scope": paths[1:]})
        with self.assertRaises(CheckError):
            verify_source(plan, raw + b"\n")
        altered = deepcopy(plan)
        altered["execution_unit_projection"]["source_snapshot"]["sha256"] = "f" * 64
        with self.assertRaises(CheckError):
            verify_identity(altered, scope)
        with patch("check_knowledge_targets.evidence_bytes", return_value=raw), \
                patch("knowledge_artifact_history.retain_bytes", return_value=value["source_snapshot"]) as store:
            retain_source(Path("."), plan, approval)
            store.assert_called_once_with(Path("."), "w", raw)
        with patch.object(core, "pointer", return_value=raw) as read:
            self.assertEqual(verify_retained(Path("."), plan, approval, historical=True), value)
            read.assert_called_once_with(Path("."), "w", value["source_snapshot"], json=False, historical=True)
        with patch.object(core, "pointer", return_value=raw + b"\n"):
            with self.assertRaises(CheckError):
                verify_retained(Path("."), plan, approval, historical=True)

    def test_w04b_slot_v2_independent_attempts_and_intent_stability(self):
        state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                 "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING",
                              "to_state": "IMPLEMENTATION"}]}
        intent = "a" * 64
        def slot(unit, digest=intent):
            return core.logical_slot(state, digest, execution_unit_id=unit, role="implementer")
        a, b = slot("TASK-001"), slot("TASK-002")
        self.assertNotEqual(a, b)
        self.assertEqual(a, slot("TASK-001", "b" * 64))
        # REQ-002 / VP-004: work identity is (role, phase, unit, generation). Neither the
        # stage-entry sequence nor the intent digest is part of it, so a failure-route
        # re-entry and an intent revision keep the same work and its consumed budget.
        reentered = {**state, "history": state["history"] + [
            {"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "TESTING"},
            {"sequence": 3, "from_state": "TESTING", "to_state": "IMPLEMENTATION"}]}
        self.assertEqual(a, core.logical_slot(reentered, intent, execution_unit_id="TASK-001", role="implementer"),
                         "re-entering IMPLEMENTATION after a TESTING failure must keep the same work")
        self.assertEqual(core.logical_slot(state, intent), core.logical_slot(state, "b" * 64),
                         "the default work of a role/phase must not depend on the intent digest")
        def approved(generation, new_generation=False):
            return {**state, "approval": {"works": [{
                "role": "implementer", "phase": "IMPLEMENTATION", "unit_id": "TASK-001",
                "generation": generation, "new_generation": new_generation}]}}
        g1, g2 = approved(1), approved(2, True)
        work_g1 = core.logical_slot(g1, intent, execution_unit_id="TASK-001", role="implementer")
        self.assertEqual(work_g1, core.logical_slot(g1, "b" * 64, execution_unit_id="TASK-001", role="implementer"))
        self.assertNotEqual(work_g1, core.logical_slot(g2, intent, execution_unit_id="TASK-001", role="implementer"),
                            "an approval declaring new_generation must open a new work with a fresh budget")
        first = {"dispatch_id": "impl-01", "state": "IMPLEMENTATION", "role": "implementer",
                 "intent_digest": intent, "execution_unit_id": "TASK-001", "slot_id": a, "attempt": 1}
        second = {**first, "dispatch_id": "impl-02", "execution_unit_id": "TASK-002", "slot_id": b}
        records = [(first, {"outcome": "accepted"})]
        core.check_retry_predecessor({}, second, [(x,y) for x,y in records if x["slot_id"]==b])
        retry = {**first, "dispatch_id": "impl-03", "attempt": 2}
        for historical in (False, True):
            with self.assertRaises(CheckError):
                core.check_retry_predecessor({}, retry, records, historical=historical)
            failed = [(first, {"outcome": "failed"})]
            core.check_retry_predecessor({}, retry, failed, historical=historical)
            with self.assertRaises(CheckError):
                core.check_retry_predecessor({}, {**retry, "execution_unit_id": "TASK-002"},
                                             failed, historical=historical)
            with self.assertRaises(CheckError):
                core.check_retry_predecessor({}, {**retry, "intent_digest": "b" * 64},
                                             failed, historical=historical)
        # VP-004: five attempts per work on any unit, the sixth is refused with the single public code.
        def refusal(boundary, prior, historical):
            try:
                core.check_retry_predecessor({}, boundary, prior, historical=historical)
            except CheckError as caught:
                return caught.code
            return None
        def numbered(n):
            return {**first, "dispatch_id": f"impl-b{n:02d}", "attempt": n}
        spent = [(numbered(n), {"outcome": "failed"}) for n in range(1, 6)]
        for historical in (False, True):
            for n in range(1, 6):
                self.assertIsNone(refusal(numbered(n), spent[:n - 1], historical),
                                  f"attempt {n} of one work must be admitted (budget is five, historical={historical})")
            self.assertEqual(refusal(numbered(6), spent, historical), "slot_attempts_exhausted")
            self.assertEqual(refusal({**numbered(6), "intent_digest": "b" * 64}, spent, historical),
                             "slot_attempts_exhausted", "an intent revision must keep the consumed spend")
        # VP-005: after a failure-route re-entry only the failed work reopens, with the next ordinal.
        reopened = core.logical_slot(reentered, intent, execution_unit_id="TASK-001", role="implementer")
        prior = [(x, y) for x, y in [(first, {"outcome": "failed"})] if x["slot_id"] == reopened]
        reopen = {**first, "dispatch_id": "impl-b-reopen", "slot_id": reopened, "attempt": 2}
        for historical in (False, True):
            self.assertIsNone(refusal(reopen, prior, historical),
                              "the failed work must reopen with an ordinal continuing from its prior spend")
            self.assertEqual(refusal({**reopen, "attempt": 1}, prior, historical), "retry_predecessor_invalid")
        state["history"] += [{"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "BLOCKED"},
                             {"sequence": 3, "from_state": "BLOCKED", "to_state": "IMPLEMENTATION"}]
        self.assertEqual(a, slot("TASK-001"))
        with self.assertRaises(CheckError):
            core.logical_slot(state, intent, execution_unit_id="TASK-001", role="tester")


    def test_w04d_logical_schedule_candidate_feasibility_and_legacy_reader(self):
        import json
        from copy import deepcopy
        from check_knowledge_targets import INDEX, read_staging_schedule
        from knowledge_execution_units import projection, require_supported_execution
        from knowledge_staging_schedule import (UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE,
            validate_unit_schedule, unit_plan_feasibility, validate_schedule)
        doc = ".agents/knowledge/domain/refund.md"
        raw = self.declaration().replace("paths: [src/B.java]",
                                          "paths: [src/B.java, " + doc + ", " + INDEX + "]").encode()
        value = projection(raw, ["src/A.java", "src/B.java", doc, INDEX])
        schedule = {"contract": UNIT_SCHEDULE_CONTRACT, "writer_unit_id": "TASK-002",
                    "allowed_before_writer_units": ["TASK-001"],
                    "allowed_before_writer_checkpoints": ["PRE_IMPLEMENT_TESTING"],
                    "must_reconcile_by": UNIT_DEADLINE}
        targets = {"cap": {"doc": doc}}
        changes = {"cap": {"operation": "register"}}
        proof = unit_plan_feasibility(schedule, value, targets, changes, preparation_required=False)
        self.assertEqual(proof["required_writer_paths"], sorted([doc, INDEX]))
        self.assertFalse(proof["activation_authorized"])
        self.assertEqual(validate_unit_schedule(schedule), schedule)
        for candidate in (
            {**schedule, "writer_unit_id":"TASK-999"},
            {**schedule, "allowed_before_writer_units":[]},
            {**schedule, "allowed_before_writer_units":["TASK-001", "TASK-999"]},
            {**schedule, "allowed_before_writer_units":["TASK-001", "task-001"]},
            {**schedule, "allowed_before_writer_checkpoints":[]},
            {**schedule, "must_reconcile_by":"COMPLETED"},
            {**schedule, "writer_dispatch_id":"physical-attempt"},
        ):
            with self.subTest(candidate=candidate), self.assertRaises(CheckError):
                unit_plan_feasibility(candidate, value, targets, changes, preparation_required=False)
        for changed in (None, {**value, "units": [{**u, "required":False} if u["unit_id"]=="TASK-002" else u
                                                   for u in value["units"]]},
                        {**value, "units":[{**u, "paths":["src/B.java"]} if u["unit_id"]=="TASK-002" else u
                                           for u in value["units"]]}):
            with self.assertRaises(CheckError):
                unit_plan_feasibility(schedule, changed, targets, changes, preparation_required=False)
        with self.assertRaises(CheckError):
            unit_plan_feasibility(schedule, value, targets, changes, preparation_required=True)
        prep = {**schedule, "allowed_before_writer_checkpoints":["PREPARE_CODEBASE", "PRE_IMPLEMENT_TESTING"]}
        self.assertFalse(unit_plan_feasibility(prep, value, targets, changes,
                                               preparation_required=True)["activation_authorized"])
        with self.assertRaises(CheckError):
            unit_plan_feasibility(schedule, value, {}, {}, preparation_required=False)
        with patch("check_knowledge_targets.evidence_bytes", return_value=json.dumps(schedule).encode()):
            self.assertEqual(read_staging_schedule(Path("."), "schedule.json", planning_only=True), schedule)
            with self.assertRaises(CheckError) as caught:
                read_staging_schedule(Path("."), "schedule.json")
            self.assertEqual(caught.exception.code, "unit_staging_not_enabled")
        with self.assertRaises(CheckError):
            require_supported_execution({}, {}, {"staging_schedule":schedule})
        legacy={"writer_dispatch_id":"writer-1","before_writer_dispatch_ids":["pre-1"]}
        with patch("check_knowledge_targets.evidence_bytes", return_value=json.dumps(legacy).encode()):
            self.assertEqual(read_staging_schedule(Path("."), "schedule.json"), legacy)
            self.assertEqual(read_staging_schedule(Path("."), "schedule.json", planning_only=True), legacy)
        self.assertEqual(validate_schedule(legacy), legacy)


    def test_w04d_logical_frontier_uses_unit_not_physical_attempt(self):
        from knowledge_staging_schedule import (UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE,
            staging_slot, deferral_allowed, writer_accepted)
        schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-002",
                  "allowed_before_writer_units":["TASK-001"],
                  "allowed_before_writer_checkpoints":["PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING"],
                  "must_reconcile_by":UNIT_DEADLINE}
        digest="a"*64
        def unit(uid,did,attempt=1):
            return {"dispatch_id":did,"execution_unit_id":uid,"state":"IMPLEMENTATION",
                    "role":"implementer","slot_version":2,"attempt":attempt,"intent_digest":digest}
        def checkpoint(stage,role,did,attempt=1):
            return {"dispatch_id":did,"state":stage,"role":role,"attempt":attempt,"intent_digest":digest}
        early=unit("TASK-001","try-1")
        retry=unit("TASK-001","try-2",2)
        writer=unit("TASK-002","try-3")
        writer_retry=unit("TASK-002","try-4",2)
        later=unit("TASK-003","TASK-001")
        prep=checkpoint("PREPARE_CODEBASE","implementer","prep-1")
        pre=checkpoint("PRE_IMPLEMENT_TESTING","tester","pre-1")
        pre_retry=checkpoint("PRE_IMPLEMENT_TESTING","tester","pre-2",2)
        post=checkpoint("TESTING","tester","TASK-001")
        failed={"outcome":"failed"}
        accepted={"outcome":"accepted"}
        self.assertEqual(staging_slot(schedule,early),staging_slot(schedule,retry))
        self.assertEqual(staging_slot(schedule,writer),staging_slot(schedule,writer_retry))
        self.assertEqual(staging_slot(schedule,pre),staging_slot(schedule,pre_retry))
        self.assertTrue(deferral_allowed(schedule,early))
        self.assertTrue(deferral_allowed(schedule,retry))
        self.assertTrue(deferral_allowed(schedule,pre_retry))
        for boundary in (writer,writer_retry,later,post):
            self.assertFalse(deferral_allowed(schedule,boundary))
        for historical in (False,True):
            core.check_dispatch_schedule({},schedule,retry,[(early,failed)],[(early,failed)],historical=historical)
            core.check_dispatch_schedule({},schedule,pre_retry,[(prep,accepted),(pre,failed)],
                                         [(pre,failed)],historical=historical)
            records=[(early,accepted),(writer,failed)]
            core.check_dispatch_schedule({},schedule,writer_retry,records,[(writer,failed)],historical=historical)
            self.assertFalse(writer_accepted(schedule,records,digest))
            for boundary in (retry,later,post,pre_retry):
                with self.assertRaises(CheckError):
                    core.check_dispatch_schedule({},schedule,boundary,records,[],historical=historical)
            records.append((writer_retry,accepted))
            self.assertTrue(writer_accepted(schedule,records,digest))
            self.assertFalse(writer_accepted(schedule,records,"b"*64))
            core.check_dispatch_schedule({},schedule,later,records,[],historical=historical)
            core.check_dispatch_schedule({},schedule,post,records,[],historical=historical)
            with self.assertRaises(CheckError):
                core.check_dispatch_schedule({},schedule,early,records,[],historical=historical)
            with self.assertRaises(CheckError):
                core.check_dispatch_schedule({},schedule,prep,[(pre,failed)],[],historical=historical)
            with self.assertRaises(CheckError):
                core.check_dispatch_schedule({},schedule,{**writer_retry,"intent_digest":"b"*64},
                                             records,[],historical=historical)
        for bad in ({**early,"role":"tester"},{**early,"slot_version":1},
                    {**post,"execution_unit_id":"TASK-001"},{**pre,"role":"implementer"}):
            with self.assertRaises(CheckError):
                staging_slot(schedule,bad)
        debt={"outcome":"ready","pending":[{"code":"target_doc_pending","path":"doc.md"}]}
        core.require_pending_reservation({},schedule,debt,retry["dispatch_id"],retry["state"],boundary=retry)
        core.require_writer_scope(schedule,debt,retry["dispatch_id"],retry["state"],[],boundary=retry)
        for boundary in (writer,writer_retry):
            with self.assertRaises(CheckError):
                core.require_writer_scope(schedule,debt,boundary["dispatch_id"],boundary["state"],[],boundary=boundary)
            core.require_writer_scope(schedule,debt,boundary["dispatch_id"],boundary["state"],["doc.md"],boundary=boundary)
        with self.assertRaises(CheckError):
            core.require_pending_reservation({},schedule,debt,later["dispatch_id"],later["state"],boundary=later)
        repair={**writer,"entry_sequence":5,"unit_post_repair":{
            "contract":"knowledge-unit-post-repair/v1","entry_sequence":5,"failure_receipt":{"ref":"forged"}}}
        self.assertEqual(staging_slot(schedule,repair),"repair:unit:TASK-002")
        self.assertFalse(deferral_allowed(schedule,repair))
        self.assertFalse(writer_accepted(schedule,[(repair,accepted)],digest))
        with self.assertRaises(CheckError):
            core.check_dispatch_schedule({},schedule,repair,[(writer,accepted)],[])
        with self.assertRaises(CheckError):
            core.require_pending_reservation({},schedule,debt,repair["dispatch_id"],repair["state"],boundary=repair)
        legacy={"writer_dispatch_id":"try-1","before_writer_dispatch_ids":["try-2"]}
        self.assertEqual(staging_slot(legacy,early),"try-1")
        self.assertFalse(deferral_allowed(legacy,early))
        self.assertTrue(deferral_allowed(legacy,retry))

    def test_w06_partial_unit_attempts_preserve_consumed_budget(self):
        from knowledge_execution_units import partial_unit_attempts
        from check_knowledge_targets import canonical_digest
        units={"TASK-001":{"paths":["src/a.py"]},"TASK-002":{"paths":["src/b.py"]},
               "TASK-003":{"paths":["src/c.py"]}}
        slots={uid:"slot-"+uid for uid in units}
        digest="a"*64
        projection="b"*64
        def record(uid,attempt,outcome):
            did=uid+"-"+str(attempt)
            b={"state":"IMPLEMENTATION","role":"implementer","execution_unit_id":uid,
               "intent_digest":digest,"slot_id":slots[uid],"attempt":attempt,"dispatch_id":did,
               "execution_unit_projection_digest":projection,
               "execution_unit_scope_digest":canonical_digest(units[uid]["paths"]),
               "allowed_paths":units[uid]["paths"]}
            e={"dispatch_id":did,"outcome":outcome,"receipt":{"ref":did+"-receipt"},
               "return":{"ref":did+"-return"},"boundary":{"ref":did+"-boundary"}}
            return b,e
        # REQ-002 / VP-018 (PRE-O-020): every work has a budget of five attempts and no grant is implied.
        accepted=record("TASK-001",1,"accepted")
        failed=record("TASK-002",1,"failed")
        ledger=partial_unit_attempts(units,slots,[accepted,failed],digest,projection)
        self.assertEqual(ledger["TASK-001"]["remaining_original_attempts"],0,
                         "fresh accepted work stays closed")
        self.assertEqual(ledger["TASK-002"]["remaining_original_attempts"],4,
                         "one failed attempt leaves four of the five")
        self.assertEqual(ledger["TASK-003"]["remaining_original_attempts"],5,
                         "untouched work keeps the whole budget of five")
        spent=[record("TASK-002",n,"failed") for n in range(1,6)]
        def remaining(count):
            return partial_unit_attempts(units,slots,[accepted]+spent[:count],digest,projection
                                         )["TASK-002"]["remaining_original_attempts"]
        self.assertEqual([remaining(n) for n in (1,2,3,4,5)],[4,3,2,1,0],
                         "the fifth failure exhausts the work without any grant")
        # The ledger and admission read one budget: remaining 1 admits attempt five, 0 refuses attempt six.
        def refusal(attempt,prior,historical):
            boundary={**record("TASK-002",attempt,"failed")[0]}
            try:
                core.check_retry_predecessor({},boundary,[(b,e) for b,e in prior],historical=historical)
            except CheckError as caught:
                return caught.code
            return None
        for historical in (False,True):
            self.assertIsNone(refusal(5,spent[:4],historical),
                              f"attempt five must be admitted after four failures (historical={historical})")
            self.assertEqual(refusal(6,spent,historical),"slot_attempts_exhausted",
                             f"the sixth attempt needs a user grant (historical={historical})")
        for bad in ([accepted,record("TASK-001",2,"failed")],
                    [accepted]+spent+[record("TASK-002",6,"failed")],
                    [record("TASK-002",2,"failed")],
                    [failed,failed],
                    [({**failed[0],"intent_digest":"c"*64},failed[1])],
                    [({**failed[0],"slot_id":"forged"},failed[1])],
                    [({**failed[0],"allowed_paths":["src/a.py"]},failed[1])],
                    [(failed[0],{**failed[1],"receipt":None})]):
            with self.assertRaises(CheckError):
                partial_unit_attempts(units,slots,bad,digest,projection)

    def test_w06_migrated_repair_eligibility_is_not_generic_cross_intent_authority(self):
        from knowledge_execution_units import repair_intent_eligible, UNIT_REVISION_CONTRACT
        from knowledge_staging_schedule import LOGICAL_MIGRATION_CONTRACT
        previous="a"*64
        projection="b"*64
        schedule="c"*64
        fresh={"previous_intent_digest":None}
        self.assertTrue(repair_intent_eligible(fresh))
        self.assertFalse(repair_intent_eligible({**fresh,"unit_revision":{}}))
        proof={"contract":UNIT_REVISION_CONTRACT,"previous_intent":{"sha256":previous},
               "projection_digest":projection,"logical_debt_migration":{
                   "contract":LOGICAL_MIGRATION_CONTRACT,"schedule_digest":schedule}}
        plan={"previous_intent_digest":previous,"unit_revision":proof,
              "unit_staging_candidate":{"projection_digest":projection,"schedule_digest":schedule},
              "execution_unit_projection":{"units_digest":projection}}
        self.assertTrue(repair_intent_eligible(plan))
        for bad in ({**plan,"unit_revision":None},{**plan,"previous_intent_digest":"d"*64},
                    {**plan,"unit_revision":{**proof,"contract":"knowledge-post-unit-remediation/v1"}},
                    {**plan,"unit_revision":{**proof,"projection_digest":"d"*64}},
                    {**plan,"unit_revision":{**proof,"logical_debt_migration":None}},
                    {**plan,"unit_staging_candidate":{**plan["unit_staging_candidate"],"schedule_digest":"d"*64}},
                    {**plan,"execution_unit_projection":{},"unit_staging_candidate":{},
                     "unit_revision":{**proof,"projection_digest":None,"logical_debt_migration":{
                         "contract":LOGICAL_MIGRATION_CONTRACT}}},
                    {**plan,"previous_intent_digest":"invalid"}):
            self.assertFalse(repair_intent_eligible(bad))

    def test_w06_repeated_migration_prefix_refuses_reorder_or_allocation(self):
        from knowledge_staging_schedule import split_migration_prefix
        from check_knowledge_targets import canonical_digest
        a,b,c="a"*64,"b"*64,"c"*64
        def record(digest):
            return ({"intent_digest":digest,"state":"PRE_IMPLEMENT_TESTING"},{"outcome":"failed"})
        prefix=[record(a),record(b)]
        proof={"closed_count":2,"closed_digest":canonical_digest(prefix),
               "previous_intent":{"sha256":b},"previous_migration_digest":"d"*64}
        self.assertEqual(split_migration_prefix(proof,prefix+[record(c)],c),(prefix,[record(c)]))
        for bad in ([record(b),record(a)], [record(a),record(c)], [record(b),record(b)],
                    [record(a),({**record(b)[0],"execution_unit_id":"TASK-001"},record(b)[1])]):
            # Even a repinned prefix is not permission to reorder, revisit or
            # import a consumed implementation allocation.
            with self.assertRaises(CheckError):
                split_migration_prefix({**proof,"closed_digest":canonical_digest(bad)},bad,c)
        revisit=prefix+[record(a),record(b)]
        with self.assertRaises(CheckError):
            split_migration_prefix({**proof,"closed_count":4,"closed_digest":canonical_digest(revisit)},revisit,c)
        missing={key:value for key,value in proof.items() if key!="previous_migration_digest"}
        with self.assertRaises(CheckError):
            split_migration_prefix(missing,prefix,c)

    def test_w04d_low_level_reconciliation_keeps_activation_hold(self):
        import argparse
        from check_knowledge_targets import reconcile_intent
        from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
        schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-002",
                  "allowed_before_writer_units":[],
                  "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                  "must_reconcile_by":UNIT_DEADLINE}
        args=argparse.Namespace(workflow_id="fixture", loaded_intent={"staging_schedule":schedule},
                                verified_schedule=(schedule,None))
        output={}
        with self.assertRaises(CheckError) as caught:
            reconcile_intent(Path("."),args,output)
        self.assertEqual(caught.exception.code,"unit_staging_not_enabled")
        self.assertEqual(output,{})


    def test_w04d_writer_frontier_requires_mandatory_earlier_dependency_closure(self):
        from knowledge_staging_schedule import (UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE,
            required_earlier_units, require_writer_frontier)
        schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-003",
                  "allowed_before_writer_units":["TASK-001","TASK-002","TASK-004"],
                  "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                  "must_reconcile_by":UNIT_DEADLINE}
        def unit(uid,required,deps):
            return {"unit_id":uid,"required":required,"dependencies":deps}
        plan={"execution_unit_projection":{"units":[
            unit("TASK-001",False,[]),unit("TASK-002",True,["TASK-001"]),
            unit("TASK-003",True,[]),unit("TASK-004",False,[]),
            unit("TASK-005",True,["TASK-001"])]}}
        writer={"dispatch_id":"writer-1","execution_unit_id":"TASK-003","state":"IMPLEMENTATION",
                "role":"implementer","slot_version":2,"intent_digest":"a"*64}
        self.assertEqual(required_earlier_units(plan,schedule),["TASK-001","TASK-002"])
        for historical,settling in ((False,False),(False,True),(True,False)):
            with self.subTest(historical=historical,settling=settling):
                expected={"historical":historical,"target_unit":"TASK-003",
                          "active_boundary":writer if historical or settling else None}
                with patch("knowledge_execution_units.satisfied_receipts",
                           side_effect=CheckError("execution_unit_projection_invalid","unsatisfied")) as gate:
                    with self.assertRaises(CheckError):
                        require_writer_frontier(Path("."),{},plan,schedule,writer,[],
                                                historical=historical,settling=settling)
                    gate.assert_called_once_with(Path("."),{},plan,[],"a"*64,["TASK-001","TASK-002"],
                                                 **expected)
                with patch("knowledge_execution_units.satisfied_receipts") as gate:
                    require_writer_frontier(Path("."),{},plan,schedule,writer,[],
                                            historical=historical,settling=settling)
                    gate.assert_called_once_with(Path("."),{},plan,[],"a"*64,["TASK-001","TASK-002"],
                                                 **expected)
                    gate.reset_mock()
                    require_writer_frontier(Path("."),{},plan,schedule,{**writer,"execution_unit_id":"TASK-002"},
                                            [],historical=historical,settling=settling)
                    gate.assert_not_called()

    def test_w04d_debt_checkpoint_retains_failed_writer_and_rejects_rollback(self):
        from knowledge_staging_schedule import (UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE,
                                               unit_debt_checkpoint, staging_slot)
        from check_knowledge_targets import RECONCILE_CONTRACT, INDEX, finding
        schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-002",
                  "allowed_before_writer_units":["TASK-001"],
                  "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                  "must_reconcile_by":UNIT_DEADLINE}
        doc=".agents/domain/shop/refund.md"
        debt=finding("target_doc_pending","outstanding","shop.refund",doc)
        registry=finding("registry_operation_pending","outstanding","shop.refund",INDEX)
        intent={"enabled":True,"staging_schedule":schedule,"planned_paths":[doc,INDEX]}
        digest="a"*64
        ptr={"ref":"evidence/earlier.json","sha256":"b"*64}
        ptr2={"ref":"evidence/failed-writer.json","sha256":"c"*64}
        preptr={"ref":"evidence/preflight.json","sha256":"d"*64}
        def boundary(uid,did,attempt=1):
            b={"workflow_id":"fixture","dispatch_id":did,"execution_unit_id":uid,
               "state":"IMPLEMENTATION","role":"implementer","slot_version":2,
               "intent_digest":digest,"slot_id":uid,"attempt":attempt,"preflight":preptr,
               "allowed_paths":[doc,INDEX] if uid=="TASK-002" else []}
            b["staging_slot"]=staging_slot(schedule,b)
            return b
        def checkpoint(phase,pending,previous=None,did=None,success=True):
            value={"reconcile_contract":RECONCILE_CONTRACT,"runtime_gate":"knowledge-runtime-gate/v1",
                   "phase":phase,"workflow_id":"fixture","intent_digest":digest,"enabled":True,
                   "staging_schedule":schedule,"findings":[],"transition_authorized":False,
                   "pending":pending,"dispatch_id":did,"latest_result_sha256":previous,
                   "outcome":"ready" if phase=="preflight" else ("pending" if pending else "passed")}
            if phase=="result":
                value["ordinary_success"]=success
            return value
        early=boundary("TASK-001","early-1")
        writer=boundary("TASK-002","writer-1")
        retry=boundary("TASK-002","writer-2",2)
        pre=checkpoint("preflight",[debt,registry])
        accepted=checkpoint("result",[debt],did="early-1")
        proof=unit_debt_checkpoint(intent,schedule,early,pre,accepted,None,None,ordinary_success=True)
        self.assertEqual(proof["disposition"],"deferred")
        self.assertEqual(proof["pending_after"],[["target_doc_pending","shop.refund",doc]])
        wpre=checkpoint("preflight",[debt],ptr["sha256"])
        failed=checkpoint("result",[debt],ptr["sha256"],"writer-1",False)
        proof=unit_debt_checkpoint(intent,schedule,writer,wpre,failed,ptr,accepted,ordinary_success=False)
        self.assertEqual(proof["disposition"],"writer_failed_pending")
        self.assertEqual(proof["previous_result"],ptr)
        self.assertFalse(proof["ordinary_success"])
        rpre=checkpoint("preflight",[debt],ptr2["sha256"])
        done=checkpoint("result",[],ptr2["sha256"],"writer-2")
        proof=unit_debt_checkpoint(intent,schedule,retry,rpre,done,ptr2,failed,ordinary_success=True)
        self.assertEqual(proof["disposition"],"reconciled")
        self.assertEqual(proof["pending_after"],[])
        self.assertEqual(proof["attempt"],2)
        for bad_pre,bad_result,bad_boundary,ref,prior,success in (
            (wpre,{**failed,"ordinary_success":True},writer,ptr,accepted,True),
            ({**wpre,"pending":[debt,registry]},failed,writer,ptr,accepted,False),
            (wpre,{**failed,"pending":[debt,registry]},writer,ptr,accepted,False),
            (wpre,failed,{**writer,"allowed_paths":[]},ptr,accepted,False),
            (wpre,failed,writer,None,None,False),
            (wpre,{**failed,"findings":[finding("registry_conflict","bad")]},writer,ptr,accepted,False),
            (wpre,{**failed,"pending":[{**debt,"code":"target_doc_missing"}]},writer,ptr,accepted,False),
            (wpre,{**failed,"pending":[debt,debt]},writer,ptr,accepted,False),
            (wpre,{**failed,"intent_digest":"e"*64},writer,ptr,accepted,False),
            (wpre,{**failed,"dispatch_id":"other"},writer,ptr,accepted,False),
            (wpre,failed,{**writer,"staging_slot":"unit:TASK-001"},ptr,accepted,False),
        ):
            with self.subTest(bad_pre=bad_pre,bad_result=bad_result,bad_boundary=bad_boundary):
                with self.assertRaises(CheckError):
                    unit_debt_checkpoint(intent,schedule,bad_boundary,bad_pre,bad_result,ref,prior,
                                         ordinary_success=success)



# ---------------------------------------------------------------------------
# Generic default-v6 admission (no contract profile). Transferred from the
# retired Harness admission suite. Real prepare/arm/claim, slot derivation, Git
# evidence, refusal observation, topology and CAS publication run; only the
# approved intent, closed history, preflight receipt and provenance are stubbed.
# ---------------------------------------------------------------------------
import copy  # noqa: E402
import shutil  # noqa: E402

from harness_evidence_fixture import (NativeEvidenceFixture, PREFIX, STATE_REF,  # noqa: E402
                                      WORKFLOW, SCRIPTS)
from check_knowledge_targets import digest_bytes  # noqa: E402
from knowledge_stage_evidence import artifact_pointer, tester_inputs  # noqa: E402
from tester_stage import ENVELOPE_NAME, PLAN_SLOT, TOKEN_PREFIX  # noqa: E402
# Import every module that binds knowledge_core names at import time BEFORE any fixture patch starts.
# Otherwise the first import happens inside a patch window and permanently binds the MagicMock
# (context/closed/reconcile) in that module for the rest of the process.
import knowledge_activation  # noqa: E402,F401
import knowledge_operations  # noqa: E402,F401
import knowledge_provenance  # noqa: E402,F401
import knowledge_recovery  # noqa: E402,F401
import knowledge_transition  # noqa: E402,F401


def admission_publish_update(root, state_ref, expected, operation, request):
    from knowledge_operations import _scaffold_authority
    from knowledge_activation import publish_update
    with _scaffold_authority(Path(root).resolve()):
        return publish_update(root, state_ref, expected, operation, request)


def admission_publish(root, ref, expected, request, **kwargs):
    from knowledge_operations import _scaffold_authority
    from knowledge_transition import publish
    with _scaffold_authority(Path(root).resolve()):
        return publish(root, ref, expected, request, **kwargs)


class DefaultV6AdmissionFixture(NativeEvidenceFixture):
    """Unprofiled default v6 state in TESTING with a stubbed approved intent and closed history.

    Holds helpers only; the tests live in subclasses (core, recovery, activation).
    """

    def setUp(self):
        super().setUp()
        model = ".agents/orchestration/wf_feature_development/state-model.md"
        (self.root / model).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SCRIPTS.parents[1] / model, self.root / model)
        self.intent = {"approval_ref": "fixture-approval", "planned_paths": [],
                       "staging_schedule": {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["P"]}}
        self.intent_ref = self.store("fixture-intent", self.intent)
        self.records = []
        self.preflight = {"outcome": "passed"}
        k = {"mode": "knowledge-v2", "adoption_ref": "workflow-definition:6/default-knowledge-v2",
             "intent": self.intent_ref, "plan_check": self.store("fixture-plan-check", {}),
             "boundary_history": [], "results": []}
        state = {"workflow_id": WORKFLOW, "workflow_name": "wf_feature_development",
                 "workflow_definition_version": 6, "current_state": "TESTING", "active_agent": "tester",
                 "status": "running", "history": [{"sequence": 1, "from_state": "IMPLEMENTATION", "to_state": "TESTING"}],
                 "approval": {"required": False, "status": "approved", "approved_scope": ["src.py"],
                              "approved_verification_scope": []},
                 "testing": {"cycle": 1, "max_cycles": 3, "source_state": "IMPLEMENTATION",
                             "pre_implementation": {"status": "not_started"}},
                 "execution": {"project_knowledge": k, "blocker": None},
                 "artifacts": {"verification_plan": self.store("fixture-verification-plan", {})["ref"]},
                 "metadata": {"raw_context": {"agent_outputs": []}}}
        self.open_tester(state)
        self.persist(state)

        def context(root, value):
            return value["execution"]["project_knowledge"], self.intent, WORKFLOW

        def dispatch_identity(root, workflow, state, request, **kwargs):
            value = core.pointer(root, workflow, request["dispatch"])
            return value, value["agent"], "approved_verification"
        self.provenance_ref = None

        def check_live(root, value, intent):
            return self.provenance_ref
        for target, side in (("knowledge_core.context", context), ("knowledge_transition.context", context),
                             ("knowledge_core.dispatch_identity", dispatch_identity),
                             ("knowledge_core.closed", lambda *a, **kw: self.records),
                             ("knowledge_core.reconcile", lambda *a, **kw: self.preflight),
                             ("knowledge_provenance.check_live", check_live),
                             ("knowledge_activation.candidate",
                              lambda root, value: (value["execution"]["project_knowledge"], WORKFLOW)),
                             ("knowledge_transition.validate", lambda *a, **kw: None)):
            mocked = patch(target, side_effect=side)
            mocked.start()
            self.addCleanup(mocked.stop)

    def knowledge(self, state=None):
        return (state if state is not None else self.state())["execution"]["project_knowledge"]

    def record(self, did, outcome, *, phase=None, role=None, digest=None, current_slot=True):
        state = self.state()
        boundary = {"dispatch_id": did, "state": phase or state["current_state"],
                    "role": role or state["active_agent"], "intent_digest": digest or self.intent_ref["sha256"],
                    "slot_id": core.logical_slot(state, self.intent_ref["sha256"]) if current_slot else "writer-slot"}
        if self.provenance_ref is not None:
            boundary.update(intent_provenance=self.provenance_ref,
                            approval_snapshot=copy.deepcopy(state["approval"]))
        resolution = {"outcome": outcome}
        if outcome in ("accepted", "failed"):
            # closed() is stubbed: represent an already validated ordinary settlement.
            for field in ("return", "acceptance", "receipt", "claim"):
                resolution[field] = self.store("fixture-" + field, {"dispatch_id": did, "field": field})
        boundary_ref = self.store("fixture-closed-boundary", boundary)
        self.records.append((boundary, resolution))
        self.knowledge(state)["boundary_history"].append(self.store("fixture-closed-resolution",
                                                                    {**resolution, "boundary": boundary_ref}))
        self.persist(state)

    def request(self, did):
        state = self.state()
        return {"dispatch": self.dispatch(did, role=state["active_agent"], phase=state["current_state"]),
                "allowed_paths": []}

    def prepare(self, did):
        return core.prepare(self.root, self.state(), self.request(did))

    def assert_code(self, code, fn, *args, **kwargs):
        with self.assertRaises(CheckError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))

    def open_tester(self, state):
        phase = state["current_state"]
        token = TOKEN_PREFIX[phase] + "-fixture"
        now = "2026-12-18T00:00:00Z"
        source_key = "source_snapshot_ref" if phase == "PRE_IMPLEMENT_TESTING" else "source_change_ref"
        source = self.store("fixture-tester-source", {})
        plan_body = {source_key: source["ref"],
                     "verification_plan_ref": state["artifacts"]["verification_plan"]}
        if phase == "PRE_IMPLEMENT_TESTING":
            plan_body.update(obligations=[], zero_obligation_rationale="Schedule admission fixture has no PRE checks")
        plan = self.store("fixture-tester-plan", plan_body)
        state["artifacts"][PLAN_SLOT[phase]] = plan["ref"]
        state["execution"]["stage_clock"] = {
            "state": phase, "dispatched_at": now, "returned_at": None,
            "slo_minutes": 15, "slo_scope_reason": "fixture", "checked_at": None,
            "elapsed_minutes": None, "status": "within_slo", "escalations": []}
        state["execution"]["dispatch_return"] = {
            "cycle_token": token, "handle": "fixture", "wait_started_at": now,
            "status": "waiting", "triage": [],
            "plan": artifact_pointer(self.root, state, PLAN_SLOT[phase]),
            "inputs": tester_inputs(self.root, state)}
        self.save(PREFIX + ENVELOPE_NAME, {
            "workflow_id": WORKFLOW, "workflow_name": state["workflow_name"],
            "current_state": phase, "agent": "tester", "cycle_token": token,
            "handle": "fixture", "artifacts": state["artifacts"]})

    def change_phase(self, phase, role):
        state = self.state()
        state.update(current_state=phase, active_agent=role)
        state["history"] = [{"sequence": 1, "from_state": "PLAN_REVIEW", "to_state": phase}]
        if role == "tester":
            self.open_tester(state)
        self.persist(state)

    def stage_publish(self, request, *, update=False):
        return admission_publish(self.root, STATE_REF, digest_bytes((self.root / STATE_REF).read_bytes()),
                                 request, update=update)

    def record_blocker(self):
        candidate = self.state()
        candidate["execution"]["blocker"] = {"resume_target": candidate["current_state"], "reason": "fixture refusal"}
        self.stage_publish({"candidate": self.store("fixture-blocker-candidate", candidate)}, update=True)

    def decision(self, event, target, evidence, **extra):
        from knowledge_transition import build_decision
        decision = build_decision(self.root, self.state(), event, target,
                                  {"rationale": "fixture guard evaluation", "evidence": evidence, **extra})
        return {"event": event, "target": target, "decision": self.store("fixture-decision", decision)}


class DefaultV6AdmissionTests(DefaultV6AdmissionFixture):
    def test_vp002_claim_rechecks_armed_allocation_after_drift_and_arm_keeps_slot_and_cycle(self):
        """VP-002 (generic part of the retired Harness admission suite): an armed boundary keeps the
        derived slot, attempt and tester cycle; the claim re-derives slot and schedule authority."""
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        entry_state = self.state()
        token = entry_state["execution"]["dispatch_return"]["cycle_token"]
        request = self.request("P")
        proposal = core.prepare(self.root, entry_state, request)
        boundary = proposal["boundary"]
        self.assertEqual(boundary["attempt"], 1)
        self.assertEqual(boundary["slot_id"], core.logical_slot(entry_state, self.intent_ref["sha256"]))
        self.assertEqual(boundary["staging_slot"], "P")
        for field in ("baseline", "preflight"):
            request[field] = self.store("fixture-" + field, proposal[field])
            boundary[field] = request[field]
        request["boundary"] = self.store("fixture-armed-boundary", boundary)
        armed = admission_publish_update(self.root, STATE_REF,
                                         digest_bytes((self.root / STATE_REF).read_bytes()), "arm", request)
        self.assertEqual(armed["outcome"], "armed")
        self.assertEqual(self.knowledge()["outstanding_boundary"], request["boundary"])
        self.assertEqual(self.state()["testing"]["cycle"], 1)
        self.assertEqual(self.state()["execution"]["dispatch_return"]["cycle_token"], token)
        state = self.state()
        claim = {"contract": core.CLAIM, "workflow_id": WORKFLOW, "boundary": request["boundary"],
                 "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}
        claim_request = {"boundary": request["boundary"], "claim": self.store("fixture-claim", claim)}
        before = (self.root / STATE_REF).read_bytes()
        self.assertEqual(core.claim_dispatch(self.root, state, claim_request)["outcome"], "claimed")
        drifted = copy.deepcopy(state)
        drifted["history"] += [{"sequence": 2, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "BLOCKED"},
                               {"sequence": 3, "from_state": "BLOCKED", "to_state": "PRE_IMPLEMENT_TESTING"}]
        with self.assertRaisesRegex(CheckError, "current logical slot"):
            core.claim_dispatch(self.root, drifted, claim_request)
        writer = {"dispatch_id": "W", "state": "IMPLEMENTATION", "role": "implementer",
                  "intent_digest": self.intent_ref["sha256"], "slot_id": "writer-slot"}
        self.records.append((writer, {"outcome": "accepted"}))
        try:
            self.assert_code("earlier_after_writer_deadline", core.claim_dispatch, self.root, state, claim_request)
        finally:
            self.records.pop()
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assertIsNone(self.knowledge().get("dispatch_claim"))

    def test_vp002_scheduled_pending_refusal_precedes_baseline_capture_and_arm_retains_state(self):
        """VP-002/VP-007: the universal scheduled-pending guard precedes baseline capture, in prepare and arm."""
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        self.preflight = {"outcome": "ready", "pending": [{"code": "target_doc_pending"}]}
        request = self.request("unreserved-P")
        for name in ("boundary", "baseline", "preflight"):
            request[name] = self.store("fixture-placeholder-" + name, {})
        before = (self.root / STATE_REF).read_bytes()
        with patch("knowledge_core.capture_v2_baseline") as capture:
            self.assert_code("pending_schedule_missing", core.prepare, self.root, self.state(), request)
            with self.assertRaises(Exception) as caught:
                admission_publish_update(self.root, STATE_REF, digest_bytes(before), "arm", request)
            self.assertEqual(getattr(caught.exception, "code", None), "pending_schedule_missing",
                             str(caught.exception))
            capture.assert_not_called()
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assertIsNone(self.knowledge().get("outstanding_boundary"))

    def test_vp002_arm_mismatch_reports_only_sorted_top_level_keys(self):
        """VP-002/VP-014: the arm refusal names the differing keys, never their values."""
        proposal = self.prepare("P")
        request = self.request("P")
        for name in ("baseline", "preflight"):
            request[name] = self.store("fixture-" + name, proposal[name])
        candidate = dict(proposal["boundary"], baseline=request["baseline"], preflight=request["preflight"])
        tampered = copy.deepcopy(candidate)
        tampered.pop("state")
        tampered["zzz_sentinel"] = "SENTINEL-VALUE"
        tampered["baseline"] = {**tampered["baseline"], "sentinel": "SENTINEL-VALUE"}
        request["boundary"] = self.store("fixture-tampered-boundary", tampered)
        before = (self.root / STATE_REF).read_bytes()
        with self.assertRaises(CheckError) as caught:
            core.arm(self.root, self.state(), request)
        message = str(caught.exception)
        keys = ("baseline", "state", "zzz_sentinel")
        for key in keys:
            self.assertIn(key, message)
        positions = [message.index(key) for key in keys]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("SENTINEL-VALUE", message)
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assertIsNone(self.knowledge().get("outstanding_boundary"))

    def test_vp002_retry_needs_a_reserved_earlier_id_unless_a_qualified_post_retry(self):
        """VP-002 (generic part of the retired Harness admission suite): without the qualified POST
        exception a retry is admitted only under a reserved earlier ID, live and historically."""
        schedule = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["P1", "P2"]}
        intent = "a" * 64

        def boundary(did, role, state, attempt=1):
            return {"dispatch_id": did, "role": role, "state": state, "attempt": attempt,
                    "intent_digest": intent, "slot_id": "slot-" + state}
        failed = {"outcome": "failed"}
        first = boundary("P1", "tester", "PRE_IMPLEMENT_TESTING")
        prior = [(first, failed)]
        for historical in (False, True):
            with self.subTest(historical=historical):
                core.check_dispatch_schedule({}, schedule, boundary("P2", "tester", "PRE_IMPLEMENT_TESTING", 2),
                                             prior, prior, historical=historical)
                for name, candidate, records in (
                        ("unreserved PRE retry", boundary("P3", "tester", "PRE_IMPLEMENT_TESTING", 2), prior),
                        ("unreserved implementer retry", boundary("W2", "implementer", "IMPLEMENTATION", 2),
                         [(boundary("W1", "implementer", "IMPLEMENTATION"), failed)])):
                    with self.assertRaises(CheckError, msg=name) as caught:
                        core.check_dispatch_schedule({}, schedule, candidate, records, records,
                                                     historical=historical)
                    self.assertEqual(caught.exception.code, "retry_not_eligible", name)


if __name__ == "__main__":
    unittest.main()
