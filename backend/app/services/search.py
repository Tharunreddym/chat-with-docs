"""Finds the passages that answer a question.

Vector search does most of the work, because question and text often use different words. Word search
(BM25) helps to order close results and takes over completely when there is no embedding model. The two
lists are joined by position (reciprocal rank fusion), because their scores cannot be compared.

Giving both the same weight made the results worse. The weights come from measuring, see eval/README.md.
"""

import re
import sqlite3
from dataclasses import dataclass

import numpy as np

CANDIDATES = 30
RANK_CONSTANT = 5
WORD_WEIGHT = 0.2
# Below this similarity a passage is about something else.
MIN_SIMILARITY = 0.55

STOPWORDS = frozenset(
    "a about all am an and any are as at be been but by can could did do does for from get had has have how i if in "
    "into is it its just me my no not of on or our shall she should so some such than that the their them then there "
    "these they this to was we were what when where which who why will with would you your".split()
)


@dataclass(frozen=True)
class Passage:
    chunk_id: int
    document_id: str
    filename: str
    kind: str
    page: int
    text: str


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]


def search(db: sqlite3.Connection, question: str, document_ids: list[str], embedder, limit: int) -> list[Passage]:
    if not document_ids:
        return []
    ranked = fuse(by_words(db, question, document_ids), by_meaning(db, question, document_ids, embedder))[:limit]
    marks = ",".join("?" * len(ranked))
    rows = db.execute(
        f"""SELECT c.id AS chunk_id, c.document_id, d.filename, d.kind, c.page, c.text
            FROM chunks c JOIN documents d ON d.id = c.document_id WHERE c.id IN ({marks})""",
        ranked,
    )
    found = {row["chunk_id"]: Passage(**row) for row in rows}
    return [found[i] for i in ranked]


def fuse(word_ranking: list[int], meaning_ranking: list[int]) -> list[int]:
    scores: dict[int, float] = {}
    for ranking, weight in ((word_ranking, WORD_WEIGHT), (meaning_ranking, 1.0)):
        for position, chunk_id in enumerate(ranking):
            scores[chunk_id] = scores.get(chunk_id, 0) + weight / (RANK_CONSTANT + position)
    return sorted(scores, key=lambda i: (-scores[i], i))


def by_words(db: sqlite3.Connection, question: str, document_ids: list[str]) -> list[int]:
    terms = dict.fromkeys(words(question))
    if not terms:
        return []
    # Quotes make every term a plain word, so nothing in the question is read as query syntax.
    query = " OR ".join(f'"{term}"' for term in terms)
    marks = ",".join("?" * len(document_ids))
    rows = db.execute(
        f"""SELECT c.id FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid
            WHERE chunks_fts MATCH ? AND c.document_id IN ({marks})
            ORDER BY bm25(chunks_fts), c.id LIMIT ?""",
        [query, *document_ids, CANDIDATES],
    )
    return [row["id"] for row in rows]


def by_meaning(db: sqlite3.Connection, question: str, document_ids: list[str], embedder) -> list[int]:
    if embedder is None:
        return []
    marks = ",".join("?" * len(document_ids))
    # Vectors of different models cannot be compared, so only those of the current model count.
    rows = db.execute(
        f"""SELECT c.id, c.embedding FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.document_id IN ({marks}) AND d.embedding_model = ? AND c.embedding IS NOT NULL""",
        [*document_ids, embedder.name],
    ).fetchall()
    if not rows:
        return []
    vectors = np.frombuffer(b"".join(row["embedding"] for row in rows), dtype=np.float32).reshape(len(rows), -1)
    similarity = vectors @ embedder.question(question)
    best = np.argsort(-similarity, kind="stable")[:CANDIDATES]
    return [rows[i]["id"] for i in best if similarity[i] >= MIN_SIMILARITY]
