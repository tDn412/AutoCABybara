"""CAB Studio compatibility router — M5.

Implements the CAB Studio HTTP API contract (/api/crs, /api/import, etc.)
against the unified FastAPI backend. This replaces the CAB Studio's Python
standard library HTTP server (server.py) with FastAPI route handlers.

DESIGN:
- All CAB data (CR records, runs, reviews, exports) stored in unified SQLite
  (autocab.db via CRRepository)
- Local source adapters write records and file manifests via CRRepository
- Advisor results live in AdvisorStore and are linked by immutable job references
- Same origin/Host guards as the original server.py, via FastAPI middlewares
- Advisor calls go through the in-process AdvisorStore (no self-HTTP)

TRANSITION: Original cab_mock/server.py is NOT deleted until:
  - This router's API is verified to be equivalent
  - Browser QA is completed
  - Rollback has been rehearsed
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import tempfile
import threading
import uuid
import zipfile
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel

# BO modules (primary parser per merge plan §3–4)
from app.compat.bo_canonical import build_snapshot, review_suggestions
from app.compat.bo_review_store import ReviewConflict
from app.cr.sources import upsert_folder_cr as _upsert_folder_cr, register_file
from app.advisor.store import AdvisorStore
from app.advisor.test_evaluation_store import EvaluationReview
from app.advisor.versions import current_versions
from app.api.schemas import EvaluationReviewCreateRequest
from app.cr.repository import CRRepository
from app.cr.schemas import CRSummary, CRDetail, PortalJob, JobHistory, JobEvents, SyncResult, RecordCreated, ReviewSaved


router = APIRouter(tags=["cab-studio-compat"])

# ---- Configuration ----------------------------------------------------------
# Data directory for CAB business data (MOP uploads, run records, reviews)
_DATA_DIR_LOCK = threading.Lock()
_DATA_DIR: Path | None = None


def _advisor_store(request: Request) -> AdvisorStore:
    return request.app.state.advisor_store


def _get_data_dir() -> Path:
    global _DATA_DIR
    if _DATA_DIR is None:
        with _DATA_DIR_LOCK:
            if _DATA_DIR is None:
                _DATA_DIR = Path(os.getenv("AUTOCAB_CAB_DATA_DIR", str(Path(__file__).resolve().parents[2] / "data" / "cab")))
                _DATA_DIR.mkdir(parents=True, exist_ok=True)
                (_DATA_DIR / "uploads").mkdir(exist_ok=True)
    return _DATA_DIR


def _cr_repository(request: Request) -> CRRepository:
    return request.app.state.cr_repository


def _detail(cr_id: str, request: Request) -> dict:
    return _build_detail(cr_id, _cr_repository(request), _advisor_store(request))


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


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


def _workspace_root() -> Path:
    """Resolve the AutoCAB project workspace root across host and container environments."""
    env_ws = os.getenv("AUTOCAB_WORKSPACE")
    if env_ws and Path(env_ws).is_dir():
        return Path(env_ws)
    file_path = Path(__file__).resolve()
    for parent in file_path.parents:
        if (parent / "cab-assistant").is_dir():
            return parent
    for parent in file_path.parents:
        if parent.name in ("cloud-impact-lab", "workspace"):
            if (parent.parent / "cab-assistant").is_dir():
                return parent.parent
            return parent
    return file_path.parents[3] if len(file_path.parents) > 3 else file_path.parents[-1]


def _packages_dir() -> Path:
    """Folders created by the browser import (see app/compat/package_import.py)."""
    return _get_data_dir() / "packages"


def _resolve_cr_dir(cr_id: str) -> Path:
    """Resolve CR bundle directory, searching cab-assistant/ and repository root."""
    root = _workspace_root()
    env_dir = os.getenv("AUTOCAB_WORKSPACE_DIR")
    candidates = [
        _packages_dir() / cr_id,
        root / "cab-assistant" / cr_id,
        root / cr_id,
    ]
    if env_dir:
        candidates.insert(0, Path(env_dir) / "cab-assistant" / cr_id)
        candidates.insert(1, Path(env_dir) / cr_id)
    candidates.extend([
        Path("/workspace/cab-assistant") / cr_id,
        Path("/home/tu/Documents/AutoCAB/cab-assistant") / cr_id,
    ])
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return root / "cab-assistant" / cr_id


# ---- Route handlers ---------------------------------------------------------


@router.get("/api/autocab/review-schema")
def cab_review_schema(request: Request):
    """Serve the existing CAB form contract using the portal's origin guard."""
    _check_origin(request)
    from app.rules.cab_models import CREvaluationRequest
    from app.advisor.cab_adapter import GROUPS
    return {"schema": CREvaluationRequest.model_json_schema(),
            "groups": {key: list(value[1]) for key, value in GROUPS.items()}}


