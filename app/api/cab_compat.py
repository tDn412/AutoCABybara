"""CAB Studio compatibility router — M5.

Implements the CAB Studio HTTP API contract (/api/crs, /api/import, etc.)
against the unified FastAPI backend. This replaces the CAB Studio's Python
standard library HTTP server (server.py) with FastAPI route handlers.

DESIGN:
- All CAB data (CR records, runs, reviews, exports) stored in unified SQLite
  (autocab.db via CRRepository)
- BO-specific tables (run, review, autocab_evaluation, etc.) handled via a
  dedicated `_connect()` that uses the unified DB
- Same origin/Host guards as the original server.py, via FastAPI middlewares
- Advisor calls go through the in-process workflow router (no self-HTTP)

TRANSITION: Original cab_mock/server.py is NOT deleted until:
  - This router's API is verified to be equivalent
  - Browser QA is completed
  - Rollback has been rehearsed
"""
from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
import tempfile
import threading
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel

# BO modules (primary parser per merge plan §3–4)
from app.compat.bo_canonical import build_snapshot, review_suggestions
from app.compat.bo_review_store import ReviewConflict, append_review, initialize_review_store, read_review
from app.compat.bo_snapshot_store import save_snapshot
from app.advisor.store import AdvisorStore
from app.cr.repository import CRRepository


router = APIRouter(tags=["cab-studio-compat"])

# ---- Configuration ----------------------------------------------------------
# Data directory for CAB business data (MOP uploads, run records, reviews)
_DATA_DIR_LOCK = threading.Lock()
_DATA_DIR: Path | None = None


def _get_data_dir() -> Path:
    global _DATA_DIR
    if _DATA_DIR is None:
        with _DATA_DIR_LOCK:
            if _DATA_DIR is None:
                _DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "cab"
                _DATA_DIR.mkdir(parents=True, exist_ok=True)
                (_DATA_DIR / "uploads").mkdir(exist_ok=True)
    return _DATA_DIR


