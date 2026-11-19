"""CAB Studio: import a whole CR package folder (MOP mandatory)."""
from __future__ import annotations

import base64
import binascii
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.cab_common import (
    _check_post_origin, _get_data_dir, _packages_dir, _cr_repository,
)
from app.cr.sources import upsert_folder_cr
from app.compat.package_import import PackageError, create_package, inspect_package
from app.text import msg

router = APIRouter(prefix="/api/import", tags=["cab-import"])


class UploadedFile(BaseModel):
    path: str = Field(min_length=1, max_length=400, description="Relative path as given by the browser")
    content: str = Field(description="Base64 file content")


class InspectRequest(BaseModel):
    files: list[UploadedFile] = Field(min_length=1, max_length=60)


class FileReportModel(BaseModel):
    path: str
    filename: str
    size: int
    role: str | None
    status: str
    reason: str = ""


class InspectResponse(BaseModel):
    ok: bool
    errors: list[str]
    files: list[FileReportModel]


class PackageRequest(InspectRequest):
    code: str = Field(default="", max_length=40, description="Optional CR number; re-importing the same code replaces the package")
    title: str = Field(default="", max_length=180)
    creator: str = Field(default="", max_length=180)
    cab_user: str = Field(default="", max_length=180)
    unit: str = Field(default="", max_length=180)


class PackageResponse(BaseModel):
    id: str
    status: str  # CREATED | UPDATED | UNCHANGED


def _decode(files: list[UploadedFile]) -> list[tuple[str, bytes]]:
    decoded = []
    for item in files:
        try:
            decoded.append((item.path, base64.b64decode(item.content, validate=True)))
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=400, detail=msg("api.cab_import.invalid_file_content", path=item.path))
    return decoded


@router.post("/inspect", response_model=InspectResponse)
def inspect(body: InspectRequest, request: Request) -> InspectResponse:
    _check_post_origin(request)
    files = _decode(body.files)
    with tempfile.TemporaryDirectory() as scratch:
        report = inspect_package(files, Path(scratch))
    return InspectResponse(
        ok=report.ok, errors=report.errors,
        files=[FileReportModel(**vars(f)) for f in report.files],
    )


@router.post("/package", response_model=PackageResponse, status_code=201)
def import_package(body: PackageRequest, request: Request) -> PackageResponse:
    _check_post_origin(request)
    files = _decode(body.files)
    staging = _get_data_dir() / ".staging"
    staging.mkdir(parents=True, exist_ok=True)
    try:
        cr_id, folder = create_package(
            files, body.model_dump(include={"title", "creator", "cab_user", "unit"}),
            body.code, _packages_dir(), staging,
        )
        status = upsert_folder_cr(cr_id, folder, _cr_repository(request), request.app.state.artifact_store)
    except PackageError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return PackageResponse(id=cr_id, status=status)
