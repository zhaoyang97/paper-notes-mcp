"""Package a verified release-build generation into a .tar.gz and .sha256 pair."""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
import tarfile
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

if __package__:
    from .release_corpus import (
        load_manifest,
        require_directory,
        require_label,
        require_regular,
        sha256_file,
    )
else:
    from release_corpus import (
        load_manifest,
        require_directory,
        require_label,
        require_regular,
        sha256_file,
    )

REPO_ROOT = Path(__file__).resolve().parent.parent


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus-dir", type=Path, required=True, help="Root of an explicit release build")
    p.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "dist",
        help="Directory where the .tar.gz archive and .sha256 checksum will be written.",
    )
    p.add_argument(
        "--tag",
        default=date.today().isoformat(),
        help="Version or date suffix used in the archive name (e.g. 2026-12-11 or v0.2.0).",
    )
    return p.parse_args()


class _HashReader:
    def __init__(self, stream: BinaryIO) -> None:
        self.stream = stream
        self.digest = hashlib.sha256()

    def read(self, size: int) -> bytes:
        chunk = self.stream.read(size)
        self.digest.update(chunk)
        return chunk


def _add_file(tf: tarfile.TarFile, name: str, path: Path, expected: str | None = None) -> None:
    require_regular(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"Expected a regular file without links: {path}")
        member = tarfile.TarInfo(name)
        member.size = info.st_size
        reader = _HashReader(stream)
        tf.addfile(member, reader)
        # Verify the exact bytes that entered the archive, not a separate read.
        if stream.read(1) or (expected is not None and reader.digest.hexdigest() != expected):
            raise ValueError(f"Release payload SHA-256 mismatch: {name}")


def pack_corpus(corpus_dir: Path, out_dir: Path, tag: str) -> tuple[Path, Path]:
    require_label(tag, "archive tag")
    sys.path.insert(0, str(REPO_ROOT / "src"))
    from paper_notes_mcp.services.corpus_layout import CURRENT, active_generation
    from paper_notes_mcp.services.corpus_validation import validate_corpus

    require_directory(corpus_dir)
    root = corpus_dir.resolve()
    pointer = root / CURRENT
    if not pointer.exists() and not pointer.is_symlink():
        raise ValueError("Packing requires an active release generation, not a flat corpus")
    require_regular(pointer)
    active = active_generation(root)
    paths, hashes = load_manifest(active)
    validate_corpus(active, require_bilingual_mirrors=True)
    if out_dir.resolve().is_relative_to(root):
        raise ValueError("Archive output directory must be outside the corpus")

    out_dir.mkdir(parents=True, exist_ok=True)
    archive_name = f"paper-notes-corpus-{tag}.tar.gz"
    archive_path = out_dir / archive_name
    sha_path = out_dir / f"{archive_name}.sha256"
    with TemporaryDirectory(prefix=".pack-", dir=out_dir) as temporary:
        archive = Path(temporary) / archive_name
        checksum = Path(temporary) / sha_path.name
        with tarfile.open(archive, "w:gz") as tf:
            for name, path in paths.items():
                _add_file(tf, name, path, hashes[name])
            if (license_data := REPO_ROOT / "LICENSE-DATA").is_file():
                _add_file(tf, "LICENSE-DATA", license_data)
        checksum.write_text(f"{sha256_file(archive)}  {archive_name}\n", encoding="utf-8")
        archive.replace(archive_path)
        checksum.replace(sha_path)
    return archive_path, sha_path


def main() -> None:
    args = parse_args()
    archive_path, sha_path = pack_corpus(args.corpus_dir, args.out_dir, args.tag)
    size_mb = archive_path.stat().st_size / (1024 * 1024)
    print(f"Packed {archive_path.name} ({size_mb:.1f} MiB)")
    print(f"Checksum written to {sha_path.name}")


if __name__ == "__main__":
    main()
