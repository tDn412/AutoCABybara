from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import threading
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import uuid4

from pydantic import BaseModel

from app.intake.classifier import PURPOSE_LABELS, classify_artifact
from app.intake.models import (
    ArtifactProcessResult,
    ArtifactPurpose,
    ArtifactSupport,
    CRPackage,
    CRPackageCreateRequest,
    CRPackageProcessResponse,
    CRPackageStatus,
    FileArtifact,
)
from app.parsers.manual_package import parse_document, command_pairs, kpi_records, reconcile
from app.parsers.package_llm import annotate_package_steps
from app.text import msg


MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_PACKAGE_BYTES = 100 * 1024 * 1024


class IntakeValidationError(ValueError):
    pass


@dataclass
class _StoredPackage:
    package: CRPackage
    contents: dict[str, bytes]


class CRPackageService:
    def __init__(self, processed_path: Path | None = None) -> None:
        self._packages: dict[str, _StoredPackage] = {}
        self._lock = threading.RLock()
        self._processed_path = processed_path

    def _processed_packages(self) -> dict[str, CRPackage]:
        if self._processed_path is None or not self._processed_path.exists():
            return {}
        with self._processed_path.open(encoding="utf-8") as source:
            return {
                item.package_id: item
                for item in (CRPackage.model_validate(raw) for raw in json.load(source))
            }

    def _save_processed(self, package: CRPackage) -> None:
        if self._processed_path is None:
            return
        packages = self._processed_packages()
        packages[package.package_id] = package
        self._processed_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with NamedTemporaryFile("w", encoding="utf-8", dir=self._processed_path.parent, delete=False) as target:
                temporary_path = Path(target.name)
                json.dump([item.model_dump(mode="json") for item in packages.values()], target, ensure_ascii=False)
            os.replace(temporary_path, self._processed_path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    @staticmethod
    def _safe_path(relative_path: str, filename: str) -> PurePosixPath:
        path = PurePosixPath(relative_path.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or path.name != filename:
            raise IntakeValidationError(msg("intake.service.unsafe_path", path=relative_path))
        return path

    @staticmethod
    def _infer_cr_id(name: str, paths: list[str]) -> str | None:
        haystack = " ".join([name, *paths])
        matches = re.findall(r"\b(?:CR[_-]?(?:NORMAL|EMERGENCY)[_-]?[A-Z0-9_-]+|CR[_-]?[A-Z0-9_-]{4,})\b", haystack, re.IGNORECASE)
        return matches[0].upper() if matches else None

    def create(self, request: CRPackageCreateRequest) -> CRPackage:
        artifacts: list[FileArtifact] = []
        contents: dict[str, bytes] = {}
        total_size = 0
        seen_hashes: dict[str, str] = {}
        for upload in request.files:
            path = self._safe_path(upload.relative_path, upload.filename)
            try:
                content = base64.b64decode(upload.content_base64, validate=True)
            except (binascii.Error, ValueError) as error:
                raise IntakeValidationError(msg("intake.service.invalid_base64", path=upload.relative_path)) from error
            if len(content) != upload.size_bytes:
                raise IntakeValidationError(msg("intake.service.size_mismatch", path=upload.relative_path))
            if len(content) > MAX_FILE_BYTES:
                raise IntakeValidationError(msg("intake.service.file_too_large", path=upload.relative_path))
            total_size += len(content)
            if total_size > MAX_PACKAGE_BYTES:
                raise IntakeValidationError(msg("intake.service.package_too_large"))
            digest = hashlib.sha256(content).hexdigest()
            if upload.sha256 and upload.sha256.lower() != digest:
                raise IntakeValidationError(msg("intake.service.sha256_mismatch", path=upload.relative_path))
            classification = classify_artifact(str(path), content)
            artifact_id = f"artifact:{uuid4()}"
            reasons = list(classification.reasons)
            support = classification.support
            if digest in seen_hashes and support == ArtifactSupport.READY:
                support = ArtifactSupport.IGNORED
                reasons.append(msg("intake.service.duplicate_content", other=seen_hashes[digest]))
            else:
                seen_hashes[digest] = str(path)
            artifact = FileArtifact(
                id=artifact_id,
                relative_path=str(path),
                filename=path.name,
                extension=path.suffix.lower(),
                size_bytes=len(content),
                sha256=digest,
                purpose=classification.purpose,
                purpose_label=PURPOSE_LABELS[classification.purpose],
                parser=classification.parser,
                support_status=support,
                reasons=reasons,
                metadata=classification.metadata,
            )
            artifacts.append(artifact)
            contents[artifact_id] = content

        package_kind = "VIPA" if any(item.purpose == ArtifactPurpose.VIPA_SCRIPT for item in artifacts) else "MANUAL"
        required = {ArtifactPurpose.VIPA_SCRIPT if package_kind == "VIPA" else ArtifactPurpose.MOP, ArtifactPurpose.GUIDE}
        if package_kind == "MANUAL":
            required.update({ArtifactPurpose.CHECKLIST, ArtifactPurpose.FORM_TEST})
        available = {item.purpose for item in artifacts if item.support_status == ArtifactSupport.READY}
        missing = sorted(item.value for item in required - available)
        completeness = round(100 * (len(required) - len(missing)) / len(required))
        counts = Counter(item.support_status.value for item in artifacts)
        warnings = [msg("intake.service.unsupported_files", count=counts[ArtifactSupport.UNSUPPORTED.value])] if counts[ArtifactSupport.UNSUPPORTED.value] else []
        package = CRPackage(
            package_id=f"cr-package:{uuid4()}",
            package_name=request.package_name,
            source_system=request.source_system,
            status=CRPackageStatus.READY if not missing else CRPackageStatus.PARTIAL,
            inferred_cr_id=self._infer_cr_id(request.package_name, [item.relative_path for item in artifacts]),
            package_kind=package_kind,
            artifacts=artifacts,
            counts={key: counts[key] for key in ArtifactSupport},
            completeness_percent=completeness,
            missing_components=missing,
            warnings=warnings,
            created_at=datetime.now(timezone.utc),
        )
        with self._lock:
            self._packages[package.package_id] = _StoredPackage(package, contents)
        return package.model_copy(deep=True)

    def list(self) -> list[CRPackage]:
        with self._lock:
            packages = self._processed_packages()
            packages.update((key, item.package) for key, item in self._packages.items())
            return [item.model_copy(deep=True) for item in packages.values()]

    def get(self, package_id: str) -> CRPackage | None:
        with self._lock:
            stored = self._packages.get(package_id)
            package = stored.package if stored else self._processed_packages().get(package_id)
            return package.model_copy(deep=True) if package else None

    def process(self, package_id: str) -> CRPackageProcessResponse | None:
        with self._lock:
            stored = self._packages.get(package_id)
            if not stored:
                return None
            stored.package.status = CRPackageStatus.PROCESSING

        documents = []
        metadata: dict[str, object] = {}
        nodes: list[dict] = []
        commands: list[dict] = []
        kpis: list[dict] = []
        results: list[ArtifactProcessResult] = []
        for artifact in stored.package.artifacts:
            if artifact.support_status != ArtifactSupport.READY:
                results.append(ArtifactProcessResult(
                    artifact_id=artifact.id, filename=artifact.filename, status=artifact.support_status.value,
                    warnings=artifact.reasons,
                ))
                continue
            content = stored.contents[artifact.id]
            try:
                with TemporaryDirectory(prefix="autocab-intake-") as directory:
                    path = Path(directory) / artifact.filename
                    path.write_bytes(content)
                    document = parse_document(path, artifact.purpose, stored.package.inferred_cr_id or package_id)
                document["relative_path"] = artifact.relative_path
                documents.append(document)
                if "mop" in document:
                    mop = document["mop"]
                    metadata["title"] = mop["mop_code"]
                    nodes.extend(mop["nodes"])
                    pairs = command_pairs(mop, artifact.relative_path + "::")
                    commands.extend(pairs)
                    metrics = kpi_records(document)
                    kpis.extend(metrics)
                    extracted = {"target_nodes": len(mop["nodes"]), "command_pairs": len(pairs), "kpi_metrics": len(metrics)}
                elif artifact.purpose == ArtifactPurpose.GUIDE:
                    extracted = {"parameters": len(document["parameters"]), "guide_fields": sum(f["state"] == "EXTRACTED" for f in document["guide_fields"])}
                else:
                    extracted = {"checklist_rows" if artifact.purpose == ArtifactPurpose.CHECKLIST else "test_cases": len(document["records"])}
                warnings = [msg("intake.service.finding_line", code=f['code'], source=f['source'], detail=f['detail']) for f in document["findings"]]
                results.append(ArtifactProcessResult(artifact_id=artifact.id, filename=artifact.filename,
                                                     status=document["extraction_status"], extracted=extracted, warnings=warnings))
            except Exception as error:
                results.append(ArtifactProcessResult(artifact_id=artifact.id, filename=artifact.filename, status="FAILED", warnings=[str(error)]))

        def as_dict(item: object) -> dict:
            if isinstance(item, BaseModel):
                return item.model_dump(mode="json")
            if isinstance(item, dict):
                return item
            raise TypeError(msg("intake.service.invalid_parser_result", type=type(item).__name__))

        commands = [as_dict(item) for item in commands]
        kpis = [as_dict(item) for item in kpis]
        metadata["documents"] = documents
        metadata["cross_checks"] = reconcile(documents)
        llm_parse = annotate_package_steps([c for c in commands if c.get("field_states", {}).get("command") == "EXTRACTED"])
        # Preserve order while removing parser duplicates.
        unique_nodes = list({(item.get("name"), item.get("ip")): item for item in nodes}.values())
        blockers: list[str] = []
        if not unique_nodes:
            blockers.append(msg("intake.service.no_target_nodes"))
        if any(item.status != "PROCESSED" for item in results):
            blockers.append(msg("intake.service.incomplete_extraction"))
        if any(doc["content_status"] == "INCOMPLETE" for doc in documents):
            blockers.append(msg("intake.service.missing_or_unverified_data"))
        if metadata["cross_checks"]:
            blockers.append(msg("intake.service.cross_document_checks"))
        blockers.append(msg("intake.service.nodes_not_reconciled"))
        failed = any(item.status == "FAILED" for item in results)
        with self._lock:
            stored.package.status = CRPackageStatus.FAILED if failed else CRPackageStatus.REQUIRES_REVIEW
            stored.package.processed_at = datetime.now(timezone.utc)
            package = stored.package.model_copy(deep=True)
            if not failed:
                self._save_processed(package)
        return CRPackageProcessResponse(
            package=package,
            metadata=metadata,
            target_nodes=unique_nodes,
            paired_commands=commands,
            kpi_metrics=kpis,
            llm_parse=llm_parse,
            file_results=results,
            provenance={
                "source_system": package.source_system,
                "package_id": package.package_id,
                "artifact_hashes": {item.relative_path: item.sha256 for item in package.artifacts},
                "processed_at": package.processed_at.isoformat() if package.processed_at else None,
                "schema_version": "2.0",
            },
            ready_for_review_queue=False,
            review_blockers=blockers,
        )


package_service = CRPackageService(Path(__file__).resolve().parents[2] / "data" / "processed_cr_packages.json")
