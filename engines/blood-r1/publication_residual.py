#!/usr/bin/env python3
"""Synthetic-only residual #22 publication checks; no source rewrite.

Reuse the exact historical #22 typed probe/assertions and current #34 oracle.
The isolated source-probe results are NOT CLI or source coverage claims.
Only explicit --run in a separately approved same-job staging CI may execute
the preverified native binaries. --self-test does not run any native code.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

MAIN = "be29ea42e2496cb5908e6024d07fbe9f43998065"
HISTORY = "ae083123372e8b18b869ad0dbc133a4f8c482166"
PUBLISH = "53bc5dcd650010c9c86c527d3281f896538ccd4a"
ORACLE = "a49d01d3dbc34004a8e0bcd60c231d0f4878c7fb"
CLI = "42c48dcf66287630ea5e76b1d445f36519ad2146"
ELF = "29a94fe3eb52ae44a98796c4aa218e19be5f664a3d1fa085b1c474316eba8ca4"
HIST_PINS = {
    "blood-output/package.blood": "ff66fe3469cd569626ca8df1cd1202059176b296",
    "blood-output/probe.blood": "18be97683381db4365f00454dd4fc85a5999d321",
    "blood-output/publish.blood": PUBLISH,
    "blood-output/test_output.py": "568cbc7a9943e2906b0f70da85038a294746f449",
    "tests/golden/scenarios/pc1_unassessed_fc.document.txt": "b7b8334f339fbd5dc414a31248624be00439e892",
    "tests/golden/scenarios/pc2_assessed_absence_ta.document.txt": "f78fd999defb50983afd07716787a7c2775ab99f",
    "tests/golden/scenarios/standard_mixed.document.txt": "9033a78b4899767b9ee225e6409d7bab3f11d6f4",
}
# One descriptor-bound path test per failure class, not both prior matrices.
FAULTS = (
    ("write", "write:error=ENOSPC:when=1", "Io", False,
     b"clinical-compiler: internal error: OSError: output staging failed\n"),
    ("file-sync", "fsync:error=EIO:when=1", "Sync", False,
     b"clinical-compiler: internal error: OSError: commit failed before publication\n"),
    ("rename", "renameat:error=EIO:when=1", "Rename", False,
     b"clinical-compiler: internal error: OSError: commit failed before publication\n"),
    ("directory-sync", "fsync:error=EIO:when=2", "SyncDir", True,
     b"clinical-compiler: internal error: OSError: directory sync failed after publication\n"),
)

def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, limit=2 * 1024 * 1024):
    require(path.is_file() and not path.is_symlink(), "regular file required")
    require(path.stat().st_size <= limit, "oversized file")
    raw = path.read_bytes()
    require(len(raw) <= limit, "file grew")
    return raw


def pinned(path, expected):
    raw = read(path)
    actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    require(actual == expected, "pinned source drift")
    return raw


def load(path, expected, name):
    pinned(path, expected)
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "source loader absent")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def source_pins(main, history, probe_source=None):
    for path, pin in HIST_PINS.items():
        pinned(history / path, pin)
    golden_dir = history / "tests/golden/scenarios"
    require({p.relative_to(history).as_posix() for p in golden_dir.glob("*.document.txt")}
            == {p for p in HIST_PINS if p.endswith(".document.txt")}, "golden set drift")
    pinned(main / "engines/blood-r1/publication_trace.py", ORACLE)
    pinned(main / "engines/blood-r1/native-r1-candidate/publish.blood", PUBLISH)
    pinned(main / "src/clinical_compiler/cli.py", CLI)
    if probe_source is not None:
        # Same-job build of exactly the old probe and the current identical publisher.
        require({p.name for p in probe_source.glob("*.blood")}
                == {"package.blood", "probe.blood", "publish.blood"}, "probe source inventory drift")
        for name in ("package.blood", "probe.blood", "publish.blood"):
            pinned(probe_source / name, HIST_PINS["blood-output/" + name])


def elf(path):
    require(path.is_absolute() and path.is_file() and not path.is_symlink()
            and 0 < path.stat().st_size < 64 * 1024 * 1024
            and os.access(path, os.X_OK), "invalid native executable")
    raw = read(path, 64 * 1024 * 1024)
    require(raw[:4] == b"\x7fELF", "expected native ELF")
    return sha(raw)


def integrated(candidate, oracle, old, label, initial, inject=None, stage=None,
               published=True, stderr=b""):
    # Every path is owned synthetic scratch. Relative Unicode output also
    # exercises the exact current CLI path normalization (not just the probe).
    with tempfile.TemporaryDirectory(prefix="publication-residual-") as work:
        root = Path(work).resolve()
        source, seed = root / "input.jsonl", root / "seed.json"
        source.write_bytes(oracle.ROW)
        seed.write_bytes(oracle.SEED)
        parent = root / "salida clínica"
        parent.mkdir()
        dest = parent / "documento"
        original = root / "original"
        if initial == "existing":
            dest.write_bytes(oracle.PRIOR)
            dest.chmod(0o644)
            original.hardlink_to(dest)
        elif initial == "symlink":
            original.write_bytes(oracle.PRIOR)
            dest.symlink_to("../original")
        elif initial == "directory":
            dest.mkdir()
        else:
            raise ValueError("invalid residual state")
        before = set(root.rglob("*"))
        old_stat = dest.lstat()
        with tempfile.TemporaryDirectory(prefix="publication-residual-trace-") as traces:
            trace = Path(traces) / "trace"
            # Preserve the historical parser's path/descriptor syntax. No -f:
            # existing oracle rejects any parent spawn or extra exec attempts.
            cmd = ["strace", "-s", "512", "-o", str(trace), "-y", "-xx",
                   "-e", "trace=%file,%process,write,fsync,fdatasync"]
            if inject is not None:
                cmd.extend(["-e", "inject=" + inject])
            cmd.extend([str(candidate), "compile", source.name, "--policy-seed",
                        seed.name, "--output", str(dest.relative_to(root))])
            env = {"PATH": os.defpath, "HOME": work, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
            result = subprocess.run(cmd, cwd=root, env=env, capture_output=True,
                                    timeout=15, check=False)
            raw = read(trace)
            # Historical exact parser is authoritative about annotated path/fd
            # and actual injection target; the current oracle checks process
            # identity/order/state. No new trace grammar or masking.
            text = raw.decode("ascii")
            report = oracle.assess_trace(text)
            require(report["exec_attempts"] == 1 and report["spawn_attempts"] == 0,
                    "unexpected process")
            require(report["injected"] == int(inject is not None), "injection count")
            if inject is not None:
                old.assert_fault_target(text, inject, root, dest, stage)
        require(result.returncode == (70 if stderr else 0) and not result.stdout
                and result.stderr == stderr, "CLI diagnostic drift")
        require(set(root.rglob("*")) == before, "unexpected residual files")
        if published:
            require(dest.is_file() and not dest.is_symlink()
                    and dest.read_bytes() == oracle.DOCUMENT
                    and stat.S_IMODE(dest.stat().st_mode) == 0o600, "published bytes/mode")
            require(len(report["renames"]) == 1, "rename count")
            rename = report["renames"][0]
            require(any(i < rename for i in report["syncs"]), "pre-rename sync")
            if not inject:
                require(any(i > rename for i in report["syncs"]), "post-rename sync")
            if initial == "existing":
                require(dest.stat().st_ino != old_stat.st_ino, "destination inode unchanged")
        elif initial == "existing":
            require(dest.read_bytes() == oracle.PRIOR
                    and dest.stat().st_ino == old_stat.st_ino
                    and stat.S_IMODE(dest.stat().st_mode) == 0o644
                    and not report["renames"], "prior destination changed")
        elif initial == "directory":
            require(dest.is_dir() and not dest.is_symlink()
                    and dest.stat().st_ino == old_stat.st_ino
                    and not report["renames"], "directory changed")
        if initial in ("existing", "symlink"):
            require(original.read_bytes() == oracle.PRIOR, "prior referent changed")
        return {"id": label, "exit": result.returncode, "published": published,
                "descriptor_target_verified": inject is not None, "trace_sha256": sha(raw)}


def self_test(old, oracle):
    # Two targeted synthetic controls prove reusing the old descriptor parser
    # handles the chosen Unicode/relative case and rejects the wrong object.
    root = Path("/tmp/publication-residual-fixture")
    dest = root / "salida clínica/documento"
    staging = dest.with_name(".documento.synthetic.tmp")
    def hx(path):
        return "".join(f"\\x{b:02x}" for b in os.fsencode(path))
    fd = f"5<{hx(staging)}>"
    parent_fd = f"5<{hx(dest.parent)}>"
    opening = f'openat(AT_FDCWD, "{hx(staging)}", O_WRONLY|O_CREAT|O_EXCL, 0600) = {fd}'
    sync = f"fsync({fd}) = 0"
    rename = (f'renameat(AT_FDCWD<{hx(root)}>, "{hx(staging.relative_to(root))}", '
              f'AT_FDCWD<{hx(root)}>, "{hx(dest.relative_to(root))}") = 0')
    fault = f"fsync({parent_fd}) = -1 EIO (Input/output error) (INJECTED)"
    text = "\n".join([opening,sync,rename,fault])
    old.assert_fault_target(text, "fsync:error=EIO:when=2", root, dest, "SyncDir")
    require(oracle.assess_trace(text)["injected"] == 1, "parser did not see injection")
    try:
        old.assert_fault_target(text.replace(fault, fault.replace(parent_fd, fd)),
                                "fsync:error=EIO:when=2", root, dest, "SyncDir")
    except AssertionError:
        pass
    else:
        raise AssertionError("wrong descriptor accepted")
    require(old.assert_probe_stage(b"SyncDir\nInput/output error\n","SyncDir") == b"Input/output error\n",
            "typed stage positive")
    try:
        old.assert_probe_stage(b"Sync\nInput/output error\n","SyncDir")
    except AssertionError:
        pass
    else:
        raise AssertionError("wrong typed stage accepted")
    require(len(FAULTS) == 4 and len({f[2] for f in FAULTS}) == 4, "fault matrix drift")
    return {"status":"STATIC_CONTROLS_PASS", "controls":4, "native":"NOT_RUN",
            "source_coverage_gate":"BLOCKED_UNVERIFIED_SOURCE_MAPPING"}


class ResidualCaseFailure(Exception):
    def __init__(self, case, kind):
        self.case, self.kind = case, kind


def checked(case, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        kind = type(exc).__name__
        raise ResidualCaseFailure(case, kind if kind in
                                  {"AssertionError","ValueError","OSError","TimeoutExpired"} else "OtherError") from None


def run(args, old, oracle):
    # This is not runnable from chat authorization or an arbitrary local shell.
    # A later separate approved CI must supply same-job staged executable and
    # historical source-only probe hashes, never download or trust arbitrary ELF.
    require(os.environ.get("GITHUB_REPOSITORY") == "fegome90-cmd/compilador_clinico"
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("GITHUB_ACTIONS") == "true", "isolated CI required")
    require(not os.environ.get("PYTHONPATH") and not os.environ.get("PYTHONHOME"),
            "reference interpreter environment must be isolated")
    require(args.candidate is not None and args.probe is not None and args.probe_source is not None
            and args.probe_sha is not None, "explicit staged binaries required")
    require(sys.platform.startswith("linux"), "Linux runner required")
    require(elf(args.candidate) == ELF and elf(args.probe) == args.probe_sha
            and args.probe_sha != ELF, "binary pin drift")
    # The historical helper invokes Python's _atomic_write using sys.executable.
    # Verify the module actually installed in that environment, not only the staged file.
    spec = importlib.util.find_spec("clinical_compiler.cli")
    require(spec is not None and spec.origin is not None, "reference Python unavailable")
    pinned(Path(spec.origin), CLI)
    rows = []
    for label, inject, stage, published, stderr in FAULTS:
        rows.append(checked(label, integrated, args.candidate, oracle, old, label, "existing", inject,
                               stage, published, stderr))
    rows.append(checked("symlink-relative-unicode", integrated, args.candidate, oracle, old, "symlink-relative-unicode", "symlink"))
    rows.append(checked("directory-relative-unicode", integrated, args.candidate, oracle, old, "directory-relative-unicode", "directory",
                           published=False, stderr=b"clinical-compiler: internal error: OSError: commit failed before publication\n"))
    # Directly reuse historical OutputTests.compare for source-only typed stages
    # and arbitrary final document bytes. Do not call setUpClass or whole suite.
    # It compares exact payload/errno/typed-stage against unchanged _atomic_write.
    old_test = old.OutputTests()
    old_test.probe = args.probe
    direct = []
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        for label, inject, stage, published, _ in FAULTS:
            checked("typed-"+label, old_test.compare, "existing", published, failure=inject.replace("renameat:", "rename:"), stage=stage)
            direct.append({"id":"typed-"+label,"stage":stage})
        for path in sorted(old.GOLD.glob("*.document.txt")):
            payload = read(path)
            checked(path.name, old_test.compare, "absent", True, document=payload)
            direct.append({"id":path.name,"payload_sha256":sha(payload),"payload_bytes":len(payload)})
        payload = "presión\n".encode() * 10000
        checked("long-utf8", old_test.compare, "existing", True, document=payload)
        direct.append({"id":"long-utf8", "payload_sha256":sha(payload),"payload_bytes":len(payload)})
    source_pins(args.main, args.history, args.probe_source)
    require(elf(args.candidate) == ELF and elf(args.probe) == args.probe_sha, "binary changed")
    require(len(rows) == 6 and len(direct) == 8, "residual matrix incomplete")
    return {"status":"PUBLICATION_RESIDUAL_PASS_SCOPED", "current_main":MAIN,
            "historical_head":HISTORY, "source_blob":PUBLISH, "native_elf_sha256":ELF,
            "direct_probe_elf_sha256":args.probe_sha,
            "integrated_cases":rows, "isolated_source_only":direct,
            "source_coverage_gate":"BLOCKED_UNVERIFIED_SOURCE_MAPPING",
            "prior_pr32_missing":["E_B:true"], "clinical_approved":False}


def main():
    sys.dont_write_bytecode = True
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--main", type=Path, required=True)
    p.add_argument("--history", type=Path, required=True)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--run", action="store_true")
    p.add_argument("--candidate", type=Path)
    p.add_argument("--probe", type=Path)
    p.add_argument("--probe-source", type=Path)
    p.add_argument("--probe-sha")
    args=p.parse_args()
    try:
        source_pins(args.main, args.history, args.probe_source)
        old=load(args.history/"blood-output/test_output.py", HIST_PINS["blood-output/test_output.py"], "historical_output")
        oracle=load(args.main/"engines/blood-r1/publication_trace.py", ORACLE, "pinned_publication_oracle")
        receipt=self_test(old,oracle) if args.self_test else run(args,old,oracle)
        print(json.dumps(receipt,sort_keys=True,separators=(",",":")))
    except ResidualCaseFailure as exc:
        print(json.dumps({"status":"PUBLICATION_RESIDUAL_NOT_PASSED",
                          "case":exc.case,"failure_class":exc.kind,
                          "source_coverage_gate":"BLOCKED_UNVERIFIED_SOURCE_MAPPING"}))
        return 1
    except Exception as exc:
        # Raw outputs/traces stay only in ephemeral fixtures. Do not print error
        # contents, paths or native log even when a synthetic assertion fails.
        print(json.dumps({"status":"PUBLICATION_RESIDUAL_NOT_PASSED",
                          "failure_class":type(exc).__name__ if type(exc).__name__ in
                          {"AssertionError","ValueError","OSError","TimeoutExpired","ModuleNotFoundError"}
                          else "OtherError","source_coverage_gate":"BLOCKED_UNVERIFIED_SOURCE_MAPPING"}))
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
