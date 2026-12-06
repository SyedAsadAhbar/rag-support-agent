# Support Agent: a RAG chatbot over a PDF

Ask questions about **Florida Insurance Agency** in plain English and get answers grounded in its
information guide, with page citations.

Stack: **Python · Google Gemini (embeddings + chat) · Supabase Postgres + pgvector · hybrid search (vector + full-text, RRF)**

Example:

```
> What are the Lakeland office hours?
The Lakeland office is open 9:00 AM–5:00 PM Monday–Thursday and 9:00 AM–1:00 PM on Friday,
closed for lunch 12:30–1:30 PM Monday–Thursday (p. 6).
```

## How it works

```
 INGEST (once)                                   QUERY (every question)
 ─────────────                                   ──────────────────────
 PDF                                             "Lakeland hours?"
  │ loaders.py   extract text per page,           │ embed.py    question -> 1024 numbers
  │              strip header, fix bullets        ▼
  ▼                                              match_chunks()  (SQL, in Supabase)
 pages                                            │  vector search: closest meaning
  │ chunker.py   ~250-token chunks,               │  keyword search: exact words
  │              40-token overlap, keep page #    │  merge both rankings (RRF) -> top 5
  ▼                                               ▼
 chunks                                          top chunks + question
  │ embed.py     Gemini embedding -> 1024 nums    │ answer.py   Gemini chat, "answer ONLY from 
  ▼                                               │             this context, cite pages"
 Supabase `chunks` table (text + vector)          ▼
                                                 answer with (p. N) citations
```

**RAG = Retrieve, Augment, Generate.** The LLM never "knows" the agency. Every answer is written
from the passages retrieved for that question, so the answers are current, cite their source,
and don't depend on the model's memory.

### Key ideas

| Concept | What it means here |
|---|---|
| **Embedding** | A list of 1024 numbers (`gemini-embedding-001`, shrunk from 3072 with `output_dimensionality`) that encodes the *meaning* of text. Similar meaning gives nearby vectors. |
| **Chunking** | LLM context is limited and precise retrieval needs small pieces, so the PDF is split into ~250-token chunks. **Overlap** repeats a little text between neighbours so a fact cut at a boundary still appears whole. |
| **Cosine distance (`<=>`)** | How far apart two vectors point. Smaller means more similar. |
| **HNSW index** | Lets Postgres find the nearest vectors fast without comparing against every row. |
| **Full-text search (`fts`)** | Classic keyword matching. Catches exact terms (names, "Lakeland", "workers' comp") that embeddings can blur. |
| **Hybrid + RRF** | Runs both searches and merges them: `score = 1/(50+rank_vector) + 1/(50+rank_keyword)`. Chunks that rank well in either list rise to the top. |
| **Grounding prompt** | The system prompt tells the model to use only the context, cite pages, and say "I don't know" instead of guessing. |

## Project layout

```
sql/schema.sql          tables, indexes, RLS, match_chunks() hybrid search function
ingestion/
  loaders.py            PDF -> clean text per page
  chunker.py            text -> overlapping, token-sized chunks
  ingest.py             load -> chunk -> embed -> store (skips unchanged files via sha256)
  test_chunks.py        preview chunks without calling any API
rag/
  config.py             env vars, model names, DB + Gemini clients
  embed.py              text -> vectors
  search.py             question -> top chunks (calls match_chunks)
  answer.py             retrieve -> build prompt -> generate
  ask.py                command-line chat
  setup_db.py           applies sql/schema.sql
web/
  server.py             FastAPI: serves the site + POST /api/chat -> rag.answer()
  static/index.html     one-page website with a floating chat widget
```

## Database

- `documents`: one row per source file (`source_uri` unique, `content_hash` to detect changes)
- `chunks`: `content`, `page`, `embedding vector(1024)`, `fts` (auto-generated tsvector)
- Row Level Security is on with no policies, so Supabase's public REST API can't read the
  tables. The scripts connect as `postgres` through `DATABASE_URL`, which bypasses RLS.

## Run it

```bash
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
# .env:  GEMINI_API_KEY=...  (free at aistudio.google.com)    DATABASE_URL=postgresql://...supabase...

python -m rag.setup_db              # create tables + search function (safe to re-run)
python -m ingestion.test_chunks     # optional: see the chunks
python -m ingestion.ingest          # embed the PDF and store it
python -m rag.ask --show-sources "What are the Lakeland office hours?"
python -m rag.ask                   # interactive chat
uvicorn web.server:app --reload     # website + chat at http://localhost:8000
```

## Ideas to extend

- Stream answers word by word to the chat widget
- Remember earlier messages so follow-up questions work
- An evaluation set of question/expected-page pairs to measure retrieval hit rate
- Re-ranking the top 20 chunks with a cross-encoder
- Ingesting the agency's web pages too (`source_type = 'web'`)