@contextmanager
def _connect():
    """Connect to the CAB Studio business SQLite DB (separate from advisor.db)."""
    data_dir = _get_data_dir()
    db = sqlite3.connect(data_dir / "cab.sqlite3", timeout=20)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _initialize_cab_db():
    """Initialize the CAB Studio SQLite schema in the unified data directory."""
    with _connect() as db:
        initialize_review_store(db)
        db.executescript("""
        CREATE TABLE IF NOT EXISTS cr (
          id TEXT PRIMARY KEY, title TEXT NOT NULL,
          filename TEXT NOT NULL, path TEXT NOT NULL, origin TEXT NOT NULL,
          created_at TEXT NOT NULL, creator TEXT NOT NULL DEFAULT '',
          cab_user TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL DEFAULT '',
          scope TEXT NOT NULL DEFAULT 'IP', cr_type TEXT NOT NULL DEFAULT 'Normal',
          status TEXT NOT NULL DEFAULT 'Đang CAB', bundle TEXT NOT NULL DEFAULT '{}',
          sync_error TEXT NOT NULL DEFAULT '', synced_at TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS run (
          id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          payload TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS review (
          id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          file_hash TEXT NOT NULL, run_id TEXT, decision TEXT NOT NULL,
          note TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS review_advisory (
          review_id TEXT PRIMARY KEY,
          advisory_id TEXT, source_revision TEXT, snapshot_id TEXT
        );
        CREATE TABLE IF NOT EXISTS autocab_evaluation (
          id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          source_revision TEXT NOT NULL, parse_id TEXT NOT NULL,
          result_hash TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS cab_source_snapshot (
          snapshot_id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          source_revision TEXT NOT NULL, parse_id TEXT NOT NULL,
          payload_hash TEXT NOT NULL, payload TEXT NOT NULL, captured_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_cab_snapshot_cr_revision
          ON cab_source_snapshot(cr_id, source_revision);
        CREATE TABLE IF NOT EXISTS autocab_job_ref (
          job_id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          snapshot_id TEXT NOT NULL, source_revision TEXT NOT NULL,
          status TEXT NOT NULL, payload TEXT NOT NULL,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS cab_frozen_export (
          id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          snapshot_id TEXT NOT NULL, review_revision INTEGER NOT NULL,
          payload TEXT NOT NULL, payload_hash TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)


# Initialize on module load
_initialize_cab_db()

MAX_UPLOAD = 8_000_000

# ---- Security guards --------------------------------------------------------

def _check_origin(request: Request):
    """Validate Host header to prevent DNS rebinding (mirrors server.py)."""
    host = request.headers.get("host", "")
    host_part = host.split(":")[0]
    if host_part not in {"127.0.0.1", "localhost", "testserver"}:
        raise HTTPException(status_code=403, detail="Local host only")


def _check_post_origin(request: Request):
    """Validate POST requests come from the local portal."""
    _check_origin(request)
    x_cab_demo = request.headers.get("x-cab-demo")
    if x_cab_demo != "1":
        raise HTTPException(status_code=403, detail="Yêu cầu phải từ portal cục bộ.")
    origin = request.headers.get("origin", "")
    if origin and not (
        origin.startswith("http://127.0.0.1")
        or origin.startswith("http://localhost")
        or origin.startswith("http://testserver")
    ):
        raise HTTPException(status_code=403, detail="Origin không hợp lệ.")


def _resolve_cr_dir(cr_id: str) -> Path:
    """Resolve CR bundle directory, searching cab-assistant/ and repository root."""
    root = Path(__file__).resolve().parents[3]
    for candidate in [root / "cab-assistant" / cr_id, root / cr_id]:
        if candidate.is_dir():
            return candidate
    return root / cr_id


# ---- Route handlers ---------------------------------------------------------


@router.get("/api/crs")
def list_crs(request: Request):
    _check_origin(request)
    with _connect() as db:
        rows = db.execute(
            """SELECT id,title,filename,origin,created_at,creator,cab_user,unit,
                      scope,cr_type,status,sync_error,synced_at,bundle
               FROM cr ORDER BY CASE WHEN origin='LOCAL_FOLDER' THEN 0 ELSE 1 END,id"""
        ).fetchall()
    values = []
    for r in rows:
        value = dict(r)
        metadata = json.loads(value.pop("bundle", "{}")).get("metadata", {})
        value.update({key: metadata.get(key, "") for key in ("start_at", "end_at")})
        values.append(value)
    return values


@router.get("/api/crs/{cr_id}")
def get_cr_detail(cr_id: str, request: Request):
    _check_origin(request)
    try:
        return _build_detail(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/crs/{cr_id}/report")
def get_cr_report(cr_id: str, request: Request):
    _check_origin(request)
    try:
        d = _build_detail(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    report = _build_report(cr_id, d)
    return Response(
        content=report.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="CAB-{cr_id}.md"'},
    )


@router.get("/api/crs/{cr_id}/autocab/review-export")
@router.get("/api/crs/{cr_id}/autocab/review-export/{export_id}")
def get_review_export(cr_id: str, request: Request, export_id: str | None = None):
    _check_origin(request)
    if export_id:
        with _connect() as db:
            row = db.execute(
                "SELECT payload FROM cab_frozen_export WHERE id=? AND cr_id=?", (export_id, cr_id)
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy bản export của CR này.")
        payload = row["payload"]
    else:
        try:
            current = _build_detail(cr_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        export_id = uuid.uuid4().hex
        advisory = current["autocab"]["latest"]
        bundle = {
            "export_id": export_id, "created_at": _now(),
            "snapshot": current["snapshot"], "review": current["autocab"]["review"],
            "advisory": advisory if advisory and not advisory["stale"] else None,
            "notice": "Kết quả advisor cũ không được ghép vào bản review mới.",
        }
        payload = json.dumps(bundle, ensure_ascii=False, sort_keys=True, indent=2)
        with _connect() as db:
            db.execute(
                "INSERT INTO cab_frozen_export VALUES (?,?,?,?,?,?,?)",
                (export_id, cr_id, current["snapshot"]["snapshot_id"],
                 current["autocab"]["review"]["revision"], payload,
                 hashlib.sha256(payload.encode()).hexdigest(), bundle["created_at"]),
            )
    return Response(
        content=payload.encode(),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{cr_id}-review-{export_id}.json"'},
    )


@router.get("/api/crs/{cr_id}/autocab/jobs/{job_id}")
def get_autocab_job(cr_id: str, job_id: str, request: Request,
                    advisor_store: AdvisorStore = Depends(lambda r: r.app.state.advisor_store)):
    _check_origin(request)
    with _connect() as db:
        ref = db.execute(
            "SELECT * FROM autocab_job_ref WHERE job_id=? AND cr_id=?", (job_id, cr_id)
        ).fetchone()
    if not ref:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ AutoCAB của CR này.")
    job = advisor_store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Advisory job not found in store.")

    job_dict = job.model_dump(mode="json")
    try:
        current = _build_detail(cr_id)
        result = job_dict.get("advisory")
        job_dict["stale"] = (
            ref["source_revision"] != current["snapshot"]["source_revision"]
            or ref["snapshot_id"] != current["snapshot"]["snapshot_id"]
            or bool(result and result.get("review_revision", 0) != current["autocab"]["review"]["revision"])
        )
        if result:
            with _connect() as db:
                db.execute(
                    "INSERT OR IGNORE INTO autocab_evaluation VALUES (?,?,?,?,?,?,?)",
                    (result["advisory_id"], cr_id, result["source_revision"], result["parse_id"],
                     result["result_hash"], json.dumps(result, ensure_ascii=False), result["created_at"]),
                )
        with _connect() as db:
            db.execute(
                "UPDATE autocab_job_ref SET status=?,payload=?,updated_at=? WHERE job_id=?",
                (job_dict["status"], json.dumps(job_dict, ensure_ascii=False), _now(), job_id),
            )
    except Exception:
        pass
    return job_dict


@router.post("/api/sync")
async def sync_folders(request: Request):
    _check_post_origin(request)
    from app.compat.bo_bundles import load_bundle, bundle_findings
    root = Path(__file__).resolve().parents[3]
    import re
    results = []
    folders = {}
    for search_dir in [root / "cab-assistant", root]:
        if search_dir.is_dir():
            for p in search_dir.glob("CR_*"):
                if p.is_dir() and not p.is_symlink() and re.fullmatch(r"CR_[A-Za-z0-9_]+", p.name):
                    folders.setdefault(p.name, p)
    for cr_id, folder in sorted(folders.items()):
        try:
            b = load_bundle(folder)
            m = b["metadata"]
            mop_path = str(folder / b["mop"]["filename"])
            stamp = _now()
            with _connect() as db:
                old = db.execute("SELECT bundle FROM cr WHERE id=?", (cr_id,)).fetchone()
                changed = not old or json.loads(old["bundle"]).get("fingerprint") != b["fingerprint"]
                db.execute(
                    """INSERT INTO cr (id,title,filename,path,origin,created_at,creator,cab_user,
                       unit,scope,cr_type,status,bundle,synced_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(id) DO UPDATE SET title=excluded.title,filename=excluded.filename,
                       path=excluded.path,origin=excluded.origin,creator=excluded.creator,
                       cab_user=excluded.cab_user,unit=excluded.unit,scope=excluded.scope,
                       cr_type=excluded.cr_type,status=excluded.status,bundle=excluded.bundle,
                       sync_error='',synced_at=excluded.synced_at""",
                    (cr_id, m["title"], b["mop"]["filename"], mop_path, "LOCAL_FOLDER", stamp,
                     m.get("creator",""), m.get("cab_user",""), m.get("unit",""),
                     m.get("scope","IP"), m.get("cr_type","Normal"),
                     m.get("status","Chưa xác minh"), json.dumps(b, ensure_ascii=False), stamp),
                )
            results.append({"id": cr_id, "status": "UPDATED" if changed else "UNCHANGED"})
        except Exception as exc:
            with _connect() as db:
                db.execute("UPDATE cr SET sync_error=? WHERE id=?", (str(exc), cr_id))
            results.append({"id": cr_id, "status": "ERROR", "error": str(exc)})
    return {"mode": "LOCAL_FOLDER", "synced_at": _now(), "results": results, "gnoc_connected": False}


@router.post("/api/import")
async def import_mop(request: Request):
    _check_post_origin(request)
    body = await request.json()
    from app.compat.bo_parser import MopError, parse_mop
    name = str(body.get("filename", ""))
    if not name.lower().endswith(".xlsx") or len(name) > 220 or any(c in name for c in "/\\\r\n"):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ tên file .xlsx hợp lệ.")
    title = str(body.get("title", "")).strip()
    if not title or len(title) > 180:
        raise HTTPException(status_code=400, detail="Tên CR cần có 1–180 ký tự.")
    content = base64.b64decode(body.get("content", ""), validate=True)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(status_code=400, detail="File tối đa 8 MB.")
    data_dir = _get_data_dir()
    with tempfile.TemporaryDirectory() as td:
        temp = Path(td) / "upload.xlsx"
        temp.write_bytes(content)
        try:
            parse_mop(temp, name)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Không nhập được MOP: " + str(exc))
    cr_id = "CR-LOCAL-" + uuid.uuid4().hex[:10].upper()
    target = data_dir / "uploads" / (cr_id + ".xlsx")
    target.write_bytes(content)
    with _connect() as db:
        fields = [str(body.get(k, "")).strip()[:180] for k in ("creator", "cab_user", "unit")]
        db.execute(
            "INSERT INTO cr (id,title,filename,path,origin,created_at,creator,cab_user,unit) VALUES (?,?,?,?,?,?,?,?,?)",
            (cr_id, title, name, str(target), "LOCAL_UPLOAD", _now(), *fields),
        )
    return Response(
        content=json.dumps({"id": cr_id}, ensure_ascii=False),
        status_code=201,
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/autocab/jobs")
async def enqueue_autocab_job(
    cr_id: str, request: Request,
    advisor_store: AdvisorStore = Depends(lambda r: r.app.state.advisor_store),
):
    _check_post_origin(request)
    body = await request.json()
    try:
        current = _build_detail(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    snapshot = current["snapshot"]
    if body.get("source_revision") != snapshot["source_revision"]:
        raise HTTPException(
            status_code=409,
            detail="Hồ sơ nguồn đã thay đổi. Tải lại CR trước khi phân tích.",
        )
    review_state = current["autocab"]["review"]
    # Store snapshot in advisor store
    from app.advisor.models import BOSnapshot
    from app.advisor.service import canonical_hash
    from app.advisor.store import SnapshotConflict
    bo_snapshot = BOSnapshot.model_validate(snapshot)
    hash_payload = bo_snapshot.model_dump(mode="json")
    hash_payload.pop("captured_at", None)
    payload_hash = canonical_hash(hash_payload)
    try:
        saved_snapshot, _ = advisor_store.put_snapshot(bo_snapshot, payload_hash)
    except SnapshotConflict:
        saved_snapshot = bo_snapshot

    from app.advisor.models import AdvisoryCreateRequest
    from app.advisor.store import IdempotencyConflict, QueueFull
    import hashlib as _hashlib
    advisory_request = AdvisoryCreateRequest(
        snapshot_id=saved_snapshot.snapshot_id,
        expected_source_revision=saved_snapshot.source_revision,
        review_revision=review_state.get("revision", 0),
        confirmed_fields=review_state.get("fields", {}),
        step_corrections=review_state.get("steps", {}),
        topology=review_state.get("topology"),
        confirmed_effects=review_state.get("effects", {}),
        stages=["LINT", "CAB_RULES", "LLM", "IMPACT"],
    )
    from app.advisor.service import canonical_hash as ch
    request_hash = ch(advisory_request.model_dump(mode="json"))
    idempotency_key = _hashlib.sha256(request_hash.encode()).hexdigest()

    try:
        job, replayed = advisor_store.enqueue_job(advisory_request, idempotency_key, request_hash)
    except IdempotencyConflict:
        job = advisor_store.get_job_by_key(idempotency_key)
        replayed = True
    except QueueFull as exc:
        raise HTTPException(status_code=429, detail=str(exc))

    job_dict = job.model_dump(mode="json")
    stamp = _now()
    with _connect() as db:
        db.execute(
            """INSERT INTO autocab_job_ref
               (job_id,cr_id,snapshot_id,source_revision,status,payload,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET
               status=excluded.status,payload=excluded.payload,updated_at=excluded.updated_at""",
            (job.job_id, cr_id, saved_snapshot.snapshot_id, saved_snapshot.source_revision,
             job.status, json.dumps(job_dict, ensure_ascii=False), stamp, stamp),
        )
    status_code = 202 if job.status in ("QUEUED", "RUNNING") else 200
    return Response(
        content=json.dumps(job_dict, ensure_ascii=False),
        status_code=status_code,
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/autocab/corrections")
async def submit_correction(
    cr_id: str, request: Request,
    advisor_store: AdvisorStore = Depends(lambda r: r.app.state.advisor_store),
):
    _check_post_origin(request)
    body = await request.json()
    try:
        current = _build_detail(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    if body.get("snapshot_id") != current["snapshot"]["snapshot_id"]:
        raise HTTPException(status_code=409, detail="Phiên bản hồ sơ đã thay đổi.")
    if body.get("kind") in ("FIELD_CONFIRM", "TOPOLOGY_IMPORT"):
        from app.advisor.cab_adapter import confirmed_values
        from app.advisor.topology import OfflineTopology
        from pydantic import ValidationError
        kind, value = body.get("kind"), body.get("value")
        if kind == "FIELD_CONFIRM":
            _, errors = confirmed_values({body.get("target"): {**value, "state": "CONFIRMED"}})
            if errors:
                raise HTTPException(status_code=422, detail=str(errors))
        elif kind == "TOPOLOGY_IMPORT":
            try:
                value = OfflineTopology.model_validate(value).model_dump(mode="json")
            except ValidationError:
                raise HTTPException(status_code=422, detail="Topology không hợp lệ.")
        body["value"] = value
        current = _build_detail(cr_id)
        if body.get("snapshot_id") != current["snapshot"]["snapshot_id"]:
            raise HTTPException(status_code=409, detail="Hồ sơ thay đổi trong lúc kiểm tra dữ liệu. Tải lại CR.")
    with _connect() as db:
        try:
            result = append_review(
                db, current["snapshot"],
                expected_revision=body.get("expected_revision"),
                actor=body.get("actor"), reason=body.get("reason"),
                kind=body.get("kind"), target=body.get("target"),
                value=body.get("value"), advisory=current["autocab"]["latest"],
            )
        except ReviewConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))
    return Response(
        content=json.dumps(result, ensure_ascii=False),
        status_code=201,
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/simulate")
async def simulate_cr(cr_id: str, request: Request):
    _check_post_origin(request)
    body = await request.json()
    from app.compat.bo_providers import SCENARIOS, simulate
    with _connect() as db:
        row = db.execute("SELECT * FROM cr WHERE id=?", (cr_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy CR.")
    cr = dict(row)
    try:
        mop = _current_mop(cr)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if body.get("file_hash") != mop["hash"]:
        raise HTTPException(status_code=409, detail="File nguồn đã thay đổi. Tải lại hồ sơ trước khi tiếp tục.")
    scenario = body.get("scenario", "normal")
    if scenario not in SCENARIOS:
        raise HTTPException(status_code=400, detail="Tình huống không hợp lệ.")
    result = simulate(mop, scenario)
    run_id = uuid.uuid4().hex
    with _connect() as db:
        db.execute(
            "INSERT INTO run VALUES (?,?,?,?)",
            (run_id, cr_id, json.dumps(result, ensure_ascii=False), result["created_at"]),
        )
    return Response(
        content=json.dumps({"id": run_id}, ensure_ascii=False),
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/review")
async def submit_review(cr_id: str, request: Request):
    _check_post_origin(request)
    body = await request.json()
    with _connect() as db:
        row = db.execute("SELECT * FROM cr WHERE id=?", (cr_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy CR.")
    cr = dict(row)
    try:
        mop = _current_mop(cr)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if body.get("file_hash") != mop["hash"]:
        raise HTTPException(status_code=409, detail="File nguồn đã thay đổi. Tải lại hồ sơ trước khi tiếp tục.")
    decision = body.get("decision")
    note = str(body.get("note", "")).strip()
    if decision not in ["NEEDS_UPDATE", "REVIEWED_DEMO"] or not 3 <= len(note) <= 4000:
        raise HTTPException(status_code=400, detail="Chọn kết quả và nhập nhận xét từ 3 đến 4.000 ký tự.")
    with _connect() as db:
        latest = db.execute(
            "SELECT id FROM run WHERE cr_id=? ORDER BY created_at DESC LIMIT 1", (cr_id,)
        ).fetchone()
        run_id = latest["id"] if latest else None
        if body.get("run_id") != run_id:
            raise HTTPException(status_code=409, detail="Có lần chạy mới. Tải lại hồ sơ trước khi ghi nhận.")
        advisory_id = body.get("advisory_id") or None
        source_revision = body.get("source_revision") or None
        if source_revision:
            current = _build_detail(cr_id)
            if source_revision != current["snapshot"]["source_revision"]:
                raise HTTPException(status_code=409, detail="Hồ sơ nguồn đã thay đổi. Tải lại trước khi ghi nhận.")
            latest_advisory = current.get("autocab", {}).get("latest")
            if advisory_id and (not latest_advisory or
                                 latest_advisory.get("advisory_id") != advisory_id or
                                 latest_advisory.get("stale")):
                raise HTTPException(status_code=409, detail="Kết quả AutoCAB đã thay đổi. Tải lại trước khi ghi nhận.")
        review_id = uuid.uuid4().hex
        db.execute(
            "INSERT INTO review (id,cr_id,file_hash,run_id,decision,note,created_at) VALUES (?,?,?,?,?,?,?)",
            (review_id, cr_id, mop["hash"], run_id, decision, note, _now()),
        )
        if advisory_id or source_revision:
            db.execute(
                "INSERT INTO review_advisory (review_id,advisory_id,source_revision,snapshot_id) VALUES (?,?,?,?)",
                (review_id, advisory_id, source_revision,
                 current["snapshot"]["snapshot_id"] if source_revision else None),
            )
    return {"saved": True, "gnoc_updated": False}


# ---- CAB Studio static files ------------------------------------------------

@router.get("/cab", include_in_schema=False)
@router.get("/cab/", include_in_schema=False)
def cab_index():
    """Serve the CAB Studio UI shell."""
    static_dir = Path(__file__).resolve().parents[1] / "static" / "cab"
    return FileResponse(
        static_dir / "index.html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"},
    )


# Note: /styles.css, /app.js etc are served from /cab/ path to avoid conflicts
# with the existing Cloud Impact Lab UI which uses /static/

@router.get("/cab/{filename:path}", include_in_schema=False)
def cab_static(filename: str):
    """Serve CAB Studio static files under /cab/ prefix."""
    static_dir = Path(__file__).resolve().parents[1] / "static" / "cab"
    file_path = static_dir / filename
    # Security: prevent path traversal
    try:
        file_path.relative_to(static_dir)
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found")
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(file_path)


# ---- Internal helpers -------------------------------------------------------

def _get_cr_row(cr_id: str) -> dict:
    with _connect() as db:
        row = db.execute("SELECT * FROM cr WHERE id=?", (cr_id,)).fetchone()
    if row is None:
        raise KeyError("Không tìm thấy CR.")
    return dict(row)


def _current_mop(cr: dict):
    from app.compat.bo_parser import MopError, parse_mop
    if cr.get("sync_error"):
        raise ValueError("Lỗi đồng bộ nguồn: " + cr["sync_error"])
    if cr["origin"] == "LOCAL_FOLDER":
        from app.compat.bo_bundles import load_bundle, bundle_findings
        b = load_bundle(_resolve_cr_dir(cr["id"]))
        mop = b["mop"]
        mop["mop_hash"] = mop["hash"]
        mop["hash"] = b["fingerprint"]
        mop["findings"] += bundle_findings(b)
        return mop
    return parse_mop(cr["path"], cr["filename"], occurrence_namespace=cr["id"])


def _build_detail(cr_id: str) -> dict:
    from app.compat.bo_bundles import load_bundle, bundle_findings, read_guide_docx
    cr = _get_cr_row(cr_id)
    try:
        mop = _current_mop(cr)
    except Exception as exc:
        raise ValueError(str(exc))

    root = Path(__file__).resolve().parents[3]
    if cr["origin"] == "LOCAL_FOLDER":
        b = load_bundle(_resolve_cr_dir(cr_id))
        for key in ("title", "creator", "cab_user", "unit", "scope", "cr_type", "status"):
            cr[key] = b["metadata"].get(key, "")
        mops = b["mops"]
        guides = b["guides"]
        tests = b["tests"]
        attachments = b["attachments"]
        gnoc = b["metadata"]
        source_revision = b["fingerprint"]
        gnoc_documents = b.get("gnoc_documents", [])
    else:
        guides = [
            read_guide_docx(p) | {"association": "UNCONFIRMED",
                                   "notice": "Tài liệu tham khảo trong thư mục."}
            for p in root.glob("*GUIDE.docx")
        ]
        mops = [mop]
        tests = []
        attachments = []
        gnoc = None
        source_revision = mop["hash"]
        gnoc_documents = []

    with _connect() as db:
        runs = db.execute(
            "SELECT id,payload,created_at FROM run WHERE cr_id=? ORDER BY created_at DESC", (cr_id,)
        ).fetchall()
        reviews = [
            dict(r)
            for r in db.execute(
                """SELECT review.*, review_advisory.advisory_id,
                          review_advisory.source_revision, review_advisory.snapshot_id
                   FROM review LEFT JOIN review_advisory ON review_advisory.review_id=review.id
                   WHERE review.cr_id=? ORDER BY review.created_at DESC""",
                (cr_id,),
            )
        ]

    history = []
    latest = None
    for row in runs:
        value = json.loads(row["payload"])
        history.append({
            "id": row["id"], "created_at": row["created_at"],
            "scenario_label": value["scenario_label"],
            "counts": value["counts"],
            "stale": value["file_hash"] != mop["hash"],
        })
        if latest is None:
            latest = {**value, "id": row["id"], "stale": value["file_hash"] != mop["hash"]}

    cr.pop("path", None)
    cr.pop("bundle", None)
    snapshot = build_snapshot(cr, mops, guides, tests, attachments, gnoc, source_revision=source_revision)

    with _connect() as db:
        snapshot = save_snapshot(db, snapshot)
        review_state = read_review(db, snapshot["snapshot_id"])
        advisory_row = db.execute(
            "SELECT payload FROM autocab_evaluation WHERE cr_id=? ORDER BY created_at DESC LIMIT 1",
            (cr_id,),
        ).fetchone()

    advisory = json.loads(advisory_row["payload"]) if advisory_row else None
    if advisory:
        advisory["stale"] = (
            advisory.get("source_revision") != snapshot["source_revision"]
            or advisory.get("parse_id") != snapshot["parse_id"]
            or advisory.get("review_revision", 0) != review_state["revision"]
        )

    return {
        "cr": cr, "mop": mop, "mops": mops, "latest": latest, "history": history,
        "reviews": reviews, "guides": guides, "tests": tests, "gnoc": gnoc,
        "attachments": attachments, "snapshot": snapshot, "gnoc_documents": gnoc_documents,
        "autocab": {
            "configured": True,  # Always configured in merged app
            "latest": advisory,
            "review": review_state,
            "suggestions": review_suggestions(snapshot),
        },
    }


def _build_report(cr_id: str, d: dict) -> str:
    lines = [
        "# Báo cáo thử nghiệm CAB",
        "",
        "**DEMO — KHÔNG PHẢI PHÊ DUYỆT CAB / KHÔNG CÓ DỮ LIỆU REALTIME**",
        "",
        f"CR: {cr_id} — {d['cr']['title']}",
        f"File: {d['mop']['filename']}",
        f"SHA-256: {d['mop']['hash']}",
        f"Xuất lúc: {_now()}",
        "",
        "## Phát hiện từ file",
    ]
    for f in d["mop"]["findings"]:
        lines.append(f"- [{f['severity']}] {f['title']} — {f['source']}, {f['node']}: {f['detail']}")
    if not d["mop"]["findings"]:
        lines.append("Chưa phát hiện trong phạm vi quy tắc hiện có; không đồng nghĩa hồ sơ đạt CAB.")

    advisory = d.get("autocab", {}).get("latest")
    lines += ["", "## AutoCAB advisor"]
    if advisory:
        lines.append(f"Advisory: {advisory['advisory_id']} | status={advisory['status']} | stale={advisory.get('stale', False)}")
        for stage in advisory.get("stages", []):
            reasons = "; ".join(stage.get("reasons", []))
            lines.append(f"- Stage {stage['stage']}: {stage['status']}" + (f" — {reasons}" if reasons else ""))
    else:
        lines.append("Chưa có kết quả AutoCAB cho hồ sơ này.")

    lines += ["", "## Kết quả mô phỏng"]
    if d["latest"]:
        r = d["latest"]
        lines += [
            f"Lần chạy: {r['id']} | {r['created_at']} | {r['scenario_label']}",
            f"Khác phiên bản: {r['stale']}", r["message"],
        ]
        for s in r["results"]:
            lines.append(f"- [{s['status']}] {s['node']}/{s['source']}: {s['command']} — {s['reason']}")
    else:
        lines.append("Chưa chạy giả lập.")

    lines += ["", "## Ghi nhận đánh giá"]
    for r in d["reviews"]:
        lines.append(f"- {r['created_at']} | {r['decision']} | {r['note']}")

    lines += ["", "## Giới hạn"]
    lines.append("Chưa kết nối GNOC/VIPA/IPMS/KMS; không chạy lệnh mạng thật.")
    return "\n".join(lines)
