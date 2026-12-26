"""Actual C ordered-sink boundary probe; compile/run only in future scratch CI."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
from validate import MAGIC, exact_trace, require

DRIVER = """#include <stdint.h>
#include <stdlib.h>
extern void blood_source_probe_b_hit(uint32_t id);
int main(int argc, char **argv) {
    for (int i=1; i<argc; ++i) {
        blood_source_probe_b_hit((uint32_t)strtoul(argv[i],0,10));
    }
    return 0;
}
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cc", type=Path, required=True)
    p.add_argument("--counter", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    a = p.parse_args()
    require(a.cc.is_absolute() and a.cc.is_file() and os.access(a.cc,os.X_OK), "explicit C compiler")
    a.work.mkdir(mode=0o700)
    (a.work/"driver.c").write_text(DRIVER)
    bin = a.work/"sink-driver"
    env={"PATH":os.defpath,"HOME":str(a.work),"LC_ALL":"C","LANG":"C"}
    subprocess.run([str(a.cc),"-std=c11","-Wall","-Wextra","-Werror","-O0",str(a.counter),str(a.work/"driver.c"),"-o",str(bin)],
                   check=True,cwd=a.work,env=env,timeout=60)

    def run(name, ids, path=True, existing=None):
        trace = a.work/name
        if existing is not None:
            trace.write_bytes(existing)
        local = dict(env)
        if path:
            local["BLOOD_SOURCE_PROBE_TRACE"] = str(trace)
        r = subprocess.run([str(bin),*[str(i) for i in ids]],cwd=a.work,env=local,
                           capture_output=True,timeout=5)
        require(r.stdout == r.stderr == b"", "sink unexpectedly emitted output")
        return r.returncode, trace

    code,f = run("ordered",[1,2,4])
    require(code == 0 and exact_trace(f.read_bytes(),[1,2,4],set(range(15))) == [1,2,4],"ordered trace differs")
    code,f = run("duplicate",[1,2,2,4])
    require(code == 0 and exact_trace(f.read_bytes(),[1,2,2,4],set(range(15))) == [1,2,2,4],"duplicate must remain observable")
    try:
        exact_trace(f.read_bytes(),[1,2,4],set(range(15)))
        raise AssertionError("duplicate falsely accepted")
    except ValueError:
        pass
    code,f = run("reorder",[4,2,1])
    require(code == 0 and exact_trace(f.read_bytes(),[4,2,1],set(range(15))) == [4,2,1],"order must remain observable")
    try:
        exact_trace(f.read_bytes(),[1,2,4],set(range(15)))
        raise AssertionError("reorder falsely accepted")
    except ValueError:
        pass
    code,f = run("foreign",[15])
    require(code==125 and f.read_bytes()==MAGIC,"foreign id not refused")
    code,f = run("overflow",[1]*65)
    require(code==125 and exact_trace(f.read_bytes(),[1]*64,set(range(15)))==[1]*64,"overflow not refused")
    code,f = run("stale",[1],existing=b"sentinel")
    require(code==125 and f.read_bytes()==b"sentinel","stale path mutated")
    witness=a.work/"witness"
    witness.write_bytes(b"symlink-target")
    (a.work/"symlink").symlink_to(witness)
    code,_=run("symlink",[1])
    require(code==125 and witness.read_bytes()==b"symlink-target","symlink target mutated")
    code,f=run("missing-env",[1],path=False)
    require(code==125 and not f.exists(),"missing trace path not refused")
    print(json.dumps({"synthetic_ordered_sink_actual_checks":8,"status":"PASS"}))


if __name__=="__main__":
    main()
