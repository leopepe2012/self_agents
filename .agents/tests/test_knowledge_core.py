"""B03 staged core guard fixtures; no installed runtime claims."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_core as core
from check_knowledge_targets import CheckError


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


if __name__ == "__main__":
    unittest.main()
