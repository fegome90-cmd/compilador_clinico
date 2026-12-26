"""Structural control-plane tests: synthetic ELF header, never executed."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import gzip
import io
import json
from pathlib import Path
import stat
import struct
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import artifact

REVISION="1"*40
OTHER_REVISION="2"*40
REAL_BINARY_PIN=artifact.PROVEN_BINARY_SHA256


def synthetic_elf() -> bytes:
    # This is NOT a Blood implementation and is intentionally not runnable.
    header=bytearray(64+56)
    header[:7]=b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI",header,16,3,62,1)
    struct.pack_into("<Q",header,32,64)
    struct.pack_into("<HHH",header,52,64,56,1)
    return bytes(header)+b"synthetic structural fixture; never execute"


class ArtifactTests(unittest.TestCase):
    def setUp(self)->None:
        tmp=tempfile.TemporaryDirectory(prefix="blood-package-structural-")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.pack_dir=self.root/"pack";self.stage_dir=self.root/"stage"
        self.pack_dir.mkdir(mode=0o700);self.stage_dir.mkdir(mode=0o700)
        self.binary=synthetic_elf();self.binary_path=self.root/"synthetic-elf"
        self.binary_path.write_bytes(self.binary)
        # Scoped test substitution; production pin has no CLI/env override.
        pin=patch.object(artifact,"PROVEN_BINARY_SHA256",artifact.sha256(self.binary))
        pin.start();self.addCleanup(pin.stop)

    def pack(self)->tuple[Path,str]:
        receipt=artifact.pack(self.binary_path,REVISION,self.pack_dir)
        self.assertEqual(receipt["status"],"INTEGRITY_VERIFIED_STAGING_ONLY")
        self.assertEqual(receipt["integration_commit"],REVISION)
        self.assertFalse(receipt["clinical_approved"])
        return Path(str(receipt["archive"])),str(receipt["archive_sha256"])

    def empty(self)->None:
        self.assertEqual(list(self.stage_dir.iterdir()),[])

    def reject_bytes(self,data:bytes)->None:
        f=self.root/"rejected.tar";f.write_bytes(data)
        with self.assertRaises(artifact.ArtifactError):
            artifact.stage(f,artifact.sha256(data),REVISION,self.stage_dir)
        self.empty()

    def test_pinned_source_inventory(self)->None:
        artifact.verify_sources()

    def test_reproducible_roundtrip_private_stage_no_spawn_or_network(self)->None:
        with patch("subprocess.Popen",side_effect=AssertionError("control plane spawned")),patch("socket.socket",side_effect=AssertionError("control plane connected")):
            path,digest=self.pack()
            other=self.root/"pack-again";other.mkdir(mode=0o700)
            second=artifact.pack(self.binary_path,REVISION,other)
            self.assertEqual(digest,second["archive_sha256"])
            self.assertEqual(path.read_bytes(),Path(str(second["archive"])).read_bytes())
            verified=artifact.verify_archive(path,digest,REVISION)
            self.assertEqual(verified.binary,self.binary)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            result=artifact.stage(path,digest,REVISION,self.stage_dir)
        self.assertEqual(result["status"],"PREPARED_PRIVATE_STAGING_NOT_EXECUTED")
        exe=Path(str(result["staged_executable"]));manifest=exe.parent/artifact.MANIFEST
        self.assertEqual(exe.read_bytes(),self.binary)
        self.assertEqual(stat.S_IMODE(exe.stat().st_mode),0o500)
        self.assertEqual(stat.S_IMODE(exe.parent.stat().st_mode),0o700)
        self.assertEqual(stat.S_IMODE(manifest.stat().st_mode),0o400)
        self.assertEqual(manifest.read_bytes(),verified.manifest)
        self.assertEqual({p.name for p in exe.parent.iterdir()},{artifact.BINARY,artifact.MANIFEST})
        self.assertEqual(json.loads(manifest.read_bytes())["engine"],artifact.BINARY)

    def test_production_pin_refuses_fixture(self)->None:
        with patch.object(artifact,"PROVEN_BINARY_SHA256",REAL_BINARY_PIN):
            with self.assertRaisesRegex(artifact.ArtifactError,"independently verified"):
                artifact.pack(self.binary_path,REVISION,self.pack_dir)
        self.assertEqual(list(self.pack_dir.iterdir()),[])

    def test_missing_symlink_and_wrong_arch_binary(self)->None:
        with self.assertRaises(artifact.ArtifactError):
            artifact.pack(self.root/"missing",REVISION,self.pack_dir)
        alias=self.root/"binary-symlink";alias.symlink_to(self.binary_path)
        with self.assertRaises(artifact.ArtifactError):
            artifact.pack(alias,REVISION,self.pack_dir)
        wrong=bytearray(self.binary);struct.pack_into("<H",wrong,18,183)
        self.binary_path.write_bytes(wrong)
        with patch.object(artifact,"PROVEN_BINARY_SHA256",artifact.sha256(wrong)):
            with self.assertRaisesRegex(artifact.ArtifactError,"x86_64"):
                artifact.pack(self.binary_path,REVISION,self.pack_dir)
        self.assertEqual(list(self.pack_dir.iterdir()),[])

    def test_stale_or_unresolved_provenance_refused(self)->None:
        with patch.object(artifact,"SOURCE_TREE","PENDING"):
            with self.assertRaisesRegex(artifact.ArtifactError,"reviewed source tree"):
                artifact.pack(self.binary_path,REVISION,self.pack_dir)
        self.assertEqual(list(self.pack_dir.iterdir()),[])
        path,digest=self.pack()
        verified=artifact.verify_archive(path,digest,REVISION)
        current=json.loads(verified.manifest)
        self.assertEqual(current["reviewed_source_commit"],"d85f272ac8199e68d6204557e0b4cbd59f2e86f3")
        self.assertEqual(current["python_reference"],"6bd3407724a76ffb30be891b9e6759911c769186")
        self.assertEqual(current["identity_policy"],"strict-A")
        stale={**current,"reviewed_source_commit":"d143172dbacbaa9c645abe3488a9cade1b2fdbf9","python_reference":"36bb1df7096f2e68c3446c0943142d3d2fe90f1f"}
        stale.pop("identity_policy")
        metadata=(json.dumps(stale,sort_keys=True,separators=(",",":"),ensure_ascii=True)+"\n").encode()
        self.reject_bytes(artifact.canonical_archive(self.binary,metadata))

    def test_pack_refuses_overwrite(self)->None:
        f,digest=self.pack();before=f.read_bytes()
        with self.assertRaises(FileExistsError):
            artifact.pack(self.binary_path,REVISION,self.pack_dir)
        self.assertEqual(f.read_bytes(),before);self.assertEqual(artifact.sha256(before),digest)

    def test_wrong_external_digest_revision_missing_and_symlink_archive(self)->None:
        f,digest=self.pack()
        for p,d,r in ((f,"0"*64,REVISION),(f,"bad",REVISION),(f,digest,OTHER_REVISION),(self.root/"missing.tar",digest,REVISION)):
            with self.subTest(digest=d,revision=r,path=p.name):
                with self.assertRaises(artifact.ArtifactError):
                    artifact.stage(p,d,r,self.stage_dir)
                self.empty()
        alias=self.root/"alias.tar";alias.symlink_to(f)
        with self.assertRaises(artifact.ArtifactError):
            artifact.stage(alias,digest,REVISION,self.stage_dir)
        self.empty()

    def test_existing_stage_and_symlink_collision_untouched(self)->None:
        f,digest=self.pack();result=artifact.stage(f,digest,REVISION,self.stage_dir)
        exe=Path(str(result["staged_executable"]))
        with self.assertRaises(FileExistsError):
            artifact.stage(f,digest,REVISION,self.stage_dir)
        self.assertEqual(exe.read_bytes(),self.binary)
        other=self.root/"other";other.mkdir(mode=0o700)
        target=self.root/"unchanged";target.mkdir(mode=0o700)
        witness=target/"witness";witness.write_bytes(b"do not modify")
        link=other/exe.parent.name;link.symlink_to(target,target_is_directory=True)
        with self.assertRaises(FileExistsError):
            artifact.stage(f,digest,REVISION,other)
        self.assertTrue(link.is_symlink());self.assertEqual(witness.read_bytes(),b"do not modify")

    def test_parent_platform_and_permissions(self)->None:
        f,digest=self.pack();alias=self.root/"stage-alias";alias.symlink_to(self.stage_dir,target_is_directory=True)
        with self.assertRaises(artifact.ArtifactError):
            artifact.stage(f,digest,REVISION,alias)
        self.stage_dir.chmod(0o755)
        try:
            with self.assertRaises(artifact.ArtifactError):
                artifact.stage(f,digest,REVISION,self.stage_dir)
        finally:
            self.stage_dir.chmod(0o700)
        with patch.object(artifact.platform,"machine",return_value="aarch64"):
            with self.assertRaises(artifact.ArtifactError):
                artifact.stage(f,digest,REVISION,self.stage_dir)
        self.empty()

    def test_corrupt_compressed_tampered_and_noncanonical_manifest(self)->None:
        f,_=self.pack();raw=f.read_bytes()
        expected=artifact.candidate_manifest(REVISION,self.binary)
        changed=json.loads(expected);changed["clinical_approved"]=True
        wrong=(json.dumps(changed,sort_keys=True,separators=(",",":"))+"\n").encode()
        duplicate=expected.replace(b'"schema":1',b'"schema":1,"schema":1')
        for data in (raw[:-7000],b"not tar",gzip.compress(raw),raw+b"trailing payload",
                     artifact.canonical_archive(self.binary,wrong),
                     artifact.canonical_archive(self.binary,duplicate),
                     artifact.canonical_archive(self.binary+b"tampered",expected)):
            with self.subTest(length=len(data)):self.reject_bytes(data)

    def test_unsafe_members_path_traversal_symlinks_duplicates_pax_and_metadata(self)->None:
        manifest=artifact.candidate_manifest(REVISION,self.binary)
        def member(name,data,mode,kind=tarfile.REGTYPE,link=""):
            info=tarfile.TarInfo(name);info.type=kind;info.linkname=link;info.mode=mode;info.size=len(data)
            return info,data
        b=member(artifact.BINARY,self.binary,0o755);m=member(artifact.MANIFEST,manifest,0o644)
        scenarios=[
            (member("../"+artifact.BINARY,self.binary,0o755),m),
            (member("/"+artifact.BINARY,self.binary,0o755),m),
            (member(artifact.BINARY,b"",0o755,tarfile.SYMTYPE,"../outside"),m),
            (member(artifact.BINARY,b"",0o755,tarfile.LNKTYPE,"../outside"),m),
            (member(artifact.BINARY,b"",0o755,tarfile.DIRTYPE),m),
            (member(artifact.BINARY,b"",0o755,tarfile.CHRTYPE),m),
            (b,b,m),(b,m,member("extra",b"x",0o644)),(m,b),
            (member(artifact.BINARY,self.binary,0o777),m),
        ]
        for entries in scenarios:
            buf=io.BytesIO()
            with tarfile.open(fileobj=buf,mode="w",format=tarfile.USTAR_FORMAT) as t:
                for info,data in entries:t.addfile(info,io.BytesIO(data))
            self.reject_bytes(buf.getvalue())
        buf=io.BytesIO()
        with tarfile.open(fileobj=buf,mode="w",format=tarfile.PAX_FORMAT,pax_headers={"comment":"unwanted"}) as t:
            for info,data in (b,m):t.addfile(info,io.BytesIO(data))
        self.reject_bytes(buf.getvalue())

    def test_size_bounds(self)->None:
        f,digest=self.pack()
        for limit,n in (("MAX_ARCHIVE_BYTES",64),("MAX_MANIFEST_BYTES",4),("MAX_BINARY_BYTES",64)):
            with patch.object(artifact,limit,n):
                with self.assertRaises(artifact.ArtifactError):
                    artifact.stage(f,digest,REVISION,self.stage_dir)
            self.empty()

    def test_stage_failure_cleans_only_own_temporary_dir(self)->None:
        f,digest=self.pack();keep=self.stage_dir/"keep";keep.write_bytes(b"unrelated synthetic")
        original=artifact.write_new
        def fail_manifest(fd,name,data,mode):
            if name==artifact.MANIFEST:raise OSError("synthetic failure")
            original(fd,name,data,mode)
        with patch.object(artifact,"write_new",side_effect=fail_manifest):
            with self.assertRaises(OSError):
                artifact.stage(f,digest,REVISION,self.stage_dir)
        self.assertEqual(list(self.stage_dir.iterdir()),[keep])
        self.assertEqual(keep.read_bytes(),b"unrelated synthetic")

    def test_failed_pack_readback_cleans_only_own_file(self)->None:
        keep=self.pack_dir/"keep";keep.write_bytes(b"untouched")
        with patch.object(artifact,"read_staged",return_value=b"bad readback"):
            with self.assertRaises(artifact.ArtifactError):
                artifact.pack(self.binary_path,REVISION,self.pack_dir)
        self.assertEqual(list(self.pack_dir.iterdir()),[keep]);self.assertEqual(keep.read_bytes(),b"untouched")

    def test_cli_failure_no_success_receipt_or_mutation(self)->None:
        f,_=self.pack();out=io.StringIO();err=io.StringIO()
        with redirect_stdout(out),redirect_stderr(err):
            rc=artifact.main(["stage","--archive",str(f),"--expected-sha256","0"*64,
                "--expected-commit",REVISION,"--stage-parent",str(self.stage_dir)])
        self.assertEqual(rc,2);self.assertEqual(out.getvalue(),"")
        self.assertIn("digest differs",err.getvalue());self.empty()


if __name__=="__main__":
    if sys.platform!="linux" or artifact.platform.machine().lower()!="x86_64":
        raise SystemExit("staging tests require Linux x86_64")
    unittest.main(verbosity=2)
