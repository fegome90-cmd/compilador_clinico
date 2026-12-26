"""Extract only exact verified official compiler archives into fresh scratch."""
from pathlib import Path, PurePosixPath
import hashlib
import sys
import tarfile


def validate_members(items):
    members = []
    seen = set()
    total = 0
    for item in items:
        p = PurePosixPath(item.name)
        if not p.parts or p.is_absolute() or ".." in p.parts or p in seen:
            raise ValueError("unsafe or duplicate archive member")
        if not (item.isdir() or item.isfile()) or item.size < 0:
            raise ValueError("unexpected special archive member")
        seen.add(p)
        members.append(item)
        total += item.size
        if len(members) > 100000 or total > 4 * 1024**3:
            raise ValueError("compiler archive exceeds bound")
    if not members:
        raise ValueError("empty compiler archive")
    return members


def extract(archive: Path, dest: Path, size: int, expected_sha: str) -> None:
    if archive.is_symlink() or not archive.is_file() or archive.stat().st_size != size:
        raise ValueError("archive size or type differs")
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected_sha:
            raise ValueError("archive SHA256 differs")
    with tarfile.open(archive, "r:gz") as tf:
        members = validate_members(tf)
        dest.mkdir(mode=0o700)
        tf.extractall(dest, members=members, filter="data")


if __name__ == "__main__":
    a, d, n, s = sys.argv[1:]
    extract(Path(a), Path(d), int(n), s)
