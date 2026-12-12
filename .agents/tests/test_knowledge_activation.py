"""B04 candidate integration: CAS and plan gate negative fixtures."""
import json
import subprocess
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
    def kgf_accept(self, description, fn, *args, **kwargs):
        """Run approved accepting behavior; an unexpected refusal is a failed assertion."""
        try:
            return fn(*args, **kwargs)
        except CheckError as exc:
            self.fail(f"{description} was refused: {exc}")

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

    def test_kgf_amendment_request_shape_and_cli_surface(self):
        """VP-008: amend-staging-schedule is an exact request and a real CLI operation."""
        from knowledge_request_validation import validate_request
        pointer = {"ref": ".agents/orchestration/runtime/w-evidence/amendment.json", "sha256": "a" * 64}
        script = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_runtime.py"
        completed = subprocess.run([sys.executable, str(script), "--help"],
                                   capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("amend-staging-schedule", completed.stdout,
                      "amend-staging-schedule must be registered as a preflight/publish operation")
        self.assertIsNone(validate_request("amend-staging-schedule", {"amendment": pointer}))
        with self.assertRaises(CheckError) as caught:
            validate_request("amend-staging-schedule", {})
        self.assertEqual(caught.exception.code, "request_field_required")
        self.assertEqual(caught.exception.path, "$.amendment")
        with self.assertRaises(CheckError):
            validate_request("amend-staging-schedule", {"amendment": pointer, "workflow_id": "w"})

    def test_kgf_amendment_request_builder_and_eligibility_contract(self):
        """VP-008/VP-009: the builder accepts exactly one amendment evidence pointer."""
        from knowledge_request_validation import build_request
        pointer = {"ref": ".agents/orchestration/runtime/w-evidence/amendment.json", "sha256": "a" * 64}
        state = {"workflow_id": "w"}
        result = self.kgf_accept("amend-staging-schedule request builder", build_request, Path("."), state,
                                 "amend-staging-schedule", {"fields": {"amendment": pointer}})
        self.assertEqual(result["request"], {"amendment": pointer})
        with self.assertRaises(CheckError):
            build_request(Path("."), state, "amend-staging-schedule",
                          {"fields": {"amendment": pointer, "extra": pointer}})

    def test_kgf_verification_revision_scope_plan_flag(self):
        """VP-011: scope-plan accepts the exact separate revision evidence input."""
        script = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_runtime.py"
        with tempfile.TemporaryDirectory() as tmp:
            completed = subprocess.run(
                [sys.executable, str(script), "--root", tmp, "--state", "state.json",
                 "--phase", "scope-plan", "--implementation-plan", "plan.md",
                 "--planned-path", "src/a.py", "--verification-revision", "revision.json"],
                capture_output=True, text=True, encoding="utf-8")
            output = completed.stdout + completed.stderr
            self.assertNotIn("unrecognized arguments", output,
                             "scope-plan must parse --verification-revision")
            self.assertNotIn("invalid choice", output)
            try:
                data = json.loads(completed.stdout)
            except ValueError:
                self.fail(f"scope-plan --verification-revision was rejected before execution: {completed.stderr.strip()}")
            self.assertNotEqual(data.get("outcome"), "passed")
            self.assertTrue(data.get("findings"), "a revision without approval must not pass")

    def test_kgf_failed_plan_receipt_refused_before_scope_access_remediation(self):
        """VP-013: remediation refuses a failed receipt without a KeyError."""
        from knowledge_transition import verify_remediation_plan
        failed = {"contract": "knowledge-plan-check/v4", "outcome": "failed",
                  "findings": [{"code": "preparation_declaration_invalid"}]}
        with patch("knowledge_transition.pointer", return_value=failed):
            try:
                verify_remediation_plan(Path("."), {"workflow_id": "w", "artifacts": {}},
                                        {"ref": "failed.json", "sha256": "a" * 64})
            except CheckError as exc:
                self.assertTrue(str(exc).strip())
            except KeyError as exc:
                self.fail(f"uncaught KeyError before plan receipt validation: {exc}")
            else:
                self.fail("failed plan receipt was accepted")

    def test_kgf_failed_plan_receipt_refused_before_scope_access_plan_review(self):
        """VP-013: the PLAN_REVIEW entrypoint refuses before keyed receipt access."""
        from knowledge_transition import proposal
        failed = {"contract": "knowledge-plan-check/v4", "outcome": "failed",
                  "findings": [{"code": "preparation_declaration_invalid"}]}
        failed_ref = {"ref": "failed.json", "sha256": "a" * 64}
        decision = {"contract": "orchestrator-transition-decision/v1", "workflow_id": "w",
                    "from_state": "PLANNING", "event": "plan_ready", "to_state": "PLAN_REVIEW",
                    "guard": "ordinary", "rationale": "fixture", "evidence": [failed_ref],
                    "plan_check": failed_ref}
        state = {"workflow_id": "w", "current_state": "PLANNING", "active_agent": "planner",
                 "execution": {"project_knowledge": {}},
                 "approval": {"knowledge_approval_ref": "approval", "status": "approved"}}
        calls = []

        def fake_pointer(root, workflow, value, **kwargs):
            calls.append(value)
            ref = value.get("ref") if isinstance(value, dict) else value
            if ref == "failed.json":
                return failed
            if ref == "decision.json":
                return decision
            raise AssertionError(f"unexpected pointer {value!r}")

        message = None
        with patch("knowledge_transition.requires_default", return_value=True), \
                patch("workflow_definition.require_profile_writer"), \
                patch("knowledge_transition.worktree") as worktree, \
                patch("knowledge_transition.transition_edge", return_value=({"PLANNING": {}}, "ordinary")), \
                patch("knowledge_transition_history.validate_decision"), \
                patch("knowledge_transition.default_live_enabled", return_value=True), \
                patch("knowledge_transition.pointer", side_effect=fake_pointer):
            worktree.require_parent_idle.return_value = None
            try:
                proposal(Path("."), state, {"event": "plan_ready", "target": "PLAN_REVIEW",
                                            "decision": {"ref": "decision.json", "sha256": "b" * 64}})
            except CheckError as exc:
                message = str(exc)
            except KeyError as exc:
                self.fail(f"uncaught KeyError before plan receipt validation: {exc}")
            else:
                self.fail("failed plan receipt was accepted")
        self.assertTrue(message and message.strip())
        self.assertTrue(any(isinstance(value, dict) and value.get("ref") == "failed.json"
                            for value in calls),
                        "the failed plan receipt was not consumed before refusal")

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


class KgfAmendmentAndRevisionTests(unittest.TestCase):
    """VP-008/009/011: exact amendment publication and VP revision evidence."""

    def setUp(self):
        from test_check_knowledge_targets import Workspace
        self.ws = Workspace(self, index=False)
        self.root = self.ws.root
        self.workflow = "wf-demo-1"
        with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        self.folder = f".agents/orchestration/runtime/{self.workflow}-evidence/"
        self.owner = "a" * 64
        self.sequence = 0

    def evidence(self, name, value):
        self.sequence += 1
        return self.raw_evidence(f"{self.sequence:02d}-{name}", canonical_bytes(value))

    def raw_evidence(self, name, raw):
        ref = self.folder + name
        target = self.root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}

    def amendment(self, intent, prior, new, *, approval="exact", entry_sequence=0,
                  after_boundary_count=0, boundary_prefix=None, history_prefix=None,
                  previous_amendment=None, owner=None, reason="fixture amendment"):
        from knowledge_staging_schedule import APPROVAL, CONTRACT
        from check_knowledge_targets import canonical_digest
        body = {"contract": CONTRACT, "workflow_id": self.workflow, "intent": intent,
                "prior_schedule_digest": canonical_digest(prior),
                "new_schedule": new, "previous_amendment": previous_amendment,
                "after_boundary_count": after_boundary_count,
                "boundary_prefix_digest": canonical_digest(boundary_prefix or []),
                "entry_sequence": entry_sequence,
                "history_digest": canonical_digest(history_prefix or []),
                "owner": {"native_owner": owner or self.owner}, "reason": reason}
        if approval == "exact":
            approval_value = {"contract": APPROVAL, "confirmed": True,
                              "approval_ref": "user-approval:amendment-1", "amendment": body}
        elif approval == "wrong":
            approval_value = {"contract": APPROVAL, "confirmed": True,
                              "approval_ref": "plan-approval", "amendment": body}
        else:
            approval_value = None
        approval_pointer = (self.evidence("amendment-approval.json", approval_value)
                            if approval_value else None)
        return self.evidence("amendment.json", {**body, "approval": approval_pointer})

    def publish_amendment(self, state_ref, k, intent_value, expected, amendment):
        from knowledge_activation import _publish_update
        with patch("knowledge_core.context", return_value=(k, intent_value, self.workflow)), \
                patch("knowledge_lifecycle.current_binding",
                      return_value={"session_sha256": self.owner}), \
                patch("knowledge_worktree.require_parent_idle"), \
                patch("knowledge_activation.candidate", return_value=(k, self.workflow)), \
                patch("knowledge_activation.worktree"):
            return _publish_update(self.root, state_ref, expected, "amend-staging-schedule",
                                   {"amendment": amendment})

    def test_kgf_amendment_ordering_never_reorders_or_extends_budget(self):
        """VP-009: only unused suffix insertions pass; inputs remain immutable."""
        from knowledge_staging_schedule import additions
        prior = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B"]}
        valid = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B", "C"]}
        boundaries = [{"dispatch_id": "A", "entry_sequence": 0}]
        snapshot = (json.loads(json.dumps(prior)), json.loads(json.dumps(valid)),
                    json.loads(json.dumps(boundaries)))
        self.assertEqual(additions(prior, valid, boundaries), ["C"])
        self.assertEqual((prior, valid, boundaries), snapshot)
        invalid = (
            ("changed writer",
             {"writer_dispatch_id": "X", "before_writer_dispatch_ids": ["A", "B", "C"]},
             boundaries, "designated writer"),
            ("removed old ID",
             {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A"]},
             boundaries, "preserve every old ID"),
            ("reordered old IDs",
             {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["B", "A", "C"]},
             boundaries, "preserve every old ID"),
            ("existing/no-op schedule", prior, boundaries, "nonempty unused"),
            ("duplicate ID",
             {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B", "C", "C"]},
             boundaries, "distinct"),
            ("already allocated addition", valid,
             [{"dispatch_id": "C", "entry_sequence": 1}], "already allocated"),
            ("insertion before dispatched prefix",
             {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "X", "B"]},
             [{"dispatch_id": "B", "entry_sequence": 1}], "precede already-dispatched"),
        )
        for label, new, used, pattern in invalid:
            with self.subTest(label=label), self.assertRaisesRegex(CheckError, pattern):
                additions(prior, new, used)
        with self.assertRaisesRegex(CheckError, "Writer deadline"):
            additions(prior, valid, [{"dispatch_id": "W", "entry_sequence": 1}])

    def test_kgf_amendment_publication_appends_pointer_and_preserves_intent(self):
        """VP-008: exact approved CAS publication preserves every original pin."""
        from runtime_state_publication import StateConflictError
        prior = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B"]}
        new = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B", "C"]}
        intent = self.evidence("intent.json", {"contract": "knowledge-intent/v2",
                                               "workflow_id": self.workflow,
                                               "staging_schedule": prior})
        provenance = self.evidence("provenance.json", {"intent": intent,
                                                       "native_owner": self.owner})
        amendment = self.amendment(intent, prior, new)
        k = {"intent": intent, "boundary_history": [], "intent_provenance": [provenance],
             "staging_amendments": []}
        state = {"workflow_id": self.workflow, "history": [], "current_state": "PLANNING",
                 "active_agent": "planner", "artifacts": {},
                 "execution": {"project_knowledge": k}}
        state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        raw = canonical_bytes(state)
        target = self.root / state_ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        intent_bytes = (self.root / intent["ref"]).read_bytes()
        result = self.publish_amendment(state_ref, k, {"staging_schedule": prior},
                                        digest_bytes(raw), amendment)
        self.assertEqual(result["outcome"], "staging_schedule_amended")
        self.assertEqual(result["publication_status"], "committed")
        self.assertFalse(result["transition_authorized"])
        updated = json.loads(target.read_text(encoding="utf-8"))["execution"]["project_knowledge"]
        self.assertEqual(updated["staging_amendments"], [amendment])
        self.assertEqual({key: value for key, value in updated.items()
                          if key != "staging_amendments"},
                         {key: value for key, value in k.items()
                          if key != "staging_amendments"})
        self.assertEqual((self.root / intent["ref"]).read_bytes(), intent_bytes)
        for bad in (self.amendment(intent, prior, new, entry_sequence=1),
                    self.amendment(intent, prior, new, approval="wrong")):
            before = target.read_bytes()
            with self.assertRaises(CheckError):
                self.publish_amendment(state_ref, k, {"staging_schedule": prior},
                                       digest_bytes(before), bad)
            self.assertEqual(target.read_bytes(), before)
        with self.assertRaises(StateConflictError):
            self.publish_amendment(state_ref, k, {"staging_schedule": prior},
                                   digest_bytes(raw), amendment)

    def test_w06_versioned_verification_revision_projection_is_authoritative(self):
        from knowledge_plan_contract import revision_projection
        vp=".agents/plans/kgf/verification.md"
        cases=[{"id":"VP-001","mandatory":True,"requirement_refs":["REQ-001"],"objective":"original"},
               {"id":"VP-002","mandatory":False,"requirement_refs":["REQ-001"],"objective":"optional"}]
        mapping=[{"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["VP-001"],"expected_result":"fixture"}]
        raw=("\n\x60\x60\x60json\n"+json.dumps({"planning_trace_version":1,
            "verification_plan":{"cases":cases,"verification_mapping":mapping}})+"\n\x60\x60\x60\n").encode("utf-8")
        def projected(name,selected,obligations):
            return self.evidence(name,{"source":{"path":vp,"sha256":digest_bytes(raw)},
                "verification_plan":{"cases":selected,"verification_mapping":obligations}})
        exact=projected("w06-exact-vp.json",cases,mapping)
        expected=({row["id"]:row for row in cases},mapping)
        for historical in (False,True):
            self.assertEqual(revision_projection(self.root,self.workflow,exact,raw,vp,historical=historical),expected)
            for name,selected,obligations in (
                    ("omitted",cases[1:],mapping),
                    ("changed",[{**cases[0],"objective":"forged"},cases[1]],mapping),
                    ("mapping",cases,[{**mapping[0],"expected_result":"forged"}])):
                with self.subTest(historical=historical,name=name):
                    pointer=projected("w06-"+name+".json",selected,obligations)
                    with self.assertRaisesRegex(CheckError,"projection differs from authoritative versioned verification rows|mapping references missing VP"):
                        revision_projection(self.root,self.workflow,pointer,raw,vp,historical=historical)

    def test_kgf_verification_revision_diff_approval_and_protected_projection(self):
        """VP-011: exact VP revision approval binds presented bytes; protected cases refuse."""
        import difflib
        import stat
        from knowledge_delivery_revision import snapshot_ref
        from knowledge_plan_contract import verification_revision_details
        vp = ".agents/plans/kgf/verification.md"
        before = b"# Verification\n\nVP-001: original\nVP-018: original\n"
        after = b"# Verification\n\nVP-001: original\nVP-018: revised\n"
        self.ws.write(vp, after.decode("utf-8"))
        mode = stat.S_IMODE((self.root / vp).stat().st_mode)
        snap = snapshot_ref(self.workflow, digest_bytes(before))
        snapshot_path = self.root / snap["ref"]
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_bytes(before)
        mapping = [{"pre_obligation_id": "PRE-O-001", "requirement_or_case_ids": ["VP-001"]},
                   {"pre_obligation_id": "PRE-O-018", "requirement_or_case_ids": ["VP-018"]}]
        base_cases = [{"id": "VP-001", "objective": "protected"},
                      {"id": "VP-018", "objective": "unprotected"}]
        changed_cases = [{"id": "VP-001", "objective": "protected"},
                         {"id": "VP-018", "objective": "revised"}]
        protected_change = [{"id": "VP-001", "objective": "changed"},
                            {"id": "VP-018", "objective": "unprotected"}]

        def projection(name, raw_bytes, cases):
            return self.evidence(name, {"source": {"path": vp, "sha256": digest_bytes(raw_bytes)},
                                        "verification_plan": {"cases": cases,
                                                              "verification_mapping": mapping}})

        before_projection = projection("before-projection.json", before, base_cases)
        plan_check = {"verification_revision_identity": {
            "contract": "knowledge-verification-identity/v1",
            "original": {"ref": vp, "sha256": digest_bytes(before)},
            "snapshot": snap, "mode": mode}}
        plan_pointer = self.evidence("revision-plan-check.json", plan_check)
        intent_pointer = self.evidence("revision-intent.json", {
            "contract": "knowledge-intent/v2", "workflow_id": self.workflow,
            "staging_schedule": None})
        state = {"workflow_id": self.workflow,
                 "artifacts": {"verification_plan": vp},
                 "execution": {"project_knowledge": {"intent": intent_pointer,
                                                    "plan_check": plan_pointer,
                                                    "boundary_history": [],
                                                    "results": []}}}

        def revision(name, raw_bytes, cases, approval):
            diff = "".join(difflib.unified_diff(
                before.decode("utf-8-sig").splitlines(keepends=True),
                raw_bytes.decode("utf-8-sig").splitlines(keepends=True),
                fromfile=vp + " (before)", tofile=vp + " (after)"))
            body = {"contract": "knowledge-verification-revision/v1",
                    "workflow_id": self.workflow, "prior_intent": intent_pointer,
                    "prior_plan_check": plan_pointer, "path": vp, "original": snap,
                    "proposed": self.raw_evidence(name + "-proposed.bin", raw_bytes),
                    "mode": mode, "diff_digest": digest_bytes(diff.encode("utf-8")),
                    "approval": None, "before_projection": before_projection,
                    "after_projection": projection(name + "-after.json", raw_bytes, cases)}
            if approval is not None:
                proposal = {key: value for key, value in body.items() if key != "approval"}
                body["approval"] = self.evidence(name + "-approval.json", {
                    "contract": "knowledge-verification-revision-approval/v1",
                    "confirmed": True, "approval_ref": approval, "proposal": proposal})
            return self.evidence(name + ".json", body)

        draft = revision("revision-draft", after, changed_cases, None)
        with patch.object(activation, "candidate",
                          return_value=(state["execution"]["project_knowledge"], self.workflow)):
            preview = activation.plan_check(
                self.root, {**state, "current_state": "PLANNING"},
                {"scope_check": {"ref": self.folder + "scope.json", "sha256": "a" * 64},
                 "verification_revision": draft})
        self.assertEqual(preview["outcome"], "verification_revision_approval_required")
        self.assertFalse(preview["transition_authorized"])
        details = preview["verification_revision"]
        self.assertEqual(details["changed"], ["VP-018"])
        self.assertIn("-VP-018: original", details["diff"])
        self.assertIn("+VP-018: revised", details["diff"])
        self.assertEqual(details["before"]["sha256"], digest_bytes(before))
        self.assertEqual(details["after"]["sha256"], digest_bytes(after))
        wrong = revision("revision-wrong", after, changed_cases, "plan-approval")
        with self.assertRaisesRegex(CheckError, "Separate exact verification revision approval"):
            verification_revision_details(self.root, state, wrong)
        approved = revision("revision-approved", after, changed_cases, "user-approval:vp-1")
        approved_details = verification_revision_details(self.root, state, approved)
        self.assertEqual(approved_details["changed"], ["VP-018"])
        self.ws.write(vp, after.decode("utf-8") + "edited\n")
        with self.assertRaisesRegex(CheckError, "proposed bytes/mode differ"):
            verification_revision_details(self.root, state, approved)
        self.ws.write(vp, after.decode("utf-8"))
        protected = revision("revision-protected", after, protected_change, "user-approval:vp-2")
        with patch("knowledge_plan_contract.successful_case_ids", return_value={"VP-001"}):
            with self.assertRaisesRegex(CheckError,
                                        "Protected verification cases cannot change: VP-001"):
                verification_revision_details(self.root, state, protected)
        with patch("knowledge_plan_contract.successful_case_ids", return_value={"VP-001"}):
            allowed = revision("revision-allowed", after, changed_cases, "user-approval:vp-3")
            self.assertEqual(
                verification_revision_details(self.root, state, allowed)["changed"], ["VP-018"])

    def test_kgf_verification_revision_scope_plan_admission(self):
        """VP-011/CR-001: real scope-plan CLI admits exact approved revision evidence; missing/stale approval refuses."""
        import difflib
        import stat
        from knowledge_delivery_revision import snapshot_ref
        from test_runtime_state_schema import materialize_v6_policy
        script = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_runtime.py"
        vp = ".agents/plans/kgf/verification.md"
        plan = ".agents/plans/kgf/implementation.md"
        before = b"# Verification\n\nVP-001: original\nVP-018: original\n"
        after = b"# Verification\n\nVP-001: original\nVP-018: revised\n"
        self.ws.write(plan, "# Plan\n")
        self.ws.write(vp, after.decode("utf-8"))
        mode = stat.S_IMODE((self.root / vp).stat().st_mode)
        snap = snapshot_ref(self.workflow, digest_bytes(before))
        snapshot_path = self.root / snap["ref"]
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_bytes(before)
        mapping = [{"pre_obligation_id": "PRE-O-001", "requirement_or_case_ids": ["VP-001"]},
                   {"pre_obligation_id": "PRE-O-018", "requirement_or_case_ids": ["VP-018"]}]
        base_cases = [{"id": "VP-001", "objective": "protected"},
                      {"id": "VP-018", "objective": "unprotected"}]
        changed_cases = [{"id": "VP-001", "objective": "protected"},
                         {"id": "VP-018", "objective": "revised"}]

        def projection(name, raw_bytes, cases):
            return self.evidence(name, {"source": {"path": vp, "sha256": digest_bytes(raw_bytes)},
                                        "verification_plan": {"cases": cases,
                                                              "verification_mapping": mapping}})

        before_projection = projection("before-projection.json", before, base_cases)
        plan_pointer = self.evidence("revision-plan-check.json", {
            "verification_revision_identity": {
                "contract": "knowledge-verification-identity/v1",
                "original": {"ref": vp, "sha256": digest_bytes(before)},
                "snapshot": snap, "mode": mode}})
        intent_pointer = self.evidence("revision-intent.json", {
            "contract": "knowledge-intent/v2", "workflow_id": self.workflow,
            "staging_schedule": None})
        diff = "".join(difflib.unified_diff(
            before.decode("utf-8-sig").splitlines(keepends=True),
            after.decode("utf-8-sig").splitlines(keepends=True),
            fromfile=vp + " (before)", tofile=vp + " (after)"))

        def revision(name, cases):
            return {"contract": "knowledge-verification-revision/v1",
                    "workflow_id": self.workflow, "prior_intent": intent_pointer,
                    "prior_plan_check": plan_pointer, "path": vp, "original": snap,
                    "proposed": self.raw_evidence(name + "-proposed.bin", after),
                    "mode": mode, "diff_digest": digest_bytes(diff.encode("utf-8")),
                    "approval": None, "before_projection": before_projection,
                    "after_projection": projection(name + "-after.json", after, cases)}

        approved_body = revision("revision-approved", changed_cases)
        proposal = {key: value for key, value in approved_body.items() if key != "approval"}
        approval = self.evidence("revision-approval.json", {
            "contract": "knowledge-verification-revision-approval/v1",
            "confirmed": True, "approval_ref": "user-approval:vp-cli",
            "proposal": proposal})
        approved = self.evidence("revision-approved.json", {**approved_body, "approval": approval})
        missing = self.evidence("revision-missing.json", revision("revision-missing", changed_cases))
        stale = self.evidence("revision-stale.json",
                              {**revision("revision-stale", base_cases), "approval": approval})
        state = {"workflow_id": self.workflow, "workflow_name": "wf_feature_development",
                 "workflow_definition_version": 6, "current_state": "PLANNING",
                 "active_agent": "planner",
                 "artifacts": {"implementation_plan": plan, "verification_plan": vp},
                 "execution": {}}
        materialize_v6_policy(self.root, state)
        state["execution"]["project_knowledge"].update(
            intent=intent_pointer, plan_check=plan_pointer, boundary_history=[], results=[])
        state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        state_path = self.root / state_ref
        state_path.parent.mkdir(parents=True, exist_ok=True)
        raw = canonical_bytes(state)
        state_path.write_bytes(raw)

        def scope_plan(revision_ref, code):
            completed = subprocess.run(
                [sys.executable, str(script), "--root", str(self.root), "--state", state_ref,
                 "--phase", "scope-plan", "--implementation-plan", plan,
                 "--planned-path", "src/coupon/a.py", "--control-path", plan,
                 "--control-path", vp, "--verification-revision", revision_ref],
                capture_output=True, text=True, encoding="utf-8")
            if code is None:
                self.assertNotEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            else:
                self.assertEqual(completed.returncode, code, completed.stdout + completed.stderr)
            self.assertFalse(completed.stderr, completed.stderr)
            return json.loads(completed.stdout)

        admitted = scope_plan(approved["ref"], 0)
        self.assertEqual(admitted["outcome"], "scope_checked")
        self.assertFalse(admitted["transition_authorized"])
        self.assertEqual(admitted["scope_check"]["verification_revision"], approved)
        self.assertEqual(admitted["scope_check"]["controls"][vp]["kind"], "worktree_plan")
        self.assertEqual(state_path.read_bytes(), raw)
        stale_detail = None
        for label, ref in (("missing", missing["ref"]), ("stale", stale["ref"])):
            refused = scope_plan(ref, None)
            self.assertEqual(refused["outcome"], "error")
            self.assertNotIn("scope_check", refused)
            self.assertFalse(refused["transition_authorized"])
            self.assertFalse(refused["state_mutated"])
            self.assertTrue(refused["findings"])
            self.assertEqual(state_path.read_bytes(), raw)
            if label == "stale":
                stale_detail = refused["findings"][0]["detail"]
        self.assertIn("approval", stale_detail.lower())


if __name__ == "__main__":
    unittest.main()
