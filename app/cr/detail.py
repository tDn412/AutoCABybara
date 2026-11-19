"""CAB Studio view of one CR over the unified registry.

Parsing a CR's Office files and building its source snapshot take seconds on large CRs (one real CR has
7 MOPs and 8,800 steps), but the result only changes when the files or the CR identity change. Both are
therefore built once per source signature and shared read-only between requests; everything that does
change per request (review events, jobs, decisions, votes) is still read from the stores every time.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path

from app.advisor.versions import current_versions
from app.compat import gnoc_source
from app.compat.bo_bundles import CR_META_FILE, FIXTURES, bundle_findings, load_bundle, read_guide_docx
from app.compat.bo_canonical import build_snapshot, review_suggestions
from app.compat.bo_parser import parse_mop
from app.cr.repository import CRRepository
from app.text import msg

IDENTITY_FIELDS = ("title", "creator", "cab_user", "unit", "scope", "cr_type", "status")
EMPTY_CRITERIA_QUEUE = {"pending": [], "violations": [], "passed": [], "settled": [], "thresholds": {}, "labels": {}}


class SourceCache:
    """Small LRU of parsed sources. One build per key at a time, so concurrent polls never parse twice."""

    def __init__(self, size: int) -> None:
        self.size = max(1, size)
        self._items: OrderedDict = OrderedDict()
        self._building: dict = {}
        self._lock = threading.Lock()

    def get(self, key, producer: Callable[[], dict]) -> dict:
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
            build_lock = self._building.setdefault(key, threading.Lock())
        with build_lock:
            with self._lock:
                if key in self._items:
                    return self._items[key]
            value = producer()
            with self._lock:
                self._items[key] = value
                self._items.move_to_end(key)
                while len(self._items) > self.size:
                    self._items.popitem(last=False)
                self._building.pop(key, None)
        return value

    def clear(self) -> None:  # tests and file imports that must not see an older parse
        with self._lock:
            self._items.clear()


SOURCES = SourceCache(int(os.getenv("AUTOCAB_SOURCE_CACHE_SIZE", "6")))
BUNDLES = SourceCache(int(os.getenv("AUTOCAB_SOURCE_CACHE_SIZE", "6")))


PARSED_SUFFIXES = (".xlsx", ".docx")


def _files_signature(paths) -> tuple:
    """Content hashes, not mtimes: a same-size rewrite within one clock tick must still count as a change.
    Hashing the few MB the parser reads costs milliseconds; parsing them costs seconds."""
    entries = []
    for path in paths:
        try:
            entries.append((str(path), hashlib.sha256(path.read_bytes()).hexdigest()))
        except OSError:
            continue
    return tuple(sorted(entries))


def folder_signature(folder: Path) -> tuple:
    files = [p for p in folder.iterdir() if p.is_file() and (p.suffix.lower() in PARSED_SUFFIXES or p.name == CR_META_FILE)] if folder.is_dir() else []
    return (str(folder.resolve()), _files_signature(files), _files_signature([FIXTURES, gnoc_source.MOCK_FILE]), gnoc_source.enabled())


def folder_bundle(folder: Path) -> dict:
    """load_bundle, reused while the files it reads are byte-identical. Read-only."""
    folder = Path(folder)
    return BUNDLES.get(folder_signature(folder), lambda: load_bundle(folder))


def _with_hash(mop: dict, fingerprint: str) -> dict:
    """The portal identifies a source by the whole-bundle fingerprint; the MOP's own hash stays as mop_hash."""
    return {**mop, "mop_hash": mop["hash"], "hash": fingerprint}


class Locator:
    """Where a CR's files live. Kept separate so routers and tests can point it at temporary directories."""

    def __init__(self, resolve_dir: Callable[[str], Path], upload_dirs: Callable[[], list[Path]], workspace_root: Callable[[], Path]):
        self.resolve_dir, self.upload_dirs, self.workspace_root = resolve_dir, upload_dirs, workspace_root

    def folder(self, cr: dict) -> Path:
        path = Path(cr["path"]) if cr.get("path") else None
        return path if path and path.is_dir() else self.resolve_dir(cr["id"])

    def upload(self, cr: dict) -> Path:
        path = Path(cr["path"])
        if path.is_file():
            return path
        for directory in self.upload_dirs():
            if (directory / cr["filename"]).is_file():
                return directory / cr["filename"]
        return path


