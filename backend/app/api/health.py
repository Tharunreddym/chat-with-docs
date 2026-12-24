from fastapi import APIRouter, Request

from app.schemas import HealthOut
from app.services import embeddings

router = APIRouter()


@router.get("/health", response_model=HealthOut)
def health(request: Request):
    state = request.app.state
    embedder = embeddings.get_embedder()
    with state.documents.db.connect() as db:
        db.execute("SELECT 1 FROM documents LIMIT 1")
    return {
        "status": "ok",
        "version": request.app.version,
        "model": state.model.name if state.model else None,
        "embeddings": embedder.name if embedder else None,
    }
