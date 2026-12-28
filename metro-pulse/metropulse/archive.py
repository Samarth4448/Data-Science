"""Content-addressed raw cache. Warehouse manifest, not a mutable pointer, selects a version."""
from pathlib import Path
import os
import re
import shutil
import tempfile
from collections.abc import Callable
from .pipeline import fetch, hash_file

_SHA = re.compile(r"^[0-9a-f]{64}$")
_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")

class RawArchive:
    def __init__(self, raw: Path):
        self.raw = Path(raw)

    def folder(self, name: str) -> Path:
        if not _NAME.fullmatch(name) or name in (".", ".."):
            raise ValueError("Invalid source name")
        return self.raw / ".versions" / name

    def get(self, name: str, sha: str) -> Path:
        if not _SHA.fullmatch(sha):
            raise ValueError("Invalid SHA-256 version")
        path = self.folder(name) / sha
        if not path.is_file():
            raise FileNotFoundError(f"Archived version missing: {name} {sha}")
        if hash_file(path) != sha:
            raise ValueError(f"Archived checksum mismatch: {name} {sha}")
        return path

    def versions(self, name: str) -> list[str]:
        folder = self.folder(name)
        return sorted(p.name for p in folder.iterdir()
                      if p.is_file() and _SHA.fullmatch(p.name)) if folder.exists() else []

    def _stage(self, name: str, writer: Callable[[Path], None], validator: Callable[[Path], None]) -> Path:
        folder = self.folder(name)
        folder.mkdir(parents=True, exist_ok=True)
        fd, filename = tempfile.mkstemp(prefix=".staging-", dir=folder)
        os.close(fd)
        tmp = Path(filename)
        try:
            writer(tmp)
            if tmp.stat().st_size == 0:
                raise ValueError("Empty source file")
            sha = hash_file(tmp)
            validator(tmp)
            if hash_file(tmp) != sha:
                raise ValueError("Source changed during validation")
            with tmp.open("rb") as handle:
                os.fsync(handle.fileno())
            target = folder / sha
            # Publish complete verified bytes once, never overwrite historical versions.
            try:
                os.link(tmp, target)
            except FileExistsError:
                pass
            return self.get(name, sha)
        finally:
            tmp.unlink(missing_ok=True)

    def import_local(self, name: str, validator: Callable[[Path], None]) -> Path:
        legacy = self.raw / name
        return self._stage(name, lambda p: shutil.copyfile(legacy, p), validator)

    def download(self, name: str, url: str, validator: Callable[[Path], None]) -> Path:
        return self._stage(name, lambda p: fetch(url, p, refresh=True), validator)

    def resolve(self, name: str, url: str, validator: Callable[[Path], None],
                *, manifest_sha: str | None = None, version: str | None = None,
                offline: bool = False, refresh: bool = False) -> Path:
        if offline and refresh:
            raise ValueError("Cannot refresh in offline mode")
        if version is not None:
            if refresh:
                raise ValueError("Cannot refresh and pin a source version")
            return self.get(name, version)
        if refresh:
            return self.download(name, url, validator)
        # Upgrade older warehouses only if their legacy cache actually matches the ledger.
        if manifest_sha is not None:
            if manifest_sha in self.versions(name):
                return self.get(name, manifest_sha)
            legacy = self.raw / name
            if legacy.is_file() and hash_file(legacy) == manifest_sha:
                result = self.import_local(name, validator)
                if result.name != manifest_sha:
                    raise ValueError("Legacy source changed while importing")
                return result
            raise FileNotFoundError(f"Warehouse-pinned version unavailable: {name} {manifest_sha}; restore matching bytes")
        versions = self.versions(name)
        if len(versions) == 1:
            return self.get(name, versions[0])
        if len(versions) > 1:
            raise ValueError(f"Multiple archived versions for {name}; explicitly pin one")
        if (self.raw / name).is_file():
            return self.import_local(name, validator)
        if offline:
            raise FileNotFoundError(f"No offline source: {name}")
        return self.download(name, url, validator)
