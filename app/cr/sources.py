"""Local source adapters for the unified CR registry."""
from __future__ import annotations

import json
from pathlib import Path

from app.compat.bo_bundles import load_bundle
from app.cr.repository import CRRepository
from app.storage.artifact_store import ArtifactStore


def register_file(repo: CRRepository, artifacts: ArtifactStore, cr_id: str,
                  path: Path, filename: str, purpose: str, expected_hash: str | None = None) -> None:
    content = path.read_bytes()
    digest = artifacts.put(content, expected_sha256=expected_hash)
    repo.register_artifact(
        artifact_id=repo._hash([cr_id, filename, digest]), cr_id=cr_id,
        filename=filename, relative_path=filename, sha256=digest,
        size_bytes=len(content), purpose=purpose,
        storage_path=str(artifacts._path_for(digest)))


def upsert_folder_cr(cr_id: str, folder: Path, repo: CRRepository,
                     artifacts: ArtifactStore) -> str:
    bundle = load_bundle(folder)
    metadata = bundle['metadata']
    old = repo.get_cr(cr_id)
    fields = {key: metadata.get(key, '') for key in ('title', 'creator', 'cab_user', 'unit',
              'start_at', 'end_at')}
    fields.update(scope=metadata.get('scope', 'IP'), cr_type=metadata.get('cr_type', 'Normal'),
                  status=metadata.get('status', 'Chưa xác minh'), origin='LOCAL_FOLDER',
                  filename=bundle['mop']['filename'], path=str(folder.resolve()),
                  bundle=json.dumps(bundle, ensure_ascii=False), sync_error='',
                  synced_at=repo._now(), source_revision=bundle['fingerprint'])
    repo.upsert_cr(cr_id, 'LOCAL_FOLDER', cr_id, **fields)
    for item in bundle['attachments']:
        register_file(repo, artifacts, cr_id, folder / item['filename'], item['filename'],
                      item['role'].upper(), item['sha256'])
    if old is None:
        return 'CREATED'
    return 'UNCHANGED' if old['source_revision'] == bundle['fingerprint'] else 'UPDATED'
