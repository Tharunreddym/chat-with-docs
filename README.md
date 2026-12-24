# Chat with Your Documents

Upload PDF, Word, text or Markdown files and ask questions. Every claim in the answer has a number. Click it and you see the page with the sentence marked.

![An answer with its source marked on the PDF page](docs/answer.png)

## How an answer is made

1. **Understand the question.** "And how much does it cost?" only makes sense with the talk before it, so the language model first rewrites it as a complete question.
2. **Search.** Vectors find passages with the same meaning, even in other words. A word index (BM25) helps to order close results.
3. **Answer.** The model gets the best six passages with numbers and may use nothing else. The answer streams in as it is written.
4. **Check.** References to passages that do not exist are removed while the text arrives. For every source, the server picks the sentence that fits the claim best, and the page view marks it.

If the search finds nothing, the app says so and does not ask the model at all.

## Does the search work?

I measured it with 58 questions. Most of them avoid the words of the text.

| Search | Right passage first | In the top 5 |
|---|---|---|
| First version of this project (TF-IDF) | 22% | 41% |
| Words only (BM25) | 50% | 66% |
| **Now (vectors plus words)** | **78%** | **97%** |

The set is small and written for this project, so read it as a comparison and not as a promise. [The method, all numbers and their limits](backend/eval/README.md). CI repeats the measurement on every change.

## What it does

* Searches one, several or all of your documents at once
* Shows the real PDF page, or the text for other files, with the passage marked
* Keeps documents after a restart, and gives every browser its own private set
* Reads files in the background, and explains what is wrong with a scan, a password or a damaged file
* Reads tables in Word files
* Works without an API key: it then answers with the best matching sentences

## Start it

```bash
cp .env.example .env      # add GROQ_API_KEY for full answers, or leave it empty
docker compose up --build -d --wait
```

Open http://localhost:3000.

Without Docker you need Python 3.12 and Node 22.18 or newer:

```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn main:app --reload        # port 8000
```

```bash
cd frontend && npm install && npm run dev     # http://localhost:3000
```

| Command | What it does |
|---|---|
| `pytest` in `backend` | Server tests, with a simulated language model |
| `python -m eval.run` in `backend` | Measures the search |
| `npm test` in `frontend` | Tests for streaming and text formatting |
| `npm run e2e` in `frontend` | Browser tests against a running app without an API key |

## Built with

FastAPI, SQLite with its FTS5 word index, `bge-small-en-v1.5` through fastembed, PyMuPDF, python-docx, LangChain text splitters, Next.js, React and TypeScript.

**One SQLite file instead of a vector database.** It holds text, vectors and word index together, so deleting a document deletes everything about it in one step. All vectors of the chosen documents are compared, which is fine for some ten thousand passages. A service for many users would move to PostgreSQL with pgvector. The change stays inside [`search.py`](backend/app/services/search.py) and [`db.py`](backend/app/core/db.py).

**Any model with an OpenAI-compatible API.** The default is `openai/gpt-oss-20b` on Groq. Set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` for another one.

**Your text.** The search model runs on your own server. When you ask, the best passages go to the language model provider.

## Settings

| Variable | Default | |
|---|---|---|
| `GROQ_API_KEY` or `LLM_API_KEY` | empty | Key for the language model |
| `LLM_BASE_URL`, `LLM_MODEL` | Groq, `openai/gpt-oss-20b` | Which model answers |
| `EMBEDDINGS` | `local` | `off` searches by words only and saves memory |
| `DATA_DIR` | `./data` | Files and database. Put this on a permanent disk |
| `RETENTION_DAYS` | `0` | Deletes documents after this many days |
| `CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K_RESULTS` | 800, 150, 6 | How passages are cut and how many are used |
| `QUESTIONS_PER_MINUTE`, `UPLOADS_PER_HOUR` | 20, 40 | Limits per address |
| `API_URL` | `http://localhost:8000` | Backend address, set when building the frontend |

## Limits

* Scans have no text, so they need text recognition before you upload them.
* There are no accounts. A random cookie is the key to your documents, so another browser starts empty.
* The search model is made for English. Other languages work less well.
