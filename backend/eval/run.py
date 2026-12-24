"""Measures how often the search finds the passage that holds the answer.

python -m eval.run            compare the search methods
python -m eval.run --check    also fail when the search got worse, used in CI
"""

import json
import math
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

from app.core.config import Settings
from app.core.db import Database
from app.services import embeddings
from app.services.documents import DocumentService
from app.services.search import by_meaning, by_words, fuse

HERE = Path(__file__).parent


def first_version(texts: dict[int, str], question: str) -> list[int]:
    """The TF-IDF search this project started with: words split at spaces, one word list per document.

    It could only search one document at a time without failing, so here it gets one shared word list,
    which is kinder than the original.
    """
    tokens = {i: Counter(text.lower().split()) for i, text in texts.items()}
    seen_in = Counter(word for counts in tokens.values() for word in counts)

    def vector(counts: Counter) -> dict[str, float]:
        weights = {
            w: n * (math.log((len(texts) + 1) / (seen_in[w] + 1)) + 1) for w, n in counts.items() if w in seen_in
        }
        norm = math.sqrt(sum(v * v for v in weights.values())) or 1
        return {w: v / norm for w, v in weights.items()}

    asked = vector(Counter(question.lower().split()))
    scores = {i: sum(v * asked.get(w, 0) for w, v in vector(counts).items()) for i, counts in tokens.items()}
    return sorted(scores, key=lambda i: (-scores[i], i))


def measure(rankings: list[list[int]], answers: list[set[int]]) -> dict[str, float]:
    ranks = []
    for ranking, right in zip(rankings, answers, strict=True):
        ranks.append(next((n for n, i in enumerate(ranking[:10], 1) if i in right), None))
    share = lambda k: sum(1 for r in ranks if r and r <= k) / len(ranks)  # noqa: E731
    return {"first": share(1), "top 3": share(3), "top 5": share(5), "MRR": sum(1 / r for r in ranks if r) / len(ranks)}


def main() -> int:
    questions = json.loads((HERE / "questions.json").read_text())
    with tempfile.TemporaryDirectory() as folder:
        # Small passages, so every section competes with every other one.
        settings = Settings(data_dir=Path(folder), chunk_size=350, chunk_overlap=0, llm_api_key="")
        settings.files_dir.mkdir(parents=True)
        service = DocumentService(Database(settings.data_dir / "eval.db"), settings)
        ids = []
        for source in sorted((HERE / "corpus").glob("*.md")):
            copy = settings.files_dir / "incoming"
            copy.write_bytes(source.read_bytes())
            row, _ = service.add("eval", source.name, "md", copy)
            service.ingest(row["id"])
            ids.append(row["id"])

        embedder = embeddings.get_embedder()
        with service.db.connect() as db:
            texts = {r["id"]: r["text"] for r in db.execute("SELECT id, text FROM chunks")}
            answers = []
            for _, phrase in questions:
                plain = re.sub(r"\s+", " ", phrase)
                right = {i for i, t in texts.items() if plain in re.sub(r"\s+", " ", t)}
                assert right, f"No passage contains {phrase!r}"
                answers.append(right)
            asked = [q for q, _ in questions]
            word = [by_words(db, q, ids) for q in asked]
            results = {"First version (TF-IDF)": [first_version(texts, q) for q in asked], "Words (BM25)": word}
            if embedder:
                meaning = [by_meaning(db, q, ids, embedder) for q in asked]
                results["Meaning (vectors)"] = meaning
                results["Both, as used"] = [fuse(a, b) for a, b in zip(word, meaning, strict=True)]

    print(f"{len(questions)} questions, {len(texts)} passages, model: {embedder.name if embedder else 'none'}\n")
    print("| Search | Right passage first | In the top 3 | In the top 5 | MRR |\n|---|---|---|---|---|")
    scores = {name: measure(rankings, answers) for name, rankings in results.items()}
    for name, s in scores.items():
        print(f"| {name} | {s['first']:.0%} | {s['top 3']:.0%} | {s['top 5']:.0%} | {s['MRR']:.2f} |")
    if "--check" not in sys.argv:
        return 0
    if not embedder:
        print("\nThe embedding model did not load.")
        return 1
    used, old = scores["Both, as used"], scores["First version (TF-IDF)"]
    if used["top 5"] < 0.9 or used["MRR"] < max(old["MRR"], 0.8):
        print("\nThe search got worse.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
