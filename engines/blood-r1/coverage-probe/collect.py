"""Compare a known instrumented build with the exact native R1 fixture.

Executes only the existing synthetic corpus in a fresh private CI directory.
Coverage results are emitted-IR outcomes, not normative source percentages.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ENGINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENGINE))
import artifact  # noqa: E402
import differential_current as corpus  # noqa: E402
import portable_parity as portable  # noqa: E402
from probe import MAX_EDGES, require, ProbeError  # noqa: E402
from receipts import job_context, verify_link, SOURCE_MANIFEST, SOURCE_COMMIT  # noqa: E402

MAGIC = b"R1COV01\n"


def read_hits(path: Path, count: int) -> set[int]:
    require(0 < count <= MAX_EDGES, "invalid inventory size")
    raw = artifact.read_regular(path, len(MAGIC) + count, "branch probe receipt")
    require(len(raw) == len(MAGIC) + count and raw.startswith(MAGIC), "missing/truncated probe receipt")
    require(all(v in (0, 1) for v in raw[len(MAGIC):]), "invalid hit value")
    require(path.stat().st_mode & 0o777 == 0o600, "probe receipt not private")
    return {i for i, v in enumerate(raw[len(MAGIC):]) if v == 1}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--candidate", required=True, type=Path, help="verified original staged R1 ELF")
    p.add_argument("--instrumented", required=True, type=Path)
    p.add_argument("--inventory", required=True, type=Path)
    p.add_argument("--link-receipt", required=True, type=Path)
    p.add_argument("--expected-link-receipt-sha256", required=True, help="trusted current-job link step output")
    p.add_argument("--report", required=True, type=Path)
    args = p.parse_args()
    job = job_context()
    artifact.verify_sources()
    require(artifact.SOURCE_MANIFEST_SHA256 == SOURCE_MANIFEST and artifact.SOURCE_HEAD == SOURCE_COMMIT, "source pin differs")
    canonical = artifact.read_regular(args.candidate, artifact.MAX_BINARY_BYTES, "verified reference ELF")
    instrumented = artifact.read_regular(args.instrumented, artifact.MAX_BINARY_BYTES, "test-only instrumented ELF")
    artifact.verify_elf(canonical)
    require(instrumented[:7] == b"\x7fELF\x02\x01\x01" and instrumented != canonical, "distinct instrumented ELF required")
    require(os.access(args.candidate, os.X_OK) and os.access(args.instrumented, os.X_OK), "executables required")
    require(args.report.is_absolute() and not args.report.exists(), "new absolute coverage report required")
    raw_inv = artifact.read_regular(args.inventory, 32 * 1024 * 1024, "IR edge inventory")
    raw_receipt = artifact.read_regular(args.link_receipt, 128 * 1024, "trusted link receipt")
    counter = artifact.read_regular(Path(__file__).resolve().parent / "counter.c", 64 * 1024, "measurement counter source")
    inv = verify_link(raw_receipt, args.expected_link_receipt_sha256, raw_inv, instrumented, counter, job)
    count = inv["denominator"]
    env = shutil.which("env", path=os.defpath)
    require(env is not None, "test-only env executable unavailable")
    _, extensions, _ = portable.load_goldens()
    cases = [*corpus.corpus(), *extensions]
    require(len(cases) == 115, "synthetic corpus changed")
    hit: set[int] = set()
    compared = 0
    failures = []
    with tempfile.TemporaryDirectory(prefix="r1-ir-coverage-synthetic-") as tmp:
        root = Path(tmp)
        work, receipts = root / "work", root / "receipts"
        work.mkdir(mode=0o700)
        receipts.mkdir(mode=0o700)
        (work / "seed-dir").mkdir()
        for i, case in enumerate(cases):
            for surface in ("stdout", "existing", "absent"):
                # The same pinned historical harness exercises both, including
                # prior/absent publication effects and exact diagnostics.
                expected = corpus.run_case(case, [str(args.candidate)], None, work, surface)
                record = receipts / f"{i}-{surface}"
                actual = corpus.run_case(case, [env, f"R1COV_COUNTER_PATH={record}", str(args.instrumented)], None, work, surface)
                compared += 1
                if actual != expected or actual.rc == 125:
                    failures.append({"case": case.name, "surface": surface, "reason": "instrumentation changed observable behavior"})
                    continue
                try:
                    hit |= read_hits(record, count)
                except (ProbeError, artifact.ArtifactError, OSError):
                    failures.append({"case": case.name, "surface": surface, "reason": "missing/corrupt coverage receipt"})
    report = {
        "scope": "TEST_ONLY_IR_BRANCH_PROBE_NOT_SOURCE_CERTIFICATION",
        "metric": inv["metric"],
        "source_coverage_gate": "BLOCKED_UNVERIFIED_SOURCE_MAPPING",
        "inventory_sha256": sha(raw_inv),
        "link_receipt_sha256": sha(raw_receipt),
        "measurement_job": job,
        "reference_sha256": sha(canonical),
        "instrumented_sha256": sha(instrumented),
        "compared": compared, "expected_comparisons": 345,
        "observable_failures": failures,
        "measured": len(hit), "denominator": count,
        "ir_percent": 100 * len(hit) / count,
        "unattributed_sites": inv["unattributed_sites"],
        "not_observed_source_files": inv["not_observed_source_files"],
        "uncovered": [e for e in inv["edges"] if e["id"] not in hit],
    }
    with args.report.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=True, indent=2)
        f.write("\n")
    print(json.dumps({k: report[k] for k in ("scope", "source_coverage_gate", "compared", "measured", "denominator", "ir_percent")}))
    return 0 if compared == 345 and not failures else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ProbeError, artifact.ArtifactError, OSError, ValueError) as exc:
        print("COVERAGE_PROBE_BLOCKED:", type(exc).__name__, str(exc), file=sys.stderr)
        raise SystemExit(2)
