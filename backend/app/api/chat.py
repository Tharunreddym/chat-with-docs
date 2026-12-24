from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.deps import Documents, Workspace
from app.schemas import ChatRequest
from app.services import embeddings
from app.services.answer import answer
from app.services.search import Passage, search

router = APIRouter()


@router.post("/stream")
async def chat_stream(body: ChatRequest, request: Request, workspace: Workspace, documents: Documents):
    """Streams the answer as server-sent events: sources, then tokens, then done or error."""
    if body.messages[-1].role != "user" or not body.messages[-1].content.strip():
        raise HTTPException(400, "The last message must be a question.")
    request.app.state.question_limit.check(request)

    def find(question: str) -> list[Passage]:
        ids = documents.ready_ids(workspace, body.document_ids)
        with documents.db.connect() as db:
            return search(db, question, ids, embeddings.get_embedder(), documents.settings.top_k_results)

    return StreamingResponse(
        answer(body.messages, find, request.app.state.model),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
