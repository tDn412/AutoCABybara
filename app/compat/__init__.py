"""BO Compatibility module — CAB Studio parsers and data models ported to the merged app.

This module contains the CAB Studio business logic (parser, bundles, canonical,
review_store, snapshot_store) adapted for use within the unified FastAPI app.

IMPORTANT: These are the *primary* BO parsers selected per the merge plan (§3, §4).
They handle MOP parsing, bundle loading, and snapshot creation for the BO workflow.
"""
from app.compat.bo_parser import MopError, parse_mop, safe_office
from app.compat.bo_canonical import build_snapshot, review_suggestions
from app.compat.bo_review_store import (
    ReviewConflict,
    append_review,
    initialize_review_store,
    read_review,
)
from app.compat.bo_snapshot_store import save_snapshot

__all__ = [
    "MopError",
    "parse_mop",
    "safe_office",
    "build_snapshot",
    "review_suggestions",
    "ReviewConflict",
    "append_review",
    "initialize_review_store",
    "read_review",
    "save_snapshot",
]