@router.get("/api/crs", response_model=list[CRSummary])
def list_crs(request: Request):
    _check_origin(request)
    values = _cr_repository(request).list_studio_crs()
    for value in values:
        value.pop('path', None)
        value.pop('bundle', None)
    return values


@router.get("/api/crs/{cr_id}", response_model=CRDetail)
def get_cr_detail(cr_id: str, request: Request):
    _check_origin(request)
    try:
        detail = _detail(cr_id, request)
        store = getattr(request.app.state, "test_evaluation_store", None)
        assessments = store.latest_for_revision(cr_id, detail["snapshot"]["source_revision"]) if store else {}
        detail["test_evaluations"] = {
            uid: item.model_dump(mode="json") for uid, item in assessments.items()
        }
        reviews = store.reviews_for_revision(cr_id, detail["snapshot"]["source_revision"]) if store else {}
        detail["test_evaluation_reviews"] = {
            evaluation_id: [item.model_dump(mode="json") for item in items]
            for evaluation_id, items in reviews.items()
        }
        return detail
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/crs/{cr_id}/test-evaluation-reviews", response_model=EvaluationReview, status_code=201)
def create_test_evaluation_review(cr_id: str, body: EvaluationReviewCreateRequest,
                                  request: Request) -> EvaluationReview:
    _check_origin(request)
    try:
        current = _detail(cr_id, request)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    snapshot = current["snapshot"]
    if body.snapshot_id != snapshot["snapshot_id"] or body.expected_source_revision != snapshot["source_revision"]:
        raise HTTPException(status_code=409, detail="BO source revision changed")
    actor, reason = body.actor.strip(), body.reason.strip()
    if not actor or len(reason) < 3:
        raise HTTPException(status_code=422, detail="Reviewer and reason are required")
    store = request.app.state.test_evaluation_store
    try:
        return store.append_review(
            body.evaluation_id, cr_id=cr_id,
            source_revision=snapshot["source_revision"],
            decision=body.decision, actor=actor, reason=reason,
        )
    except ValueError as error:
        code = 404 if str(error) == "Test evaluation not found" else 409
        raise HTTPException(status_code=code, detail=str(error)) from error


