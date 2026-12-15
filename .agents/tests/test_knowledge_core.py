"""B03 staged core guard fixtures; no installed runtime claims."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_core as core
from check_knowledge_targets import CheckError


class NormalizedFinalizationCompatibilityTests(unittest.TestCase):
    def test_w05a2b_live_normalization_requires_fresh_protected_implementation(self):
        from knowledge_core import finalization_normalizes, MUTATION
        from knowledge_finalization import CONTRACT, CONTRACT_V2
        from workflow_definition import B1_CONTRACT_PROFILE, B2_CONTRACT_PROFILE, HARNESS_CONTRACT_PROFILE
        root=Path(".")
        workflow="wf-fixture"
        boundary={"contract":MUTATION,"state":"IMPLEMENTATION","role":"implementer",
                  "dispatch":{"ref":"dispatch","sha256":"a"*64}}
        knowledge={"contract_profile":B2_CONTRACT_PROFILE}
        with patch("knowledge_core.pointer",return_value={"variant":"implementer.change"}):
            self.assertTrue(finalization_normalizes(root,workflow,knowledge,boundary,{},None))
            self.assertTrue(finalization_normalizes(root,workflow,knowledge,boundary,{},({},{"contract":CONTRACT_V2})))
            self.assertFalse(finalization_normalizes(root,workflow,knowledge,boundary,{},({},{"contract":CONTRACT})))
            self.assertFalse(finalization_normalizes(root,workflow,knowledge,boundary,{"acceptance":{}},None))
            for profile in (None,B1_CONTRACT_PROFILE,HARNESS_CONTRACT_PROFILE):
                k={} if profile is None else {"contract_profile":profile}
                self.assertFalse(finalization_normalizes(root,workflow,k,boundary,{},None))
            self.assertTrue(finalization_normalizes(root,workflow,knowledge,{**boundary,"state":"REMEDIATION"},{},None))
            for other in ({"state":"PREPARE_CODEBASE"},{"role":"tester","state":"TESTING"},
                          {"role":"code_reviewer","state":"CODE_REVIEW"}):
                self.assertFalse(finalization_normalizes(root,workflow,knowledge,{**boundary,**other},{},None))
        with patch("knowledge_core.pointer",return_value={"variant":"implementer.prepare"}):
            self.assertFalse(finalization_normalizes(root,workflow,knowledge,boundary,{},None))

    def test_w05a2b3_nonprotected_only_omission_or_reference_changes_journal(self):
        import json
        from knowledge_core import finalization_normalizes, MUTATION
        from knowledge_finalization import CONTRACT, CONTRACT_V4
        from workflow_definition import B1_CONTRACT_PROFILE,HARNESS_CONTRACT_PROFILE
        dispatch={"result_contract":"result-contract/v1","variant":"implementer.change",
                  "invocation_kind":"workflow","dispatch_id":"fixture","agent":"implementer",
                  "workflow_id":"wf-fixture","current_state":"IMPLEMENTATION"}
        full={**dispatch,"executor_agent":"implementer","result":{}}
        short={"result":{}}
        boundary={"contract":MUTATION,"state":"IMPLEMENTATION","role":"implementer","dispatch":{},"dispatch_id":"fixture"}
        request={"return":{}}
        for profile in (None,B1_CONTRACT_PROFILE,HARNESS_CONTRACT_PROFILE):
            k={} if profile is None else {"contract_profile":profile}
            def decide(raw,prepared=None,knowledge=k,req=request):
                with patch("knowledge_core.pointer",side_effect=lambda *args,**kwargs:json.dumps(raw).encode() if kwargs.get("json") is False else dispatch):
                    return finalization_normalizes(Path("."),"wf-fixture",knowledge,boundary,req,prepared)
            self.assertFalse(decide(full))
            self.assertTrue(decide(short))
            self.assertFalse(decide(short,({},{"contract":CONTRACT})))
            self.assertTrue(decide(short,({},{"contract":CONTRACT_V4})))
            self.assertFalse(decide(short,req={**request,"acceptance":{}}))
            self.assertFalse(decide(short,knowledge={**k,"correction_lineage":{"fixture":[{}]}}))
            self.assertFalse(decide({**short,"dispatch_id":"foreign"}))

    def test_w05a2b2_exact_protected_stage_variant_matrix(self):
        from knowledge_core import finalization_normalizes, MUTATION, REVIEW
        from workflow_definition import B2_CONTRACT_PROFILE
        knowledge={"contract_profile":B2_CONTRACT_PROFILE}
        for contract,stage,role,variant in (
                (MUTATION,"PREPARE_CODEBASE","implementer","implementer.prepare"),
                (MUTATION,"PRE_IMPLEMENT_TESTING","tester","tester.pre"),
                (MUTATION,"IMPLEMENTATION","implementer","implementer.change"),
                (MUTATION,"REMEDIATION","implementer","implementer.change"),
                (MUTATION,"TESTING","tester","tester.verify"),
                (REVIEW,"CODE_REVIEW","code_reviewer","reviewer.review")):
            boundary={"contract":contract,"state":stage,"role":role,"dispatch":{}}
            with self.subTest(stage=stage):
                with patch("knowledge_core.pointer",return_value={"variant":variant}):
                    self.assertTrue(finalization_normalizes(Path("."),"wf-fixture",knowledge,boundary,{},None))
                    self.assertFalse(finalization_normalizes(Path("."),"wf-fixture",knowledge,{**boundary,"role":"planner"},{},None))
                with patch("knowledge_core.pointer",return_value={"variant":"foreign.variant"}):
                    self.assertFalse(finalization_normalizes(Path("."),"wf-fixture",knowledge,boundary,{},None))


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
        boundary={"intent_digest":"b"*64}
        source="c"*64
        resolution={"boundary":active,"claim":{"ref":"claim","sha256":"d"*64},
                    "return":{"ref":"return","sha256":"e"*64},
                    "diagnostic":{"ref":"ordinary","sha256":"f"*64},
                    "receipt":{"ref":"receipt","sha256":"1"*64},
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

    def test_historical_owner_epoch_projection_keeps_all_ordinals(self):
        from knowledge_owner_recovery import _owner_at_verified_epoch
        chain=[({"ref":"r1"},{"new_owner":"b"},2),
               ({"ref":"r2"},{"new_owner":"c"},4)]
        for ordinal,epoch,owner in ((0,0,"a"),(1,0,"a"),(2,1,"b"),(3,1,"b"),(4,2,"c"),(5,2,"c")):
            self.assertEqual(_owner_at_verified_epoch(chain,"a",epoch,ordinal),owner)
        for ordinal,epoch in ((1,1),(2,0),(4,1),(4,3),(0,False)):
            with self.assertRaises(CheckError):
                _owner_at_verified_epoch(chain,"a",epoch,ordinal)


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

    def test_approved_verification_identity_and_retained_bytes(self):
        import tempfile
        import subprocess
        from knowledge_plan_contract import verification_identity,verify_bound_verification,verify_retained_verification
        from knowledge_delivery_revision import snapshot_ref
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            subprocess.run(["git","init","-q",str(root)],check=True)
            (root/".gitignore").write_text(".agents/orchestration/runtime/\n",encoding="utf-8")
            (root/".agents/orchestration/runtime/w-evidence").mkdir(parents=True)
            (root/"plans").mkdir()
            path=root/"plans/verification.md"
            raw=b"VP-001 original\n"
            path.write_bytes(raw)
            state={"workflow_id":"w","artifacts":{"implementation_plan":"plans/implementation.md",
                                                  "verification_plan":"plans/verification.md"}}
            identity=verification_identity(root,state)
            self.assertEqual(identity["snapshot"],snapshot_ref("w",identity["original"]["sha256"]))
            plan={"contract":"knowledge-plan-check/v4","workflow_id":"w","plan_ref":"plans/implementation.md",
                  "verification_plan":identity}
            with self.assertRaises(CheckError):
                verify_bound_verification(root,state,plan)
            self.assertEqual(verify_bound_verification(root,state,plan,retain=True),identity["original"])
            path.write_bytes(b"VP-001 edited\n")
            with self.assertRaisesRegex(CheckError,"approved revision"):
                verify_bound_verification(root,state,plan)
            self.assertEqual(verify_retained_verification(root,plan,historical=True),raw)
            (root/identity["snapshot"]["ref"]).write_bytes(b"corrupt")
            with self.assertRaises(CheckError):
                verify_retained_verification(root,plan,historical=True)
            with self.assertRaises(CheckError):
                verify_bound_verification(root,state,{**plan,"contract":"knowledge-plan-check/v3"})
            state["artifacts"]["verification_plan"]="plans/missing.md"
            with self.assertRaises(CheckError):
                verification_identity(root,state)

    def test_logical_requirement_output_and_foreign_legacy_rejection(self):
        import tempfile
        import subprocess
        from knowledge_stage_evidence import logical_requirements,local_legacy_ref
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            subprocess.run(["git","init","-q",str(root)],check=True)
            (root/".gitignore").write_text(".agents/orchestration/runtime/\n",encoding="utf-8")
            state={"workflow_id":"w","current_state":"TESTING","artifacts":{}}
            requirement={"artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"}
            decision={"case_id":"VP-001","mode":"execute","evidence_requirement":requirement}
            plan={"selected_cases":{"direct":["VP-001"]},"decisions":[decision]}
            self.assertEqual(logical_requirements(root,state,plan,"TESTING"),[])
            self.assertEqual(local_legacy_ref(state,"plans/check.log"),"plans/check.log")
            with self.assertRaises(CheckError):
                local_legacy_ref(state,".agents/orchestration/runtime/foreign-evidence/test-report.json")
            for bad in ({"artifact_slot":"pre_test_report"},{"case_id":"VP-002"},{"binding":"latest"}):
                decision["evidence_requirement"]={**requirement,**bad}
                with self.assertRaises(CheckError):
                    logical_requirements(root,state,plan,"TESTING")
            decision["evidence_requirement"]={**requirement,"binding":"explicit_evidence",
                "source":{"workflow_id":"other","dispatch_id":"d","cycle_token":"t","delivery_revision":1,
                          "pointer":{"ref":".agents/orchestration/runtime/other-evidence/core-artifact-"+"a"*64+".bin",
                                     "sha256":"a"*64}}}
            decision["mode"]="reuse"
            with self.assertRaisesRegex(CheckError,"fresh execution required"):
                logical_requirements(root,state,plan,"TESTING")

    def test_approved_declaration_projection_and_explicit_pre_transport(self):
        import json
        from knowledge_stage_evidence import approved_evidence_requirements,verify_requirement_projection,logical_requirements,report_evidence_ref
        pre={"artifact_slot":"pre_test_report","binding":"current_cycle","case_id":"VP-001"}
        final={"artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"}
        rows=[{"phase":"PRE_IMPLEMENT_TESTING","evidence_requirement":pre},
              {"phase":"TESTING","evidence_requirement":final}]
        def block(rows):
            return ("```json\n"+json.dumps({"evidence_requirements":rows})+"\n```\n").encode()
        for raw in (b"\xff",b"static_reuse: invalid",block([{"phase":[],"evidence_requirement":pre}])):
            with self.assertRaises(CheckError):
                approved_evidence_requirements(raw)
        declared=approved_evidence_requirements(block(rows))
        self.assertEqual(approved_evidence_requirements(b"# Legacy VP-001"),{})
        for raw in (block(rows+rows),block(rows)[:-4],b"evidence_requirement: invalid",b"```yaml\nevidence_requirement: invalid\n```"):
            with self.assertRaises(CheckError):
                approved_evidence_requirements(raw)
        for phase,plan,field in (
            ("PRE_IMPLEMENT_TESTING",{"obligations":[{"requirement_or_case_ids":["VP-001"],"evidence_requirement":pre}]},"obligations"),
            ("TESTING",{"selected_cases":{"direct":["VP-001"]},"decisions":[{"case_id":"VP-001","evidence_requirement":final}]},"decisions")):
            verify_requirement_projection(plan,phase,declared)
            for rows in ([],[dict(plan[field][0],evidence_requirement={"artifact_slot":"verification_plan","binding":"approved_revision"})],plan[field]*2):
                with self.assertRaisesRegex(CheckError,"omits or changes"):
                    verify_requirement_projection({**plan,field:rows},phase,declared)
        digest="a"*64
        pointer={"ref":f".agents/orchestration/runtime/w-evidence/core-artifact-{digest}.bin","sha256":digest}
        explicit={"artifact_slot":"test_report","binding":"explicit_evidence","case_id":"VP-001","source":{
            "workflow_id":"w","dispatch_id":"d","cycle_token":"t","delivery_revision":1,"pointer":pointer}}
        state={"workflow_id":"w","current_state":"PRE_IMPLEMENT_TESTING","execution":{"project_knowledge":{
            "contract_profile":"knowledge-core/b4-v1","retry_policy":{}}}}
        plan={"obligations":[{"requirement_or_case_ids":["VP-001"],"mode":"execute","evidence_requirement":explicit}]}
        with patch("knowledge_artifact_history.resolve_explicit_report",return_value={"pointer":pointer}) as resolver:
            self.assertEqual(logical_requirements(Path("."),state,plan,"PRE_IMPLEMENT_TESTING"),[pointer])
            resolver.assert_called_once()
        with self.assertRaisesRegex(CheckError,"Historical input"):
            report_evidence_ref(state,plan,pointer["ref"])
        plan["obligations"][0]["mode"]="reuse"
        with self.assertRaisesRegex(CheckError,"fresh execution required"):
            logical_requirements(Path("."),state,plan,"PRE_IMPLEMENT_TESTING")

    def test_typed_current_cycle_report_cannot_change_execution_mode(self):
        from knowledge_stage_evidence import verify_final_report
        state={"workflow_id":"w","current_state":"TESTING","testing":{"source_state":"IMPLEMENTATION"},
               "execution":{"project_knowledge":{"contract_profile":"knowledge-core/b4-v1","retry_policy":{}}},
               "artifacts":{"verification_plan":"vp.md","test_execution_plan":"plan.json"}}
        plan={"source_change_ref":"change.md","selected_cases":{"direct":["VP-001"]},
              "decisions":[{"case_id":"VP-001","mode":"execute","evidence_requirement":{
                  "artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"}}]}
        row={"case_id":"VP-001","result":"passed","evidence_mode":"reused","evidence_refs":["check.log"],
             "origin_evidence_ref":"check.log","validity_rationale":"claimed valid"}
        report={"status":"passed","verification_plan_ref":"vp.md","test_execution_plan_ref":"plan.json",
                "source_change_ref":"change.md","testing_source_state":"IMPLEMENTATION","case_results":[row],
                "conclusion":{"result":"passed","blocking_failures":[]},"failures":[]}
        with patch("knowledge_stage_evidence.evidence_bytes",return_value=b"fixture"):
            with self.assertRaisesRegex(CheckError,"Typed execution decision differs"):
                verify_final_report(Path("."),state,plan,report)
            row["evidence_mode"]="executed"
            row.pop("origin_evidence_ref")
            self.assertEqual(verify_final_report(Path("."),state,plan,report),set())
            plan["decisions"][0]["mode"]="reuse"
            with self.assertRaisesRegex(CheckError,"Typed execution decision differs"):
                verify_final_report(Path("."),state,plan,report)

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
        from workflow_definition import HARNESS_CONTRACT_PROFILE
        preflight={"outcome":"ready","pending":[{"code":"registry_operation_pending"},
                                                   {"code":"target_doc_pending"}]}
        schedule={"writer_dispatch_id":"impl-03","before_writer_dispatch_ids":["prep-01","pre-01"]}
        for k in ({},{"contract_profile":HARNESS_CONTRACT_PROFILE}):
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
        debt=[{"code":"target_doc_pending","path":"docs/domain/cap.md"}]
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
            {"code":"registry_operation_pending","path":"docs/domain/index.md"},
            {"code":"target_doc_pending","path":"docs/domain/cap.md"}]}
        schedule={"writer_dispatch_id":"writer","before_writer_dispatch_ids":["early"]}
        complete=["docs/domain/index.md","docs/domain/cap.md"]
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
        state = {"current_state": "IMPLEMENTATION"}
        k = {"intent": {"sha256": "a" * 64}}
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
        self.assertNotEqual(a1[0]["slot_id"],a2[0]["slot_id"])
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
            ({},shared,{"staging_schedule":schedule},"execution_unit_revalidation_unsupported"),
            ({"contract_profile":"knowledge-core/harness-v1"},plan,{"staging_schedule":None},"execution_units_not_enabled")):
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
        from check_knowledge_targets import canonical_digest
        state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                 "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING",
                              "to_state": "IMPLEMENTATION"}]}
        intent = "a" * 64
        def slot(unit, digest=intent):
            return core.logical_slot(state, digest, execution_unit_id=unit, role="implementer")
        a, b = slot("TASK-001"), slot("TASK-002")
        self.assertNotEqual(a, b)
        self.assertEqual(a, slot("TASK-001", "b" * 64))
        self.assertEqual(a, canonical_digest({"workflow_id": "w", "state_entry_sequence": 1,
                                               "role": "implementer", "execution_unit_id": "TASK-001"}))
        self.assertEqual(core.logical_slot(state, intent), canonical_digest(
            {"workflow_id": "w", "state": "IMPLEMENTATION", "entry_sequence": 1, "intent_digest": intent}))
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
        accepted=record("TASK-001",1,"accepted")
        failed=record("TASK-002",1,"failed")
        ledger=partial_unit_attempts(units,slots,[accepted,failed],digest,projection)
        self.assertEqual(ledger["TASK-001"]["remaining_original_attempts"],0)
        self.assertEqual(ledger["TASK-002"]["remaining_original_attempts"],1)
        self.assertEqual(ledger["TASK-003"]["remaining_original_attempts"],2)
        exhausted=record("TASK-002",2,"failed")
        self.assertEqual(partial_unit_attempts(units,slots,[accepted,failed,exhausted],digest,projection)
                         ["TASK-002"]["remaining_original_attempts"],0)
        for bad in ([accepted,record("TASK-001",2,"failed")],
                    [failed,exhausted,record("TASK-002",3,"failed")],
                    [record("TASK-002",2,"failed")],
                    [failed,failed],
                    [({**failed[0],"intent_digest":"c"*64},failed[1])],
                    [({**failed[0],"slot_id":"forged"},failed[1])],
                    [({**failed[0],"allowed_paths":["src/a.py"]},failed[1])],
                    [(failed[0],{**failed[1],"receipt":None})],
                    [(failed[0],{**failed[1],"outcome":"interrupted"})]):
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

    def test_s3b_pre_o003_s_writer_ready_before_independent_earlier_unit_but_exit_waits(self):
        """PRE-O-003 / REQ-003,005,010: an S writer with its own dependencies met is admitted while an
        independent mandatory earlier unit is outstanding; implementation exit waits for that unit."""
        from pathlib import Path
        from workflow_definition import S_CONTRACT_PROFILE
        from knowledge_execution_units import projection, aggregate
        from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE, require_writer_frontier
        row = ("  - unit_id: %s\n    state: IMPLEMENTATION\n    role: implementer\n    required: true\n"
               "    dependencies: []\n    change_ids: [%s]\n    paths: [%s]\n")
        raw = "```yaml\nexecution_units:\n" + row % ("TASK-001", "CHG-001", "src/E.java") \
              + row % ("TASK-002", "CHG-002", "src/W.java") + "```\n"
        digest = "a" * 64
        schedule = {"contract": UNIT_SCHEDULE_CONTRACT, "writer_unit_id": "TASK-002",
                    "allowed_before_writer_units": ["TASK-001"],
                    "allowed_before_writer_checkpoints": ["PRE_IMPLEMENT_TESTING"], "must_reconcile_by": UNIT_DEADLINE}
        plan = {"execution_unit_projection": projection(raw.encode(), ["src/E.java", "src/W.java"]),
                "unit_staging_candidate": {"diagnostic": True}, "scope_check": {"ref": "scope", "sha256": "0" * 64}}
        state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                 "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}],
                 "execution": {"project_knowledge": {"contract_profile": S_CONTRACT_PROFILE}}}
        def record(uid, outcome="accepted"):
            boundary = {"dispatch_id": "d-" + uid, "execution_unit_id": uid, "state": "IMPLEMENTATION",
                        "role": "implementer", "slot_version": 2, "intent_digest": digest,
                        "slot_id": core.logical_slot(state, digest, execution_unit_id=uid, role="implementer")}
            return boundary, {"dispatch_id": boundary["dispatch_id"], "outcome": outcome,
                              "receipt": {"ref": uid + "-receipt", "sha256": "b" * 64},
                              "return": {"ref": uid + "-return", "sha256": "c" * 64}}
        early, writer = record("TASK-001"), record("TASK-002")
        debt_free = {"pending": [], "findings": [], "ordinary_success": True, "unit_debt": {"disposition": "reconciled"}}
        receipts = {"scope": {"staging_schedule": schedule}, "TASK-001-receipt": debt_free,
                    "TASK-002-receipt": debt_free}
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True), \
                patch("knowledge_core.pointer", side_effect=lambda root, workflow, ref, **kw: receipts[ref["ref"]]):
            with self.subTest(case="writer admitted while the independent earlier unit is outstanding"):
                try:
                    require_writer_frontier(Path("."), state, plan, schedule, writer[0], [])
                except CheckError as refusal:
                    self.fail("S writer refused though its own dependencies are met: %s" % refusal)
            with self.subTest(case="exit refused while the earlier unit is outstanding"):
                with self.assertRaisesRegex(CheckError, "TASK-001"):
                    aggregate(Path("."), state, plan, [writer], digest)
            evidence = {uid: early[1]["receipt"] if uid == "TASK-001" else writer[1]["receipt"]
                        for uid in ("TASK-001", "TASK-002")}
            with patch("knowledge_execution_units.satisfied_receipts", return_value=evidence):
                with self.subTest(case="exit allowed once the earlier unit completed debt-free"):
                    proof = aggregate(Path("."), state, plan, [writer, early], digest)
                    self.assertEqual(proof["knowledge_writer_receipt"], writer[1]["receipt"])
                    self.assertEqual(proof["knowledge_latest_result"], early[1]["receipt"])
                receipts["TASK-001-receipt"] = {**debt_free, "pending": [{"code": "target_doc_pending"}]}
                with self.subTest(case="exit refused while the latest result carries debt"):
                    with self.assertRaisesRegex(CheckError, "outstanding logical knowledge debt"):
                        aggregate(Path("."), state, plan, [writer, early], digest)

    def test_w04d_debt_checkpoint_retains_failed_writer_and_rejects_rollback(self):
        from knowledge_staging_schedule import (UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE,
                                               unit_debt_checkpoint, staging_slot)
        from check_knowledge_targets import RECONCILE_CONTRACT, INDEX, finding
        schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-002",
                  "allowed_before_writer_units":["TASK-001"],
                  "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                  "must_reconcile_by":UNIT_DEADLINE}
        doc="docs/domain/shop/refund.md"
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


class S3bFinalGateTests(unittest.TestCase):
    """Final-gate S3b behavior, driven through the production readers/guards in isolated S fixtures.

    Only the fixture S writer switch is patched. Evidence pointers are real SHA-256-addressed files in a
    disposable Git checkout whose runtime directory is ignored, and baselines are real sparse v2 captures
    (`capture_v2_baseline`), so integrity, live admission and historical reads run through the production
    `pointer`; unit edit history, editor view, carry, debt stop and retry route are real code.
    """
    D = "a" * 64
    P, Q, R, SPATH = "src/P.py", "src/Q.py", "src/R.py", "src/S.py"
    A, B, C = "TASK-001", "TASK-002", "TASK-003"
    ROW = ("  - unit_id: %s\n    state: IMPLEMENTATION\n    role: implementer\n    required: true\n"
           "    dependencies: [%s]\n    change_ids: [CHG-00%s]\n    paths: [%s]\n%s")

    def setUp(self):
        import hashlib
        import json
        import shutil
        import subprocess
        import tempfile
        from workflow_definition import S_CONTRACT_PROFILE
        self.hashlib, self.json = hashlib, json
        self.root = Path(tempfile.mkdtemp(prefix="s3b-final-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "src").mkdir()
        self.git = lambda *args: subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
            cwd=self.root, check=True, capture_output=True)
        self.git("init", "-q")
        (self.root / ".gitignore").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-q", "-m", "init")
        self.refs, self.records = 0, []
        self.history = [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}]
        self.s_state = {"workflow_id": "w", "current_state": "IMPLEMENTATION", "history": self.history,
                        "execution": {"project_knowledge": {"contract_profile": S_CONTRACT_PROFILE}}}
        active = patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True)
        active.start()
        self.addCleanup(active.stop)

    def put(self, value):
        """Write immutable evidence and return its real pointer."""
        ref = ".agents/orchestration/runtime/w-evidence/%d.json" % self.refs
        self.refs += 1
        data = self.json.dumps(value, sort_keys=True).encode()
        (self.root / ref).parent.mkdir(parents=True, exist_ok=True)
        (self.root / ref).write_bytes(data)
        return {"ref": ref, "sha256": self.hashlib.sha256(data).hexdigest()}

    def get(self, pointer):
        return self.json.loads((self.root / pointer["ref"]).read_bytes())

    def capture(self):
        """The real sparse v2 baseline entries: a clean tracked file and an absent new path are omitted."""
        from check_knowledge_targets import capture_v2_baseline
        return capture_v2_baseline(self.root)["entries"]

    def plan(self, rows, paths, *, chain=True):
        from knowledge_execution_units import projection
        raw = "```yaml\nexecution_units:\n" + "".join(rows) + "```\n"
        return {"execution_unit_projection": projection(raw.encode(), paths, chain=chain)}

    def chain_plan(self, owners, shared, private):
        """owners in order; each later one depends on its predecessor and takes the shared path over."""
        rows = []
        for index, uid in enumerate(owners):
            mine = [shared] + private.get(uid, [])
            rows.append(self.ROW % (uid, owners[index - 1] if index else "", uid[-1],
                                    ", ".join(mine), ("    handover_paths: [%s]\n" % shared) if index else ""))
        paths = sorted({shared, *[p for v in private.values() for p in v]})
        return self.plan(rows, paths), paths

    def settle(self, uid, did, writes, allowed, *, attempt=1, entry=1, staged_repair=None, outcome="accepted",
               completion=False):
        """One real S settlement: derive the increment from the verified delta and re-verify it.

        The pre-mutation identity is pinned from the live files before they are written (`scoped_identity`);
        the baseline is the sparse capture. Repair attribution is derived from `history`; `staged_repair`
        only adds the staged proof marker, which must agree with it.
        """
        from knowledge_execution_units import unit_edits, verify_unit_edits, unit_snapshot, scoped_identity
        baseline = self.put({"entries": self.capture()})
        boundary = {"workflow_id": "w", "dispatch_id": did, "slot_id": "%s-slot-%d" % (uid, entry), "attempt": attempt,
                    "entry_sequence": entry, "intent_digest": self.D, "state": "IMPLEMENTATION", "role": "implementer",
                    "slot_version": 2, "execution_unit_id": uid, "baseline": baseline, "allowed_paths": allowed,
                    "unit_before": scoped_identity(self.root, allowed)}
        if staged_repair is not None:
            boundary["unit_post_repair"] = {"contract": "knowledge-unit-post-repair/v1", "entry_sequence": staged_repair}
        for path, text in writes.items():
            (self.root / path).write_text(text, encoding="utf-8")
        actual = sorted(writes)
        receipt = {"unit_edits": unit_edits(self.root, self.s_state, boundary, actual, self.records)}
        if completion:
            receipt["execution_unit_completion"] = {"snapshot": unit_snapshot(self.root, allowed)}
        verify_unit_edits(self.root, self.s_state, boundary, receipt, actual, self.records, historical=False)
        self.records.append((boundary, {"dispatch_id": did, "outcome": outcome, "receipt": self.put(receipt)}))
        return boundary, receipt, actual

    def write(self, path, text):
        (self.root / path).write_text(text, encoding="utf-8")

    def restore(self, path, text):
        """An external restoration of a tracked file to its clean HEAD content (sparse capture then omits it)."""
        self.write(path, text)
        self.git("add", "--", path)
        self.git("commit", "-q", "--allow-empty", "-m", "restore " + path)

    def editors(self, plan, records=None):
        from knowledge_execution_units import unit_editors
        return unit_editors(self.root, self.s_state, plan, self.records if records is None else records, self.D)

    def test_vp001_only_fresh_s_gains_units_and_chains(self):
        """VP-001: S admits a fresh three-owner plan; retrofit, other profiles, standalone chains and knowledge transfers refuse."""
        from workflow_definition import S_CONTRACT_PROFILE, FLEX_CONTRACT_PROFILE
        from knowledge_execution_units import require_supported_execution
        plan, _ = self.chain_plan([self.A, self.B, self.C], self.P, {})
        plan = {**plan, "outcome": "enabled_no_capture_required", "previous_intent_digest": None}
        scope = {"staging_schedule": None}
        require_supported_execution({"contract_profile": S_CONTRACT_PROFILE}, plan, scope)
        for name, knowledge, changed in (
                ("S retrofit with a previous intent", {"contract_profile": S_CONTRACT_PROFILE}, {"previous_intent_digest": "b" * 64}),
                ("S with a revision proof", {"contract_profile": S_CONTRACT_PROFILE}, {"unit_revision": {}}),
                ("F profile", {"contract_profile": FLEX_CONTRACT_PROFILE}, {}),
                ("unprofiled three-owner chain", {}, {})):
            with self.subTest(refused=name):
                with self.assertRaises(CheckError) as caught:
                    require_supported_execution(knowledge, {**plan, **changed}, scope)
                self.assertIn(caught.exception.code, ("execution_units_not_enabled", "unit_staging_not_enabled"))
        with self.subTest(refused="standalone projection of a longer chain"):
            with self.assertRaises(CheckError) as caught:
                self.plan([self.ROW % (self.A, "", "1", self.P, ""),
                           self.ROW % (self.B, self.A, "2", self.P, "    handover_paths: [%s]\n" % self.P),
                           self.ROW % (self.C, self.B, "3", self.P, "    handover_paths: [%s]\n" % self.P)],
                          [self.P], chain=False)
            self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")
            self.assertIn("exactly two owners", str(caught.exception))
        with self.subTest(refused="knowledge document handover"):
            doc = "docs/domain/shop/refund.md"
            rows = [self.ROW % (self.A, "", "1", doc, ""),
                    self.ROW % (self.B, self.A, "2", doc, "    handover_paths: [%s]\n" % doc)]
            with self.assertRaises(CheckError) as caught:
                require_supported_execution({"contract_profile": S_CONTRACT_PROFILE},
                                            {**self.plan(rows, [doc]), "outcome": "enabled_no_capture_required",
                                             "previous_intent_digest": None}, scope)
            self.assertEqual(caught.exception.code, "execution_units_not_enabled")
            self.assertIn("never transfer between units", str(caught.exception))

    def test_vp006_editor_history_a_b_b_repair_keeps_original_a_and_latest_b(self):
        """VP-006 / CR-010: A edits P, hands over to opted-in B, B edits and then repairs P without any staging proof.

        The repair flag is derived from the verified POST re-entry in `history`, never from a boundary marker.
        """
        from knowledge_execution_units import aggregate, unit_edits, verify_unit_edits
        plan, paths = self.chain_plan([self.A, self.B], self.P, {self.A: [self.Q]})
        allowed = {self.A: [self.P, self.Q], self.B: [self.P]}
        self.settle(self.A, "dA", {self.P: "a1", self.Q: "q1"}, allowed[self.A])
        self.settle(self.B, "dB", {self.P: "b1"}, allowed[self.B])
        self.history += [{"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "TESTING"},
                         {"sequence": 3, "from_state": "TESTING", "to_state": "IMPLEMENTATION", "event": "production_failure"}]
        repaired, _, _ = self.settle(self.B, "dB-repair", {self.P: "b2"}, allowed[self.B], entry=3)
        self.assertNotIn("unit_post_repair", repaired)
        view = self.editors(plan)
        shared = view["paths"][self.P]
        self.assertEqual([e["unit_id"] for e in shared["edits"]], [self.A, self.B, self.B])
        self.assertEqual([e["repair"] for e in shared["edits"]], [False, False, True])
        self.assertEqual([e["dispatch_id"] for e in shared["edits"]], ["dA", "dB", "dB-repair"])
        self.assertEqual((shared["original_unit"], shared["latest_edit_unit"]), (self.A, self.B))
        private = view["paths"][self.Q]
        self.assertEqual((private["original_unit"], private["latest_edit_unit"], len(private["edits"])), (self.A, self.A, 1))
        with self.subTest(case="reopen: the same view from the retained receipts only"):
            self.assertEqual(self.editors(plan, self.json.loads(self.json.dumps(self.records))), view)
        with self.subTest(case="resend: replaying the repair settlement is inert and byte-identical"):
            boundary, receipt = self.records[-1][0], self.get(self.records[-1][1]["receipt"])
            prefix = self.records[:-1]
            self.assertEqual(unit_edits(self.root, self.s_state, boundary, [self.P], prefix), receipt["unit_edits"])
            verify_unit_edits(self.root, self.s_state, boundary, receipt, [self.P], prefix, historical=True)
        with self.subTest(case="aggregate exposes the same editor history"):
            with patch("knowledge_execution_units.satisfied_receipts", return_value={self.A: "ra", self.B: "rb"}):
                proof = aggregate(self.root, self.s_state, plan, self.records, self.D)
            self.assertEqual(proof["unit_editors"]["paths"][self.P], shared)
        with self.subTest(case="unprofiled state never gains editor history"):
            legacy = {k: v for k, v in self.s_state.items() if k != "execution"}
            with patch("knowledge_execution_units.satisfied_receipts", return_value={self.A: "ra", self.B: "rb"}):
                self.assertNotIn("unit_editors", aggregate(self.root, legacy, plan, self.records, self.D))
        for name, mutate in (("truncated", lambda r: r[1:]), ("reordered", lambda r: [r[1], r[0], r[2]]),
                             ("duplicated", lambda r: r + [r[2]]), ("hole", lambda r: [r[0], r[2]])):
            with self.subTest(tamper=name), self.assertRaises(CheckError) as caught:
                self.editors(plan, mutate(self.records))
            self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")
        with self.subTest(case="a staged proof marker that disagrees with the verified re-entry is refused"):
            from knowledge_execution_units import verify_unit_edits
            boundary, receipt = self.records[-1][0], self.get(self.records[-1][1]["receipt"])
            with self.assertRaises(CheckError) as caught:
                verify_unit_edits(self.root, self.s_state, {**boundary, "unit_post_repair": {"entry_sequence": 2}},
                                  receipt, [self.P], self.records[:-1], historical=True)
            self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")
            self.assertIn("differs from the verified re-entry", str(caught.exception))

    def test_vp006_three_owner_unstaged_repair_marks_only_the_repairing_final_owner_edit(self):
        """VP-006 / CR-010: A -> B -> C on P; after a real POST failure C repairs P. Only that edit is a repair."""
        plan, _ = self.chain_plan([self.A, self.B, self.C], self.P, {})
        allowed = [self.P]
        for uid, did, text in ((self.A, "dA", "a1"), (self.B, "dB", "b1"), (self.C, "dC", "c1")):
            self.settle(uid, did, {self.P: text}, allowed)
        self.history += [{"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "TESTING"},
                         {"sequence": 3, "from_state": "TESTING", "to_state": "IMPLEMENTATION", "event": "production_failure"}]
        self.settle(self.C, "dC-repair", {self.P: "c2"}, allowed, entry=3)
        shared = self.editors(plan)["paths"][self.P]
        self.assertEqual([(e["unit_id"], e["repair"]) for e in shared["edits"]],
                         [(self.A, False), (self.B, False), (self.C, False), (self.C, True)])
        self.assertEqual((shared["original_unit"], shared["latest_edit_unit"]), (self.A, self.C))
        for stale in (self.A, self.B):
            from knowledge_execution_units import require_editor_authority
            with self.subTest(stale_owner=stale), self.assertRaises(CheckError) as caught:
                require_editor_authority(self.root, self.s_state, plan, self.records, stale, self.D)
            self.assertEqual(caught.exception.code, "unit_edit_stale_owner")

    def optin_chain(self, owners, optin):
        """A shared-path chain whose successors request dependency revalidation only where `optin` lists them."""
        rows = []
        for index, uid in enumerate(owners):
            rows.append(self.ROW % (uid, owners[index - 1] if index else "", uid[-1], self.P,
                                    ("    handover_paths: [%s]\n" % self.P) if index else "")
                        + ("    allow_dependency_revalidation: true\n" if uid in optin else ""))
        return self.plan(rows, [self.P])

    def test_vp006_shared_carry_needs_every_successor_opt_in_and_verified_re_entry(self):
        """VP-006 / CR-009: S unstaged shared completion carries only when every successor opted in and re-entry is verified."""
        from workflow_definition import S_CONTRACT_PROFILE
        from knowledge_execution_units import completion_record, require_supported_execution
        history = self.history + [{"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "TESTING"},
                                  {"sequence": 3, "from_state": "TESTING", "to_state": "IMPLEMENTATION", "event": "production_failure"}]
        s_state = {**self.s_state, "history": history}
        def accepted(uid):
            original = {**self.s_state, "history": list(self.history)}
            slot = core.logical_slot(original, self.D, execution_unit_id=uid, role="implementer")
            boundary = {"dispatch_id": "d" + uid, "execution_unit_id": uid, "state": "IMPLEMENTATION", "role": "implementer",
                        "slot_version": 2, "intent_digest": self.D, "slot_id": slot, "entry_sequence": 1}
            return boundary, {"dispatch_id": "d" + uid, "outcome": "accepted"}
        records = [accepted(self.A)]
        refusal = "Required execution unit is not satisfied: " + self.A
        for name, owners, optin in (("no successor opted in", [self.A, self.B], ()),
                                    ("one successor missing in a longer chain", [self.A, self.B, self.C], (self.B,)),
                                    ("the last successor missing in a longer chain", [self.A, self.B, self.C], (self.C,))):
            with self.subTest(refused=name):
                plan = self.optin_chain(owners, optin)
                with self.assertRaises(CheckError) as caught:
                    completion_record(s_state, plan, records, self.D, self.A, root=self.root)
                self.assertEqual((caught.exception.code, str(caught.exception)), ("execution_unit_projection_invalid", refusal))
        with self.subTest(case="partial opt-in is also refused at admission, not only at carry"):
            plan = {**self.optin_chain([self.A, self.B, self.C], (self.B,)), "outcome": "enabled_no_capture_required",
                    "previous_intent_digest": None}
            with self.assertRaises(CheckError) as caught:
                require_supported_execution({"contract_profile": S_CONTRACT_PROFILE}, plan, {"staging_schedule": None})
            self.assertEqual(caught.exception.code, "execution_unit_revalidation_unsupported")
        with self.subTest(case="a fully opted-in chain still needs the verified retained re-entry, not the caller's flag"):
            plan = self.optin_chain([self.A, self.B, self.C], (self.B, self.C))
            for root in (None, self.root):
                with self.assertRaises(CheckError) as caught:
                    completion_record(s_state, plan, records, self.D, self.A, root=root)
                self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")
        with self.subTest(case="fresh work without carry stays possible: no re-entry means the original success is current"):
            plan = self.optin_chain([self.A, self.B], ())
            self.assertIs(completion_record(self.s_state, plan, records, self.D, self.A)[0], records[0][0])

    def test_vp006_disjoint_unit_carry_and_off_s_shared_rerun_are_unchanged(self):
        """VP-006: the unstaged disjoint carry stays eligible on S; shared owners off S must rerun."""
        from knowledge_execution_units import completion_record
        plan = self.plan([self.ROW % (self.A, "", "1", self.P, ""), self.ROW % (self.B, self.A, "2", self.Q, "")],
                         [self.P, self.Q])
        original = {**self.s_state, "history": list(self.history)}
        slot = core.logical_slot(original, self.D, execution_unit_id=self.A, role="implementer")
        boundary = {"dispatch_id": "dA", "execution_unit_id": self.A, "state": "IMPLEMENTATION", "role": "implementer",
                    "slot_version": 2, "intent_digest": self.D, "slot_id": slot, "entry_sequence": 1}
        records = [(boundary, {"dispatch_id": "dA", "outcome": "accepted"})]
        history = self.history + [{"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "TESTING"},
                                  {"sequence": 3, "from_state": "TESTING", "to_state": "IMPLEMENTATION",
                                   "event": "production_failure"}]
        s_state = {**self.s_state, "history": history}
        with self.subTest(case="S carries the still-current disjoint predecessor completion"):
            self.assertIs(completion_record(s_state, plan, records, self.D, self.A)[0], boundary)
        with self.subTest(case="a later failed attempt of A shadows its old success"):
            retry = {**boundary, "dispatch_id": "dA2", "entry_sequence": 3,
                     "slot_id": core.logical_slot(s_state, self.D, execution_unit_id=self.A, role="implementer")}
            with self.assertRaisesRegex(CheckError, "not satisfied"):
                completion_record(s_state, plan, records + [(retry, {"dispatch_id": "dA2", "outcome": "failed"})],
                                  self.D, self.A)
        with self.subTest(case="shared owners off S must rerun"):
            legacy = {k: v for k, v in s_state.items() if k != "execution"}
            two_owner, _ = self.chain_plan([self.A, self.B], self.P, {})
            with self.assertRaisesRegex(CheckError, "not satisfied"):
                completion_record(legacy, two_owner, records, self.D, self.A)

    def test_vp005_three_owner_history_records_failed_edits_and_refuses_forged_increments(self):
        """VP-005: A -> B -> C on P keeps every actual edit in order, incl. B's failed attempt; forgeries refuse."""
        from knowledge_execution_units import verify_unit_edits, unit_edits
        plan, paths = self.chain_plan([self.A, self.B, self.C], self.P, {self.A: [self.R], self.B: [self.SPATH]})
        allowed = {self.A: [self.P, self.R], self.B: [self.P, self.SPATH], self.C: [self.P]}
        self.settle(self.A, "dA", {self.P: "a1"}, allowed[self.A])
        failed = self.settle(self.B, "dB1", {self.P: "b-bad"}, allowed[self.B], outcome="failed")
        self.settle(self.B, "dB2", {self.P: "b1"}, allowed[self.B], attempt=2)
        noop = self.settle(self.C, "dC", {}, allowed[self.C])
        self.assertEqual(noop[2], [])
        view = self.editors(plan)["paths"]
        self.assertEqual([(e["unit_id"], e["dispatch_id"]) for e in view[self.P]["edits"]],
                         [(self.A, "dA"), (self.B, "dB1"), (self.B, "dB2")])
        self.assertEqual((view[self.P]["original_unit"], view[self.P]["latest_edit_unit"]), (self.A, self.B))
        for untouched in (self.R, self.SPATH):
            self.assertEqual((view[untouched]["edits"], view[untouched]["latest_edit_unit"]), ([], None))
        self.settle(self.C, "dC2", {self.P: "c1"}, allowed[self.C], attempt=2)
        final = self.editors(plan)["paths"][self.P]
        self.assertEqual((final["original_unit"], final["latest_edit_unit"]), (self.A, self.C))
        self.assertEqual([e["unit_id"] for e in final["edits"]], [self.A, self.B, self.B, self.C])
        # Forged increments for the last settlement: each alteration is refused even with a recomputed chain.
        boundary, receipt = self.records[-1][0], self.get(self.records[-1][1]["receipt"])
        prefix = self.records[:-1]
        edit = receipt["unit_edits"]["edits"][0]
        # The pin is the previous editor's retained after identity (real mode), tagged as a file.
        self.assertEqual(edit["before"], {"kind": "file", **final["edits"][2]["after"]})
        from check_knowledge_targets import canonical_digest
        def forged(**change):
            value = {**receipt["unit_edits"], "edits": [{**edit, **change}]}
            value["chain"] = canonical_digest({"previous": value["previous"], "edits": value["edits"]})
            return {**receipt, "unit_edits": value}
        for name, bad in (("drifted before-bytes", forged(before={"kind": "file", "sha256": "0" * 64, "mode": 420})),
                          ("before without its tag", forged(before={k: v for k, v in edit["before"].items() if k != "kind"})),
                          ("before claimed absent", forged(before={"kind": "absent"})),
                          ("other dispatch", forged(dispatch_id="dB1")),
                          ("other unit", forged(unit_id=self.B)),
                          ("forged repair flag", forged(repair=9)),
                          ("after differs from completion",
                           {**forged(), "execution_unit_completion": {"snapshot": {self.P: {"sha256": "1" * 64, "mode": 420}}}}),
                          ("untouched path added", {**receipt, "unit_edits": {**receipt["unit_edits"], "edits": [edit, {**edit, "path": self.R}],
                            "chain": canonical_digest({"previous": receipt["unit_edits"]["previous"], "edits": [edit, {**edit, "path": self.R}]})}}),
                          ("edit omitted", {**receipt, "unit_edits": {**receipt["unit_edits"], "edits": [],
                            "chain": canonical_digest({"previous": receipt["unit_edits"]["previous"], "edits": []})}}),
                          ("wrong predecessor link", {**receipt, "unit_edits": {**receipt["unit_edits"], "previous": "f" * 64}})):
            with self.subTest(forgery=name), self.assertRaises(CheckError) as caught:
                verify_unit_edits(self.root, self.s_state, boundary, bad, [self.P], prefix, historical=True)
            self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")
        with self.subTest(case="a boundary without its pinned unit_before cannot verify even a valid increment"):
            unpinned = {k: v for k, v in boundary.items() if k != "unit_before"}
            with self.assertRaises(CheckError) as caught:
                verify_unit_edits(self.root, self.s_state, unpinned, receipt, [self.P], prefix, historical=True)
            self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")
            self.assertIn("lacks its scoped before identities", str(caught.exception))
        with self.subTest(case="a non-unit boundary never carries edit history"):
            with self.assertRaises(CheckError) as caught:
                verify_unit_edits(self.root, {k: v for k, v in self.s_state.items() if k != "execution"}, boundary,
                                  receipt, [self.P], prefix, historical=True)
            self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")

    def test_vp005_retained_bytes_are_integrity_checked_and_verify_without_todays_files(self):
        """VP-005 / REQ-006,008: valid retained edits verify without live files; changed referenced bytes are evidence_unusable."""
        from knowledge_execution_units import unit_editors, verify_unit_edits, dispatch_fields
        plan = self.edited_chain()
        view = self.editors(plan, self.json.loads(self.json.dumps(self.records)))
        (a_boundary, a_result), (b_boundary, b_result) = self.records
        receipt = self.get(b_result["receipt"])
        with self.subTest(case="valid history verifies from retained evidence once the working files are gone"):
            for path in (self.P, self.Q):
                (self.root / path).unlink()
            self.assertEqual(unit_editors(self.root, self.s_state, plan, self.records, self.D, historical=True), view)
            verify_unit_edits(self.root, self.s_state, b_boundary, receipt, [self.P], self.records[:-1], historical=True)
        state = self.s_state_with(plan)
        for name, pointer, call in (
                ("an earlier receipt of the chain", a_result["receipt"],
                 lambda: unit_editors(self.root, self.s_state, plan, self.records, self.D, historical=True)),
                ("the head receipt the increment links to", a_result["receipt"],
                 lambda: verify_unit_edits(self.root, self.s_state, b_boundary, receipt, [self.P], self.records[:-1],
                                           historical=True)),
                ("the pinned dispatch baseline", b_boundary["baseline"],
                 lambda: dispatch_fields(self.root, state, plan, {"agent": "implementer", "execution_unit_id": self.B},
                                         [self.P], self.records, self.D, historical=True, active_boundary=b_boundary))):
            undo = self.tamper(pointer)
            try:
                with self.subTest(tampered=name), self.assertRaises(CheckError) as caught:
                    call()
                self.assertEqual(caught.exception.code, "evidence_unusable")
            finally:
                undo()
        with self.subTest(case="the untouched control verifies again"):
            self.assertEqual(unit_editors(self.root, self.s_state, plan, self.records, self.D, historical=True), view)

    def test_vp005_editor_union_drives_aggregate_freshness_not_only_the_last_delta(self):
        """VP-005 / DEC-003 consumers: the exit proof must cover earlier-unit edits (A's edit of P) as well as B's."""
        from knowledge_execution_units import aggregate
        plan, paths = self.chain_plan([self.A, self.B], self.P, {self.A: [self.R]})
        self.settle(self.A, "dA", {self.P: "a1", self.R: "r1"}, [self.P, self.R])
        self.settle(self.B, "dB", {self.P: "b1"}, [self.P])
        with patch("knowledge_execution_units.satisfied_receipts", return_value={self.A: "ra", self.B: "rb"}):
            proof = aggregate(self.root, self.s_state, plan, self.records, self.D)
        editors = proof["unit_editors"]["paths"]
        self.assertEqual({p: (v["original_unit"], v["latest_edit_unit"]) for p, v in editors.items()},
                         {self.P: (self.A, self.B), self.R: (self.A, self.A)})
        # Dropping A's receipt from the committed prefix must refuse the exit proof rather than report B alone.
        with patch("knowledge_execution_units.satisfied_receipts", return_value={self.A: "ra", self.B: "rb"}):
            with self.assertRaises(CheckError) as caught:
                aggregate(self.root, self.s_state, plan, self.records[1:], self.D)
            self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")

    # ---- VP-004: late debt stops safely -------------------------------------------------------
    def debt_fixture(self):
        from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE, staging_slot
        from check_knowledge_targets import RECONCILE_CONTRACT, INDEX, finding
        schedule = {"contract": UNIT_SCHEDULE_CONTRACT, "writer_unit_id": self.B, "allowed_before_writer_units": [self.A],
                    "allowed_before_writer_checkpoints": ["PRE_IMPLEMENT_TESTING"], "must_reconcile_by": UNIT_DEADLINE}
        doc = "docs/domain/shop/refund.md"
        debt = finding("target_doc_pending", "outstanding", "shop.refund", doc)
        intent = {"enabled": True, "staging_schedule": schedule, "planned_paths": [doc, INDEX]}
        def boundary(uid, did):
            b = {"workflow_id": "w", "dispatch_id": did, "execution_unit_id": uid, "state": "IMPLEMENTATION",
                 "role": "implementer", "slot_version": 2, "intent_digest": self.D, "slot_id": uid, "attempt": 1,
                 "preflight": {"ref": "evidence/pre.json", "sha256": "d" * 64}}
            b["staging_slot"] = staging_slot(schedule, b)
            return b
        def checkpoint(phase, pending, did=None, ok=True):
            value = {"reconcile_contract": RECONCILE_CONTRACT, "runtime_gate": "knowledge-runtime-gate/v1",
                     "phase": phase, "workflow_id": "w", "intent_digest": self.D, "enabled": True,
                     "staging_schedule": schedule, "findings": [], "transition_authorized": False,
                     "pending": pending, "dispatch_id": did, "latest_result_sha256": None,
                     "outcome": "ready" if phase == "preflight" else ("pending" if pending else "passed")}
            if phase == "result":
                value["ordinary_success"] = ok
            return value
        return schedule, intent, boundary, checkpoint, debt

    def s_context(self):
        from workflow_definition import S_CONTRACT_PROFILE
        return {"contract_profile": S_CONTRACT_PROFILE}

    def test_vp001_unprofiled_reservation_and_frontier_stay_legacy_while_verified_s_stops_on_debt(self):
        """VP-001 / CR-002: the same accepted writer W, pending earlier E and recognized pending target, once unprofiled
        and once verified S. Unprofiled: no S advice at reservation or checkpoint, frontier keeps earlier_after_writer_deadline.
        Verified S: post_writer_knowledge_debt at reservation; clean E is eligible."""
        from knowledge_staging_schedule import unit_debt_checkpoint, check_unit_frontier
        schedule, intent, boundary, checkpoint, debt = self.debt_fixture()
        writer, early = boundary(self.B, "dW"), boundary(self.A, "dA")
        accepted = [(writer, {"dispatch_id": "dW", "outcome": "accepted"})]
        pending = checkpoint("preflight", [debt])
        with self.subTest(profile="unprofiled", surface="reservation"):
            core.require_pending_reservation({}, schedule, pending, "dA", "IMPLEMENTATION",
                                             boundary=early, records=accepted)
        with self.subTest(profile="unprofiled", surface="frontier after the reservation"):
            with self.assertRaises(CheckError) as caught:
                check_unit_frontier(schedule, early, accepted)
            self.assertEqual(caught.exception.code, "earlier_after_writer_deadline")
        with self.subTest(profile="unprofiled", surface="checkpoint"):
            # Legacy lineage keeps its deferral disposition instead of the S stop.
            proof = unit_debt_checkpoint(intent, schedule, early, checkpoint("preflight", [debt]),
                                         checkpoint("result", [debt], "dA"), None, None, ordinary_success=True,
                                         prior_records=accepted)
            self.assertEqual(proof["disposition"], "deferred")
        with self.subTest(profile="S", surface="reservation"):
            with self.assertRaises(CheckError) as caught:
                core.require_pending_reservation(self.s_context(), schedule, pending, "dA", "IMPLEMENTATION",
                                                 boundary=early, records=accepted)
            self.assertEqual(caught.exception.code, "post_writer_knowledge_debt")
            self.assertEqual(caught.exception.assessment["unit"], self.A)
            self.assertEqual(caught.exception.assessment["evidence"]["preflight_status"], "pending")
        with self.subTest(profile="S", surface="clean E is eligible"):
            check_unit_frontier(schedule, early, accepted, s=True)
            core.require_pending_reservation(self.s_context(), schedule, checkpoint("preflight", []), "dA",
                                             "IMPLEMENTATION", boundary=early, records=accepted)
        with self.subTest(profile="S", surface="failed writer keeps recognized earlier deferral, not later work"):
            failed = [(writer, {"dispatch_id": "dW", "outcome": "failed"})]
            core.require_pending_reservation(self.s_context(), schedule, pending, "dA", "IMPLEMENTATION",
                                             boundary=early, records=failed)
            with self.assertRaises(CheckError) as caught:
                check_unit_frontier(schedule, boundary(self.C, "dC"), failed, s=True)
            self.assertEqual(caught.exception.code, "staging_deadline_reached")

    def test_vp003_earlier_unit_debt_stop_names_unit_obligation_and_safe_choices_at_every_result_surface(self):
        """VP-003 / G-1: S earlier unit after the accepted writer: exact post_writer_knowledge_debt with DEC-001 fields at the
        carried-debt and failed-unit checkpoints; a reopened obligation retains rollback detail plus the pending target."""
        from knowledge_staging_schedule import unit_debt_checkpoint
        schedule, intent, boundary, checkpoint, debt = self.debt_fixture()
        writer, early = boundary(self.B, "dW"), boundary(self.A, "dA")
        accepted_writer = [(writer, {"dispatch_id": "dW", "outcome": "accepted"})]
        with self.subTest(case="clean E proceeds"):
            proof = unit_debt_checkpoint(intent, schedule, early, checkpoint("preflight", []),
                                         checkpoint("result", [], "dA"), None, None, ordinary_success=True,
                                         prior_records=accepted_writer, s=True)
            self.assertEqual((proof["disposition"], proof["pending_after"]), ("reconciled", []))
        for name, pre, result, ok in (("debt carried into the unit", [debt], [], True),
                                      ("debt reopened at settlement", [], [debt], True),
                                      ("failed unit leaves debt", [debt], [debt], False)):
            for attempt in (1, 2):
                with self.subTest(case=name, repeat=attempt):
                    with self.assertRaises(CheckError) as caught:
                        unit_debt_checkpoint(intent, schedule, early, checkpoint("preflight", pre),
                                             checkpoint("result", result, "dA", ok), None, None,
                                             ordinary_success=ok, prior_records=accepted_writer, s=True)
                    self.assertEqual(caught.exception.code, "post_writer_knowledge_debt")
                    assessment = caught.exception.assessment
                    self.assertEqual((assessment["code"], assessment["unit"]), ("post_writer_knowledge_debt", self.A))
                    self.assertEqual([(o["code"], o["path"]) for o in assessment["obligations"]],
                                     [("target_doc_pending", "docs/domain/shop/refund.md")])
                    self.assertEqual(assessment["safe_options"], ["grant", "redirect", "replan", "cancel"])
                    self.assertEqual((assessment["blocked"], assessment["automatic_grant"], assessment["accepted_slot_unlocked"]),
                                     (False, False, False))
                    message = str(caught.exception)
                    self.assertIn("Stop and ask", message)
                    for forbidden in ("BLOCKED", "waive evidence and continue", "second writer is allowed"):
                        self.assertNotIn(forbidden, message)
        with self.subTest(case="a failed writer keeps the pre-writer deferral rights"):
            failed = [(writer, {"dispatch_id": "dW", "outcome": "failed"})]
            proof = unit_debt_checkpoint(intent, schedule, early, checkpoint("preflight", [debt]),
                                         checkpoint("result", [debt], "dA"), None, None, ordinary_success=True,
                                         prior_records=failed, s=True)
            self.assertEqual(proof["disposition"], "deferred")

    def reconcile_failure(self, findings, pending):
        """A reconciliation failure as `knowledge_core.reconcile` tags it: the structured observation rides on the error."""
        exc = CheckError("core_boundary_invalid", "Knowledge reconciliation failed: " + str(findings))
        exc.observation = {"findings": findings, "pending": pending}
        return exc

    def test_vp003_rolled_back_and_error_only_observations_keep_their_facts_in_the_stop(self):
        """VP-003 / CR-003 / OBS-1: rollback retains completed_obligation_rolled_back AND target_doc_pending with capability/path;
        an error-only observation retains its code and detail as unavailable (never clean); non-observation errors and
        unprofiled callers get no stop."""
        from check_knowledge_targets import finding
        schedule, intent, boundary, checkpoint, debt = self.debt_fixture()
        writer, early = boundary(self.B, "dW"), boundary(self.A, "dA")
        accepted = [(writer, {"dispatch_id": "dW", "outcome": "accepted"})]
        rolled = finding("completed_obligation_rolled_back", "reverted", "shop.refund", "docs/domain/shop/refund.md")
        refs = {"boundary_ref": {"ref": "evidence/b.json", "sha256": "b" * 64}, "preflight_ref": early["preflight"]}
        for phase in ("preflight", "result"):
            with self.subTest(case="rollback with a pending target", phase=phase):
                exc = self.reconcile_failure([rolled, debt], [debt])
                stop = core.observation_stop(self.s_context(), schedule, early, accepted, exc, phase, **refs)
                self.assertEqual(stop.code, "post_writer_knowledge_debt")
                assessment = stop.assessment
                self.assertEqual(assessment["unit"], self.A)
                self.assertEqual(sorted((o["code"], o["capability"], o["path"]) for o in assessment["obligations"]),
                                 [("completed_obligation_rolled_back", "shop.refund", "docs/domain/shop/refund.md"),
                                  ("target_doc_pending", "shop.refund", "docs/domain/shop/refund.md")])
                self.assertEqual(assessment["evidence"]["observation"]["status"], "failed")
                self.assertEqual(assessment["evidence"]["observation"]["phase"], phase)
                self.assertEqual(assessment["evidence"]["observation"]["error"]["code"], "core_boundary_invalid")
                # A failed preflight observation is the preflight itself, never a clean one; a result-phase failure
                # follows a clean retained preflight.
                self.assertEqual(assessment["evidence"]["preflight_status"], "failed" if phase == "preflight" else "clean")
                self.assertEqual(assessment["evidence"]["boundary"], refs["boundary_ref"])
                self.assertEqual(assessment["evidence"]["writer"]["dispatch"], "dW")
                self.assertEqual(assessment["safe_options"], ["grant", "redirect", "replan", "cancel"])
                self.assertIs(assessment["blocked"], False)
                self.assertNotIn("BLOCKED", str(stop))
                self.assertIn(self.json.dumps(assessment, sort_keys=True), str(stop))
        with self.subTest(case="error-only observation is unavailable, with the original code and detail"):
            stop = core.observation_stop(self.s_context(), schedule, early, accepted,
                                         self.reconcile_failure([], []), "preflight", **refs)
            observation = stop.assessment["evidence"]["observation"]
            self.assertEqual((observation["status"], observation["error"]["code"]), ("unavailable", "core_boundary_invalid"))
            self.assertEqual(stop.assessment["evidence"]["preflight_status"], "unavailable")
            self.assertIn("Knowledge reconciliation failed", observation["error"]["detail"])
            self.assertEqual(stop.assessment["obligations"], [])
        with self.subTest(case="an authority or pointer failure carries no observation and stays a plain refusal"):
            self.assertIsNone(core.observation_stop(self.s_context(), schedule, early, accepted,
                                                    CheckError("evidence_unusable", "x"), "preflight", **refs))
        with self.subTest(case="unprofiled caller never gets S advice"):
            self.assertIsNone(core.observation_stop({}, schedule, early, accepted,
                                                    self.reconcile_failure([rolled], [debt]), "preflight", **refs))
        with self.subTest(case="before the accepted writer a failed observation is not a post-writer stop"):
            failed = [(writer, {"dispatch_id": "dW", "outcome": "failed"})]
            self.assertIsNone(core.observation_stop(self.s_context(), schedule, early, failed,
                                                    self.reconcile_failure([rolled], [debt]), "preflight", **refs))

    def test_vp003_reconcile_tags_engine_facts_only_never_authority_or_evidence_errors(self):
        """VP-003 / CR-003: core `reconcile` tags only the findings the engine returned. A failed live read is tagged by the
        checker's own classifier at that operation (covered by the armed recovery fixture), never here; an authority or
        evidence-admission error raised inside the engine keeps its code and carries no observation, so no stop replaces it."""
        from check_knowledge_targets import finding
        schedule, intent, boundary, checkpoint, debt = self.debt_fixture()
        early = boundary(self.A, "dA")
        accepted = [(boundary(self.B, "dW"), {"dispatch_id": "dW", "outcome": "accepted"})]
        rolled = finding("completed_obligation_rolled_back", "reverted", "shop.refund", "docs/domain/shop/refund.md")
        k = {"intent": {"ref": "intent.json", "sha256": "e" * 64}}

        def run(engine):
            with patch.multiple(core, latest=lambda *a: (None, None), trusted_controls=lambda *a: {},
                                strict_v6_git_boundary=lambda *a: None, reconcile_intent=engine):
                return core.reconcile(self.root, "w", k, {"staging_schedule": None}, "preflight")

        def refuses(code, detail):
            def engine(root, args, output, **kw):
                raise CheckError(code, detail)
            return engine

        for code, detail in (("unit_staging_invalid", "Pending permission differs from checked ordinary outcome"),
                             ("evidence_unusable", "Pending requires approved staging evidence")):
            with self.subTest(origin=code), self.assertRaises(CheckError) as caught:
                run(refuses(code, detail))
            self.assertEqual((caught.exception.code, str(caught.exception)), (code, detail))
            self.assertFalse(hasattr(caught.exception, "observation"))
            self.assertIsNone(core.observation_stop(self.s_context(), schedule, early, accepted, caught.exception, "preflight"))

        def facts(root, args, output, **kw):
            output.update(findings=[rolled, debt], pending=[debt], outcome="pending")
        with self.subTest(origin="engine facts"), self.assertRaises(CheckError) as caught:
            run(facts)
        self.assertEqual(caught.exception.code, "core_boundary_invalid")
        self.assertEqual(caught.exception.observation, {"findings": [rolled, debt], "pending": [debt]})
        stop = core.observation_stop(self.s_context(), schedule, early, accepted, caught.exception, "preflight")
        self.assertEqual(stop.code, "post_writer_knowledge_debt")
        self.assertEqual(stop.assessment["evidence"]["observation"]["error"]["code"], "core_boundary_invalid")

    def test_vp003_recovery_assessment_surfaces_post_writer_debt_stop(self):
        """VP-003 / DEC-005 G-1: the read-only recovery assessment of the stopped boundary shows unit, obligations and choices."""
        schedule, intent, boundary, checkpoint, debt = self.debt_fixture()
        early = {**boundary(self.A, "dA"), "contract": core.MUTATION, "baseline": self.put({"entries": {}}),
                 "allowed_paths": [self.P], "preflight": self.put(checkpoint("preflight", [debt]))}
        records = [(boundary(self.B, "dW"), {"dispatch_id": "dW", "outcome": "accepted"})]
        status = self.recovery_status_of(early, records)
        shown = self.json.dumps(status["stop_recovery_assessment"], sort_keys=True)
        self.assertIn("post_writer_knowledge_debt", shown)
        self.assertIn(self.A, shown)
        self.assertIn("target_doc_pending", shown)
        self.assertIs(status["stop_recovery_assessment"]["transition_authorized"], False)
        stop = status["post_writer_knowledge_debt"]
        self.assertEqual(status["stop_recovery_assessment"]["post_writer_knowledge_debt"], stop)
        self.assertEqual((stop["code"], stop["unit"]), ("post_writer_knowledge_debt", self.A))
        self.assertEqual([(o["code"], o["path"]) for o in stop["obligations"]],
                         [("target_doc_pending", "docs/domain/shop/refund.md")])
        self.assertEqual(stop["safe_options"], ["grant", "redirect", "replan", "cancel"])
        self.assertEqual((stop["blocked"], stop["automatic_grant"], stop["accepted_slot_unlocked"]),
                         (False, False, False))
        self.assertIn("Stop and ask", stop["diagnostic"])
        self.assertNotIn("BLOCKED", stop["diagnostic"])
        self.assertEqual(stop["evidence"]["preflight"], early["preflight"])
        self.assertEqual(stop["evidence"]["boundary"], status["boundary"])
        with self.subTest(case="a clean preflight shows no stop"):
            clean = {**early, "preflight": self.put(checkpoint("preflight", []))}
            clean_status = self.recovery_status_of(clean, records)
            self.assertNotIn("post_writer_knowledge_debt", clean_status)
            self.assertNotIn("post_writer_knowledge_debt", clean_status["stop_recovery_assessment"])
        with self.subTest(case="before the accepted writer the same debt is a permitted deferral, not a stop"):
            early_records = [(boundary(self.B, "dW"), {"dispatch_id": "dW", "outcome": "failed"})]
            self.assertNotIn("post_writer_knowledge_debt", self.recovery_status_of(early, early_records))
        with self.subTest(case="a failed current result observation is assessed with its original code, never as clean"):
            from check_knowledge_targets import finding
            rolled = finding("completed_obligation_rolled_back", "reverted", "shop.refund", "docs/domain/shop/refund.md")
            clean = {**early, "preflight": self.put(checkpoint("preflight", []))}
            failed = self.recovery_status_of(clean, records, observation_failure=self.reconcile_failure([rolled, debt], [debt]))
            observed = failed["post_writer_knowledge_debt"]
            self.assertEqual(sorted(o["code"] for o in observed["obligations"]),
                             ["completed_obligation_rolled_back", "target_doc_pending"])
            self.assertEqual(observed["evidence"]["preflight_status"], "clean")
            self.assertEqual(observed["evidence"]["observation"]["error"]["code"], "core_boundary_invalid")
            self.assertEqual(failed["current_result_observation_issue"]["code"], "core_boundary_invalid")
            self.assertIs(failed["stop_recovery_assessment"]["transition_authorized"], False)
            self.assertEqual(failed["stop_recovery_assessment"]["post_writer_knowledge_debt"], observed)
        with self.subTest(case="an error-only result observation is unavailable, not clean, and keeps the issue"):
            clean = {**early, "preflight": self.put(checkpoint("preflight", []))}
            unavailable = self.recovery_status_of(clean, records, observation_failure=self.reconcile_failure([], []))
            self.assertEqual(unavailable["post_writer_knowledge_debt"]["evidence"]["observation"]["status"], "unavailable")
            self.assertIn("current_result_observation_issue", unavailable)
        with self.subTest(case="a non-observation failure stays an issue and creates no stop"):
            clean = {**early, "preflight": self.put(checkpoint("preflight", []))}
            plain = self.recovery_status_of(clean, records, observation_failure=CheckError("evidence_unusable", "x"))
            self.assertNotIn("post_writer_knowledge_debt", plain)
            self.assertEqual(plain["current_result_observation_issue"]["code"], "evidence_unusable")

    def recovery_status_of(self, early, records, *, plan=None, unreconciled=None, observation_failure=None,
                           observed=None, intent=None, expect_pending=True):
        """Real read-only `recovery_status` of an outstanding S unit boundary; only external stores are stubbed.

        With `observation_failure` or `observed` the result observation runs against a real retained intent
        (`effective_schedule`, `deferral_allowed` are the production ones). The stubbed engine enforces what
        `reconcile_intent` enforces: a result observation must request exactly the pending permission of the
        boundary's checked authority (`expect_pending`) with the ordinary outcome, else `unit_staging_invalid`.
        """
        import contextlib
        import knowledge_recovery as recovery
        k = {**self.s_state["execution"]["project_knowledge"], "outstanding_boundary": self.put(early)}
        self.reconcile_calls = []
        if plan is not None:
            k["plan_check"] = self.put({"fixture": "plan check"})
        if observation_failure is not None or observed is not None:
            k["intent"] = self.put(intent if intent is not None else
                                   {"enabled": True, "staging_schedule": self.debt_fixture()[0]})

        def engine(root, workflow, knowledge, retained, phase, *, boundary=None, pending=None, state=None,
                   ordinary_success=None):
            self.reconcile_calls.append((phase, pending, ordinary_success))
            if (phase, pending, ordinary_success) != ("result", expect_pending, True):
                raise CheckError("unit_staging_invalid", "Pending permission differs from checked ordinary outcome")
            if observation_failure is not None:
                raise observation_failure
            return {"pending": observed}
        state = {**self.s_state, "execution": {"project_knowledge": k}}
        # `knowledge_recovery` binds `pointer` at import; whichever test imports it first fixes the binding,
        # so patch the recovery module's own reference instead of relying on setUp's `knowledge_core` patch.
        stubs = dict(context=lambda root, st: (k, None, "w"),
                     stop_fence_status=lambda root, wf: {}, closed=lambda *a, **kw: records,
                     inspect_lifecycle=lambda *a, **kw: {"status": "completed"},
                     changed_paths_v2=lambda *a, **kw: set([self.P] if unreconciled is None else unreconciled),
                     strict_v6_git_boundary=lambda *a, **kw: None,
                     optional_regular_path=lambda *a, **kw: None, current_binding=lambda *a, **kw: None)
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.multiple(recovery, **stubs))
            for target, value in (("knowledge_owner_recovery.owner_status", {
                    "mode": "unenrolled", "external_recovery_available": False, "local_recovery_available": False,
                    "owner_epoch": None, "binding_owner": None}),
                    ("knowledge_finalization.prepared_status", None),
                    ("knowledge_recovery.indexed_return_status", None),
                    ("knowledge_delivery_revision.current_revision", None),
                    ("knowledge_retry_policy.verified_state_view", {"correction": {"stop_reasons": []}}),
                    ("knowledge_core.controls_for_state", {})):
                stack.enter_context(patch(target, return_value=value))
            if plan is not None:
                stack.enter_context(patch("knowledge_execution_units.current_projection", return_value=plan))
            if observation_failure is not None or observed is not None:
                stack.enter_context(patch.object(recovery, "reconcile", side_effect=engine))
            return recovery.recovery_status(self.root, state)

    def test_vp003_recovery_of_an_outstanding_post_repair_uses_the_repair_authority_and_keeps_its_facts(self):
        """VP-003 / CR-011: recovery observes the outstanding unit's result with the pending permission of its checked
        authority (repair: none; earlier: allowed; unstaged: none), so clean facts show no stop and a reopened target keeps
        its rollback and pending rows on BOTH recovery keys with the original observation issue."""
        from check_knowledge_targets import finding
        schedule, intent, boundary, checkpoint, debt = self.debt_fixture()
        retained = {"enabled": True, "staging_schedule": schedule}
        records = [(boundary(self.B, "dW"), {"dispatch_id": "dW", "outcome": "accepted"})]
        rolled = finding("completed_obligation_rolled_back", "reverted", "shop.refund", "docs/domain/shop/refund.md")

        def armed(unit, *, repair=False, preflight=None):
            b = boundary(unit, "dR")
            if repair:
                b = {**b, "unit_post_repair": {"contract": "knowledge-unit-post-repair/v1", "entry_sequence": 3},
                     "staging_slot": "repair:unit:" + unit}
            return {**b, "contract": core.MUTATION, "baseline": self.put({"entries": {}}), "allowed_paths": [self.P],
                    "preflight": self.put(preflight or checkpoint("preflight", []))}

        def assert_no_stop(status):
            self.assertNotIn("post_writer_knowledge_debt", status)
            self.assertNotIn("post_writer_knowledge_debt", status["stop_recovery_assessment"])
            self.assertNotIn("current_result_observation_issue", status)

        repair = armed(self.A, repair=True)
        with self.subTest(case="clean facts of an outstanding earlier-unit POST repair show no stop and no issue"):
            status = self.recovery_status_of(repair, records, observed=[], intent=retained, expect_pending=False)
            self.assertEqual(self.reconcile_calls, [("result", False, True)])
            assert_no_stop(status)
        with self.subTest(case="a reopened target keeps rollback and pending rows on both keys and the original issue"):
            failure = self.reconcile_failure([rolled, debt], [debt])
            status = self.recovery_status_of(repair, records, observation_failure=failure, intent=retained,
                                             expect_pending=False)
            self.assertEqual(self.reconcile_calls, [("result", False, True)])
            stop = status["post_writer_knowledge_debt"]
            self.assertEqual(status["stop_recovery_assessment"]["post_writer_knowledge_debt"], stop)
            self.assertEqual(stop["unit"], self.A)
            self.assertEqual(sorted(o["code"] for o in stop["obligations"]),
                             ["completed_obligation_rolled_back", "target_doc_pending"])
            self.assertEqual((stop["evidence"]["observation"]["status"], stop["evidence"]["preflight_status"]),
                             ("failed", "clean"))
            issue = status["current_result_observation_issue"]
            self.assertEqual((issue["code"], issue["detail"]), (failure.code, str(failure)))
            self.assertEqual(stop["evidence"]["observation"]["error"], {"code": failure.code, "detail": str(failure)})
            self.assertIs(status["stop_recovery_assessment"]["transition_authorized"], False)
        with self.subTest(case="an outstanding ordinary earlier unit still observes with deferral allowed"):
            status = self.recovery_status_of(armed(self.A), records, observed=[], intent=retained, expect_pending=True)
            self.assertEqual(self.reconcile_calls, [("result", True, True)])
            assert_no_stop(status)
        with self.subTest(case="clean unstaged S boundary: no stop, no artificial evidence issue"):
            bare = armed(self.A, preflight={**checkpoint("preflight", []), "staging_schedule": None})
            status = self.recovery_status_of(bare, records, observed=[], intent={"enabled": True, "staging_schedule": None},
                                             expect_pending=False)
            self.assertEqual(self.reconcile_calls, [("result", False, True)])
            assert_no_stop(status)

    # ---- DEC-003/AC-006 consumers: coverage, stale authority, exit freshness, recovery attribution ----
    def edited_chain(self):
        """A edits P and its private Q, then B takes P over and edits it: B is P's latest verified editor."""
        plan, _ = self.chain_plan([self.A, self.B], self.P, {self.A: [self.Q]})
        self.settle(self.A, "dA", {self.P: "a1", self.Q: "q1"}, [self.P, self.Q])
        self.settle(self.B, "dB", {self.P: "b1"}, [self.P])
        return plan

    def s_state_with(self, plan):
        paths = sorted({p for unit in plan["execution_unit_projection"]["units"] for p in unit["paths"]})
        return {**self.s_state, "approval": {"approved_scope": paths}}

    def tamper(self, pointer):
        """Change the referenced bytes under the unchanged pointer; returns an undo."""
        path = self.root / pointer["ref"]
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        return lambda: path.write_bytes(original)

    def test_vp005_unit_editors_coverage_and_after_bind_each_edit_to_its_bytes(self):
        """VP-005 / REQ-006: coverage is the ordered union of verified editors and each edit retains its own after bytes."""
        from knowledge_execution_units import unit_snapshot
        plan = self.edited_chain()
        view = self.editors(plan)
        self.assertEqual(view["coverage"], {self.P: [self.A, self.B], self.Q: [self.A]})
        live = unit_snapshot(self.root, [self.P, self.Q])
        first, latest = view["paths"][self.P]["edits"]
        self.assertEqual(latest["after"], live[self.P])
        self.assertNotEqual(first["after"], latest["after"])
        self.assertEqual(view["paths"][self.Q]["edits"][-1]["after"], live[self.Q])
        self.assertEqual(self.editors(plan, self.json.loads(self.json.dumps(self.records))), view)
        with self.subTest(case="a path nobody edited is absent from coverage"):
            self.records.clear()
            for path in (self.P, self.Q):
                (self.root / path).unlink()
            self.settle(self.A, "dA2", {self.P: "a1"}, [self.P, self.Q])
            only = self.editors(plan)
            self.assertEqual(only["coverage"], {self.P: [self.A]})
            self.assertEqual((only["paths"][self.Q]["edits"], only["paths"][self.Q]["latest_edit_unit"]), ([], None))

    def test_vp005_stale_owner_is_refused_at_prepare_claim_settlement_and_replay(self):
        """VP-005 / REQ-006,007: a unit earlier in the chain than the latest editor cannot repair or undo; the latest owner can."""
        from knowledge_execution_units import dispatch_fields, verify_boundary, require_editor_authority
        plan = self.edited_chain()
        state = self.s_state_with(plan)
        dispatch = {A: {"agent": "implementer", "execution_unit_id": A} for A in (self.A, self.B)}
        scope = {self.A: sorted([self.P, self.Q]), self.B: [self.P]}
        from knowledge_execution_units import scoped_identity
        pinned = {"allowed_paths": scope[self.A], "intent_digest": self.D, "unit_before": scoped_identity(self.root, scope[self.A]),
                  "baseline": self.put({"entries": {}})}
        with patch("knowledge_execution_units.satisfied_receipts", return_value={}):
            for name, call in (
                    ("prepare", lambda: dispatch_fields(self.root, state, plan, dispatch[self.A], scope[self.A], self.records, self.D)),
                    ("claim", lambda: verify_boundary(self.root, state, plan, dispatch[self.A], pinned, self.records)),
                    ("settlement", lambda: verify_boundary(self.root, state, plan, dispatch[self.A], pinned,
                                                            self.records, settling=True)),
                    ("replay", lambda: verify_boundary(self.root, state, plan, dispatch[self.A], pinned,
                                                        self.records, historical=True))):
                with self.subTest(boundary=name), self.assertRaises(CheckError) as caught:
                    call()
                self.assertEqual(caught.exception.code, "unit_edit_stale_owner")
                self.assertIn(self.P, str(caught.exception))
                self.assertIn("latest verified editor is " + self.B, str(caught.exception))
            fields = dispatch_fields(self.root, state, plan, dispatch[self.B], scope[self.B], self.records, self.D)
            self.assertEqual(fields["execution_unit_id"], self.B)
        with self.subTest(case="before B edits, A keeps authority over P"):
            self.records.pop()
            require_editor_authority(self.root, state, plan, self.records, self.A, self.D)
        with self.subTest(case="a history that never recorded edits grants and refuses nothing"):
            require_editor_authority(self.root, state, plan, [], self.A, self.D)

    def prepared(self, plan, uid, scope):
        """What production `prepare` pins for `uid` from the live files only (no supplied baseline), plus its boundary."""
        from knowledge_execution_units import dispatch_fields, unit_snapshot
        fields = dispatch_fields(self.root, self.s_state_with(plan), plan, {"agent": "implementer", "execution_unit_id": uid},
                                 scope, self.records, self.D)
        baseline = self.put({"entries": self.capture()})
        return fields, {"allowed_paths": scope, "intent_digest": self.D, "baseline": baseline, **fields}

    def test_vp004_latest_editor_bytes_refuse_before_proposal_arm_and_claim_with_the_exact_pin(self):
        """VP-004 / CR-004,007: prepare pins the live identity (never a sparse omission); a drifted, restored or deleted latest file
        is unit_edit_stale_bytes at prepare, arm recomputation and claim, and nothing the user wrote is overwritten."""
        from knowledge_execution_units import dispatch_fields, verify_boundary, unit_snapshot
        plan, _ = self.chain_plan([self.A, self.B], self.P, {self.A: [self.Q], self.B: [self.R, self.SPATH]})
        self.restore(self.SPATH, "clean tracked head")
        self.settle(self.A, "dA", {self.P: "a1", self.Q: "q1"}, [self.P, self.Q])
        self.settle(self.B, "dB", {self.P: "b1"}, [self.P, self.R, self.SPATH])
        state, scope = self.s_state_with(plan), [self.P, self.R, self.SPATH]
        dispatch = {"agent": "implementer", "execution_unit_id": self.B}
        with patch("knowledge_execution_units.satisfied_receipts", return_value={}):
            fields, boundary = self.prepared(plan, self.B, scope)
            before = fields["unit_before"]
            with self.subTest(case="matching control: file hash and mode for P, verified absence, an omitted clean tracked file"):
                self.assertEqual(before[self.R], {"kind": "absent"})
                self.assertEqual(before[self.P], {"kind": "file", **unit_snapshot(self.root, [self.P])[self.P]})
                self.assertEqual(before[self.SPATH], {"kind": "file", **unit_snapshot(self.root, [self.SPATH])[self.SPATH]})
                recorded = self.get(boundary["baseline"])["entries"]
                self.assertNotIn(self.SPATH, recorded)      # the sparse capture omits it, yet the pin is a file, not absence
                self.assertNotIn(self.R, recorded)          # a new absent path is omitted too, and pins as absent
                verify_boundary(self.root, state, plan, dispatch, boundary, self.records)
                verify_boundary(self.root, state, plan, dispatch, boundary, self.records, settling=True)
            for name, change in (("unattributed edit with different bytes", lambda: self.write(self.P, "unattributed user edit")),
                                 ("restoration to a clean tracked identity", lambda: self.restore(self.P, "clean tracked head of P")),
                                 ("explicit deletion of the tracked latest file", lambda: (self.restore(self.P, "head"),
                                                                                           (self.root / self.P).unlink()))):
                original = (self.root / self.P).read_bytes()
                change()
                touched = (self.root / self.P).read_bytes() if (self.root / self.P).exists() else None
                for surface, call in (
                        ("prepare", lambda: dispatch_fields(self.root, state, plan, dispatch, scope, self.records, self.D)),
                        ("claim", lambda: verify_boundary(self.root, state, plan, dispatch, boundary, self.records))):
                    with self.subTest(change=name, boundary=surface), self.assertRaises(CheckError) as caught:
                        call()
                    self.assertEqual(caught.exception.code, "unit_edit_stale_bytes")
                    self.assertIn(self.P, str(caught.exception))
                self.assertEqual((self.root / self.P).read_bytes() if (self.root / self.P).exists() else None, touched)
                (self.root / self.P).write_bytes(original)
            with self.subTest(case="the matching control still passes after the refusals"):
                dispatch_fields(self.root, state, plan, dispatch, scope, self.records, self.D)

    def test_vp004_restored_private_path_is_refused_by_the_pin_a_sparse_baseline_would_hide(self):
        """VP-004 / CR-004: a failed reconciled attempt edits tracked private Q; restoring Q to clean HEAD omits it from
        the sparse capture, but the live pin still refuses the retry. Settlement and replay compare the retained pin."""
        from knowledge_execution_units import dispatch_fields, verify_boundary, unit_snapshot, scoped_identity
        plan, _ = self.chain_plan([self.A, self.B], self.P, {self.A: [self.Q]})
        state, scope = self.s_state_with(plan), [self.P, self.Q]
        dispatch = {"agent": "implementer", "execution_unit_id": self.A}
        self.restore(self.Q, "clean tracked Q")
        self.settle(self.A, "dA1", {self.Q: "failed private edit"}, scope, outcome="failed")
        failed_pin = scoped_identity(self.root, scope)
        self.restore(self.Q, "clean tracked Q")
        self.assertNotIn(self.Q, self.capture())                           # what the real capture records: nothing for Q
        before_records, user_bytes = list(self.records), (self.root / self.Q).read_bytes()
        with self.subTest(case="prepare: unit_edit_stale_bytes before any proposal"):
            with self.assertRaises(CheckError) as caught:
                dispatch_fields(self.root, state, plan, dispatch, scope, self.records, self.D)
            self.assertEqual(caught.exception.code, "unit_edit_stale_bytes")
            self.assertIn(self.Q, str(caught.exception))
        with self.subTest(case="claim of a boundary armed before the restoration is refused with the same code"):
            armed = {"allowed_paths": scope, "intent_digest": self.D, "baseline": self.put({"entries": {}}),
                     "execution_unit_id": self.A, "slot_version": 2, "unit_before": failed_pin}
            with self.assertRaises(CheckError) as caught:
                verify_boundary(self.root, state, plan, dispatch, armed, self.records)
            self.assertEqual(caught.exception.code, "unit_edit_stale_bytes")
        with self.subTest(case="settlement and replay: a pin that contradicts the latest verified edit"):
            tampered = {"allowed_paths": scope, "intent_digest": self.D, "baseline": self.put({"entries": {}}),
                        "unit_before": {**failed_pin, self.Q: {"kind": "file", "sha256": "1" * 64, "mode": 420}}}
            for name, kwargs in (("settlement", {"settling": True}), ("replay", {"historical": True})):
                with self.subTest(boundary=name), self.assertRaises(CheckError) as caught:
                    verify_boundary(self.root, state, plan, dispatch, tampered, self.records, **kwargs)
                self.assertEqual(caught.exception.code, "unit_edit_stale_bytes")
        with self.subTest(case="a pin that contradicts an explicit baseline entry is a projection error"):
            contradicting = {"allowed_paths": scope, "intent_digest": self.D, "unit_before": failed_pin,
                             "baseline": self.put({"entries": {self.Q: {"sha256": "2" * 64, "mode": 420}}})}
            with self.assertRaises(CheckError) as caught:
                verify_boundary(self.root, state, plan, dispatch, contradicting, self.records, settling=True)
            self.assertEqual(caught.exception.code, "execution_unit_projection_invalid")
            self.assertIn("contradicts the pinned dispatch baseline", str(caught.exception))
        with self.subTest(case="nothing changed on refusal"):
            self.assertEqual((self.records, (self.root / self.Q).read_bytes()), (before_records, user_bytes))
        with self.subTest(case="a retry on top of the unchanged failed edit passes"):
            (self.root / self.Q).write_text("failed private edit", encoding="utf-8")
            self.assertEqual(dispatch_fields(self.root, state, plan, dispatch, scope, self.records, self.D)["unit_before"],
                             scoped_identity(self.root, scope))

    def test_vp005_aggregate_exit_refuses_live_bytes_that_differ_from_the_latest_verified_edit(self):
        """VP-005 / REQ-005,006: exit freshness spans every verified-edited path; replay reads retained evidence only."""
        from knowledge_execution_units import aggregate
        plan = self.edited_chain()
        with patch("knowledge_execution_units.satisfied_receipts", return_value={self.A: "ra", self.B: "rb"}):
            self.assertEqual(aggregate(self.root, self.s_state, plan, self.records, self.D)["unit_editors"]["coverage"],
                             {self.P: [self.A, self.B], self.Q: [self.A]})
            for victim in (self.P, self.Q):
                original = (self.root / victim).read_bytes()
                (self.root / victim).write_text("unattributed", encoding="utf-8")
                with self.subTest(drifted=victim):
                    with self.assertRaises(CheckError) as caught:
                        aggregate(self.root, self.s_state, plan, self.records, self.D)
                    self.assertEqual(caught.exception.code, "unit_edit_stale_bytes")
                    self.assertIn(victim, str(caught.exception))
                    self.assertIn("unit_editors", aggregate(self.root, self.s_state, plan, self.records, self.D,
                                                            historical=True))
                (self.root / victim).write_bytes(original)
            self.assertIn("unit_editors", aggregate(self.root, self.s_state, plan, self.records, self.D))

    def test_vp005_recovery_status_attributes_the_outstanding_delta_per_path(self):
        """VP-005 / AC-006: the read-only recovery view names original, latest and every editor, and flags a stale owner."""
        schedule, intent, boundary, checkpoint, debt = self.debt_fixture()
        plan = self.edited_chain()
        early = {**boundary(self.A, "dA-retry"), "contract": core.MUTATION, "baseline": self.put({"entries": {}}),
                 "allowed_paths": [self.P, self.Q], "preflight": self.put(checkpoint("preflight", []))}
        status = self.recovery_status_of(early, list(self.records), plan=plan, unreconciled=[self.P, self.Q, "docs/other.md"])
        attribution = status["unit_editor_attribution"]
        self.assertEqual(attribution[self.P], {"original_unit": self.A, "latest_edit_unit": self.B,
                                               "edit_units": [self.A, self.B], "outstanding_unit": self.A,
                                               "stale_owner": True})
        self.assertEqual(attribution[self.Q], {"original_unit": self.A, "latest_edit_unit": self.A,
                                               "edit_units": [self.A], "outstanding_unit": self.A, "stale_owner": False})
        self.assertIsNone(attribution["docs/other.md"])
        self.assertEqual(status["stop_recovery_assessment"]["unit_editor_attribution"], attribution)
        self.assertIs(status["stop_recovery_assessment"]["transition_authorized"], False)
        with self.subTest(case="an altered retained history is reported as an issue, never as attribution"):
            broken = self.recovery_status_of(early, list(self.records[1:]), plan=plan, unreconciled=[self.P])
            self.assertNotIn("unit_editor_attribution", broken)
            self.assertIn("unit_editor_attribution_issue", broken["stop_recovery_assessment"])
        with self.subTest(case="no attribution without a retained edit history"):
            self.assertNotIn("unit_editor_attribution", self.recovery_status_of(early, [], plan=plan))

    # ---- VP-007: qualified tester retry on S ----------------------------------------------------
    def test_vp007_s_tester_retry_requires_qualified_failed_return_after_accepted_writer(self):
        """VP-007: only a genuine failed tester after the accepted S writer retries; any attempt ordinal within capacity."""
        from workflow_definition import S_CONTRACT_PROFILE
        from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
        schedule = {"contract": UNIT_SCHEDULE_CONTRACT, "writer_unit_id": self.B, "allowed_before_writer_units": [self.A],
                    "allowed_before_writer_checkpoints": ["PRE_IMPLEMENT_TESTING"], "must_reconcile_by": UNIT_DEADLINE}
        k = {"contract_profile": S_CONTRACT_PROFILE}
        writer = ({"dispatch_id": "dW", "execution_unit_id": self.B, "state": "IMPLEMENTATION", "role": "implementer",
                   "slot_version": 2, "intent_digest": self.D, "slot_id": "w"},
                  {"dispatch_id": "dW", "outcome": "accepted"})
        def tester(index, outcome="failed", disposition="accepted", complete=True):
            b = {"dispatch_id": "t%d" % index, "state": "TESTING", "role": "tester", "intent_digest": self.D,
                 "slot_id": "t", "attempt": index, "entry_sequence": 2}
            e = {"dispatch_id": b["dispatch_id"], "outcome": outcome, "return_disposition": disposition}
            if complete:
                e.update({"return": {"ref": "r"}, "acceptance": {"ref": "a"}, "receipt": {"ref": "c"}, "claim": {"ref": "l"}})
            return b, e
        def attempt(records, prior, n):
            boundary = {"dispatch_id": "t%d" % n, "state": "TESTING", "role": "tester", "intent_digest": self.D,
                        "slot_id": "t", "attempt": n, "entry_sequence": 2}
            with patch("knowledge_core.flex_retry_authority") as authority:
                core.check_dispatch_schedule(k, schedule, boundary, records, prior, root=self.root, workflow="w")
            return authority
        first = tester(1)
        with self.subTest(case="qualified retry derives the accepted writer from the unit schedule"):
            authority = attempt([writer, first], [first], 2)
            authority.assert_called_once()
            self.assertEqual(authority.call_args.args[6], "dW")
        with self.subTest(case="ordinal above two stays eligible while the predecessor chain is qualified"):
            second = tester(2)
            self.assertTrue(attempt([writer, first, second], [first, second], 3).called)
        # The accepted writer is derived from the unit schedule, so a disqualified predecessor or a writer
        # accepted only after the failure is retry_not_eligible, while no writer at all is the writer frontier.
        for name, records, prior, code in (
                ("rejected predecessor", [writer, tester(1, disposition="rejected")], [tester(1, disposition="rejected")],
                 "retry_not_eligible"),
                ("abandoned predecessor", [writer, tester(1, outcome="abandoned", complete=False)],
                 [tester(1, outcome="abandoned", complete=False)], "retry_not_eligible"),
                ("recovery-only predecessor", [writer, tester(1, complete=False)], [tester(1, complete=False)],
                 "retry_not_eligible"),
                ("writer accepted only after the failed tester", [first, writer], [first], "retry_not_eligible"),
                ("no accepted writer", [first], [first], "staging_deadline_reached")):
            with self.subTest(refusal=name):
                with patch("knowledge_core.flex_retry_authority") as authority, self.assertRaises(CheckError) as caught:
                    core.check_dispatch_schedule(k, schedule, {"dispatch_id": "t2", "state": "TESTING", "role": "tester",
                                                               "intent_digest": self.D, "slot_id": "t", "attempt": 2,
                                                               "entry_sequence": 2},
                                                 records, prior, root=self.root, workflow="w")
                self.assertEqual(caught.exception.code, code)
                authority.assert_not_called()



if __name__ == "__main__":
    unittest.main()
