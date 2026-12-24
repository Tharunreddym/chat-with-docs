"""Chat with Your Documents: the API."""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat, documents, health
from app.api.deps import RateLimit
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.services import embeddings
from app.services.documents import DocumentService
from app.services.llm import LanguageModel


def create_app(settings: Settings, model: LanguageModel | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        service = app.state.documents
        service.delete_expired()

        def prepare():
            embeddings.get_embedder()  # The first load takes a few seconds. Nobody should wait for it.
            for document_id in service.unfinished():
                service.ingest(document_id)

        threading.Thread(target=prepare, daemon=True).start()
        yield
        if app.state.model:
            await app.state.model.http.aclose()

    app = FastAPI(title="Chat with Your Documents", version="2.0.0", lifespan=lifespan)
    app.state.documents = DocumentService(Database(settings.data_dir / "documents.db"), settings)
    app.state.model = model or (LanguageModel(settings) if settings.llm_api_key else None)
    app.state.question_limit = RateLimit(settings.questions_per_minute, 60)
    app.state.upload_limit = RateLimit(settings.uploads_per_hour, 3600)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.include_router(health.router, prefix="/api")
    app.include_router(documents.router, prefix="/api/documents", tags=["documents"])
    app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
    return app


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
app = create_app(get_settings())
