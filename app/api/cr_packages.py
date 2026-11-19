from fastapi import APIRouter, HTTPException, status

from app.intake.models import CRPackage, CRPackageCreateRequest, CRPackageProcessResponse
from app.intake.service import IntakeValidationError, package_service
from app.text import msg


router = APIRouter(prefix="/api/v1/cr-packages", tags=["cr-packages"])


@router.post("", response_model=CRPackage, status_code=status.HTTP_201_CREATED)
def create_package(request: CRPackageCreateRequest) -> CRPackage:
    try:
        return package_service.create(request)
    except IntakeValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("", response_model=list[CRPackage])
def list_packages() -> list[CRPackage]:
    return package_service.list()


@router.get("/{package_id}", response_model=CRPackage)
def get_package(package_id: str) -> CRPackage:
    package = package_service.get(package_id)
    if package is None:
        raise HTTPException(status_code=404, detail=msg("api.cr_packages.package_not_found"))
    return package


@router.post("/{package_id}/process", response_model=CRPackageProcessResponse)
def process_package(package_id: str) -> CRPackageProcessResponse:
    result = package_service.process(package_id)
    if result is None:
        raise HTTPException(status_code=404, detail=msg("api.cr_packages.package_not_found"))
    return result
