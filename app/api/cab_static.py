"""CAB Studio static shell under /cab/ (separate from the topology UI under /static/)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse


router = APIRouter(tags=["cab-studio-static"])


@router.get("/cab", include_in_schema=False)
@router.get("/cab/", include_in_schema=False)
def cab_index():
    """Serve the CAB Studio UI shell."""
    static_dir = Path(__file__).resolve().parents[1] / "static" / "cab"
    return FileResponse(
        static_dir / "index.html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"},
    )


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