def _source_key(cr: dict, locator: Locator) -> tuple:
    origin = cr["origin"]
    if origin == "LOCAL_FOLDER":
        return (cr["id"], origin, folder_signature(locator.folder(cr)))
    identity = json.dumps({k: cr.get(k) for k in IDENTITY_FIELDS}, sort_keys=True, ensure_ascii=False)
    if origin == "PARSED_FIXTURE":
        return (cr["id"], origin, hashlib.sha256(cr["bundle"].encode()).hexdigest(), identity)
    guides = sorted(locator.workspace_root().glob("*GUIDE.docx"))
    return (cr["id"], origin, _files_signature([locator.upload(cr), *guides]), identity)


def _build_source(cr: dict, locator: Locator) -> dict:
    origin = cr["origin"]
    identity = {k: cr.get(k) for k in ("id", "origin", *IDENTITY_FIELDS)}
    if origin in ("LOCAL_FOLDER", "PARSED_FIXTURE"):
        bundle = json.loads(cr["bundle"]) if origin == "PARSED_FIXTURE" else folder_bundle(locator.folder(cr))
        mop = _with_hash(bundle["mop"], bundle["fingerprint"])
        package = bundle_findings(bundle) if origin == "LOCAL_FOLDER" else []
        mop["findings"] = mop["findings"] + package
        identity.update({key: bundle["metadata"].get(key, "") for key in IDENTITY_FIELDS})
        source = {"mop": mop, "mops": bundle["mops"], "guides": bundle["guides"], "tests": bundle["tests"],
                  "attachments": bundle["attachments"], "gnoc": bundle["metadata"],
                  "source_revision": bundle["fingerprint"], "gnoc_documents": bundle.get("gnoc_documents", []),
                  "package_findings": package}
    else:
        mop = parse_mop(str(locator.upload(cr)), cr["filename"], occurrence_namespace=cr["id"])
        guides = [read_guide_docx(p) | {"association": "UNCONFIRMED", "notice": msg("cr.detail.guide_notice")}
                  for p in locator.workspace_root().glob("*GUIDE.docx")]
        source = {"mop": mop, "mops": [mop], "guides": guides, "tests": [], "attachments": [], "gnoc": None,
                  "source_revision": mop["hash"], "gnoc_documents": []}
    source["identity"] = identity
    source["snapshot"] = build_snapshot(identity, source["mops"], source["guides"], source["tests"],
                                        source["attachments"], source["gnoc"], source_revision=source["source_revision"],
                                        package_findings=source.get("package_findings"))
    return source


def parsed_source(cr: dict, locator: Locator) -> dict:
    """Parsed files and source snapshot of a CR record. Shared between requests: treat as read-only."""
    if cr.get("sync_error"):
        raise ValueError(msg("cr.detail.source_sync_error", error=cr["sync_error"]))
    try:
        return SOURCES.get(_source_key(cr, locator), lambda: _build_source(cr, locator))
    except ValueError:
        raise
    except Exception as exc:  # parser errors reach the portal as 400 with their message
        raise ValueError(str(exc)) from exc


def current_mop(cr: dict, locator: Locator) -> dict:
    return parsed_source(cr, locator)["mop"]


def current_state(cr_id: str, repo: CRRepository, locator: Locator) -> tuple[dict, dict, dict]:
    """(source, saved snapshot, review state): enough to judge whether a job or advisory is stale."""
    cr = repo.get_studio_cr(cr_id)
    source = parsed_source(cr, locator)
    snapshot = repo.save_source_snapshot(source["snapshot"])
    return source, snapshot, repo.read_review(snapshot["snapshot_id"])


def is_stale(ref: dict, advisory: dict | None, snapshot: dict, review: dict, versions: dict) -> bool:
    """A job or advisory no longer describes the current files, review or evaluation code."""
    return (ref["source_revision"] != snapshot["source_revision"]
            or ref["snapshot_id"] != snapshot["snapshot_id"]
            or bool(advisory and (advisory.get("review_revision", 0) != review["revision"]
                                  or advisory.get("evaluation_versions", {}) != versions)))


