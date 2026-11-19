"""Browser import of a CR package folder (MOP is mandatory).

Files are validated and staged outside the packages directory, checked with
`load_bundle` (the same loader used by folder sync), then swapped in. A package
without a MOP workbook is rejected before anything is stored.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from app.compat.bo_bundles import CR_META_FIELDS, CR_META_FILE, bundle_role, load_bundle
from app.compat.bo_parser import MopError
from app.parsers.manual_contract import TemplateError
from app.text import msg

MAX_FILES = 20
MAX_FILE_BYTES = 8_000_000
MAX_TOTAL_BYTES = 40_000_000
SUPPORTED = {".xlsx", ".docx"}
PACKAGE_PREFIX = "CR_PKG_"
CODE_RE = re.compile(r"[A-Za-z0-9_]{1,40}")


class PackageError(ValueError):
    """The package is not acceptable; the message is shown to the BO engineer."""


@dataclass
class FileReport:
    path: str
    filename: str
    size: int
    role: str | None
    status: str  # ACCEPTED | IGNORED | REJECTED
    reason: str = ""


@dataclass
class Inspection:
    files: list[FileReport] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def accepted_files(self) -> list[FileReport]:
        return [f for f in self.files if f.status == "ACCEPTED"]

    @property
    def ok(self) -> bool:
        return not self.errors


def _top_level_name(path: str) -> tuple[str | None, str]:
    """Return (filename, ignore_reason). Only files directly inside the chosen folder count."""
    parts = [p for p in PurePosixPath(path.replace("\\", "/")).parts if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        return None, msg("compat.package_import.invalid_path")
    if len(parts) > 2:
        return None, msg("compat.package_import.nested_path")
    return parts[-1], ""


def inspect_package(files: list[tuple[str, bytes]], workdir: Path) -> Inspection:
    """Classify uploaded files. `files` is [(relative_path, content)]; `workdir` is a scratch dir."""
    result = Inspection()
    if len(files) > MAX_FILES:
        result.errors.append(msg("compat.package_import.too_many_files", max_files=MAX_FILES))
        return result
    seen: set[str] = set()
    total = 0
    mops = 0
    workdir.mkdir(parents=True, exist_ok=True)
    for index, (path, content) in enumerate(files):
        name, why = _top_level_name(path)
        size = len(content)
        if name is None:
            result.files.append(FileReport(path, PurePosixPath(path).name or path, size, None, "IGNORED", why))
            continue
        suffix = PurePosixPath(name).suffix.lower()
        if name.startswith("~$") or name.startswith(".~lock."):
            result.files.append(FileReport(path, name, size, None, "IGNORED", msg("compat.package_import.office_lock_file")))
            continue
        if suffix not in SUPPORTED:
            result.files.append(FileReport(path, name, size, None, "IGNORED", msg("compat.package_import.unsupported_extension")))
            continue
        if name.lower() in seen:
            result.files.append(FileReport(path, name, size, None, "REJECTED", msg("compat.package_import.duplicate_name")))
            result.errors.append(msg("compat.package_import.duplicate_name_detail", name=name))
            continue
        seen.add(name.lower())
        if size > MAX_FILE_BYTES:
            result.files.append(FileReport(path, name, size, None, "REJECTED", msg("compat.package_import.file_too_large")))
            result.errors.append(msg("compat.package_import.file_too_large_detail", name=name))
            continue
        total += size
        # Keep the real filename: bundle_role() uses it (e.g. "guide" in the name).
        scratch = workdir / str(index) / name
        scratch.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_bytes(content)
        try:
            role = bundle_role(scratch)
        except Exception as exc:  # unreadable/corrupt Office file
            result.files.append(FileReport(path, name, size, None, "REJECTED", msg("compat.package_import.unreadable_detail", exc=exc)))
            result.errors.append(msg("compat.package_import.unreadable_file", name=name))
            continue
        mops += role == "mop"
        result.files.append(FileReport(path, name, size, role, "ACCEPTED"))
    if total > MAX_TOTAL_BYTES:
        result.errors.append(msg("compat.package_import.total_too_large"))
    if mops == 0:
        result.errors.append(msg("compat.package_import.missing_mop"))
    return result


def create_package(files: list[tuple[str, bytes]], meta: dict, code: str, packages_dir: Path, staging_dir: Path) -> tuple[str, Path]:
    """Validate, stage, verify with load_bundle, then swap into `packages_dir`. Returns (cr_id, folder)."""
    code = (code or "").strip()
    if code and not CODE_RE.fullmatch(code):
        raise PackageError(msg("compat.package_import.invalid_code"))
    stage_root = staging_dir / uuid.uuid4().hex
    try:
        inspection = inspect_package(files, stage_root / "_scratch")
        if not inspection.ok:
            raise PackageError(" ".join(inspection.errors))
        accepted = {f.path: f for f in inspection.accepted_files}
        digest = hashlib.sha256()
        entries = sorted((accepted[path].filename, content) for path, content in files if path in accepted)
        for name, content in entries:
            digest.update(name.encode() + hashlib.sha256(content).digest())
        cr_id = PACKAGE_PREFIX + (code or digest.hexdigest()[:12].upper())
        staged = stage_root / cr_id
        staged.mkdir(parents=True)
        for name, content in entries:
            (staged / name).write_bytes(content)
        (staged / CR_META_FILE).write_text(
            json.dumps({k: str(meta.get(k, "")).strip()[:180] for k in CR_META_FIELDS}, ensure_ascii=False), encoding="utf-8")
        try:
            load_bundle(staged)
        except (MopError, TemplateError) as exc:
            raise PackageError(str(exc)) from exc
        packages_dir.mkdir(parents=True, exist_ok=True)
        folder = packages_dir / cr_id
        previous = None
        if folder.exists():
            previous = packages_dir / f".{cr_id}.old-{uuid.uuid4().hex[:8]}"
            folder.rename(previous)
        shutil.move(str(staged), str(folder))
        if previous is not None:
            shutil.rmtree(previous, ignore_errors=True)
        return cr_id, folder
    finally:
        shutil.rmtree(stage_root, ignore_errors=True)
