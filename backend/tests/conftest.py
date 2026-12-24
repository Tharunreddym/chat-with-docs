import hashlib
import io
import json
import os
import tempfile

os.environ |= {"DATA_DIR": tempfile.mkdtemp(), "EMBEDDINGS": "off", "LLM_API_KEY": ""}

import docx  # noqa: E402
import httpx  # noqa: E402
import numpy as np  # noqa: E402
import pymupdf  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.services import embeddings  # noqa: E402
from app.services.llm import LanguageModel  # noqa: E402
from main import create_app  # noqa: E402


class FakeEmbedder:
    """Knows two topics by word. Enough to test everything around the real model."""

    name = "fake"
    topics = ({"refund", "money", "cash", "reimbursed"}, {"battery", "charge", "power"})

    def _vector(self, text: str) -> np.ndarray:
        words = set(text.lower().replace(".", "").replace("?", "").split())
        noise = int(hashlib.md5(text.encode(), usedforsecurity=False).hexdigest(), 16) % 7 / 100
        vector = np.array([*(float(len(words & topic) > 0) for topic in self.topics), 0.1 + noise], dtype=np.float32)
        return vector / np.linalg.norm(vector)

    def documents(self, texts):
        return np.stack([self._vector(t) for t in texts])

    def question(self, text):
        return self._vector(text)


@pytest.fixture
def use_embedder(monkeypatch):
    def use(embedder):
        monkeypatch.setattr(embeddings, "get_embedder", lambda: embedder)

    use(None)
    return use


@pytest.fixture
def settings(tmp_path, use_embedder):
    settings = Settings(data_dir=tmp_path, llm_api_key="", max_upload_size_mb=1, uploads_per_hour=1000)
    settings.files_dir.mkdir(parents=True)
    return settings


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as client:
        yield client


class FakeModelServer:
    """Answers like Groq does, over the real HTTP client code."""

    def __init__(self):
        self.replies: list = []
        self.requests: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        reply = self.replies.pop(0)
        if isinstance(reply, int):
            return httpx.Response(reply, json={"error": {"message": "secret detail"}})
        pieces = [reply[i : i + 3] for i in range(0, len(reply), 3)]
        lines = [f"data: {json.dumps({'choices': [{'delta': {'content': p}}]})}\n\n" for p in pieces]
        return httpx.Response(200, text="".join([*lines, "data: [DONE]\n\n"]))


@pytest.fixture
def model_server():
    return FakeModelServer()


@pytest.fixture
def smart_client(settings, model_server):
    model = LanguageModel(settings, httpx.MockTransport(model_server))
    with TestClient(create_app(settings, model)) as client:
        yield client


def make_pdf(*pages: str) -> bytes:
    pdf = pymupdf.open()
    for text in pages:
        pdf.new_page().insert_textbox((72, 72, 300, 700), text, fontsize=12)
    return pdf.tobytes()


def make_docx(*paragraphs: str, table: list[list[str]] | None = None) -> bytes:
    document = docx.Document()
    for text in paragraphs:
        document.add_paragraph(text)
    if table:
        grid = document.add_table(len(table), len(table[0]))
        for row, values in zip(grid.rows, table, strict=True):
            for cell, value in zip(row.cells, values, strict=True):
                cell.text = value
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def upload(client, name: str, content: bytes) -> dict:
    """Uploads and returns the document after reading it. The test client finishes background work first."""
    response = client.post("/api/documents/upload", files={"file": (name, content)})
    assert response.status_code == 202, response.text
    documents = client.get("/api/documents").json()["documents"]
    return next(d for d in documents if d["id"] == response.json()["id"])


def ask(client, *talk: str, **body) -> dict:
    """Sends a conversation, alternating user and assistant, and collects the streamed answer."""
    messages = [{"role": ("user", "assistant")[i % 2], "content": text} for i, text in enumerate(talk)]
    response = client.post("/api/chat/stream", json={"messages": messages, **body})
    assert response.status_code == 200, response.text
    events = [json.loads(line[6:]) for line in response.text.split("\n\n") if line]
    result = {"text": "".join(e["content"] for e in events if e["type"] == "token"), "error": None, "cited": None}
    for e in events:
        result |= {k: v for k, v in e.items() if k in ("sources", "cited", "quotes", "error", "question")}
    return result
