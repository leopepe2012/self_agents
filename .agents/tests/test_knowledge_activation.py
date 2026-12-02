"""B04 candidate integration: CAS and plan gate negative fixtures."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_activation as activation
from check_knowledge_targets import CheckError, digest_bytes
from knowledge_bootstrap import canonical_bytes


from knowledge_retry_policy import (pin, verify_policy, reservation, replay, empty_counts, settlement,
                                    replay_verified_lineage, prepare_reservation)


class RetryPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = pin("w", "wf_quick_update", {"ref": "policy.json", "sha256": "a"*64})

    def boundary(self, records, did, *, slot="s", role="tester", revisions=None):
        view = replay(self.policy, records, revision_count=revisions)
        counts = view["slots"].get(slot, empty_counts())
        previous = next((r for b, r in reversed(records) if b["slot_id"] == slot), None)
        b = {"workflow_id": "w", "slot_id": slot, "dispatch_id": did, "role": role,
             "state": "TESTING", "intent_digest": "b"*64, "attempt": counts["dispatches"]+1}
        b["retry_reservation"] = reservation(self.policy, counts, view["workflow_recovery"], b, previous)
        return b

    def resolution(self, b, outcome="failed", disposition="accepted", **extra):
        return {"dispatch_id": b["dispatch_id"], "outcome": outcome,
                "return_disposition": disposition, **extra}

    def test_prepare_free_arm_reserved_and_replay_idempotent(self):
        b = self.boundary([], "a")
        self.assertEqual(replay(self.policy, [])["slots"], {})
        pending = replay(self.policy, [], pending=b)
        self.assertEqual(pending["slots"]["s"], {**empty_counts(), "dispatches": 1, "reserved": 1})
        self.assertEqual(replay(self.policy, [], pending=b), pending)
        history = [(b, self.resolution(b))]
        self.assertEqual(replay(self.policy, history)["slots"]["s"]["executions"], 1)

    def test_verified_veto_then_success(self):
        a = self.boundary([], "a")
        veto = self.resolution(a, "not_started", "not_delivered", claim={"ref": "claim"},
                               native_lifecycle={"status": "vetoed", "veto": {"ref": "veto"}})
        self.assertEqual(settlement(veto), "verified_no_start")
        history = [(a, veto)]
        b = self.boundary(history, "b")
        self.assertEqual(b["retry_reservation"]["category"], "no_start")
        history.append((b, self.resolution(b, "accepted")))
        view = replay(self.policy, history)
        self.assertEqual(view["slots"]["s"], {**empty_counts(), "dispatches": 2, "executions": 1, "no_start": 1})
        self.assertEqual(view["workflow_recovery"], 1)
        with self.assertRaisesRegex(CheckError, "Accepted predecessor"):
            self.boundary(history, "c")

    def test_unverified_no_start_and_unknown_terminal_charge_execution(self):
        a = self.boundary([], "a")
        history = [(a, self.resolution(a, "not_started", "not_delivered"))]
        b = self.boundary(history, "b")
        self.assertEqual(b["retry_reservation"]["category"], "task_retry")
        history.append((b, self.resolution(b, native_lifecycle={"status": "failed"})))
        with self.assertRaisesRegex(CheckError, "max_execution_attempts"):
            self.boundary(history, "c")

    def test_verified_infrastructure_has_independent_bounded_category(self):
        # Pure replay uses already verified core records, not raw caller evidence.
        a=self.boundary([],"a")
        def infra(b):
            return self.resolution(b,"interrupted","not_delivered",infrastructure_evidence={"ref":"verified"})
        history=[(a,infra(a))]
        for did in ("b","c"):
            b=self.boundary(history,did)
            self.assertEqual(b["retry_reservation"]["category"],"infrastructure")
            history.append((b,infra(b)))
        view=replay(self.policy,history)
        self.assertEqual(view["slots"]["s"]["executions"],0)
        self.assertEqual(view["slots"]["s"]["infrastructure"],2)
        self.assertEqual(view["workflow_recovery"],2)
        with self.assertRaisesRegex(CheckError,"max_infrastructure_retries"):
            self.boundary(history,"d")

    def test_repeated_veto_does_not_refund_no_start_charge(self):
        a = self.boundary([], "a")
        def veto(b):
            return self.resolution(b, "not_started", "not_delivered", claim={"ref": "claim"},
                                   native_lifecycle={"status": "vetoed", "veto": {"ref": "veto"}})
        history = [(a, veto(a))]
        b = self.boundary(history, "b")
        history.append((b, veto(b)))
        self.assertEqual(replay(self.policy, history)["slots"]["s"]["executions"], 0)
        with self.assertRaisesRegex(CheckError, "max_no_start_recoveries"):
            self.boundary(history, "c")

    def test_correction_reexecution_and_sealed_successor_separate_charges(self):
        a = self.boundary([], "a")
        history = [(a, self.resolution(a, disposition="rejected"))]
        b = self.boundary(history, "b", revisions=lambda b, r: 1)
        self.assertEqual(b["retry_reservation"]["category"], "correction")
        history.append((b, self.resolution(b, "accepted")))
        view = replay(self.policy, history, revision_count=lambda b, r: int(b["dispatch_id"] == "a"))
        self.assertEqual(view["slots"]["s"]["corrections"], 2)
        self.assertEqual(view["slots"]["s"]["executions"], 2)
        with self.assertRaisesRegex(CheckError, "Delivery correction budget exceeded"):
            replay(self.policy, history, revision_count=lambda b, r: 1)

    def test_tightening_overrides_and_policy_integrity(self):
        p = pin("w", "wf_quick_update", self.policy["knowledge_policy"],
                workflow_overrides={"max_dispatches_per_slot": 2, "max_recovery_dispatches_per_workflow": 0},
                role_overrides={"tester": {"max_execution_attempts": 1}})
        self.assertEqual(verify_policy(p, "w", "wf_quick_update", self.policy["knowledge_policy"]), p)
        self.policy = p
        a = self.boundary([], "a")
        history = [(a, self.resolution(a))]
        with self.assertRaisesRegex(CheckError, "max_execution_attempts"):
            self.boundary(history, "b")
        p["effective"]["max_dispatches_per_slot"] = 5
        with self.assertRaises(CheckError):
            verify_policy(p, "w", "wf_quick_update", p["knowledge_policy"])
        with self.assertRaises(CheckError):
            pin("w", "wf_quick_update", p["knowledge_policy"], workflow_overrides={"max_execution_attempts": True})
        with self.assertRaises(CheckError):
            pin("w", "wf_quick_update", p["knowledge_policy"], role_overrides={"tester": {"max_recovery_dispatches_per_workflow": 1}})

    def test_forged_reservation_and_repeated_identity_fail(self):
        a = self.boundary([], "a")
        history = [(a, self.resolution(a))]
        b = self.boundary(history, "a", slot="other")
        with self.assertRaisesRegex(CheckError, "Repeated or foreign"):
            replay(self.policy, history, pending=b)
        b = self.boundary(history, "b")
        b["retry_reservation"]["category"] = "infrastructure"
        with self.assertRaisesRegex(CheckError, "Persisted retry reservation"):
            replay(self.policy, history, pending=b)


    def test_closed_lineage_cannot_contain_pending_or_unknown_settlement(self):
        a = self.boundary([], "a")
        with self.assertRaisesRegex(CheckError, "Unsettled allocation"):
            replay(self.policy, [(a, None)])
        for outcome, disposition in (("unknown", "accepted"), ("accepted", "rejected"),
                                     ("not_started", "accepted")):
            with self.assertRaisesRegex(CheckError, "outcome/disposition"):
                replay(self.policy, [(a, self.resolution(a, outcome, disposition))])
        a["attempt"] = True
        with self.assertRaisesRegex(CheckError, "ordinal"):
            replay(self.policy, [], pending=a)

    def test_rc05_uses_verified_successors_and_pending_reservation(self):
        a = self.boundary([], "a")
        first = [(a, self.resolution(a, disposition="rejected", delivery_revision={"ref": "r2"}))]
        # One prior sealed correction + one redispatch after rejection consumes
        # C2 at allocation, before the new execution has a delivery revision.
        with self.assertRaisesRegex(CheckError, "verified correction lineage"):
            replay(self.policy, first)
        draft = {**a, "dispatch_id": "b", "attempt": 2}
        with patch("knowledge_delivery_revision.chain", return_value=[("r1", {}, b""), ("r2", {}, b"")]) as chain:
            proposed = prepare_reservation(None, "w", self.policy, first, draft)
            self.assertEqual(proposed["category"], "correction")
            b = {**draft, "retry_reservation": proposed}
            pending = replay_verified_lineage(None, "w", self.policy, first, pending=b)
            self.assertEqual(pending["slots"]["s"]["corrections"], 2)
            self.assertEqual(pending["slots"]["s"]["reserved"], 1)
            self.assertEqual(pending["workflow_recovery"], 1)
            with self.assertRaisesRegex(CheckError, "correction budget exceeded"):
                replay_verified_lineage(None, "w", self.policy, first, pending=b,
                                        pending_revision={"ref": "b2"})
            final = first + [(b, self.resolution(b, "accepted"))]
            settled = replay_verified_lineage(None, "w", self.policy, final, historical=True)
            self.assertEqual(settled["slots"]["s"]["corrections"], 2)
            self.assertEqual(settled["slots"]["s"]["reserved"], 0)
            self.assertEqual(settled["slots"]["s"]["executions"], 2)
            self.assertTrue(chain.call_args.kwargs["historical"])

    def test_verified_lineage_requires_exact_pending_and_propagates_chain_error(self):
        a = self.boundary([], "a")
        with self.assertRaisesRegex(CheckError, "without an allocated boundary"):
            replay_verified_lineage(None, "w", self.policy, [], pending_revision={"ref": "r"})
        with self.assertRaisesRegex(CheckError, "Terminal retry history"):
            replay_verified_lineage(None, "w", self.policy, [], pending=a, historical=True)
        with patch("knowledge_delivery_revision.chain", side_effect=CheckError("bad_chain", "missing snapshot")):
            with self.assertRaisesRegex(CheckError, "missing snapshot"):
                replay_verified_lineage(None, "w", self.policy, [], pending=a, pending_revision={"ref": "r"})
        records = [(a, self.resolution(a))]
        for changed in ({"dispatch_id": "a"}, {"workflow_id": "foreign"}, {"role": "implementer"},
                        {"state": "CODE_REVIEW"}, {"intent_digest": "c"*64}):
            draft = {**a, "dispatch_id": "b", "attempt": 2, **changed}
            with self.assertRaises(CheckError):
                prepare_reservation(None, "w", self.policy, records, draft)

    def test_b3_profile_is_reader_first_and_legacy_mixing_rejected(self):
        from workflow_definition import B3_CONTRACT_PROFILE, b2_profile, b3_profile, core_contract_profile, require_profile_writer
        k={"contract_profile":B3_CONTRACT_PROFILE,"retry_policy":self.policy}
        self.assertTrue(b2_profile(k))
        self.assertTrue(b3_profile(k))
        with self.assertRaisesRegex(ValueError,"staged"):
            require_profile_writer(k)
        for bad in ({"retry_policy":self.policy},{"contract_profile":B3_CONTRACT_PROFILE},
                    {"contract_profile":"knowledge-core/b2-v1","retry_policy":self.policy}):
            with self.assertRaises(ValueError):
                core_contract_profile(bad)

    def test_confirmed_extension_preserves_consumed_capacity(self):
        from knowledge_retry_extension import CONTRACT, effective_policy
        self.policy = pin("w", "wf_quick_update", self.policy["knowledge_policy"],
                          workflow_overrides={"max_execution_attempts":1})
        a = self.boundary([], "a")
        history = [(a, self.resolution(a))]
        from check_knowledge_targets import canonical_digest
        ext={"contract":CONTRACT,"workflow_id":"w","policy_digest":canonical_digest(self.policy),
             "after":1,"history_digest":canonical_digest(history),"slot_id":"s","role":"tester",
             "intent_digest":a["intent_digest"],"dispatch_id":"a","previous_extension":None,
             "changes":{"max_execution_attempts":{"old":1,"new":2}},
             "reason":"recorded operator confirmation","confirmation":{"ref":"confirmation","sha256":"a"*64}}
        with self.assertRaisesRegex(CheckError,"max_execution_attempts"):
            self.boundary(history,"b")
        view=replay(self.policy,history,extensions=[ext])
        self.assertEqual(view["slots"]["s"]["executions"],1)
        b={**a,"dispatch_id":"b","attempt":2}
        b["retry_reservation"]=reservation(effective_policy(self.policy,b,[ext]),view["slots"]["s"],0,b,history[-1][1])
        self.assertEqual(replay(self.policy,history,pending=b,extensions=[ext])["slots"]["s"]["reserved"],1)
        with self.assertRaises(CheckError):
            replay(self.policy,history,pending=b)
        for bad in ({**ext,"after":0},{**ext,"slot_id":"foreign"},
                    {**ext,"changes":{"max_execution_attempts":{"old":1,"new":3}}}):
            with self.assertRaises(CheckError):
                replay(self.policy,history,extensions=[bad])
        with self.assertRaises(CheckError):
            replay(self.policy,history,extensions=[ext,ext])

    def test_extension_confirmation_must_match_exact_receipt(self):
        from knowledge_retry_extension import read_extensions, CONFIRMATION
        receipt={"after":1,"confirmation":{"ref":"confirmation","sha256":"a"*64},"reason":"test"}
        confirmation={"contract":CONFIRMATION,"confirmed":True,
                      "extension":{"after":1,"reason":"test"}}
        k={"retry_extensions":[{"ref":"receipt","sha256":"b"*64}]}
        with patch("knowledge_core.pointer",side_effect=[receipt,confirmation]):
            self.assertEqual(read_extensions(None,"w",k),[receipt])
        with patch("knowledge_core.pointer",side_effect=[receipt,{**confirmation,"confirmed":False}]):
            with self.assertRaisesRegex(CheckError,"confirmation"):
                read_extensions(None,"w",k)

    def test_extension_requires_derived_slot_and_blocked_resume(self):
        from knowledge_retry_extension import require_current_slot
        from knowledge_core import logical_slot
        h=[{"sequence":1,"from_state":"PLAN_REVIEW","to_state":"TESTING"}]
        state={"workflow_id":"w","current_state":"TESTING","active_agent":"tester","history":h}
        b={"state":"TESTING","role":"tester","intent_digest":"i","slot_id":logical_slot(state,"i")}
        require_current_slot(state,b,"i")
        blocked={**state,"current_state":"BLOCKED","history":h+[{"sequence":2,"from_state":"TESTING","to_state":"BLOCKED"}],
                 "execution":{"blocker":{"resume_target":"TESTING"}}}
        require_current_slot(blocked,b,"i")
        with self.assertRaisesRegex(CheckError,"resume target"):
            require_current_slot({**blocked,"execution":{"blocker":{"resume_target":"IMPLEMENTATION"}}},b,"i")
        reentered={**state,"history":h+[{"sequence":2,"from_state":"TESTING","to_state":"REMEDIATION"},
                  {"sequence":3,"from_state":"REMEDIATION","to_state":"TESTING"}]}
        with self.assertRaisesRegex(CheckError,"logical retry slot"):
            require_current_slot(reentered,b,"i")
        with self.assertRaisesRegex(CheckError,"intent"):
            require_current_slot(state,b,"new")

    def test_workflow_recovery_cap_across_slots(self):
        self.policy = pin("w", "wf_quick_update", self.policy["knowledge_policy"],
                          workflow_overrides={"max_recovery_dispatches_per_workflow": 1})
        a = self.boundary([], "a", slot="s1")
        records = [(a, self.resolution(a))]
        b = self.boundary(records, "b", slot="s1")
        records.append((b, self.resolution(b)))
        c = self.boundary(records, "c", slot="s2")
        records.append((c, self.resolution(c)))
        self.assertEqual(replay(self.policy, records)["workflow_recovery"], 1)
        with self.assertRaisesRegex(CheckError, "max_recovery_dispatches_per_workflow"):
            self.boundary(records, "d", slot="s2")


class ActivationTests(unittest.TestCase):
    def test_harness_profile_reader_preserves_raw_identity(self):
        from workflow_definition import core_contract_profile
        try:
            profile = core_contract_profile({"contract_profile": "knowledge-core/harness-v1"})
        except ValueError as error:
            self.fail(f"harness profile reader rejected enrolled state: {error}")
        self.assertEqual(profile, "knowledge-core/harness-v1")

    def test_unknown_profile_is_rejected_by_the_python_reader(self):
        from workflow_definition import core_contract_profile
        with self.assertRaises(ValueError):
            core_contract_profile({"contract_profile": "knowledge-core/unknown-v1"})

    def test_vp017_failure_file_refs_are_exact(self):
        from knowledge_stage_evidence import verify_final_report
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source.md").write_text("fixture source", encoding="utf-8")
            (root / "evidence.log").write_text("fixture failure", encoding="utf-8")
            state = {"artifacts":{"verification_plan":"verification.md", "test_execution_plan":"plan.json"},
                     "testing":{"source_state":"IMPLEMENTATION"}}
            plan = {"source_change_ref":"source.md", "selected_cases":{"required":["VP1"]}}
            report = {"status":"failed", "verification_plan_ref":"verification.md", "test_execution_plan_ref":"plan.json",
                      "source_change_ref":"source.md", "testing_source_state":"IMPLEMENTATION",
                      "case_results":[{"case_id":"VP1", "result":"failed", "evidence_mode":"executed", "evidence_refs":["evidence.log"]}],
                      "failures":[{"case_id":"VP1", "classification":"production_code", "probable_cause":"assertion failed"}],
                      "conclusion":{"result":"failed", "blocking_failures":["VP1"]}}
            for ref in ("evidence.log:12", "evidence.log\r", "missing.log"):
                with self.subTest(ref=ref):
                    report["failures"][0]["file_refs"] = [ref]
                    with self.assertRaisesRegex(CheckError, r"test_report\.failures\[0\]\.file_refs\[0\]"):
                        verify_final_report(root, state, plan, report, require_success=False)
            report["failures"][0]["file_refs"] = ["evidence.log"]
            self.assertEqual(verify_final_report(root, state, plan, report, require_success=False), {"production_code"})

    def test_b2_final_delivery_outcomes_and_partial_observations(self):
        from knowledge_stage_evidence import verify_final_report
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"source.md").write_text("fixture source",encoding="utf-8")
            (root/"evidence.log").write_text("fixture failure",encoding="utf-8")
            state={"artifacts":{"verification_plan":"verification.md","test_execution_plan":"plan.json"},
                   "testing":{"source_state":"IMPLEMENTATION"}}
            plan={"source_change_ref":"source.md","selected_cases":{"required":["VP1","VP2"]}}
            report={"status":"failed","verification_plan_ref":"verification.md",
                    "test_execution_plan_ref":"plan.json","source_change_ref":"source.md",
                    "testing_source_state":"IMPLEMENTATION",
                    "case_results":[{"case_id":"VP1","result":"failed","evidence_mode":"executed",
                                     "evidence_refs":["evidence.log"]}],
                    "failures":[{"case_id":"VP1","classification":"production_code","probable_cause":"assertion failed"}],
                    "conclusion":{"result":"failed","blocking_failures":["VP1"]}}
            self.assertEqual(verify_final_report(root,state,plan,report,require_success=False),{"production_code"})
            with self.assertRaises(CheckError):
                verify_final_report(root,state,plan,report)
            blocked={**report,"status":"blocked","case_results":[],
                     "failures":[{"classification":"environment_or_tooling","probable_cause":"runner unavailable"}],
                     "conclusion":{"result":"blocked","blocking_failures":["runner unavailable"]}}
            self.assertEqual(verify_final_report(root,state,plan,blocked,require_success=False),{"environment_or_tooling"})
            second={**report["case_results"][0],"case_id":"VP2"}
            with self.assertRaisesRegex(CheckError,"Failed cases lack classified diagnostics: VP2"):
                verify_final_report(root,state,plan,{**report,"case_results":[*report["case_results"],second]},require_success=False)
            with self.assertRaisesRegex(CheckError,"Failed cases lack classified diagnostics: VP1"):
                verify_final_report(root,state,plan,{**report,"failures":blocked["failures"]},require_success=False)
            both={**report,"case_results":[*report["case_results"],second],
                  "failures":[*report["failures"],{"case_id":"VP2","classification":"unknown","probable_cause":"unclassified assertion"}]}
            self.assertEqual(verify_final_report(root,state,plan,both,require_success=False),{"production_code","unknown"})
            for invalid in (
                {**blocked,"failures":[]},
                {**report,"failures":[{"case_id":"VP3","classification":"production_code","probable_cause":"unknown case"}]},
                {**report,"case_results":[{**report["case_results"][0],"result":"passed"}]},
                {**report,"case_results":[{**report["case_results"][0],"evidence_mode":"reused"}]},
                {**report,"status":"passed","conclusion":{"result":"passed","blocking_failures":[]}},
            ):
                with self.subTest(invalid=invalid), self.assertRaises(CheckError):
                    verify_final_report(root,state,plan,invalid,require_success=False)

    def test_tester_mixed_classification_requires_conservative_block(self):
        from knowledge_stage_evidence import tester_allowed_events
        for phase,blocked,examples in (
            ("TESTING","testing_blocked",[
                ({"production_code"},{"production_failure"}),
                ({"test_artifact"},{"test_artifact_failure"}),
                ({"production_code","unknown"},{"testing_blocked"}),
                ({"test_artifact","environment_or_tooling"},{"testing_blocked"}),
                ({"production_code","test_artifact"},{"testing_blocked"}),
                ({"verification_plan_gap","unknown"},{"testing_blocked"})]),
            ("PRE_IMPLEMENT_TESTING","pre_testing_blocked",[
                ({"test_artifact"},{"test_artifact_failure"}),
                ({"verification_plan_gap"},{"spec_or_scope_change_required"}),
                ({"test_artifact","verification_plan_gap"},{"pre_testing_blocked"}),
                ({"verification_plan_gap","unknown"},{"pre_testing_blocked"})])):
            for classes,expected in examples:
                with self.subTest(phase=phase,classes=classes):
                    self.assertEqual(tester_allowed_events(phase,"failed",classes),expected)
            self.assertEqual(tester_allowed_events(phase,"failed",set()),set())
            self.assertEqual(tester_allowed_events(phase,"failed",{"foreign"}),set())
            self.assertEqual(tester_allowed_events(phase,"ready" if phase.startswith("PRE") else "passed",{"unknown"}),set())

    def test_b2_pre_blocked_delivery_without_fabricated_manifest(self):
        from knowledge_stage_evidence import verify_pre_report
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"source.json").write_text("{}",encoding="utf-8")
            state={"artifacts":{"verification_plan":"verification.md","pre_test_execution_plan":"pre-plan.json",
                                "base_spec_test_manifest":None}}
            plan={"verification_plan_ref":"verification.md","source_snapshot_ref":"source.json"}
            raw=b"\x60\x60\x60yaml\npre_test_report:\n  status: blocked\n  cycle_token: token\n  pre_test_execution_plan_ref: pre-plan.json\n  manifest_ref: null\n  source_snapshot_ref: source.json\n  observations: []\n  blockers:\n    - classification: environment_or_tooling\n      detail: runner unavailable\n\x60\x60\x60\n"
            result={"cycle_token":"token","manifest_ref":None}
            self.assertEqual(verify_pre_report(root,state,plan,raw,result,require_success=False),{"environment_or_tooling"})
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw,result)
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw.replace(b"environment_or_tooling",b"production_code"),result,require_success=False)
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw,{**result,"cycle_token":"stale"},require_success=False)

    def test_preparation_parser_uses_prospective_scope_and_reports_independent_errors(self):
        from knowledge_stage_evidence import parse_preparation_declaration
        raw=b"""\x60\x60\x60yaml
