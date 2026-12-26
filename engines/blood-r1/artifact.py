#!/usr/bin/env python3
"""Offline, preactivation Blood R1 artifact control plane.

No execution, installation, network, default routing or fallback. The operator
must obtain expected digest and revision from a separately trusted CI receipt;
the archive cannot authenticate its own origin.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import hmac
import io
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import stat
import struct
import sys
import tarfile
from typing import Iterator

HERE = Path(__file__).resolve().parent
SOURCE_HEAD = "d85f272ac8199e68d6204557e0b4cbd59f2e86f3"
SOURCE_TREE = "a3a5981c18edbfa55f2e9b8468e7e58345dab784"
SOURCE_MANIFEST_SHA256 = "f6df0c33c802e5467b9aeabde6f8055110c79ee91ab40ec20448d68f101f8a17"
PYTHON_REFERENCE = "6bd3407724a76ffb30be891b9e6759911c769186"
BLOOD_TOOLCHAIN_SHA256 = "22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a"
PROVEN_BINARY_SHA256 = "29a94fe3eb52ae44a98796c4aa218e19be5f664a3d1fa085b1c474316eba8ca4"
BINARY = "clinical-compiler-blood"
MANIFEST = "manifest.json"
MAX_BINARY_BYTES = 64 * 1024 * 1024
MAX_MANIFEST_BYTES = 16 * 1024
MAX_ARCHIVE_BYTES = MAX_BINARY_BYTES + 64 * 1024
MAX_PINNED_SOURCE_BYTES = 2 * 1024 * 1024


class ArtifactError(ValueError):
    """A control-plane rejection, never a clinical compiler diagnostic."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked_hex(value: str, length: int, label: str) -> str:
    if re.fullmatch(f"[0-9a-f]{{{length}}}", value) is None:
        raise ArtifactError(f"invalid {label}")
    return value


