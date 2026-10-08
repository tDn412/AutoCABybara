"""Tests for the content-addressable artifact store (M3)."""
from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.storage.artifact_store import ArtifactStore


@pytest.fixture
def store(tmp_path: Path) -> ArtifactStore:
    return ArtifactStore(tmp_path / "artifacts")


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def test_put_and_get_content(store: ArtifactStore) -> None:
    content = b"Hello, AutoCAB artifact storage!"
    digest = store.put(content)
    assert digest == _sha256(content)
    retrieved = store.get(digest)
    assert retrieved == content


def test_put_is_idempotent(store: ArtifactStore) -> None:
    """Storing the same bytes twice should not raise and returns same hash."""
    content = b"idempotent content"
    digest1 = store.put(content)
    digest2 = store.put(content)
    assert digest1 == digest2


def test_get_missing_returns_none(store: ArtifactStore) -> None:
    fake_hash = "a" * 64
    assert store.get(fake_hash) is None


def test_exists_true_after_put(store: ArtifactStore) -> None:
    content = b"exists test"
    digest = store.put(content)
    assert store.exists(digest) is True


def test_exists_false_for_missing(store: ArtifactStore) -> None:
    assert store.exists("b" * 64) is False


def test_verify_valid_content(store: ArtifactStore) -> None:
    content = b"verify me"
    digest = store.put(content)
    assert store.verify(digest) is True


def test_verify_missing_content_false(store: ArtifactStore) -> None:
    assert store.verify("c" * 64) is False


def test_put_rejects_wrong_expected_hash(store: ArtifactStore) -> None:
    content = b"content with hash check"
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        store.put(content, expected_sha256="wrong" + "0" * 59)


def test_put_accepts_correct_expected_hash(store: ArtifactStore) -> None:
    content = b"content with correct hash"
    expected = _sha256(content)
    digest = store.put(content, expected_sha256=expected)
    assert digest == expected


def test_delete_removes_artifact(store: ArtifactStore) -> None:
    content = b"to be deleted"
    digest = store.put(content)
    assert store.exists(digest)
    result = store.delete(digest)
    assert result is True
    assert not store.exists(digest)


def test_delete_nonexistent_returns_false(store: ArtifactStore) -> None:
    result = store.delete("d" * 64)
    assert result is False


def test_path_structure_is_sharded(store: ArtifactStore) -> None:
    """Artifacts should be stored in sharded subdirectories to avoid FS limits."""
    content = b"sharding test"
    digest = store.put(content)
    expected_path = store.root / digest[:2] / digest[2:4] / f"{digest}.bin"
    assert expected_path.exists()


@pytest.mark.parametrize("digest", ["abcd", "g" * 64, "../" + "a" * 61, "a/" * 32, ""])
@pytest.mark.parametrize("method", ["get", "exists", "delete", "verify"])
def test_rejects_invalid_digest(store, digest, method):
    with pytest.raises(ValueError, match="Invalid SHA-256"):
        getattr(store, method)(digest)


def test_uppercase_digest_uses_same_artifact(store):
    digest = store.put(b"case insensitive")
    assert store.get(digest.upper()) == b"case insensitive"
    assert store.exists(digest.upper())
    assert store.verify(digest.upper())
    assert store.delete(digest.upper())


def test_concurrent_puts_use_independent_temporary_files(store, monkeypatch):
    import threading
    import app.storage.artifact_store as module

    replace = module.os.replace
    writers = 8
    barrier = threading.Barrier(writers)

    def synchronized_replace(source, destination):
        barrier.wait(timeout=10)
        replace(source, destination)

    monkeypatch.setattr(module.os, "replace", synchronized_replace)
    with ThreadPoolExecutor(max_workers=writers) as pool:
        digests = list(pool.map(store.put, [b"shared content"] * writers))
    assert len(set(digests)) == 1
    assert store.get(digests[0]) == b"shared content"
    assert not list(store.root.rglob("*.tmp"))


def test_failed_write_cleans_temporary_file(store, monkeypatch):
    import app.storage.artifact_store as module

    def fail_replace(*args):
        raise OSError("disk error")

    monkeypatch.setattr(module.os, "replace", fail_replace)
    with pytest.raises(OSError, match="disk error"):
        store.put(b"failed content")
    assert not list(store.root.rglob("*.tmp"))
    assert not store.exists(_sha256(b"failed content"))
