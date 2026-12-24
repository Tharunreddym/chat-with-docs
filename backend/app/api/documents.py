import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response, UploadFile

from app.api.deps import Documents, Workspace
from app.schemas import DocumentListOut, DocumentOut, PageOut
from app.services.page_image import draw_page
from app.services.parsing import detect_kind

router = APIRouter()


# These endpoints are not async on purpose: FastAPI runs them in threads, so slow files block nobody.
@router.post("/upload", response_model=DocumentOut, status_code=202)
def upload_document(
    file: UploadFile, request: Request, tasks: BackgroundTasks, workspace: Workspace, documents: Documents
):
    """Accepts a file and returns at once. Reading it continues in the background."""
    request.app.state.upload_limit.check(request)
    settings = documents.settings
    filename = Path((file.filename or "document").replace("\\", "/")).name[:200]
    head = file.file.read(2048)
    kind = detect_kind(filename, head)
    if not head:
        raise HTTPException(400, "This file is empty.")
    if not kind:
        raise HTTPException(415, "This is not a readable PDF, Word (.docx), text or Markdown file.")

    with tempfile.NamedTemporaryFile(dir=settings.files_dir, prefix="upload-", delete=False) as out:
        temporary = Path(out.name)
        size = 0
        block = head
        while block and size <= settings.max_upload_bytes:
            size += len(block)
            out.write(block)
            block = file.file.read(1024 * 1024)
    try:
        if size > settings.max_upload_bytes:
            raise HTTPException(413, f"This file is larger than {settings.max_upload_size_mb} MB.")
        document, is_new = documents.add(workspace, filename, kind, temporary)
    finally:
        temporary.unlink(missing_ok=True)
    if is_new:
        tasks.add_task(documents.ingest, document["id"])
    return dict(document)


@router.get("", response_model=DocumentListOut)
def list_documents(workspace: Workspace, documents: Documents):
    rows = [dict(row) for row in documents.overview(workspace)]
    return {"documents": rows, "total": len(rows)}


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, workspace: Workspace, documents: Documents):
    if not documents.delete(workspace, document_id):
        raise HTTPException(404, "Document not found.")


def _marked_text(passage, quote: str) -> str:
    """The quote if it really is part of the passage, otherwise the whole passage."""
    return quote if quote and quote in passage["text"] else passage["text"]


@router.get("/{document_id}/pages/{number}", response_model=PageOut)
def read_page(
    document_id: str, number: int, workspace: Workspace, documents: Documents, chunk: int | None = None, quote: str = ""
):
    page, passage = documents.page(workspace, document_id, number, chunk)
    if not page:
        raise HTTPException(404, "Page not found.")
    highlight = None
    if passage:
        marked = _marked_text(passage, quote)
        start = passage["start"] + passage["text"].index(marked)
        highlight = (start, start + len(marked))
    return {"number": number, "text": page["text"], "highlight": highlight}


@router.get("/{document_id}/pages/{number}/image")
def page_image(
    document_id: str, number: int, workspace: Workspace, documents: Documents, chunk: int | None = None, quote: str = ""
):
    """The page as it looks in the PDF, with the passage marked in yellow."""
    page, passage = documents.page(workspace, document_id, number, chunk)
    if not page or page["kind"] != "pdf":
        raise HTTPException(404, "Page not found.")
    image = draw_page(documents.file_of(document_id), number, _marked_text(passage, quote) if passage else None)
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})
