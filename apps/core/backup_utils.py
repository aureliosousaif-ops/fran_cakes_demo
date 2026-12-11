"""Utilitários compartilhados entre backup_db e restore_db."""

import gzip
import hashlib
import json
import tarfile
from datetime import datetime
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_log(output_dir: Path, message: str) -> None:
    line = f"{datetime.now().isoformat(timespec='seconds')} {message}\n"
    try:
        with (output_dir / "backup.log").open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass


def create_media_archive(media_root: Path, output_dir: Path, stamp: str) -> Path | None:
    source = Path(media_root)
    if not source.exists() or not any(source.iterdir()):
        return None
    target = output_dir / f"media-{stamp}.tar.gz"
    with tarfile.open(target, "w:gz") as archive:
        archive.add(source, arcname=".", recursive=True)
    return target


def write_manifest(output_dir: Path, stamp: str, engine: str,
                   db_file: Path, media_file: Path | None) -> Path:
    manifest = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "engine": engine,
        "database_file": db_file.name,
        "database_sha256": sha256_file(db_file),
        "media_file": media_file.name if media_file else None,
        "media_sha256": sha256_file(media_file) if media_file else None,
    }
    target = output_dir / f"manifest-{stamp}.json"
    target.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def read_manifest(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_gzip(path: Path) -> bytes:
    with gzip.open(path, "rb") as handle:
        return handle.read()


def prune(output_dir: Path, keep_days: int) -> int:
    """Remove conjuntos de backup mais antigos que ``keep_days`` dias."""
    if keep_days <= 0:
        return 0
    from datetime import timedelta

    import re

    cutoff = datetime.now().date() - timedelta(days=keep_days)
    prefixes = ("fran-", "media-", "manifest-")
    removed = 0
    for path in output_dir.iterdir():
        if not path.name.startswith(prefixes):
            continue
        match = re.search(r"\d{8}-\d{6}", path.name)
        if not match:
            continue
        try:
            file_date = datetime.strptime(match.group(0), "%Y%m%d-%H%M%S").date()
        except ValueError:
            continue
        if file_date < cutoff:
            path.unlink()
            removed += 1
    return removed
