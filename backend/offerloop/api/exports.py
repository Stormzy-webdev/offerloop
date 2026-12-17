"""CV PDFs and the "applied" mark."""

from __future__ import annotations

import os
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

from ..exports import Export, ExportError, export_pdf, mark_applied, undo_applied
from ..jobs import Job
from ..pdf.render import PdfError
from .deps import get_db

router = APIRouter(prefix="/api", tags=["exports"])


@router.post("/jobs/{job_id}/pdf")
def make_pdf(job_id: int, request: Request, pages: int = Query(2, ge=1, le=2), conn: sqlite3.Connection = Depends(get_db)) -> Export:
    # A plain `def` route: FastAPI runs it in a worker thread, which Playwright's sync API needs.
    try:
        return export_pdf(conn, job_id, request.app.state.paths, max_pages=pages)
    except (ExportError, PdfError) as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.get("/exports/{file_name}")
def get_export(file_name: str, request: Request) -> FileResponse:
    folder = request.app.state.paths.exports.resolve()
    path = (folder / file_name).resolve()
    # Only files directly in the exports folder (blocks ../ tricks).
    if path.parent != folder or path.suffix.lower() != ".pdf" or not path.is_file():
        raise HTTPException(status_code=404, detail="PDF not found")
    # inline: the browser shows it in a tab instead of downloading it again.
    return FileResponse(path, media_type="application/pdf", content_disposition_type="inline", filename=path.name)


@router.post("/exports/open-folder")
def open_folder(request: Request) -> dict:
    """Open private/exports in File Explorer (the app only ever runs on this PC)."""
    folder = request.app.state.paths.exports
    folder.mkdir(parents=True, exist_ok=True)
    os.startfile(folder)  # Windows only, like the rest of Offerloop
    return {"ok": True}


@router.post("/jobs/{job_id}/applied")
def applied(job_id: int, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Job:
    try:
        return mark_applied(conn, job_id, request.app.state.paths)
    except ExportError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.delete("/jobs/{job_id}/applied")
def undo(job_id: int, conn: sqlite3.Connection = Depends(get_db)) -> Job:
    try:
        return undo_applied(conn, job_id)
    except ExportError as error:
        raise HTTPException(status_code=409, detail=str(error))
