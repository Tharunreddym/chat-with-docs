"""Storing, reading in and deleting documents. Every query is limited to one workspace."""

import hashlib
import logging
import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import Settings
from app.core.db import Database
from app.services import embeddings
from app.services.parsing import UnreadableDocument, read_pages

log = logging.getLogger(__name__)


class DocumentService:
    def __init__(self, db: Database, settings: Settings):
        self.db = db
        self.settings = settings
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
            add_start_index=True,
        )
        # Reading in needs memory and CPU. Two at a time keep the rest of the app quick.
        self.slots = threading.Semaphore(2)

    def file_of(self, document_id: str) -> Path:
        return self.settings.files_dir / document_id

    def add(self, workspace: str, filename: str, kind: str, temporary: Path) -> tuple[sqlite3.Row, bool]:
        """Registers an uploaded file. The same file twice gives the first document again."""
        sha256 = hashlib.file_digest(temporary.open("rb"), "sha256").hexdigest()
        with self.db.connect() as db:
            known = db.execute(
                "SELECT * FROM documents WHERE workspace = ? AND sha256 = ? AND status != 'failed'", (workspace, sha256)
            ).fetchone()
            if known:
                return known, False
            document_id = uuid.uuid4().hex
            size = temporary.stat().st_size
            temporary.rename(self.file_of(document_id))
            row = db.execute(
                """INSERT INTO documents (id, workspace, filename, kind, sha256, size_bytes, uploaded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING *""",
                (document_id, workspace, filename, kind, sha256, size, datetime.now(UTC).isoformat()),
            ).fetchone()
            return row, True

    def ingest(self, document_id: str) -> None:
        """Reads the text, cuts it into passages and indexes them. Runs in the background."""
        with self.slots:
            with self.db.connect() as db:
                row = db.execute("SELECT kind FROM documents WHERE id = ?", (document_id,)).fetchone()
            if not row:
                return
            try:
                self._ingest(document_id, row["kind"])
            except UnreadableDocument as exc:
                self._fail(document_id, str(exc))
            except Exception:
                log.exception("Reading document %s failed", document_id)
                self._fail(document_id, "Something went wrong while reading this file.")

    def _ingest(self, document_id: str, kind: str) -> None:
        pages = read_pages(self.file_of(document_id), kind, self.settings.max_pages)
        chunks = [
            (document_id, number, piece.metadata["start_index"], piece.page_content)
            for number, page in enumerate(pages, 1)
            for piece in self.splitter.create_documents([page])
        ]
        embedder = embeddings.get_embedder()
        vectors = (
            [v.tobytes() for v in embedder.documents([c[3] for c in chunks])] if embedder else [None] * len(chunks)
        )
        with self.db.connect() as db:
            if not db.execute("SELECT 1 FROM documents WHERE id = ?", (document_id,)).fetchone():
                return  # deleted in the meantime
            db.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))
            db.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
            db.executemany("INSERT INTO pages VALUES (?, ?, ?)", [(document_id, n, t) for n, t in enumerate(pages, 1)])
            db.executemany(
                "INSERT INTO chunks (document_id, page, start, text, embedding) VALUES (?, ?, ?, ?, ?)",
                [(*chunk, vector) for chunk, vector in zip(chunks, vectors, strict=True)],
            )
            db.execute(
                """UPDATE documents SET status = 'ready', error = NULL, page_count = ?, chunk_count = ?,
                   embedding_model = ? WHERE id = ?""",
                (len(pages), len(chunks), embedder.name if embedder else None, document_id),
            )

    def _fail(self, document_id: str, message: str) -> None:
        with self.db.connect() as db:
            db.execute("UPDATE documents SET status = 'failed', error = ? WHERE id = ?", (message, document_id))
        self.file_of(document_id).unlink(missing_ok=True)

    def overview(self, workspace: str) -> list[sqlite3.Row]:
        with self.db.connect() as db:
            return db.execute(
                "SELECT * FROM documents WHERE workspace = ? ORDER BY uploaded_at DESC", (workspace,)
            ).fetchall()

    def ready_ids(self, workspace: str, wanted: list[str] | None) -> list[str]:
        ids = [row["id"] for row in self.overview(workspace) if row["status"] == "ready"]
        return ids if wanted is None else [i for i in ids if i in set(wanted)]

    def page(self, workspace: str, document_id: str, number: int, chunk_id: int | None):
        """The text and kind of a page, and the passage on it if one is asked for."""
        with self.db.connect() as db:
            page = db.execute(
                """SELECT p.text, d.kind FROM pages p JOIN documents d ON d.id = p.document_id
                   WHERE d.workspace = ? AND d.id = ? AND p.number = ?""",
                (workspace, document_id, number),
            ).fetchone()
            chunk = db.execute(
                "SELECT start, text FROM chunks WHERE id = ? AND document_id = ? AND page = ?",
                (chunk_id, document_id, number),
            ).fetchone()
        return page, chunk

    def delete(self, workspace: str, document_id: str) -> bool:
        with self.db.connect() as db:
            gone = db.execute("DELETE FROM documents WHERE workspace = ? AND id = ?", (workspace, document_id)).rowcount
        if gone:
            self.file_of(document_id).unlink(missing_ok=True)
        return bool(gone)

    def delete_expired(self) -> None:
        if not self.settings.retention_days:
            return
        limit = (datetime.now(UTC) - timedelta(days=self.settings.retention_days)).isoformat()
        with self.db.connect() as db:
            rows = db.execute("DELETE FROM documents WHERE uploaded_at < ? RETURNING id", (limit,)).fetchall()
        for row in rows:
            self.file_of(row["id"]).unlink(missing_ok=True)

    def unfinished(self) -> list[str]:
        """Documents that were being read when the server stopped."""
        with self.db.connect() as db:
            return [r["id"] for r in db.execute("SELECT id FROM documents WHERE status = 'processing'")]