def _read_fd(fd: int, limit: int, label: str, mode: int | None = None) -> bytes:
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 <= before.st_size <= limit:
            raise ArtifactError(f"{label} is not a bounded regular file")
        if mode is not None and (
            stat.S_IMODE(before.st_mode) != mode or before.st_uid != os.getuid()
        ):
            raise ArtifactError(f"{label} staging permissions differ")
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        if (
            len(data) != before.st_size or len(data) > limit
            or (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            != (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
        ):
            raise ArtifactError(f"{label} changed during read")
        return data


def read_regular(path: Path, limit: int, label: str) -> bytes:
    if not path.is_absolute():
        raise ArtifactError(f"{label} path must be absolute")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        raise ArtifactError(f"cannot open {label} as a regular file") from error
    return _read_fd(fd, limit, label)


def read_staged(dirfd: int, name: str, limit: int, mode: int) -> bytes:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dirfd)
    return _read_fd(fd, limit, name, mode)


def verify_sources() -> None:
    manifest = read_regular(
        HERE / "source-manifest.json", MAX_MANIFEST_BYTES, "pinned source manifest"
    )
    if not hmac.compare_digest(sha256(manifest), SOURCE_MANIFEST_SHA256):
        raise ArtifactError("pinned #31 integration source manifest differs")
    entries = json.loads(manifest)["files"]
    names: set[str] = set()
    for entry in entries:
        relative = entry["path"]
        parts = PurePosixPath(relative).parts
        if relative in names or not parts or parts[0] == "/" or ".." in parts:
            raise ArtifactError("invalid pinned source inventory")
        names.add(relative)
        path = HERE.joinpath(*parts)
        if path.resolve(strict=True) != path:
            raise ArtifactError("pinned source path is not canonical")
        raw = read_regular(path, MAX_PINNED_SOURCE_BYTES, "pinned source")
        if len(raw) != entry["bytes"] or sha256(raw) != entry["sha256"]:
            raise ArtifactError("pinned #31 integration source bytes differ")
    actual = {str(p.relative_to(HERE)) for p in (HERE / "native-r1-candidate").rglob("*.blood")}
    if actual != {n for n in names if n.endswith(".blood")}:
        raise ArtifactError("unexpected Blood source inventory")


def verify_elf(binary: bytes) -> None:
    # Format/architecture sanity, not a claim that a fixture can execute.
    if not 64 <= len(binary) <= MAX_BINARY_BYTES:
        raise ArtifactError("binary size outside staging bounds")
    if binary[:7] != b"\x7fELF\x02\x01\x01":
        raise ArtifactError("expected little-endian ELF64")
    kind, machine, version = struct.unpack_from("<HHI", binary, 16)
    phoff = struct.unpack_from("<Q", binary, 32)[0]
    ehsize, phentsize, phnum = struct.unpack_from("<HHH", binary, 52)
    if (
        kind not in (2, 3) or machine != 62 or version != 1
        or ehsize != 64 or phentsize != 56 or phnum == 0
        or phoff < 64 or phoff + phentsize * phnum > len(binary)
    ):
        raise ArtifactError("expected structurally bounded Linux x86_64 ELF")
    if not hmac.compare_digest(sha256(binary), PROVEN_BINARY_SHA256):
        raise ArtifactError("binary differs from independently verified #31 SHA-256")


def candidate_manifest(revision: str, binary: bytes) -> bytes:
    """Reconstruct expected metadata; don't accept the archive's claims."""
    checked_hex(revision, 40, "integration commit")
    checked_hex(SOURCE_TREE, 40, "reviewed source tree")
    verify_elf(binary)
    data = {
        "schema": 1,
        "artifact_kind": "experimental-staging-candidate",
        "candidate_version": f"0.1.0-portable-r1-staging-{revision[:12]}",
        "clinical_approved": False,
        "contract": "R1-portable-proposed-v1",
        "identity_policy": "strict-A",
        "engine": BINARY,
        "integration_commit": revision,
        "platform": "linux-x86_64-elf64-le",
        "python_reference": PYTHON_REFERENCE,
        "reviewed_source_commit": SOURCE_HEAD,
        "reviewed_source_tree": SOURCE_TREE,
        "source_manifest_sha256": SOURCE_MANIFEST_SHA256,
        "toolchain": {
            "name": "blood",
            "version": "0.0.23",
            "linux_x86_64_archive_sha256": BLOOD_TOOLCHAIN_SHA256,
        },
        "binary": {"name": BINARY, "bytes": len(binary), "sha256": sha256(binary)},
    }
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def canonical_archive(binary: bytes, manifest: bytes) -> bytes:
    if len(binary) > MAX_BINARY_BYTES or not 0 < len(manifest) <= MAX_MANIFEST_BYTES:
        raise ArtifactError("archive members outside staging bounds")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data, mode in ((BINARY, binary, 0o755), (MANIFEST, manifest, 0o644)):
            member = tarfile.TarInfo(name)
            member.type = tarfile.REGTYPE
            member.mode = mode
            member.uid = member.gid = member.mtime = 0
            member.uname = member.gname = ""
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    raw = buffer.getvalue()
    if len(raw) > MAX_ARCHIVE_BYTES:
        raise ArtifactError("archive size outside staging bounds")
    return raw


@dataclass(frozen=True, slots=True)
class Verified:
    revision: str
    archive_sha256: str
    archive_bytes: int
    binary: bytes
    manifest: bytes

    def receipt(self) -> dict[str, object]:
        return {
            "status": "INTEGRITY_VERIFIED_STAGING_ONLY",
            "engine": BINARY,
            "integration_commit": self.revision,
            "archive_sha256": self.archive_sha256,
            "archive_bytes": self.archive_bytes,
            "binary_sha256": sha256(self.binary),
            "manifest_sha256": sha256(self.manifest),
            "platform": "linux-x86_64-elf64-le",
            "clinical_approved": False,
        }


def verify_bytes(raw: bytes, expected_digest: str, revision: str) -> Verified:
    checked_hex(expected_digest, 64, "trusted archive SHA-256")
    checked_hex(revision, 40, "trusted integration commit")
    if not 0 < len(raw) <= MAX_ARCHIVE_BYTES:
        raise ArtifactError("archive size outside staging bounds")
    observed = sha256(raw)
    if not hmac.compare_digest(observed, expected_digest):
        raise ArtifactError("archive digest differs from trusted CI receipt")
    members: list[bytes] = []
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tar:
            for name, limit, mode in (
                (BINARY, MAX_BINARY_BYTES, 0o755), (MANIFEST, MAX_MANIFEST_BYTES, 0o644)
            ):
                member = tar.next()
                if (
                    member is None or member.name != name
                    or member.type != tarfile.REGTYPE or member.linkname
                    or member.pax_headers or member.issparse() or member.mode != mode
                    or member.mtime != 0 or member.uid != 0 or member.gid != 0
                    or not 0 < member.size <= limit
                ):
                    raise ArtifactError("unexpected or unsafe archive member")
                stream = tar.extractfile(member)
                if stream is None:
                    raise ArtifactError("archive member is not readable")
                with stream:
                    data = stream.read(limit + 1)
                if len(data) != member.size:
                    raise ArtifactError("truncated or oversized archive member")
                members.append(data)
            if tar.next() is not None:
                raise ArtifactError("unexpected extra archive member")
    except (tarfile.TarError, OSError, ValueError, EOFError, OverflowError) as error:
        if isinstance(error, ArtifactError):
            raise
        raise ArtifactError("invalid uncompressed USTAR archive") from error
    binary, manifest = members
    expected = candidate_manifest(revision, binary)
    if not hmac.compare_digest(manifest, expected):
        raise ArtifactError("manifest differs from fixed candidate provenance")
    # Reject hidden extended headers, alternate metadata and trailing payloads
    # even if the general-purpose tar parser had ignored them.
    if raw != canonical_archive(binary, expected):
        raise ArtifactError("archive is not exact canonical two-member USTAR")
    return Verified(revision, observed, len(raw), binary, expected)


def verify_archive(path: Path, expected_digest: str, revision: str) -> Verified:
    return verify_bytes(
        read_regular(path, MAX_ARCHIVE_BYTES, "candidate archive"), expected_digest, revision
    )


@contextmanager
def private_parent(path: Path) -> Iterator[int]:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ArtifactError("parent must be an existing absolute non-symlink directory")
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700:
            raise ArtifactError("parent must be owned by this user with mode 0700")
        yield fd
    finally:
        os.close(fd)


def write_new(dirfd: int, name: str, data: bytes, mode: int) -> None:
    # Exclusive failure precedes permission to clean up our own new file.
    fd = os.open(
        name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dirfd
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
    except BaseException:
        os.unlink(name, dir_fd=dirfd)
        raise


def pack(binary_path: Path, revision: str, parent: Path) -> dict[str, object]:
    verify_sources()
    binary = read_regular(binary_path, MAX_BINARY_BYTES, "new native ELF")
    manifest = candidate_manifest(revision, binary)
    raw = canonical_archive(binary, manifest)
    digest = sha256(raw)
    verified = verify_bytes(raw, digest, revision)
    name = f"clinical-compiler-blood-r1-staging-{revision[:12]}-linux-x86_64.tar"
    with private_parent(parent) as fd:
        write_new(fd, name, raw, 0o600)
        try:
            if read_staged(fd, name, MAX_ARCHIVE_BYTES, 0o600) != raw:
                raise ArtifactError("archive readback differs")
            os.fsync(fd)
        except BaseException:
            os.unlink(name, dir_fd=fd)
            raise
    return {**verified.receipt(), "archive": str(parent / name)}


def require_staging_platform() -> None:
    if sys.platform != "linux" or platform.machine().lower() != "x86_64":
        raise ArtifactError("staging supports only Linux x86_64")


def stage(path: Path, digest: str, revision: str, parent: Path) -> dict[str, object]:
    require_staging_platform()
    verified = verify_archive(path, digest, revision)
    name = f"blood-r1-staging-{revision[:12]}"
    with private_parent(parent) as parentfd:
        # Repeated requests refuse existing targets, including symlinks.
        os.mkdir(name, 0o700, dir_fd=parentfd)
        childfd: int | None = None
        created: list[str] = []
        try:
            childfd = os.open(
                name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parentfd
            )
            st = os.fstat(childfd)
            if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700:
                raise ArtifactError("fresh staging directory permissions differ")
            for file, data, mode in (
                (BINARY, verified.binary, 0o500), (MANIFEST, verified.manifest, 0o400)
            ):
                write_new(childfd, file, data, mode)
                created.append(file)
            if (
                read_staged(childfd, BINARY, MAX_BINARY_BYTES, 0o500) != verified.binary
                or read_staged(childfd, MANIFEST, MAX_MANIFEST_BYTES, 0o400) != verified.manifest
            ):
                raise ArtifactError("staged bytes differ")
            os.fsync(childfd)
            os.fsync(parentfd)
        except BaseException:
            try:
                if childfd is not None:
                    for file in reversed(created):
                        os.unlink(file, dir_fd=childfd)
                os.rmdir(name, dir_fd=parentfd)
            except OSError as cleanup_error:
                raise ArtifactError(
                    f"staging failed; incomplete directory {name!r} must not be executed"
                ) from cleanup_error
            raise
        finally:
            if childfd is not None:
                os.close(childfd)
    return {
        **verified.receipt(),
        "status": "PREPARED_PRIVATE_STAGING_NOT_EXECUTED",
        "staged_executable": str(parent / name / BINARY),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("pack", help="Package a newly built, reviewed ELF (CI only)")
    p.add_argument("--binary", type=Path, required=True)
    p.add_argument("--integration-commit", required=True)
    p.add_argument("--output-parent", type=Path, required=True)
    for action in ("verify", "stage"):
        q = sub.add_parser(action)
        q.add_argument("--archive", type=Path, required=True)
        q.add_argument("--expected-sha256", required=True)
        q.add_argument("--expected-commit", required=True)
        if action == "stage":
            q.add_argument("--stage-parent", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "pack":
            result = pack(args.binary, args.integration_commit, args.output_parent)
        elif args.command == "verify":
            result = verify_archive(args.archive, args.expected_sha256, args.expected_commit).receipt()
        else:
            result = stage(args.archive, args.expected_sha256, args.expected_commit, args.stage_parent)
    except (ArtifactError, OSError, UnicodeError) as error:
        reason = str(error) if isinstance(error, ArtifactError) else type(error).__name__
        print(f"candidate-artifact: error: {reason}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