preparation_targets:
  - surface_id: s1
    path: src/a.py
    kind: method
    signature: public method
    task_ids: [T1]
    obligation_ids: [O1]
\x60\x60\x60
"""
        self.assertEqual(list(parse_preparation_declaration(raw,["src/a.py"])),["s1"])
        bad=raw.replace(b"kind: method",b"kind: invalid").replace(b"signature: public method",b"signature: >-")
        with self.assertRaises(CheckError) as caught:
            parse_preparation_declaration(bad,["src/b.py"])
        for message in ("outside checked scope","invalid preparation target kind","signature"):
            self.assertIn(message,str(caught.exception))

    def test_explicit_unknown_profile_is_not_legacy(self):
        from workflow_definition import core_contract_profile, B1_CONTRACT_PROFILE, plan_check_contract, profile_history_required
        self.assertIsNone(core_contract_profile({}))
        self.assertEqual(plan_check_contract({}),"knowledge-plan-check/v2")
        pinned={"contract_profile":B1_CONTRACT_PROFILE}
        self.assertEqual(plan_check_contract(pinned),"knowledge-plan-check/v3")
        with patch("workflow_definition.CURRENT_DEFINITION_VERSION",5):
            self.assertTrue(profile_history_required(pinned))
        for value in (None,"unknown"):
            with self.assertRaisesRegex(ValueError,"Unsupported explicit"):
                core_contract_profile({"contract_profile":value})

    def test_pinned_preparation_projection_and_legacy_receipt(self):
        from knowledge_plan_contract import preparation_identity, verify_plan_contract, verify_live_plan
        from workflow_definition import B1_CONTRACT_PROFILE
        from check_knowledge_targets import digest_bytes
        raw=b"\x60\x60\x60yaml\npreparation_targets: []\nno_preparation_rationale: Existing surfaces\n\x60\x60\x60\n"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"plan.md").write_bytes(raw)
            from check_knowledge_targets import canonical_digest
            scope={"contract":"knowledge-scope-check/v1","workflow_id":"w","plan_ref":"plan.md",
                   "plan_digest":digest_bytes(raw),"scope_digest":canonical_digest(["src/a.py"]),
                   "planned_paths":["src/a.py"],"policy_digest":"a"*64}
            k={"contract_profile":B1_CONTRACT_PROFILE}
            plan={**scope,"contract":"knowledge-plan-check/v3","preparation":preparation_identity(raw,scope["planned_paths"])}
            verify_live_plan(root,k,plan,scope)
            for bad in ({"contract":"knowledge-plan-check/v2"}, {"preparation":{**plan["preparation"],"declaration_digest":"0"*64}}):
                with self.assertRaises(CheckError):
                    verify_plan_contract(k,{**plan,**bad},scope)
            with self.assertRaises(CheckError):
                verify_plan_contract({},plan,scope)
            (root/"plan.md").write_bytes(raw+b"changed")
            verify_plan_contract(k,plan,scope)
            with self.assertRaises(CheckError):
                verify_live_plan(root,k,plan,scope)

    def test_publication_observation_does_not_attribute_concurrent_change(self):
        from knowledge_request_validation import publication_observation
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"state.json"
            path.write_bytes(b"before")
            before=digest_bytes(b"before")
            self.assertFalse(publication_observation(root,"state.json",before)["state_mutated"])
            path.write_bytes(b"after")
            observed=publication_observation(root,"state.json",before)
            self.assertIsNone(observed["state_mutated"])
            self.assertTrue(observed["state_bytes_changed"])
            self.assertTrue(publication_observation(root,"state.json",before,
                            confirmed_sha=digest_bytes(b"after"))["state_mutated"])

    def test_reconciliation_cannot_cover_unaccounted_new_target(self):
        from knowledge_stage_evidence import verify_preparation_accounting
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"report.md").write_text("Reconciliation evidence",encoding="utf-8")
            manifest={"reconciliation_report_ref":{"path":"report.md","fragment":"cleanup"}}
            with self.assertRaisesRegex(CheckError,"New preparation target"):
                verify_preparation_accounting(root,{"new":{"path":"src/a.py"}},manifest,[],profiled=True)
            target={"path":"src/a.py","disposition":"cleanup","report_ref":"report.md"}
            verify_preparation_accounting(root,{"old":target},manifest,[],profiled=True)
            with self.assertRaisesRegex(CheckError,"report differs"):
                verify_preparation_accounting(root,{"old":{**target,"report_ref":"other.md"}},manifest,[],profiled=True)
            with self.assertRaisesRegex(CheckError,"fragment differs"):
                verify_preparation_accounting(root,{"old":{**target,"report_fragment":"other"}},manifest,[],profiled=True)

    def test_request_builder_does_not_create_evidence(self):
        from knowledge_request_validation import build_request
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            state={"workflow_id":"w"}
            ptr={"ref":"existing","sha256":"a"*64}
            result=build_request(root,state,"activation-plan",{"fields":{"scope_check":ptr}})
            self.assertEqual(result,{"request":{"scope_check":ptr},"request_complete":True})
            self.assertEqual(list(root.iterdir()),[])
            with self.assertRaises(CheckError):
                build_request(root,state,"activation-plan",{"fields":{},"evidence_refs":{}})
            with self.assertRaises(CheckError):
                build_request(root,state,"activation-plan",{"decision_fields":{}})

    def test_request_validation_is_typed(self):
        from knowledge_request_validation import validate_request
        with self.assertRaises(CheckError) as misplaced:
            validate_request("transition-publish",{"target":"TESTING","completion":None})
        self.assertEqual(misplaced.exception.path,"$.completion")
        self.assertEqual(misplaced.exception.code,"request_field_invalid")
        with self.assertRaises(CheckError) as caught:
            validate_request("activation-plan",{})
        self.assertEqual(caught.exception.code,"request_field_required")
        self.assertEqual(caught.exception.path,"$.scope_check")

    def test_activation_entrypoints_own_request_shape(self):
        for operation, fn, field in (
                ("activation-plan", activation.plan_check, "scope_check"),
                ("activation-intent", activation.bind_checked, "plan_check")):
            with self.subTest(operation=operation), patch.object(activation, "candidate") as candidate:
                with self.assertRaises(CheckError) as caught:
                    fn(Path("."), {}, {})
                self.assertEqual(caught.exception.code, "request_field_required")
                self.assertEqual(caught.exception.path, "$."+field)
                self.assertEqual(caught.exception.request_operation, operation)
                candidate.assert_not_called()

    def test_plan_refuses_unresolved_boundary(self):
        request={"scope_check":{"ref":"x","sha256":"a"*64}}
        with patch.object(activation, "candidate", return_value=({"outstanding_boundary": {"ref": "x"}}, "w")):
            with self.assertRaisesRegex(CheckError, "Resolve outstanding boundary"):
                activation.plan_check(Path("."), {"current_state": "PLANNING"}, request)

    def test_plan_refuses_ordinary_mutation_state(self):
        request={"scope_check":{"ref":"x","sha256":"a"*64}}
        with patch.object(activation, "candidate", return_value=({}, "w")):
            with self.assertRaisesRegex(CheckError, "Plan check requires"):
                activation.plan_check(Path("."), {"current_state": "IMPLEMENTATION"}, request)

    def test_publish_cas_and_no_transition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            state = {"workflow_id":"w","execution": {"project_knowledge": {}}, "current_state": "PLANNING"}
            raw = canonical_bytes(state)
            target.write_bytes(raw)
            with patch.object(activation, "candidate", return_value=({}, "w")), \
                    patch.object(activation, "ignored_runtime_ref"), \
                    patch.object(activation, "bind_fragment", return_value={"outcome": "bound", "project_knowledge": {"intent": "fixture"}}):
                out = activation.publish_update(root, ref, digest_bytes(raw), "bind", {})
                self.assertFalse(out["transition_authorized"])
                self.assertIn(b'"current_state":"PLANNING"', target.read_bytes())
                self.assertIn(b'"intent":"fixture"', target.read_bytes())
                self.assertEqual(out["publication_status"],"committed")
                self.assertEqual(out["state_sha256"],digest_bytes(target.read_bytes()))
                from runtime_state_publication import StateConflictError
                before=target.read_bytes()
                with self.assertRaises(StateConflictError):
                    activation.publish_update(root, ref, digest_bytes(raw), "bind", {})
                self.assertEqual(target.read_bytes(),before)

    def test_committed_activation_cleanup_failure_is_not_replayable(self):
        from runtime_state_publication import lock_path
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ref=".agents/orchestration/runtime/w.json"
            target=root/ref
            target.parent.mkdir(parents=True)
            raw=canonical_bytes({"workflow_id":"w","execution":{"project_knowledge":{}},"current_state":"PLANNING"})
            target.write_bytes(raw)
            actual=activation.replace_locked
            def commit_then_fail_cleanup(staged,target,expected):
                actual(staged,target,expected)
                lock_path(target).write_bytes(b"foreign")
            with patch.object(activation,"candidate",return_value=({},"w")), \
                    patch.object(activation,"ignored_runtime_ref"), \
                    patch.object(activation,"bind_fragment",return_value={"outcome":"bound","project_knowledge":{"intent":"fixture"}}), \
                    patch.object(activation,"replace_locked",side_effect=commit_then_fail_cleanup):
                with self.assertRaises(OSError) as caught:
                    activation.publish_update(root,ref,digest_bytes(raw),"bind",{})
            self.assertEqual(caught.exception.committed_state_sha256,digest_bytes(target.read_bytes()))
            self.assertTrue(caught.exception.publication_cleanup_failed)
            self.assertIn(b'"intent":"fixture"',target.read_bytes())
            self.assertEqual(lock_path(target).read_bytes(),b"foreign")

    def test_existing_lock_not_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            raw = canonical_bytes({"execution": {"project_knowledge": {}}})
            target.write_bytes(raw)
            lock = target.parent / "w-core-update.lock"
            lock.write_bytes(b"owner")
            with patch.object(activation, "candidate", return_value=({}, "w")), \
                    patch.object(activation, "ignored_runtime_ref"):
                with self.assertRaises(FileExistsError):
                    activation.publish_update(root, ref, digest_bytes(raw), "bind", {})
            self.assertEqual(lock.read_bytes(), b"owner")
            self.assertEqual(target.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
