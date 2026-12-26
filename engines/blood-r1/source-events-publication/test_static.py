"""Offline static and local C sink controls; never a substitute for native Blood execution."""
from __future__ import annotations
import argparse, json, os, subprocess, tempfile, unittest
from pathlib import Path
import prepare, measure

class StaticControls(unittest.TestCase):
    def test_map(self):
        self.assertEqual(len(prepare.OUTCOME_IDS),10)
        self.assertEqual(set().union(*map(set,prepare.EXPECTED.values())),set(range(11)))
        self.assertEqual(prepare.EXPECTED["create-missing-parent"],[0])
        self.assertEqual(prepare.EXPECTED["write:error=ENOSPC:when=1"],[1,2,4,6,7])
        self.assertEqual(sum(not v for v in prepare.EXPECTED.values()),5)
    def test_exact_replay(self):
        s=(CANDIDATE/"native-r1-candidate/publish.blood").read_text()
        anchors,spans,edits,rewritten=prepare.rewrite(s)
        self.assertEqual(spans["CREATE"],(324,364));self.assertEqual(spans["WRITE"],(430,477));self.assertEqual(spans["COMMIT"],(661,724))
        self.assertEqual(prepare.replay(s,edits),rewritten)
        self.assertEqual(rewritten.count("SourceProbeSink.hit("),11)
        self.assertEqual(rewritten.count("AtomicFile.abort(move staged)"),1)
        self.assertEqual(rewritten.count("AtomicFile.commit_durable_staged(move staged, .Stable)?"),1)
        self.assertEqual(rewritten.count("AtomicFile.create(path, 384u32)?"),1)
        self.assertEqual(rewritten.count("AtomicFile.write_all(staged, document)?"),1)
        with self.assertRaises(ValueError):prepare.rewrite(s+"\n")
        with self.assertRaises(ValueError):prepare.replay(s,[(2,5,"x"),(4,8,"y")])
    def test_syscall_parser(self):
        a='12 write(3, "hello", 5) = 5\n12 fsync(3) = -1 EIO (Input/output error) (INJECTED)\n'
        b='42 openat(AT_FDCWD, "/private-sink", O_WRONLY|O_CREAT, 0600) = 6\n42 pwrite64(6, "events", 6, 0) = 6\n42 write(4, "hello", 5) = 5\n42 fsync(4) = -1 EIO (Input/output error) (INJECTED)\n'
        self.assertEqual(measure.trace_signature(a),measure.trace_signature(b))
        self.assertNotEqual(measure.trace_signature(a),measure.trace_signature(a.replace("INJECTED","other")))
        with self.assertRaises(ValueError):measure.trace_signature("1 write(3, 0x1, 5 <unfinished ...>\n")
    def test_mutation_signature_exact_event_and_canonical_stage(self):
        # Frozen oracle classification; literal local strace rows only, no trace execution.
        oracle=measure.load(CANDIDATE/"publication_trace.py","control_oracle",prepare.ORACLE)
        root_a=Path("/tmp/r1-native-synthetic-orig");root_b=Path("/tmp/r1-native-synthetic-inst")
        target_a=root_a/"out/record.txt";target_b=root_b/"out/record.txt";event=Path("/tmp/events-x/event-0")
        def normal(root,pid,nonce,fd):
            s=f"{root}/out/.record.txt.blood-tmp-{pid}-{nonce}"
            return f'{pid} openat(AT_FDCWD, "{s}", O_WRONLY|O_CREAT|O_EXCL, 0600) = {fd}\n{pid} renameat(AT_FDCWD, "{s}", AT_FDCWD, "{root}/out/record.txt") = -1 EIO (Input/output error) (INJECTED)\n{pid} unlinkat(AT_FDCWD, "{s}", 0) = 0\n'
        a=normal(root_a,123,42,3); b=normal(root_b,567,99,4)
        opened=f'567 openat(AT_FDCWD, "{event}", O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC, 0600) = 6\n'
        # Insert sink exactly after staging open. Different FDs/pids/nonces are not new operations.
        def insert(x,y): i=x.index("\n")+1;return x[:i]+y+x[i:]
        baseline,no=measure.mutation_signature(a,root_a,target_a,None,oracle)
        instrumented,proof=measure.mutation_signature(insert(b,opened),root_b,target_b,event,oracle)
        self.assertEqual(baseline,instrumented);self.assertIsNone(no)
        self.assertEqual(proof["path"],"$EVENT_EXACT");self.assertEqual(proof["mode"],"0600")
        self.assertEqual(len(baseline),3)
        self.assertEqual(oracle.assess_trace(insert(b,opened))["mutation_attempts"],4)
        # All substitutions retain the same scalar mutation count but cannot pass equivalence.
        for altered in (
            b.replace(".record.txt.blood-tmp-567-99","different-file"),
            b.replace("unlinkat(AT_FDCWD, ","rmdir(").replace('", 0) = 0','") = 0'),
            b.replace("O_CREAT|O_EXCL, 0600","O_CREAT|O_EXCL, 0644"),
            b.replace("EIO (Input/output error)","ENOSPC (No space left on device)"),
            b.replace("(INJECTED)",""),
            b.replace('unlinkat(AT_FDCWD, "'+str(root_b)+'/out/.record.txt.blood-tmp-567-99','unlinkat(AT_FDCWD, "'+str(root_b)+'/out/.record.txt.blood-tmp-567-100'),
        ):
            altered=insert(altered,opened)
            self.assertEqual(oracle.assess_trace(altered)["mutation_attempts"],4)
            actual,_=measure.mutation_signature(altered,root_b,target_b,event,oracle)
            self.assertNotEqual(actual,baseline)
        # Extra open to wrong path is counted but never excluded.
        fake=opened.replace(str(event),"/tmp/events-x/wrong")
        extra,proof=measure.mutation_signature(insert(b,fake),root_b,target_b,event,oracle)
        self.assertIsNone(proof);self.assertEqual(len(extra),4);self.assertNotEqual(extra,baseline)
        for bad in (opened+opened,opened.replace("0600","0644"),
                    opened.replace("O_EXCL|",""),opened.replace("= 6","= -1 EIO (INJECTED)"),
                    opened.replace('O_CREAT|','O_TRUNC|O_CREAT|')):
            with self.assertRaises(ValueError):measure.mutation_signature(insert(b,bad),root_b,target_b,event,oracle)
        with self.assertRaises(ValueError):measure.mutation_signature(b.replace("blood-tmp-567","blood-tmp-555"),root_b,target_b,None,oracle)
        with self.assertRaises(ValueError):measure.mutation_signature('567 unlinkat(5, "record.txt", 0) = 0\n',root_b,target_b,None,oracle)
        with self.assertRaises(ValueError):measure.mutation_signature('567 ftruncate(7, 0) = 0\n',root_b,target_b,None,oracle)
    def test_prepare_exact(self):
        with tempfile.TemporaryDirectory() as p:
            root=Path(p)/"stage"
            report=prepare.prepare(CANDIDATE,B2,root)
            self.assertEqual(len(report["original"]),19);self.assertEqual(len(report["instrumented"]),20)
            self.assertEqual(report["native_status"],"NOT_RUN")
            self.assertEqual({n for n,v in report["original"].items() if report["instrumented"][n]!=v},{"main.blood","package.blood","publish.blood"})
            self.assertEqual(prepare.blob((root/"original/publish.blood").read_bytes()),prepare.PUBLISH)
    def test_compare_rejects_mutation(self):
        from copy import deepcopy
        bare=[];inst=[]
        cases=[(initial,label) for initial in ("existing","absent") for label in prepare.EXPECTED if label!="create-missing-parent"]+[("missing-parent","create-missing-parent")]
        for initial,label in cases:
            a={"case":label,"initial":initial,"behavior":{"mutations":[]},"event_open":None,"oracle":{"mutation_attempts":0,"renames":[],"syncs":[],"published":False},"ids":None,"event_sha256":None}
            b=deepcopy(a);b["ids"]=prepare.EXPECTED[label];b["event_sha256"]="synthetic" if b["ids"] else None;b["oracle"]["mutation_attempts"]+=int(bool(b["ids"]))
            if b["ids"]: b["event_open"]={"op":"openat","path":"$EVENT_EXACT","flags":sorted(measure.EVENT_FLAGS),"mode":"0600","rc":"FD_OPENED","errno":None,"injected":False}
            bare.append(a);inst.append(b)
        self.assertEqual(measure.compare(bare,inst)["source_decision_observed"],10)
        # Regression: replace one mutation by different path/class, leave counts equal.
        a=bare[0];b=inst[0]
        a["behavior"]["mutations"]=[{"op":"openat","args":["AT_FDCWD","$ROOT/out/.record.txt.blood-tmp-$ID0","O_WRONLY|O_CREAT|O_EXCL","0600"],"rc":"FD_OPENED","errno":None,"injected":False}]
        b["behavior"]["mutations"]=deepcopy(a["behavior"]["mutations"])
        a["oracle"]["mutation_attempts"]+=1;b["oracle"]["mutation_attempts"]+=1
        self.assertEqual(measure.compare(bare,inst)["source_decision_observed"],10)
        b["behavior"]["mutations"][0]["args"][1]="$ROOT/out/wrong"
        self.assertEqual(b["oracle"]["mutation_attempts"],a["oracle"]["mutation_attempts"]+1)
        with self.assertRaises(ValueError): measure.compare(bare,inst)
        b["behavior"]["mutations"]=deepcopy(a["behavior"]["mutations"])
        b["behavior"]["mutations"][0]["op"]="creat"
        with self.assertRaises(ValueError): measure.compare(bare,inst)
        b["behavior"]["mutations"]=deepcopy(a["behavior"]["mutations"])
        proof=b["event_open"];b["event_open"]=None
        with self.assertRaises(ValueError): measure.compare(bare,inst)
        b["event_open"]=proof;b["oracle"]["mutation_attempts"]+=1
        with self.assertRaises(ValueError): measure.compare(bare,inst)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--b2",type=Path,required=True);args=p.parse_args();CANDIDATE=args.candidate;B2=args.b2
    import sys;sys.argv=[sys.argv[0]];unittest.main()
