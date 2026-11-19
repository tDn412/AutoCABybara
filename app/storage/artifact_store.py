"""Local filesystem artifact store.

Stores file bytes indexed by content SHA-256 hash (content-addressable storage).
This ensures immutability and deduplication, consistent with plan section 6:
 - "original file kept in local artifact storage"
 - "preserve UID/hash and historical IDs where possible"
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


class ArtifactStore:
    """Content-addressable local storage for CR file artifacts.

    Files are stored as: <root>/<sha256[:2]>/<sha256[2:4]>/<sha256>.bin
    This avoids filesystem limits on directory entry counts.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path_for(self, sha256: str) -> Path:
        if re.fullmatch(r"[0-9a-fA-F]{64}", sha256) is None:
            raise ValueError(f"Invalid SHA-256 hash: {sha256!r}")
        sha256 = sha256.lower()
        return self.root / sha256[:2] / sha256[2:4] / f"{sha256}.bin"

    def put(self, content: bytes, expected_sha256: str | None = None) -> str:
        """Store content and return its SHA-256 hex digest.

        If expected_sha256 is provided, it is checked against actual hash.
        Operation is idempotent - storing the same bytes again is a no-op.
        """
        actual = hashlib.sha256(content).hexdigest()
        if expected_sha256 and expected_sha256.lower() != actual:
            raise ValueError(
                f"SHA-256 mismatch: expected {expected_sha256}, got {actual}"
            )
        path = self._path_for(actual)
        if path.exists():
            return actual  # Already stored; content-addressable = idempotent
        path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write via temp file
        tmp = None
        try:
            with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as target:
                tmp = Path(target.name)
                target.write(content)
            os.replace(tmp, path)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        return actual

    def get(self, sha256: str) -> bytes | None:
        """Retrieve content by SHA-256 hash, or None if not found."""
        path = self._path_for(sha256)
        return path.read_bytes() if path.exists() else None

    def exists(self, sha256: str) -> bool:
        """Return True if an artifact with this hash is stored."""
        return self._path_for(sha256).exists()

    def delete(self, sha256: str) -> bool:
        """Remove an artifact. Returns True if it existed. Use with caution."""
        path = self._path_for(sha256)
        if path.exists():
            path.unlink()
            return True
        return False

    def verify(self, sha256: str) -> bool:
        """Verify stored content matches its claimed hash."""
        content = self.get(sha256)
        if content is None:
            return False
        actual = hashlib.sha256(content).hexdigest()
        return actual == sha256.lower()
