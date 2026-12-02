"""Operator-console cooperative recovery, not attestation, fencing or a sandbox.

Same-OS callers can deliberately forge records or drive the console. Only the
state CAS publishes authority; unreferenced records remain unauthenticated orphans.
"""
from __future__ import annotations
import argparse
import getpass
import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path

from check_knowledge_targets import CheckError, canonical_digest, digest_bytes, evidence_bytes, strict_json, valid_workflow_id
from knowledge_core import pointer, MUTATION
from knowledge_bootstrap import canonical_bytes
from knowledge_provenance import store
import knowledge_owner_recovery as recovery

LIMIT=("Local cooperative trust does not protect against a same-OS agent or process that deliberately forges declarations, "
       "drives the console, or bypasses guards. It is not external attestation, host fencing or native proof of cessation.")


def now():
    return datetime.now(timezone.utc).isoformat()


class Console:
    def __init__(self):
        if os.name=="nt":
            self.reader=open("CONIN$","r",encoding="utf-8")
            try:
                self.writer=open("CONOUT$","w",encoding="utf-8")
            except BaseException:
                self.reader.close()
                raise
        else:
            self.reader=open("/dev/tty","r",encoding="utf-8")
            try:
                self.writer=open("/dev/tty","w",encoding="utf-8")
            except BaseException:
                self.reader.close()
                raise

    def write_line(self,text):
        self.writer.write(str(text)+"\n")
        self.writer.flush()

    def read_line(self,prompt):
        self.write_line(prompt)
        value=self.reader.readline()
        if not value:
            recovery.reject("Missing operator console confirmation")
        return value.rstrip("\r\n")

    def close(self):
        self.reader.close()
        self.writer.close()


def ask(console,transcript,prompt,expected=None):
    console.write_line(prompt)
    value=console.read_line(prompt)
    if not isinstance(value,str) or not value.strip() or (expected is not None and value!=expected):
        recovery.reject("Wrong or missing typed operator confirmation")
    transcript.append({"prompt":prompt,"answer":value,"at":now()})
    return value


def load(root,workflow):
    ref=recovery.ROOT+workflow+".json"
    raw=evidence_bytes(root,ref)
    state=strict_json(raw,ref,"core_owner_recovery_invalid")
    if state.get("workflow_id")!=workflow:
        recovery.reject("Workflow identity differs from canonical state")
    return ref,raw,state


def classify(root,state,new_owner=None):
    k=state["execution"]["project_knowledge"]
    result={"classification":"blocked","blockers":[],"hints":[],"assurance":recovery.LOCAL,
            "independently_attested":False,"assurance_limit":LIMIT}
    if not k.get("recovery_authority"):
        result.update(classification="not_enrolled_quarantine",blockers=["not_enrolled_quarantine"],
                      hints=["Resume the exact original session or quarantine-and-successor in a separate worktree; never retroactively enroll."])
        return result,None
    a=recovery.lineage_authority(root,state["workflow_id"],k)
    if a["contract"]!=recovery.LOCAL_AUTHORITY:
        result.update(classification="signed_authority",blockers=["signed_authority"],hints=["Use the independent signed owner retirement path."])
        return result,None
    if new_owner is None:
        old=recovery.effective_owner(root,state["workflow_id"],k,recovery.raw_binding(root,state["workflow_id"]))
        # Status without a candidate identity observes blockers without proposing a transfer.
        new_owner="0"*64
        used={old}|{v["old_owner"] for _,v,_ in recovery.transfers(root,state["workflow_id"],k)}
        while new_owner in used:
            new_owner=canonical_digest(new_owner)
    try:
        observation=recovery.observe(root,state,{"new_owner":new_owner})
    except CheckError as exc:
        message=str(exc)
        routes=(("Indexed ordinary","indexed_return_requires_ordinary_reconciliation","Original session reconciles, otherwise quarantine-and-successor."),
                ("indexed_return","indexed_return_requires_ordinary_reconciliation","Original session reconciles, otherwise quarantine-and-successor."),
                ("no-start","known_no_start","Use core-no-start."),("bootstrap lock","bootstrap_lock","Quarantine-and-successor; do not delete retained bootstrap locks."),
                ("planner window","planner_window","Use signed planner-window cessation only."),("partial recovery","partial_recovery","Resolve the exact partial recovery first."),
                ("advisor","advisor_recovery","Resolve advisor checkpoint/enforce separately."),("lock","publication_lock","Use core-recover-lock."),
                ("parent","parent_marker","Use core-recover-parent."),("writer","writer_marker","Use core-recover-writer."),
                ("marker","foreign_marker","Preserve foreign controls; no automatic cleanup."))
        code,hint=next(((code,hint) for fragment,code,hint in routes if fragment.lower() in message.lower()),
                       ("observation_refused","Preserve evidence and use the exact ordinary recovery route or quarantine-and-successor."))
        result.update(blockers=[code],hints=[hint],diagnostic=message)
        return result,None
    delta=False
    if observation["boundary"] is not None:
        b=pointer(root,state["workflow_id"],observation["boundary"])
        delta=b["contract"]==MUTATION and observation["observed_snapshot"]!=pointer(root,state["workflow_id"],b["baseline"])
    result["classification"]="restore_required" if delta else "claimed_transferable" if observation["boundary"] else "idle_transferable"
    result["observation"]=observation
    return result,observation