def build_view(cr_id: str, repo: CRRepository, advisor_store, locator: Locator,
               criteria_queue: Callable[[str, dict | None], dict], feedback: Callable[[str, str], dict]) -> dict:
    cr = repo.get_studio_cr(cr_id)
    source, snapshot, review_state = current_state(cr_id, repo, locator)
    mop = source["mop"]
    cr = {**cr, **source["identity"]}
    cr.pop("path", None)
    cr.pop("bundle", None)

    history, latest = [], None
    for row in repo.list_runs(cr_id):
        value = json.loads(row["payload"])
        stale = value["file_hash"] != mop["hash"]
        history.append({"id": row["id"], "created_at": row["created_at"], "scenario_label": value["scenario_label"],
                        "counts": value["counts"], "stale": stale})
        if latest is None:
            latest = {**value, "id": row["id"], "stale": stale}

    advisory = None
    for ref in repo.list_jobs(cr_id):
        job = advisor_store.get_job(ref["job_id"])
        if job and job.advisory:
            advisory = job.advisory.model_dump(mode="json")
            break
    if advisory:
        advisory["stale"] = (
            advisory.get("source_revision") != snapshot["source_revision"]
            or advisory.get("parse_id") != snapshot["parse_id"]
            or advisory.get("review_revision", 0) != review_state["revision"]
            or advisory.get("evaluation_versions", {}) != current_versions()
        )
    return {
        "cr": cr, "mop": mop, "mops": source["mops"], "latest": latest, "history": history,
        "reviews": repo.list_decisions(cr_id), "guides": source["guides"], "tests": source["tests"], "gnoc": source["gnoc"],
        "attachments": source["attachments"], "snapshot": snapshot, "gnoc_documents": source["gnoc_documents"],
        "autocab": {
            "configured": True,
            "latest": advisory,
            "ai_feedback": feedback(cr_id, advisory["advisory_id"]) if advisory else {},
            "criteria_queue": criteria_queue(cr_id, advisory) if advisory else dict(EMPTY_CRITERIA_QUEUE),
            "review": review_state,
            "suggestions": review_suggestions(snapshot),
        },
    }


def for_browser(view: dict) -> dict:
    """The portal never reads the parsed snapshot copy or the per-MOP parse documents; leave them out of the
    HTTP response (they tripled a large CR's payload). Internal callers keep the full view."""
    def mop_view(mop):
        return {k: v for k, v in mop.items() if k != "document"}
    slim = {**view, "snapshot": {k: v for k, v in view.get("snapshot", {}).items() if k != "parsed"}}
    if "mops" in view:
        slim["mops"] = [mop_view(m) for m in view["mops"]]
    if "mop" in view:
        slim["mop"] = _without_repeated_lists(mop_view(view["mop"]), view.get("mops"))
    return slim


def _repeats(combined: list, parts: list[list]) -> bool:
    flat = [item for part in parts for item in part]
    return len(combined) >= len(flat) and all(a is b for a, b in zip(combined, flat))


def _without_repeated_lists(mop: dict, mops: list[dict] | None) -> dict:
    """The combined MOP repeats every scenario's steps, tasks and findings. When it is exactly that concatenation
    (plus bundle-level findings at the end), send only the extra findings; app.js rebuilds the lists."""
    if not mops:
        return mop
    steps, tasks, findings = ([m.get(key, []) for m in mops] for key in ("steps", "tasks", "findings"))
    if not (len(mop.get("steps", [])) == sum(map(len, steps)) and _repeats(mop.get("steps", []), steps)
            and len(mop.get("tasks", [])) == sum(map(len, tasks)) and _repeats(mop.get("tasks", []), tasks)
            and _repeats(mop.get("findings", []), findings)):
        return mop
    extra = mop["findings"][sum(map(len, findings)):]
    rest = {k: v for k, v in mop.items() if k not in ("steps", "tasks", "findings")}
    return {**rest, "derived_from_mops": True, "extra_findings": extra}
