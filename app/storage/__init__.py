"""Storage module - artifact storage and migration utilities.

Provides a local filesystem-based artifact store that keeps file bytes
separate from the metadata DB (per plan section 6).
"""
from app.storage.artifact_store import ArtifactStore

__all__ = ["ArtifactStore"]