def main(argv=None,*,console=None):
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="operation",required=True)
    for name in ("status","recover","commit"):
        sub=subs.add_parser(name)
        sub.add_argument("--root",required=True)
        sub.add_argument("--workflow",required=True)
        if name!="commit":
            sub.add_argument("--new-owner",required=name=="recover")
        if name=="recover":
            sub.add_argument("--evidence",action="append",default=[])
        if name=="commit":
            sub.add_argument("--declaration",required=True)
    args=parser.parse_args(argv)
    owned=None
    records=[]
    commit_ref=None
    publication="not_published"
    try:
        root=Path(args.root).resolve(strict=True)
        valid_workflow_id(args.workflow)
        state_ref,raw,state=load(root,args.workflow)
        if args.operation=="status":
            result,_=classify(root,state,args.new_owner)
            print(json.dumps(result))
            return 0
        if console is None:
            try:
                owned=console=Console()
            except OSError as exc:
                print(json.dumps({"error":"Operator console unavailable: "+str(exc),"publication_status":publication}))
                return 2
        if args.operation=="recover":
            status,observation=classify(root,state,args.new_owner)
            if observation is None:
                print(json.dumps(status))
                return 1
            sources=[]
            for ref in args.evidence:
                source={"ref":ref,"sha256":digest_bytes(evidence_bytes(root,ref))}
                pointer(root,args.workflow,source,json=False)
                sources.append(source)
            console.write_line(json.dumps(status))
            transcript=[]
            started=now()
            token=args.workflow+" "+canonical_digest(observation)[:12]
            ask(console,transcript,"Type "+token,token)
            ask(console,transcript,"Type STOPPED: all original main, child and detached execution stopped","STOPPED")
            ask(console,transcript,"Type NO-RESTART: restart prevented","NO-RESTART")
            reason=ask(console,transcript,"Enter reason")
            label=ask(console,transcript,"Enter declared_by label")
            declaration={**observation,"contract":recovery.DECLARATION,"assurance":recovery.LOCAL,"independently_attested":False,
                         "all_execution_stopped":True,"restart_prevented":True,"reason":reason,"operator_evidence":sources,
                         "operator":{"declared_by":label,"os_user":getpass.getuser(),"host":socket.gethostname(),"pid":os.getpid(),
                                     "started_at":started,"declared_at":now()},"transcript":transcript}
            declaration_sha=digest_bytes(canonical_bytes(declaration))
            declaration_ref={"ref":recovery.ROOT+args.workflow+"-evidence/core-operator-retirement-"+declaration_sha+".json",
                             "sha256":declaration_sha}
            if status["classification"]=="restore_required":
                declaration_ref=store(root,args.workflow,"operator-retirement",declaration)
                print(json.dumps({"classification":"restore_required","declaration":declaration_ref,"publication_status":publication,
                                  "assurance":recovery.LOCAL,"independently_attested":False,"hint":"Preserve content, restore exact baseline, then run commit."}))
                return 3
        else:
            ref=args.declaration
            declaration_ref={"ref":ref,"sha256":digest_bytes(evidence_bytes(root,ref))}
            k=state["execution"]["project_knowledge"]
            declaration=recovery.local_declaration(root,args.workflow,k,declaration_ref)
            status,observation=classify(root,state,declaration["new_owner"])
            if observation is None or status["classification"]=="restore_required":
                print(json.dumps({**status,"error":"Commit requires exact original baseline restoration","publication_status":publication}))
                return 1
            expected={**observation,"contract":recovery.DECLARATION}
            expected["observed_snapshot"]=declaration["observed_snapshot"]
            if any(declaration[key]!=value for key,value in expected.items()):
                recovery.reject("Declaration differs from current exact observation")
        transcript=[]
        token=args.workflow+" "+declaration_ref["sha256"][:12]
        ask(console,transcript,"Commit: type "+token,token)
        if args.operation=="recover":
            declaration_ref=store(root,args.workflow,"operator-retirement",declaration)
        records.append(declaration_ref)
        commit={"contract":recovery.COMMIT,"workflow_id":args.workflow,"authority":declaration["authority"],"declaration":declaration_ref,
                "assurance":recovery.LOCAL,"independently_attested":False,"transcript":transcript,"committed_at":now()}
        commit_ref=store(root,args.workflow,"operator-commit",commit)
        records.append(commit_ref)
        publication="unknown"
        result=recovery.publish(root,state_ref,declaration["state_sha256"],"recover-owner",{"retirement":commit_ref},_operator=recovery._OPERATOR_COMMIT)
        publication="committed"
        print(json.dumps({**result,"retirement":commit_ref,"declaration":declaration_ref,"assurance":recovery.LOCAL,"independently_attested":False}))
        return 0
    except (CheckError,OSError,ValueError,KeyError,TypeError) as exc:
        reconciliation=None
        if commit_ref is not None:
            try:
                _,_,durable=load(root,args.workflow)
                reconciliation=recovery.reconcile_retirement(root,durable,commit_ref)
                publication=reconciliation["publication_status"]
            except (CheckError,OSError,ValueError,KeyError,TypeError,AttributeError):
                publication="unknown"
        output={"error":str(exc),"publication_status":publication,"assurance":recovery.LOCAL,"independently_attested":False,
                "retry_safe":False}
        if reconciliation is not None:
            output["retirement_reconciliation"]=reconciliation
        if publication=="not_published":
            output["orphans"]=records
        elif publication=="committed":
            output.update(retirement=commit_ref,cleanup_pending=None,
                          hint=("Re-read durable state and run exact recover-owner-cleanup; never roll back."
                                if reconciliation["cleanup_eligible"] else
                                "Transfer committed but workflow advanced; do not clean current controls or roll back."))
        else:
            output.update(records=records,hint="Reconcile owner_transfers and state SHA before retry or cleanup.")
        print(json.dumps(output))
        return 0 if publication=="committed" else 1
    finally:
        if owned is not None:
            owned.close()


if __name__=="__main__":
    raise SystemExit(main())
