"""CAB Studio: CR list and detail, folder sync, MOP upload, simulation, report and review export."""
from __future__ import annotations

from typing import Any

import base64
import binascii
import hashlib
import json
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response

from app.cr import detail as cr_detail
from app.cr.schemas import CRDetail, CRSummary, RecordCreated, SyncResult
from app.compat.bo_parser import parse_mop
from app.cr.sources import register_file, upsert_folder_cr as _upsert_folder_cr
from app.api import cab_common as common
from app.api.cab_schemas import ImportMopRequest, SimulateRequest
from app.text import msg

router = APIRouter(tags=["cab-studio-crs"])


@router.get("/api/autocab/review-schema", response_model=dict[str, Any])
def cab_review_schema(request: Request):
    """Serve the existing CAB form contract using the portal's origin guard."""
    common._check_origin(request)
    from app.rules.cab_models import CREvaluationRequest
    from app.advisor.cab_adapter import GROUP_INPUTS
    return {"schema": CREvaluationRequest.model_json_schema(),
            "groups": {key: list(value) for key, value in GROUP_INPUTS.items()}}


@router.get("/api/crs", response_model=list[CRSummary])
def list_crs(request: Request):
    common._check_origin(request)
    values = common._cr_repository(request).list_studio_crs()
    for value in values:
        value.pop('path', None)
        value.pop('bundle', None)
    return values


@router.get("/api/crs/{cr_id}", response_model=CRDetail)
def get_cr_detail(cr_id: str, request: Request):
    common._check_origin(request)
    try:
        detail = common._detail(cr_id, request)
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
        return cr_detail.for_browser(detail)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/crs/{cr_id}/report", response_class=Response)
def get_cr_report(cr_id: str, request: Request):
    common._check_origin(request)
    try:
        d = common._detail(cr_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    from app.api.cab_brief import _brief
    from app.cr.brief import to_markdown
    report = common._build_report(cr_id, d) + "\n\n" + to_markdown(_brief(cr_id, request)[0])
    return Response(
        content=report.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="CAB-{cr_id}.md"'},
    )


@router.get("/api/crs/{cr_id}/autocab/review-export", response_class=Response)
@router.get("/api/crs/{cr_id}/autocab/review-export/{export_id}", response_class=Response)
def get_review_export(cr_id: str, request: Request, export_id: str | None = None):
    common._check_origin(request)
    if export_id:
        row = common._cr_repository(request).get_frozen_export(export_id, cr_id)
        if row is None:
            raise HTTPException(status_code=404, detail=msg("api.cab_crs.export_not_found"))
        payload = row["payload"]
    else:
        try:
            current = common._detail(cr_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        export_id = uuid.uuid4().hex
        advisory = current["autocab"]["latest"]
        bundle = {
            "export_id": export_id, "created_at": common._now(),
            "snapshot": current["snapshot"], "review": current["autocab"]["review"],
            "advisory": advisory if advisory and not advisory["stale"] else None,
            "notice": msg("api.cab_crs.export_notice"),
        }
        payload = json.dumps(bundle, ensure_ascii=False, sort_keys=True, indent=2)
        common._cr_repository(request).put_frozen_export(
            export_id, cr_id, current['snapshot']['snapshot_id'],
            current['autocab']['review']['revision'], payload)
    return Response(
        content=payload.encode(),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{cr_id}-review-{export_id}.json"'},
    )


@router.post("/api/sync", response_model=SyncResult)
async def sync_folders(request: Request):
    common._check_post_origin(request)
    root = common._workspace_root()
    import re
    results = []
    folders = {}
    search_dirs = [root / "cab-assistant", root, Path("/workspace/cab-assistant"), common._packages_dir()]
    for search_dir in search_dirs:
        if search_dir.is_dir():
            for p in search_dir.glob("CR_*"):
                if p.is_dir() and not p.is_symlink() and re.fullmatch(r"CR_[A-Za-z0-9_]+", p.name):
                    folders.setdefault(p.name, p)
    for cr_id, folder in sorted(folders.items()):
        try:
            status = _upsert_folder_cr(cr_id, folder, common._cr_repository(request), request.app.state.artifact_store)
            # /api/sync has always reported a new folder as UPDATED; keep that contract.
            results.append({"id": cr_id, "status": "UPDATED" if status == "CREATED" else status})
        except Exception as exc:
            common._cr_repository(request).mark_sync_error(cr_id, str(exc))
            results.append({"id": cr_id, "status": "ERROR", "error": str(exc)})
    return {"mode": "LOCAL_FOLDER", "synced_at": common._now(), "results": results, "gnoc_connected": False}


@router.post("/api/import", response_model=RecordCreated, status_code=201)
async def import_mop(body: ImportMopRequest, request: Request):
    common._check_post_origin(request)
    name = body.filename
    if not name.lower().endswith(".xlsx") or len(name) > 220 or any(c in name for c in "/\\\r\n"):
        raise HTTPException(status_code=400, detail=msg("api.cab_crs.only_xlsx"))
    title = body.title.strip()
    if not title or len(title) > 180:
        raise HTTPException(status_code=400, detail=msg("api.cab_crs.title_length"))
    try:
        content = base64.b64decode(body.content, validate=True)
    except (binascii.Error, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=msg("api.cab_crs.invalid_file_content")) from exc
    if len(content) > common.MAX_UPLOAD:
        raise HTTPException(status_code=400, detail=msg("api.cab_crs.file_too_large"))
    data_dir = common._get_data_dir()
    with tempfile.TemporaryDirectory() as td:
        temp = Path(td) / "upload.xlsx"
        temp.write_bytes(content)
        try:
            parse_mop(temp, name)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=msg("api.cab_crs.mop_import_failed", error=str(exc)))
    cr_id = "CR-LOCAL-" + uuid.uuid4().hex[:10].upper()
    target = data_dir / "uploads" / (cr_id + ".xlsx")
    target.write_bytes(content)
    fields = {key: getattr(body, key).strip()[:180] for key in ('creator', 'cab_user', 'unit')}
    digest = hashlib.sha256(content).hexdigest()
    repo = common._cr_repository(request)
    repo.upsert_cr(cr_id, 'LOCAL_UPLOAD', cr_id, title=title, filename=name,
                   path=str(target), origin='LOCAL_UPLOAD', status=msg("api.cab_crs.status_in_cab"),
                   source_revision=digest, **fields)
    register_file(repo, request.app.state.artifact_store, cr_id, target, name, 'MOP', digest)
    return Response(
        content=json.dumps({"id": cr_id}, ensure_ascii=False),
        status_code=201,
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/simulate", response_model=RecordCreated)
async def simulate_cr(cr_id: str, body: SimulateRequest, request: Request):
    common._check_post_origin(request)
    from app.compat.bo_providers import SCENARIOS, simulate
    try:
        cr = common._cr_repository(request).get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=msg("api.common.cr_not_found")) from exc
    try:
        mop = common._current_mop(cr)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if body.file_hash != mop["hash"]:
        raise HTTPException(status_code=409, detail=msg("api.common.source_file_changed"))
    scenario = body.scenario
    if scenario not in SCENARIOS:
        raise HTTPException(status_code=400, detail=msg("api.cab_crs.invalid_scenario"))
    result = simulate(mop, scenario)
    run_id = uuid.uuid4().hex
    common._cr_repository(request).save_run(cr_id, run_id, result)
    return Response(
        content=json.dumps({"id": run_id}, ensure_ascii=False),
        media_type="application/json",
    )

