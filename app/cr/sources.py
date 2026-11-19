"""Local source adapters for the unified CR registry."""
from __future__ import annotations

from pathlib import Path

from app.cr.repository import CRRepository
from app.storage.artifact_store import ArtifactStore
from app.text import msg


def register_file(repo: CRRepository, artifacts: ArtifactStore, cr_id: str,
                  path: Path, filename: str, purpose: str, expected_hash: str | None = None) -> None:
    content = path.read_bytes()
    digest = artifacts.put(content, expected_sha256=expected_hash)
    repo.register_artifact(
        artifact_id=repo._hash([cr_id, filename, digest]), cr_id=cr_id,
        filename=filename, relative_path=filename, sha256=digest,
        size_bytes=len(content), purpose=purpose,
        storage_path=str(artifacts._path_for(digest)))


# (database, cr_id) -> content signature of the folder at its last successful sync in this process.
# Lets the 60-second portal sync skip parsing and re-registering folders whose files did not change.
_SYNCED: dict[tuple[str, str], tuple] = {}


def upsert_folder_cr(cr_id: str, folder: Path, repo: CRRepository,
                     artifacts: ArtifactStore) -> str:
    from app.cr.detail import folder_bundle, folder_signature
    signature = folder_signature(folder)
    key = (str(repo.path), cr_id)
    old = repo.get_cr(cr_id)
    if old is not None and not old['sync_error'] and _SYNCED.get(key) == signature:
        return 'UNCHANGED'
    bundle = folder_bundle(folder)
    metadata = bundle['metadata']
    fields = {key: metadata.get(key, '') for key in ('title', 'creator', 'cab_user', 'unit',
              'start_at', 'end_at')}
    fields.update(scope=metadata.get('scope', 'IP'), cr_type=metadata.get('cr_type', 'Normal'),
                  status=metadata.get('status', msg("cr.repository.status_unverified")), origin='LOCAL_FOLDER',
                  filename=bundle['mop']['filename'], path=str(folder.resolve()),
                  sync_error='',
                  synced_at=repo._now(), source_revision=bundle['fingerprint'])
    repo.upsert_cr(cr_id, 'LOCAL_FOLDER', cr_id, **fields)
    for item in bundle['attachments']:
        register_file(repo, artifacts, cr_id, folder / item['filename'], item['filename'],
                      item['role'].upper(), item['sha256'])
    _SYNCED[key] = signature
    if old is None:
        return 'CREATED'
    return 'UNCHANGED' if old['source_revision'] == bundle['fingerprint'] else 'UPDATED'
