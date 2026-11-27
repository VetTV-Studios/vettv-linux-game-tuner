"""Timestamped config snapshots with SHA-256 verification and byte-for-byte restore."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable

SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


class BackupError(RuntimeError):
    """Raised when a snapshot cannot be verified or restored."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


@dataclass
class BackupFile:
    src: str
    rel: str
    sha256: str
    size: int
    existed: bool = True

    def as_dict(self) -> dict:
        return {
            "src": self.src,
            "rel": self.rel,
            "sha256": self.sha256,
            "size": self.size,
            "existed": self.existed,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "BackupFile":
        return cls(
            src=str(payload["src"]),
            rel=str(payload["rel"]),
            sha256=str(payload["sha256"]),
            size=int(payload["size"]),
            existed=bool(payload.get("existed", True)),
        )


@dataclass
class BackupManifest:
    id: str
    timestamp: str
    created_at: str
    files: list[BackupFile] = field(default_factory=list)
    note: str = ""
    game_id: str = ""
    root: str = ""

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "created_at": self.created_at,
            "files": [item.as_dict() for item in self.files],
            "note": self.note,
            "game_id": self.game_id,
            "root": self.root,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "BackupManifest":
        return cls(
            id=str(payload["id"]),
            timestamp=str(payload["timestamp"]),
            created_at=str(payload.get("created_at") or payload["timestamp"]),
            files=[BackupFile.from_dict(item) for item in payload.get("files", [])],
            note=str(payload.get("note") or ""),
            game_id=str(payload.get("game_id") or ""),
            root=str(payload.get("root") or ""),
        )


def _rel_for(src: Path, index: int) -> str:
    # Keep a stable, collision-free relative name inside the snapshot.
    safe = SAFE_NAME.sub("_", src.name) or "file"
    parent = SAFE_NAME.sub("_", src.parent.name) or "dir"
    return f"{index:02d}_{parent}_{safe}"


def snapshot(
    sources: Iterable[Path],
    backup_root: Path,
    *,
    note: str = "",
    game_id: str = "",
    clock: datetime | None = None,
) -> BackupManifest:
    """Copy each existing (or remember each missing) source into a new snapshot."""
    now = clock or datetime.now().astimezone()
    stamp = now.strftime("%Y%m%dT%H%M%S")
    # Disambiguate if two snapshots land in the same second.
    dest = backup_root / stamp
    suffix = 1
    while dest.exists():
        suffix += 1
        dest = backup_root / f"{stamp}-{suffix}"
    files_dir = dest / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    items: list[BackupFile] = []
    for index, src in enumerate(sources):
        src = Path(src)
        rel = _rel_for(src, index)
        dest_file = files_dir / rel
        if src.is_file():
            data = src.read_bytes()
            dest_file.write_bytes(data)
            digest = sha256_bytes(data)
            if sha256_file(dest_file) != digest:
                raise BackupError(f"snapshot failed sha256 verification for {src}")
            items.append(BackupFile(src=str(src), rel=rel, sha256=digest, size=len(data), existed=True))
        else:
            # Record that the file did not exist so restore can delete a later create.
            items.append(BackupFile(src=str(src), rel=rel, sha256="", size=0, existed=False))

    manifest = BackupManifest(
        id=dest.name,
        timestamp=stamp if suffix == 1 else dest.name,
        created_at=now.isoformat(timespec="seconds"),
        files=items,
        note=note,
        game_id=game_id,
        root=str(dest),
    )
    manifest_path = dest / "manifest.json"
    manifest_path.write_text(json.dumps(manifest.as_dict(), indent=2) + "\n", encoding="utf-8")
    verify_snapshot(manifest)
    return manifest


def manifest_path(backup_dir: Path) -> Path:
    return Path(backup_dir) / "manifest.json"


def load_manifest(backup_dir: Path) -> BackupManifest:
    path = manifest_path(backup_dir)
    if not path.is_file():
        raise BackupError(f"no manifest in {backup_dir}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    manifest = BackupManifest.from_dict(payload)
    manifest.root = str(Path(backup_dir))
    return manifest


def verify_snapshot(manifest: BackupManifest) -> None:
    root = Path(manifest.root)
    for item in manifest.files:
        if not item.existed:
            continue
        path = root / "files" / item.rel
        if not path.is_file():
            raise BackupError(f"missing snapshot file {path}")
        digest = sha256_file(path)
        if digest != item.sha256:
            raise BackupError(f"sha256 mismatch for {item.src}: expected {item.sha256}, got {digest}")


def restore(manifest: BackupManifest, *, verify_before: bool = True) -> list[Path]:
    """Restore every recorded file to the exact original bytes.

    Files that did not exist at snapshot time are removed if they were created
    later. Returns the list of paths that were written or removed.
    """
    if verify_before:
        verify_snapshot(manifest)
    touched: list[Path] = []
    root = Path(manifest.root)
    for item in manifest.files:
        dest = Path(item.src)
        if not item.existed:
            if dest.is_file():
                dest.unlink()
                touched.append(dest)
            continue
        data = (root / "files" / item.rel).read_bytes()
        digest = sha256_bytes(data)
        if digest != item.sha256:
            raise BackupError(f"refusing to restore corrupted snapshot bytes for {item.src}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        written = sha256_file(dest)
        if written != item.sha256:
            raise BackupError(f"restore sha256 mismatch for {item.src}: expected {item.sha256}, got {written}")
        # Byte-for-byte: compare the full blob, not just the hash.
        if dest.read_bytes() != data:
            raise BackupError(f"restore was not byte-for-byte for {item.src}")
        touched.append(dest)
    return touched


def list_backups(backup_root: Path) -> list[BackupManifest]:
    if not backup_root.is_dir():
        return []
    manifests: list[BackupManifest] = []
    for child in sorted(backup_root.iterdir(), reverse=True):
        if child.is_dir() and (child / "manifest.json").is_file():
            try:
                manifests.append(load_manifest(child))
            except (BackupError, json.JSONDecodeError, KeyError, TypeError):
                continue
    return manifests