@router.get("/api/crs/{cr_id}/report")
def get_cr_report(cr_id: str, request: Request):
    _check_origin(request)
    try:
        d = _detail(cr_id, request)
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
        row = _cr_repository(request).get_frozen_export(export_id, cr_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy bản export của CR này.")
        payload = row["payload"]
    else:
        try:
            current = _detail(cr_id, request)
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
        _cr_repository(request).put_frozen_export(
            export_id, cr_id, current['snapshot']['snapshot_id'],
            current['autocab']['review']['revision'], payload)
    return Response(
        content=payload.encode(),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{cr_id}-review-{export_id}.json"'},
    )


@router.get("/api/crs/{cr_id}/autocab/jobs/{job_id}", response_model=PortalJob, response_model_exclude_unset=True)
def get_autocab_job(cr_id: str, job_id: str, request: Request,
                    advisor_store: AdvisorStore = Depends(_advisor_store)):
    _check_origin(request)
    ref = _cr_repository(request).get_job_reference(cr_id, job_id)
    if not ref:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ AutoCAB của CR này.")
    job = advisor_store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Advisory job not found in store.")

    job_dict = job.model_dump(mode="json")
    job_dict["queue"] = advisor_store.queue_state(job_id)
    try:
        current = _detail(cr_id, request)
        result = job_dict.get("advisory")
        job_dict["stale"] = (
            ref["source_revision"] != current["snapshot"]["source_revision"]
            or ref["snapshot_id"] != current["snapshot"]["snapshot_id"]
            or bool(result and result.get("review_revision", 0) != current["autocab"]["review"]["revision"])
            or bool(result and result.get("evaluation_versions", {}) != current_versions())
        )
    except (KeyError, ValueError):
        job_dict['stale'] = True
    return job_dict


def _require_cr_job(cr_id, job_id, repo):
    if repo.get_job_reference(cr_id, job_id) is None:
        raise HTTPException(404, 'Không tìm thấy tác vụ AutoCAB của CR này.')


@router.get('/api/crs/{cr_id}/autocab/jobs', response_model=JobHistory, response_model_exclude_unset=True)
def list_autocab_jobs(cr_id: str, request: Request,
                      advisor_store: AdvisorStore = Depends(_advisor_store)):
    _check_origin(request)
    try:
        current = _detail(cr_id, request)
    except KeyError:
        raise HTTPException(404, 'Không tìm thấy CR.')
    versions = current_versions()
    jobs = []
    for ref in _cr_repository(request).list_jobs(cr_id):
        job = advisor_store.get_job(ref['job_id'])
        if job is None:
            continue
        item = job.model_dump(mode='json')
        result = item.get('advisory')
        item['stale'] = (ref['source_revision'] != current['snapshot']['source_revision']
            or ref['snapshot_id'] != current['snapshot']['snapshot_id']
            or bool(result and (result.get('review_revision', 0) != current['autocab']['review']['revision']
                or result.get('evaluation_versions', {}) != versions)))
        jobs.append(item)
    return {'jobs': jobs}


@router.get('/api/crs/{cr_id}/autocab/jobs/{job_id}/events', response_model=JobEvents)
def autocab_events(cr_id: str, job_id: str, request: Request,
                   after_seq: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
                   advisor_store: AdvisorStore = Depends(_advisor_store)):
    _check_origin(request)
    _require_cr_job(cr_id, job_id, _cr_repository(request))
    events = advisor_store.events(job_id, after_seq, limit)
    return {'events': events, 'next_seq': events[-1]['seq'] if events else after_seq,
            'has_more': len(events) == limit}


@router.get('/api/crs/{cr_id}/autocab/jobs/{job_id}/log-export')
def autocab_log_export(cr_id: str, job_id: str, request: Request,
                       advisor_store: AdvisorStore = Depends(_advisor_store)):
    _check_origin(request)
    _require_cr_job(cr_id, job_id, _cr_repository(request))

    def lines():
        cursor = 0
        while True:
            events = advisor_store.events(job_id, cursor, 500)
            if not events:
                break
            for event in events:
                yield f"{event['timestamp']} [{event['level']}] {event['step']} ({event['code']}): {event['message']}\n"
            cursor = events[-1]['seq']

    return StreamingResponse(lines(), media_type='text/plain; charset=utf-8',
                             headers={'Content-Disposition': 'attachment; filename="autocab-log.txt"'})


@router.post("/api/sync", response_model=SyncResult)
async def sync_folders(request: Request):
    _check_post_origin(request)
    from app.compat.bo_bundles import load_bundle, bundle_findings
    root = _workspace_root()
    import re
    results = []
    folders = {}
    search_dirs = [root / "cab-assistant", root, Path("/workspace/cab-assistant"), _packages_dir()]
    for search_dir in search_dirs:
        if search_dir.is_dir():
            for p in search_dir.glob("CR_*"):
                if p.is_dir() and not p.is_symlink() and re.fullmatch(r"CR_[A-Za-z0-9_]+", p.name):
                    folders.setdefault(p.name, p)
    for cr_id, folder in sorted(folders.items()):
        try:
            status = _upsert_folder_cr(cr_id, folder, _cr_repository(request), request.app.state.artifact_store)
            # /api/sync has always reported a new folder as UPDATED; keep that contract.
            results.append({"id": cr_id, "status": "UPDATED" if status == "CREATED" else status})
        except Exception as exc:
            _cr_repository(request).mark_sync_error(cr_id, str(exc))
            results.append({"id": cr_id, "status": "ERROR", "error": str(exc)})
    return {"mode": "LOCAL_FOLDER", "synced_at": _now(), "results": results, "gnoc_connected": False}


@router.post("/api/import", response_model=RecordCreated, status_code=201)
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
    try:
        content = base64.b64decode(body.get("content", ""), validate=True)
    except (binascii.Error, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail='Nội dung tệp không hợp lệ.') from exc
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
    fields = {key: str(body.get(key, '')).strip()[:180] for key in ('creator', 'cab_user', 'unit')}
    digest = hashlib.sha256(content).hexdigest()
    repo = _cr_repository(request)
    repo.upsert_cr(cr_id, 'LOCAL_UPLOAD', cr_id, title=title, filename=name,
                   path=str(target), origin='LOCAL_UPLOAD', status='Đang CAB',
                   source_revision=digest, **fields)
    register_file(repo, request.app.state.artifact_store, cr_id, target, name, 'MOP', digest)
    return Response(
        content=json.dumps({"id": cr_id}, ensure_ascii=False),
        status_code=201,
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/autocab/jobs", response_model=PortalJob, response_model_exclude_unset=True)
async def enqueue_autocab_job(
    cr_id: str, request: Request,
    advisor_store: AdvisorStore = Depends(_advisor_store),
):
    _check_post_origin(request)
    body = await request.json()
    try:
        current = _detail(cr_id, request)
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
        coordination=review_state.get("coordination"),
        evaluation_versions=current_versions(),
        stages=["LINT", "CAB_RULES", "LLM", "IMPACT"],
    )
    from app.advisor.service import canonical_hash as ch
    request_hash = ch(advisory_request.model_dump(mode="json"))
    idempotency_key = _hashlib.sha256(request_hash.encode()).hexdigest()
    # Repeated clicks reuse an active job; a deliberate rerun gets a new identity.
    if body.get('rerun') is True:
        active_refs = _cr_repository(request).list_jobs(cr_id)
        existing = next((item for ref in active_refs if (item := advisor_store.get_job(ref['job_id'])) and item.status in {'QUEUED','RUNNING'}), None)
        if existing:
            return existing.model_dump(mode='json')
        idempotency_key += ':' + uuid.uuid4().hex


    try:
        job, replayed = advisor_store.enqueue_job(advisory_request, idempotency_key, request_hash)
    except IdempotencyConflict:
        job = advisor_store.get_job_by_key(idempotency_key)
        replayed = True
    except QueueFull as exc:
        raise HTTPException(status_code=429, detail=str(exc))

    job_dict = job.model_dump(mode="json")
    _cr_repository(request).register_job(cr_id, job_dict)
    status_code = 202 if job.status in ("QUEUED", "RUNNING") else 200
    return Response(
        content=json.dumps(job_dict, ensure_ascii=False),
        status_code=status_code,
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/autocab/corrections")
async def submit_correction(
    cr_id: str, request: Request,
    advisor_store: AdvisorStore = Depends(_advisor_store),
):
    _check_post_origin(request)
    body = await request.json()
    try:
        current = _detail(cr_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    if body.get("snapshot_id") != current["snapshot"]["snapshot_id"]:
        raise HTTPException(status_code=409, detail="Phiên bản hồ sơ đã thay đổi.")
    if body.get("kind") in ("FIELD_CONFIRM", "TOPOLOGY_IMPORT", "COORDINATION_IMPORT"):
        from app.advisor.cab_adapter import confirmed_values
        from app.advisor.topology import OfflineTopology
        from pydantic import ValidationError
        kind, value = body.get("kind"), body.get("value")
        if kind == "FIELD_CONFIRM":
            if not isinstance(value, dict):
                raise HTTPException(status_code=422, detail="Trường CAB cần giá trị và danh sách dẫn chứng.")
            _, errors = confirmed_values({body.get("target"): {**value, "state": "CONFIRMED"}})
            if errors:
                raise HTTPException(status_code=422, detail=str(errors))
        elif kind == "TOPOLOGY_IMPORT":
            try:
                value = OfflineTopology.model_validate(value).model_dump(mode="json")
            except ValidationError:
                raise HTTPException(status_code=422, detail="Topology không hợp lệ.")
        elif kind == "COORDINATION_IMPORT":
            from app.advisor.coordination import OfflineCoordination
            try:
                value = OfflineCoordination.model_validate(value).model_dump(mode="json")
            except ValidationError:
                raise HTTPException(status_code=422, detail="Lịch CR không hợp lệ: cần phiên bản, nguồn, thời gian có múi giờ và bằng chứng.")
        body["value"] = value
        current = _detail(cr_id, request)
        if body.get("snapshot_id") != current["snapshot"]["snapshot_id"]:
            raise HTTPException(status_code=409, detail="Hồ sơ thay đổi trong lúc kiểm tra dữ liệu. Tải lại CR.")
    try:
        result = _cr_repository(request).append_correction(
            current['snapshot'], expected_revision=body.get('expected_revision'),
            actor=body.get('actor'), reason=body.get('reason'), kind=body.get('kind'),
            target=body.get('target'), value=body.get('value'),
            advisory=current['autocab']['latest'])
    except ReviewConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=json.dumps(result, ensure_ascii=False),
        status_code=201,
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/simulate", response_model=RecordCreated)
async def simulate_cr(cr_id: str, request: Request):
    _check_post_origin(request)
    body = await request.json()
    from app.compat.bo_providers import SCENARIOS, simulate
    try:
        cr = _cr_repository(request).get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='Không tìm thấy CR.') from exc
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
    _cr_repository(request).save_run(cr_id, run_id, result)
    return Response(
        content=json.dumps({"id": run_id}, ensure_ascii=False),
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/review", response_model=ReviewSaved)
async def submit_review(cr_id: str, request: Request):
    _check_post_origin(request)
    body = await request.json()
    try:
        cr = _cr_repository(request).get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='Không tìm thấy CR.') from exc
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
    current = _detail(cr_id, request)
    advisory_id = body.get('advisory_id') or None
    source_revision = body.get('source_revision') or None
    if source_revision and source_revision != current['snapshot']['source_revision']:
        raise HTTPException(status_code=409, detail='Hồ sơ nguồn đã thay đổi. Tải lại trước khi ghi nhận.')
    latest_advisory = current.get('autocab', {}).get('latest')
    if advisory_id and (not latest_advisory or latest_advisory.get('advisory_id') != advisory_id or latest_advisory.get('stale')):
        raise HTTPException(status_code=409, detail='Kết quả AutoCAB đã thay đổi. Tải lại trước khi ghi nhận.')
    try:
        _cr_repository(request).save_decision(
            cr_id, current['snapshot']['snapshot_id'], file_hash=mop['hash'],
            run_id=body.get('run_id'), decision=decision, note=note,
            source_revision=current['snapshot']['source_revision'], advisory_id=advisory_id)
    except ReviewConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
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

def _current_mop(cr: dict):
    from app.compat.bo_parser import MopError, parse_mop
    if cr.get("sync_error"):
        raise ValueError("Lỗi đồng bộ nguồn: " + cr["sync_error"])
    if cr["origin"] == "LOCAL_FOLDER":
        from app.compat.bo_bundles import load_bundle, bundle_findings
        b = load_bundle(Path(cr['path']) if Path(cr['path']).is_dir() else _resolve_cr_dir(cr['id']))
        mop = b["mop"]
        mop["mop_hash"] = mop["hash"]
        mop["hash"] = b["fingerprint"]
        mop["findings"] += bundle_findings(b)
        return mop
    path = Path(cr["path"])
    if not path.is_file():
        root = _workspace_root()
        for candidate in [
            root / "cab-assistant" / cr["filename"],
            root / cr["filename"],
            Path("/workspace/cab-assistant") / cr["filename"],
            _get_data_dir() / "uploads" / cr["filename"],
        ]:
            if candidate.is_file():
                path = candidate
                break
    return parse_mop(str(path), cr["filename"], occurrence_namespace=cr["id"])


def _build_detail(cr_id: str, repo: CRRepository, advisor_store: AdvisorStore) -> dict:
    from app.compat.bo_bundles import load_bundle, bundle_findings, read_guide_docx
    cr = repo.get_studio_cr(cr_id)
    try:
        mop = _current_mop(cr)
    except Exception as exc:
        raise ValueError(str(exc))

    root = _workspace_root()
    if cr["origin"] == "LOCAL_FOLDER":
        b = load_bundle(Path(cr['path']) if Path(cr['path']).is_dir() else _resolve_cr_dir(cr_id))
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

    runs = repo.list_runs(cr_id)
    reviews = repo.list_decisions(cr_id)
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

    snapshot = repo.save_source_snapshot(snapshot)
    review_state = repo.read_review(snapshot['snapshot_id'])
    advisory = None
    for ref in repo.list_jobs(cr_id):
        job = advisor_store.get_job(ref['job_id'])
        if job and job.advisory:
            advisory = job.advisory.model_dump(mode='json')
            break
    if advisory:
        advisory["stale"] = (
            advisory.get("source_revision") != snapshot["source_revision"]
            or advisory.get("parse_id") != snapshot["parse_id"]
            or advisory.get("review_revision", 0) != review_state["revision"]
            or advisory.get("evaluation_versions", {}) != current_versions()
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
