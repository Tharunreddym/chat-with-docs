"""Turns text into vectors, so a question finds passages that say the same in other words."""

import logging
from functools import lru_cache

import numpy as np

from app.core.config import get_settings

log = logging.getLogger(__name__)


class LocalEmbedder:
    """A small model that runs on the CPU. Nothing leaves this machine."""

    def __init__(self, name: str):
        from fastembed import TextEmbedding

        self.name = name
        self.model = TextEmbedding(name)

    def documents(self, texts: list[str]) -> np.ndarray:
        # Small batches: 32 at once needs more memory than a small server has.
        return _unit(np.array(list(self.model.passage_embed(texts, batch_size=4)), dtype=np.float32))

    def question(self, text: str) -> np.ndarray:
        return _unit(np.array(list(self.model.query_embed(text)), dtype=np.float32))[0]


def _unit(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)


@lru_cache
def get_embedder():
    """None when vectors are switched off or the model cannot be loaded. Word search still works then."""
    settings = get_settings()
    if settings.embeddings == "off":
        return None
    try:
        return LocalEmbedder(settings.embedding_model)
    except Exception as exc:
        log.warning("No embedding model, searching by words only: %s", exc)
        return None
