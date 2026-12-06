"""H6 exact planning control primitives in a real temporary Git workspace."""
import copy
import json
import os
import shutil
import stat
import sys
import unittest

import test_knowledge_scope as scope
from check_knowledge_targets import CheckError, canonical_digest, capture_v2_baseline
from knowledge_plan_controls import (
    declare, register, verify_control, content_only, identity, publish_supplied, snapshot, verify_snapshot,
)


def remove_git_dir(root):
    """Windows Git objects are read-only; clear the bit before removing .git."""
    def clear(function, path):
        os.chmod(path, stat.S_IWRITE)
        function(path)
    if sys.version_info >= (3, 12):
        shutil.rmtree(root / ".git", onexc=lambda function, path, exc: clear(function, path))
    else:
        shutil.rmtree(root / ".git", onerror=lambda function, path, exc: clear(function, path))


class PlanControlTests(unittest.TestCase):
    setUp=scope.ScopeEvidenceTests.setUp
    git=scope.ScopeEvidenceTests.git
    save=scope.ScopeEvidenceTests.save
    def new_state(self):
        plan=".agents/plans/b02/new-plan.md"
        self.artifacts["implementation_plan"]=plan
        return {"workflow_id":self.workflow,"current_state":"PLANNING","active_agent":"planner",
                "history":[],"artifacts":self.artifacts},plan

    def evidence(self,name,value):
        ref=self.folder+name+".json"
        return {"ref":ref,"sha256":self.save(ref,value)}

    def declaration(self,state,plan):
        base=self.evidence("planner-baseline",capture_v2_baseline(self.root))
        return declare(self.root,state,[self.source],[plan],base)

    def kgf_accept(self,description,fn,*args,**kwargs):
        """Run approved accepting behavior; an unexpected refusal is a failed assertion."""
        try:
            return fn(*args,**kwargs)
        except CheckError as exc:
            self.fail(f"{description} was refused: {exc}")

    def test_h6_predeclared_control_snapshot_and_revision(self):
        state,plan=self.new_state()
        first=self.declaration(state,plan)
        self.ws.write(plan,"# first approved plan\n")
        registered=register(self.root,state,first,[self.source])
        control=registered["controls"][plan]
        self.assertEqual(control["kind"],"worktree_plan")
        self.assertIsNone(control["index_entry"])
        verify_control(self.root,plan,control)
        intent=self.evidence("intent-h6",{"approval_ref":"approved-fixture","control_paths":[plan]})
        receipt=snapshot(self.root,self.workflow,registered,approval_ref="approved-fixture",intent=intent)
        self.ws.write(plan,"# revised plan\n")
        with self.assertRaises(CheckError):
            verify_control(self.root,plan,control)
        second=register(self.root,state,first,[self.source])["controls"][plan]
        self.assertTrue(content_only(control,second))
        self.assertNotEqual(control["entry"]["sha256"],second["entry"]["sha256"])
        verify_snapshot(self.root,self.workflow,receipt,historical=True)
        self.assertEqual((self.root/receipt["artifacts"][plan]["snapshot"]["ref"]).read_text(),
                         "# first approved plan\n")
        (self.root/receipt["artifacts"][plan]["snapshot"]["ref"]).write_text("tampered")
        with self.assertRaises(CheckError):
            verify_snapshot(self.root,self.workflow,receipt,historical=True)

    def test_h6_no_retroactive_control_or_scope_expansion(self):
        # Historical name: A-3 now permits declaration-time adoption of a
        # pre-existing untracked control, pinning its bytes before admission.
        # It still proves possession only and cannot legitimize scope expansion.
        state,plan=self.new_state()
        self.ws.write(plan,"# already present")
        first=self.kgf_accept("pre-existing control declaration", self.declaration, state, plan)
        before=first["before"][plan]
        self.assertEqual(before["entry"]["sha256"], scope.sha256((self.root/plan).read_bytes()))
        self.assertIsNone(before["index_entry"])
        self.assertNotIn("author", first)
        self.ws.write(self.source,"unapproved production mutation")
        with self.assertRaisesRegex(CheckError,"nonplanning"):
            register(self.root,state,first,[self.source])
        (self.root/self.source).unlink()
        changed=copy.deepcopy(state)
        changed["artifacts"]["implementation_plan"]=".agents/plans/b02/another.md"
        with self.assertRaisesRegex(CheckError,"slots changed"):
            register(self.root,changed,first,[self.source])

    def test_h6_tracking_deletion_and_role_checks(self):
        state,plan=self.new_state()
        wrong={**state,"active_agent":"implementer"}
        with self.assertRaisesRegex(CheckError,"planner stage"):
            self.declaration(wrong,plan)
        first=self.declaration(state,plan)
        self.ws.write(plan,"# created")
        registered=register(self.root,state,first,[self.source])
        self.git("add","-f","--",plan)
        self.ws.commit("tracked replacement")
        with self.assertRaisesRegex(CheckError,"HEAD changed|tracking"):
            register(self.root,state,first,[self.source])
        # Content identity ignores index membership: unchanged worktree bytes
        # still verify after a control-only commit.
        self.kgf_accept("control verification after control-only commit",
                        verify_control, self.root, plan, registered["controls"][plan])
        (self.root/plan).unlink()
        with self.assertRaises(CheckError):
            verify_control(self.root,plan,registered["controls"][plan])

    def test_h6_protected_or_overlapping_slots_rejected(self):
        state,plan=self.new_state()
        for protected in (".omp/AGENTS.md",".github/plan.md","docs/domain/plan.md","AGENTS.md","docs/AGENTS.md",self.verification):
            candidate=copy.deepcopy(state)
            candidate["artifacts"]["implementation_plan"]=protected
            with self.subTest(path=protected),self.assertRaises(CheckError):
                self.declaration(candidate,protected)
        base=self.evidence("planner-baseline",capture_v2_baseline(self.root))
        with self.assertRaises(CheckError):
            declare(self.root,state,[plan],[plan],base)


    def test_kgf_supplied_review_accepts_content_stable_untracked_control(self):
        """VP-004: supplied no-write review registers untracked or staged pinned controls."""
        from unittest.mock import patch
        state,plan=self.new_state()
        state["execution"]={"project_knowledge":{}}
        self.ws.write(plan,"# supplied plan\n")
        baseline=self.evidence("supplied-baseline", capture_v2_baseline(self.root))

        def register(review_id):
            review={"contract":"knowledge-plan-supplied-review/v1","workflow_id":self.workflow,
                    "dispatch_id":review_id,"state":"PLANNING",
                    "history_digest":canonical_digest(state.get("history",[])),
                    "planned_paths":[self.source],"baseline":baseline,
                    "controls":{plan:identity(self.root,plan)},
                    "no_write":True,"rationale":"fixture reviewed a content-stable supplied plan"}
            review_ref=self.evidence("supplied-review-"+review_id,review)
            request={"dispatch_id":review_id,"planned_paths":[self.source],
                     "control_paths":[plan],"baseline":baseline,"review":review_ref}
            with patch("knowledge_plan_controls.require_window_context",
                       return_value=({"policy":{"ref":".agents/project-knowledge.json","sha256":"a"*64}},
                                     "fixture-owner")):
                return self.kgf_accept(f"supplied no-write registration {review_id}", publish_supplied,
                                       self.root,state,request)

        from knowledge_core import pointer
        untracked=register("supplied-1")
        self.assertEqual(untracked["outcome"],"supplied_plan_registered")
        registered=pointer(self.root,self.workflow,untracked["registration"])
        control=registered["registration"]["controls"][plan]
        self.assertEqual(control["kind"],"worktree_plan")
        self.assertIsNone(control["index_entry"])
        self.assertEqual(control["entry"]["sha256"], scope.sha256((self.root/plan).read_bytes()))
        # Staged content-stable identity still registers through the real strict boundary.
        self.git("add","--",plan)
        staged=register("supplied-2")
        self.assertEqual(staged["outcome"],"supplied_plan_registered")
        staged_record=pointer(self.root,self.workflow,staged["registration"])
        staged_control=staged_record["registration"]["controls"][plan]
        self.assertEqual(staged_control["kind"],"worktree_plan")
        self.assertIsNone(staged_control["index_entry"])
        self.assertEqual(staged_control["entry"]["sha256"], scope.sha256((self.root/plan).read_bytes()))
        self.ws.write(plan,"# changed during no-write review\n")
        with self.assertRaises(CheckError):
            verify_control(self.root,plan,staged_control)

    def test_kgf_declaration_window_ignores_control_only_index_drift(self):
        """VP-005: only control-only index drift is harmless inside a declared window."""
        state,plan=self.new_state()
        first=self.kgf_accept("declaration", self.declaration, state, plan)
        self.ws.write(plan,"# planned\n")
        registered=self.kgf_accept("initial registration", register, self.root, state, first, [self.source])
        self.assertEqual(registered["controls"][plan]["kind"],"worktree_plan")
        self.assertIsNone(registered["controls"][plan]["index_entry"])
        self.git("add","--",plan)
        again=self.kgf_accept("control-only index drift registration", register,
                              self.root, state, first, [self.source])
        self.assertEqual(again["controls"][plan]["kind"],"worktree_plan")
        self.assertIsNone(again["controls"][plan]["index_entry"])
        self.ws.write(self.source,"unplanned production bytes")
        self.git("add","--",self.source)
        with self.assertRaises(CheckError):
            register(self.root,state,first,[self.source])

    def test_b4_cas_window_scope_and_approved_snapshot(self):
        # Exercise the actual state lock and publisher, with a synthetic
        # profile fixture and simulated native events (JS hook tested separately).
        from unittest.mock import patch
        from knowledge_activation import _publish_update
        from knowledge_lifecycle import BINDING
        from knowledge_core import pointer
        from knowledge_plan_controls import (native_ref,current_registration,registration_history,
            snapshot_for_binding,verify_bound_snapshot,verify_current_bound)
        from check_knowledge_targets import make_scope_check,read_scope_check,verify_scope_controls,direct_plan_content_only
        from workflow_definition import B4_CONTRACT_PROFILE
        state,plan=self.new_state()
        state_ref=f".agents/orchestration/runtime/{self.workflow}.json"
        policy=self.evidence("policy-fixture",{})
        state["execution"]={"project_knowledge":{"contract_profile":B4_CONTRACT_PROFILE,"retry_policy":{},
                                "policy":policy}}
        owner="a"*64
        self.save(BINDING,{"contract":"knowledge-core-session-binding/v1","workflow_id":self.workflow,
                          "state_ref":state_ref,"workspace":str(self.root.resolve()),"session_sha256":owner})
        def persist(value):
            return self.save(state_ref,value)
        def load():
            return json.loads((self.root/state_ref).read_text(encoding="utf-8"))
        def publish(operation,request,expected=None):
            return _publish_update(self.root,state_ref,expected or scope.sha256((self.root/state_ref).read_bytes()),operation,request)
        def finish(window,did):
            def lifecycle(phase,value):
                ref=native_ref(self.workflow,window,phase)
                return {"ref":ref,"sha256":self.save(ref,value)}
            admission=lifecycle("admitted",{"contract":"knowledge-plan-control-admission/v1",
                "workflow_id":self.workflow,"window":window,"dispatch_id":did,"owner":owner,
                "state":"PLANNING","role":"planner","tool_call_id":"call-"+did,"index":0})
            start=lifecycle("started",{"contract":"knowledge-plan-control-start/v1","admission":admission,
                "child_id":"child-"+did,"session_sha256":"b"*64})
            terminal={"contract":"knowledge-plan-control-terminal/v1","admission":admission,"started":start,
                      "child_id":"child-"+did,"session_sha256":"b"*64,"status":"failed"}
            lifecycle("terminal",terminal)
            with self.assertRaisesRegex(CheckError,"completion"):
                publish("register-plan-controls",{"window":window})
            # Test fixtures replace the simulated terminal file only to
            # exercise a separate matching completed event. Production hook
            # uses immutable no-clobber files and cannot replace a terminal.
            lifecycle("terminal",{**terminal,"status":"completed"})
        def bind_fixture(st,previous=None):
            registration=current_registration(self.root,st)
            checked=make_scope_check(self.root,self.workflow,plan,policy["sha256"],[self.source],
                                     st["artifacts"],[plan],None,registration=registration)
            scope_ptr=self.evidence("checked-"+str(len(st["execution"]["project_knowledge"].get("plan_control_snapshots",[]))),checked)
            self.assertEqual(read_scope_check(self.root,self.workflow,scope_ptr["ref"],scope_ptr["sha256"]),checked)
            verify_scope_controls(self.root,checked)
            self.assertEqual(checked["controls"][plan]["kind"],"worktree_plan")
            intent={key:checked[key] for key in ("plan_ref","plan_digest","planned_paths","staging_ref","staging_digest","staging_schedule")}
            intent.update(workflow_id=self.workflow,control_paths=[plan],approval_ref="approved-fixture",
                          scope_check_ref=scope_ptr["ref"],scope_check_digest=scope_ptr["sha256"],
                          previous_intent_ref=previous["ref"] if previous else None,
                          previous_intent_digest=previous["sha256"] if previous else None)
            intent_ptr=self.evidence("bound-"+intent["plan_digest"],intent)
            # H6 historical receipts were v3. Retain an actual contract-shaped
            # predecessor so H11 can verify it without inventing V4 evidence.
            from knowledge_plan_contract import preparation_identity,verify_plan_contract,verify_live_plan
            plan_check={key:checked[key] for key in ("workflow_id","policy_digest","plan_ref","plan_digest","planned_paths")}
            plan_check.update(contract="knowledge-plan-check/v3",scope_check=scope_ptr,
                              preparation=preparation_identity((self.root/plan).read_bytes(),checked["planned_paths"]))
            verify_plan_contract(st["execution"]["project_knowledge"],plan_check,checked)
            with self.assertRaisesRegex(CheckError,"Unsupported plan-check version"):
                verify_live_plan(self.root,st["execution"]["project_knowledge"],plan_check,checked)
            plan_ptr=self.evidence("plan-check-"+intent["plan_digest"],plan_check)
            snap=snapshot_for_binding(self.root,st,{"intent":intent_ptr,"plan_check":plan_ptr})
            k=st["execution"]["project_knowledge"]
            k.setdefault("plan_control_snapshots",[]).append(snap)
            k.setdefault("intent_provenance",[]).append(self.evidence("prov-"+intent["plan_digest"],
                {"intent":intent_ptr,"plan_snapshot":snap,"plan_check":plan_ptr}))
            k["intent"]=intent_ptr
            persist(st)
            verify_current_bound(self.root,st,intent,checked)
            return intent_ptr,checked,snap,intent
        original=persist(state)
        # This is a staged active-v6 fixture even when CI runs it from the
        # v5 compatibility checkout. Keep the real release guard in place.
        with patch("workflow_definition.CURRENT_DEFINITION_VERSION",6), \
                patch("workflow_definition.B4_PROFILE_WRITER_ENABLED",True), \
                patch("knowledge_activation.candidate",
                      side_effect=lambda root,st:(st["execution"]["project_knowledge"],st["workflow_id"])):
            request={"dispatch_id":"planner-1","baseline":self.evidence("first-baseline",capture_v2_baseline(self.root)),
                     "planned_paths":[self.source],"control_paths":[plan]}
            declared=publish("declare-plan-controls",request)
            window=declared["window"]
            from knowledge_plan_controls import verify_prewrite
            st=load()
            retained_window=pointer(self.root,self.workflow,window)
            self.assertTrue(verify_prewrite(self.root,st,retained_window))
            self.ws.write(plan,"# appeared before admission")
            with self.assertRaisesRegex(CheckError,"pre-write frontier changed"):
                verify_prewrite(self.root,st,retained_window)
            (self.root/plan).unlink()
            self.assertTrue(verify_prewrite(self.root,st,retained_window))
            with self.assertRaises(CheckError):
                publish("declare-plan-controls",request,expected=original)
            with self.assertRaisesRegex(CheckError,"Outstanding planner window"):
                publish("declare-plan-controls",request)
            with self.assertRaisesRegex(CheckError,"Incomplete native"):
                publish("register-plan-controls",{"window":window})
            self.ws.write(plan,"# first\n")
            finish(window,"planner-1")
            publish("register-plan-controls",{"window":window})
            st=load()
            # An exact eligible worktree control is content-admissible before
            # binding; the old tracking refusal no longer applies (REQ-001).
            unbound=self.kgf_accept("registered untracked control scope", make_scope_check,
                                    self.root,self.workflow,plan,policy["sha256"],[self.source],
                                    st["artifacts"],[plan],None)
            self.assertEqual(unbound["controls"][plan]["kind"],"worktree_plan")
            first,old_scope,old_snapshot,old_intent=bind_fixture(st)
            # A revision must retain and verify the old bound plan before writing.
            request={**request,"dispatch_id":"planner-2","baseline":self.evidence("revision-baseline",capture_v2_baseline(self.root))}
            window=publish("declare-plan-controls",request)["window"]
            self.ws.write(plan,"# second\n")
            finish(window,"planner-2")
            publish("register-plan-controls",{"window":window})
            st=load()
            second,new_scope,new_snapshot,new_intent=bind_fixture(st,first)
            self.assertTrue(direct_plan_content_only(old_scope,new_scope))
            self.assertEqual(len(registration_history(self.root,st)),2)
            self.assertNotEqual(first,second)
            # Historical verification follows immutable receipt bytes, not current plan.
            remove_git_dir(self.root)
            verify_bound_snapshot(self.root,st,old_snapshot,old_intent,old_scope,intent_ref=first,previous=None,historical=True)
            verify_bound_snapshot(self.root,st,new_snapshot,new_intent,new_scope,intent_ref=second,previous=old_snapshot,historical=True)
            old=pointer(self.root,self.workflow,old_snapshot,historical=True)
            (self.root/old["artifacts"][plan]["snapshot"]["ref"]).write_text("tampered")
            with self.assertRaises(CheckError):
                verify_bound_snapshot(self.root,st,new_snapshot,new_intent,new_scope,intent_ref=second,previous=old_snapshot,historical=True)

    def test_b4_profile_staged_and_inherits_retry(self):
        from workflow_definition import B4_CONTRACT_PROFILE,b2_profile,b3_profile,b4_profile,require_profile_writer,core_contract_profile
        k={"contract_profile":B4_CONTRACT_PROFILE,"retry_policy":{}}
        self.assertTrue(b2_profile(k) and b3_profile(k) and b4_profile(k))
        with self.assertRaisesRegex(ValueError,"B4 planning writer remains staged"):
            require_profile_writer(k)
        with self.assertRaisesRegex(ValueError,"explicit B4"):
            core_contract_profile({"plan_control_window":{}})
        from unittest.mock import patch
        with patch("workflow_definition.CURRENT_DEFINITION_VERSION",5), \
                patch("workflow_definition.B4_PROFILE_WRITER_ENABLED",True):
            with self.assertRaisesRegex(ValueError,"compatible active v6 writer"):
                require_profile_writer(k)
        with patch("workflow_definition.CURRENT_DEFINITION_VERSION",6), \
                patch("workflow_definition.B4_PROFILE_WRITER_ENABLED",True):
            require_profile_writer(k)


    def test_b4_failed_planner_recovery_requires_restoration_and_retains_history(self):
        from unittest.mock import patch
        from knowledge_activation import _publish_update
        from knowledge_lifecycle import BINDING
        from knowledge_plan_controls import native_ref,recovery_history
        from workflow_definition import B4_CONTRACT_PROFILE
        state,plan=self.new_state()
        state_ref=f".agents/orchestration/runtime/{self.workflow}.json"
        policy=self.evidence("recovery-policy",{})
        state["execution"]={"project_knowledge":{"contract_profile":B4_CONTRACT_PROFILE,
                                                   "retry_policy":{},"policy":policy}}
        self.save(state_ref,state)
        owner="a"*64
        self.save(BINDING,{"contract":"knowledge-core-session-binding/v1","workflow_id":self.workflow,
                          "state_ref":state_ref,"workspace":str(self.root.resolve()),"session_sha256":owner})
        def publish(op,req):
            return _publish_update(self.root,state_ref,scope.sha256((self.root/state_ref).read_bytes()),op,req)
        with patch("workflow_definition.CURRENT_DEFINITION_VERSION",6), patch("workflow_definition.B4_PROFILE_WRITER_ENABLED",True), patch("knowledge_activation.candidate",
                side_effect=lambda root,st:(st["execution"]["project_knowledge"],st["workflow_id"])):
            req={"dispatch_id":"failed-planner","baseline":self.evidence("failed-baseline",capture_v2_baseline(self.root)),
                 "planned_paths":[self.source],"control_paths":[plan]}
            window=publish("declare-plan-controls",req)["window"]
            recovery={"window":window,"reason":"reviewed fixture recovery"}
            with self.assertRaisesRegex(CheckError,"independent signed cessation"):
                publish("recover-plan-controls",recovery)
            def event(phase,value):
                ref=native_ref(self.workflow,window,phase)
                return {"ref":ref,"sha256":self.save(ref,value)}
            a=event("admitted",{"contract":"knowledge-plan-control-admission/v1","workflow_id":self.workflow,
                    "window":window,"dispatch_id":"failed-planner","owner":owner,"state":"PLANNING",
                    "role":"planner","tool_call_id":"fixture-call","index":0})
            s=event("started",{"contract":"knowledge-plan-control-start/v1","admission":a,
                    "child_id":"fixture-child","session_sha256":"b"*64})
            event("terminal",{"contract":"knowledge-plan-control-terminal/v1","admission":a,"started":s,
                    "child_id":"fixture-child","session_sha256":"b"*64,"status":"failed"})
            self.ws.write(plan,"# partial")
            with self.assertRaisesRegex(CheckError,"Restore exact"):
                publish("recover-plan-controls",recovery)
            (self.root/plan).unlink()
            marker=self.folder+"core-parent-live.json"
            self.save(marker,{"contract":"knowledge-core-parent/v1","workflow_id":self.workflow,"owner":owner,
                "state":"PLANNING","role":"planner","claim":None,"boundary":None,"call_id":"fixture-call",
                "id":"fixture-child","session_sha256":"b"*64})
            # Simulate a process failure after immutable marker retention
            # and unlink, before the state replacement. The next CAS must
            # preserve the same retired marker rather than lose its identity.
            with patch("knowledge_activation.replace_locked",side_effect=OSError("fixture CAS failure")):
                with self.assertRaisesRegex(OSError,"fixture CAS failure"):
                    publish("recover-plan-controls",recovery)
            self.assertFalse((self.root/marker).exists())
            pending=json.loads((self.root/state_ref).read_text())
            self.assertEqual(pending["execution"]["project_knowledge"]["plan_control_window"],window)
            self.assertEqual(publish("recover-plan-controls",recovery)["outcome"],"planner_window_recovered")
            self.assertFalse((self.root/marker).exists())
            current=json.loads((self.root/state_ref).read_text())
            k=current["execution"]["project_knowledge"]
            self.assertNotIn("plan_control_window",k)
            self.assertNotIn("plan_control_registration",k)
            recovered=recovery_history(self.root,current)["failed-planner"]
            self.assertIsNotNone(recovered["retired_parent"])
            self.assertTrue((self.root/recovered["retired_parent"]["ref"]).is_file())
            with self.assertRaisesRegex(CheckError,"cannot be reused"):
                publish("declare-plan-controls",req)
            remove_git_dir(self.root)
            self.assertIn("failed-planner",recovery_history(self.root,current,historical=True))


    def test_b4_signed_unknown_window_recovery(self):
        import base64
        import subprocess
        from unittest.mock import patch
        from knowledge_activation import _publish_update
        from knowledge_lifecycle import BINDING
        from knowledge_plan_controls import recovery_observation,recovery_history
        from workflow_definition import B4_CONTRACT_PROFILE
        from knowledge_bootstrap import canonical_bytes
        keys=json.loads(subprocess.run(["node","-e",
            "const c=require('node:crypto');const k=c.generateKeyPairSync('ed25519');process.stdout.write(JSON.stringify({pub:k.publicKey.export({format:'der',type:'spki'}).toString('base64'),priv:k.privateKey.export({format:'der',type:'pkcs8'}).toString('base64')}));"],
            capture_output=True,text=True,check=True).stdout)
        state,plan=self.new_state()
        state_ref=f".agents/orchestration/runtime/{self.workflow}.json"
        state["execution"]={"project_knowledge":{"contract_profile":B4_CONTRACT_PROFILE,"retry_policy":{},
                                "policy":self.evidence("signed-policy",{})}}
        state["metadata"]={"raw_context":{"agent_outputs":[]}}
        self.save(state_ref,state)
        self.save(BINDING,{"contract":"knowledge-core-session-binding/v1","workflow_id":self.workflow,
                          "state_ref":state_ref,"workspace":str(self.root.resolve()),"session_sha256":"a"*64,
                          "recovery_public_key_sha256":scope.sha256(keys["pub"].encode())})
        def publish(op,req):
            return _publish_update(self.root,state_ref,scope.sha256((self.root/state_ref).read_bytes()),op,req)
        def sign(name,value):
            encoded=base64.b64encode(canonical_bytes(value)).decode("ascii")
            proc=subprocess.run(["node","-e",
                "const c=require('node:crypto'),fs=require('node:fs');const v=JSON.parse(fs.readFileSync(0,'utf8'));const key=c.createPrivateKey({key:Buffer.from(v.key,'base64'),format:'der',type:'pkcs8'});process.stdout.write(c.sign(null,Buffer.from(v.statement,'base64'),key).toString('base64'));"],
                input=json.dumps({"key":keys["priv"],"statement":encoded}),capture_output=True,text=True,check=True)
            return self.evidence(name,{"statement":encoded,"signature":proc.stdout})
        with patch("workflow_definition.CURRENT_DEFINITION_VERSION",6), patch("workflow_definition.B4_PROFILE_WRITER_ENABLED",True), patch("knowledge_activation.candidate",
                side_effect=lambda root,st:(st["execution"]["project_knowledge"],st["workflow_id"])):
            publish("enroll-recovery-authority",{"public_key":keys["pub"]})
            window=publish("declare-plan-controls",{"dispatch_id":"unknown-planner",
                "baseline":self.evidence("unknown-baseline",capture_v2_baseline(self.root)),
                "planned_paths":[self.source],"control_paths":[plan]})["window"]
            current=json.loads((self.root/state_ref).read_text())
            obs=recovery_observation(self.root,current)
            statement={**obs,"all_planner_execution_stopped":True,"restart_prevented":True,
                       "source_evidence":[self.evidence("external-source",{"fixture":"independent observer"})]}
            wrong=sign("wrong-cessation",{**statement,"native_owner":"c"*64})
            req={"window":window,"reason":"reviewed independent cessation"}
            with self.assertRaisesRegex(CheckError,"differs from exact window"):
                publish("recover-plan-controls",{**req,"cessation":wrong})
            proof=sign("correct-cessation",statement)
            self.assertEqual(publish("recover-plan-controls",{**req,"cessation":proof})["outcome"],"planner_window_recovered")
            current=json.loads((self.root/state_ref).read_text(encoding="utf-8"))
            remove_git_dir(self.root)
            self.assertIn("unknown-planner",recovery_history(self.root,current,historical=True))
            (self.root/proof["ref"]).write_text("{}")
            with self.assertRaises(CheckError):
                recovery_history(self.root,current,historical=True)

    def test_b4_profile_mixed_field_matrix(self):
        from workflow_definition import core_contract_profile
        fields=("plan_control_window","plan_control_registration","plan_control_history",
                "plan_control_snapshots","plan_control_recoveries")
        for profile in (None,"knowledge-core/b1-v1","knowledge-core/b2-v1","knowledge-core/b3-v1"):
            k={} if profile is None else {"contract_profile":profile}
            if profile=="knowledge-core/b3-v1":
                k["retry_policy"]={}
            self.assertEqual(core_contract_profile(k),profile)
            for key in fields:
                with self.subTest(profile=profile,key=key),self.assertRaisesRegex(ValueError,"explicit B4"):
                    core_contract_profile({**k,key:None})
        with self.assertRaisesRegex(ValueError,"Unsupported"):
            core_contract_profile({"contract_profile":"knowledge-core/b99-v1"})
