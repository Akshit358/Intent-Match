# IntentMatch — AI-Powered Job Intent Explorer

**IntentMatch** is a graduate portfolio backend that turns natural-language career intent into structured signals and **semantic job matches**. It demonstrates how modern retrieval (pgvector + embeddings), light NLP (rule-based + semantic labelling), caching, and API design come together to solve a real problem: **helping candidates find roles that match what they *mean*, not just keywords they type**.

---

## Project Overview

Job boards surface thousands of listings; graduates often search with vague, multi-constraint queries (“**remote-friendly Python internships in Melbourne with ML exposure**”). Keyword search misses synonyms and intent; pure filters miss nuance. IntentMatch **extracts intent**, **embeds** it with a compact sentence model, and **ranks** roles using **vector similarity** with **metadata filters** and a **keyword safety net**, then explains *why* each job scored well.

### Example user input

> “I’m a final-year CS student in Melbourne. I want a **graduate software engineer** role, **Python** and **TypeScript**, **2–3 days remote**, **junior/mid**, **avoid finance**, interested in **healthtech** or **SaaS**, under **2 years** experience.”

The API returns a structured **intent breakdown** (experience band, stack, location, remote preference, industries, deal-breakers) and **ranked jobs** with **similarity scores** and short **match explanations**.

---

## Architecture

High-level flow: **HTTP → validation → intent extraction → embedding → cache lookup → DB vector search + hybrid fallback → rank → explain → response**.

```mermaid
flowchart LR
  subgraph Client
    U[User / Frontend]
  end
  subgraph API["FastAPI"]
    R[Router /matching]
    V[Pydantic schemas]
    L[Logging & rate limits]
  end
  subgraph Application
    IE[Intent extraction]
    ES[Embedding service]
    MS[Matching service]
    CR[Cache service]
  end
  subgraph Data
    PG[(PostgreSQL + pgvector)]
    RD[(Redis)]
  end
  U --> R --> V
  R --> IE
  R --> MS
  MS --> CR
  MS --> ES
  MS --> PG
  CR --> RD
  ES --> RD
```

**ASCII (alternative)**

```
[Client] -> [FastAPI + CORS + slowapi]
                |
                v
        [Pydantic validation]
                |
     +----------+----------+
     v          v          v
[Intent]   [Embedding]  [Cache key]
 extraction    (384-d)      (Redis)
     |          |              |
     +----------+--------------+
                v
        [Matching engine]
     pgvector cosine + filters
     + keyword hybrid fallback
     + heap top-10
                |
                v
        [Response + explanations]
```

---

## Tech Stack (pinned in `requirements.txt`)

| Layer | Technology | Version (see repo) | Why |
|--------|------------|-------------------|-----|
| API | **FastAPI** | pinned | Async-first, OpenAPI docs, excellent typing with Pydantic v2 |
| Validation | **Pydantic v2** + **pydantic-settings** | pinned | Strict request/response contracts and 12-factor config |
| Server | **Uvicorn** | pinned | ASGI server suitable for production behind a reverse proxy |
| Rate limiting | **slowapi** | pinned | Simple sliding-window limits per IP for demo APIs |
| ORM | **SQLAlchemy 2.0** (async) | pinned | Mature async Postgres access, composable queries |
| DB | **PostgreSQL** + **pgvector** | Docker image pinned | Industry-standard relational store + ANN-friendly vectors |
| Driver | **asyncpg** | pinned | Fast async driver for SQLAlchemy |
| Migrations | **Alembic** | pinned | Schema evolution; HNSW index documented in migration workflow |
| Embeddings | **sentence-transformers** `all-MiniLM-L6-v2` | pinned | **384-d** vectors, strong speed/quality trade-off on CPU |
| Cache | **Redis** | pinned | Low-latency cache for repeated intents and embedding text |
| Container | **Docker** + **Compose** | pinned | Reproducible Postgres+pgvector+Redis for local and deploy |

---

## Core Features

- **Structured intent extraction** from free text (experience, stack, cities, remote, industry, deal-breakers).
- **Semantic search** with **cosine similarity** in **pgvector** (384-dimensional embeddings).
- **Hybrid retrieval**: vector primary; **keyword** overlap as fallback/boost for noisy short queries.
- **Metadata filtering**: location, experience, remote preference.
- **Top-N ranking** with **`heapq`** (priority queue) for efficient top-10 selection.
- **“Why this matches”** explanations combining score, overlap, and filters.
- **Redis caching** for hot paths (intent hash + normalized query).
- **Production-oriented API**: CORS, **rate limiting**, structured logging, health check.

---

## Detailed Technical Breakdown

### Python concepts

- **Type hints** across services and routers for clarity and IDE support.
- **Async/await** for I/O-bound DB and Redis.
- **Dependency injection** via FastAPI `Depends` wiring sessions and services.
- **Context managers** and lifespan hooks for startup/shutdown (DB engine disposal).

### Data structures & algorithms

- **Priority queue (`heapq`)** to maintain **top-k** matches without sorting the full candidate set when combining multiple scored lists.
- **Hash-based cache keys** (normalized intent + query fingerprint) for stable Redis lookups.
- **Inverted-style keyword maps** (dictionaries) for fast hybrid overlap checks.

### AI / ML

- **Sentence embeddings** with **`sentence-transformers/all-MiniLM-L6-v2`** — **384 dimensions**, chosen for CPU-friendly inference and solid semantic retrieval for short career text.
- **Intent extraction** combines **regex** (years, cities), **lexicons** (tech, industries), and **semantic label scoring** using the *same* embedding model (lightweight “soft classification” without a second heavy NLI model).

### Database

- **pgvector** stores job **embedding** + **metadata** columns.
- **HNSW** index (documented via Alembic workflow) for approximate nearest neighbour search under cosine distance ops.
- **Async SQLAlchemy** session per request (`async_sessionmaker`).

### Software engineering

- **Clean Architecture** boundaries: **domain intent** vs **infrastructure** (DB, Redis) vs **application services** (matching, embeddings).
- **Separation of concerns**: repositories encapsulate persistence; services hold business rules.
- **Observability**: structured logs (JSON-capable) and explicit error handling in routers.

---

## Project Flow

1. Client sends **POST `/api/v1/analyze-intent`** with natural language + optional preferences.
2. **Schemas** validate and coerce input.
3. **Intent extraction** produces `IntentExtracted`.
4. **Embedding service** embeds a canonical string built from intent + raw text; checks **embedding cache**.
5. **Matching service** builds a **cache key**; on miss, runs **vector search** + **hybrid keyword** pass, applies **filters**, merges scores, **heap-selects top 10**, builds explanations.
6. Response returns intent, ranked jobs, scores, and explanations; result cached in **Redis**.

---

## The website

Open `/` on the running server. You can search in plain English, see why each job fits, sign up, save jobs, track applications (saved, applied, interview, offer, rejected) and keep searches that count new matches.

| Path | What it does |
| --- | --- |
| `frontend/` | The screens. `app.js` draws them, `server.js` talks to the API |
| `app/domain/text_analysis.py` | Rules for reading requests and ads, ranking and reasons |
| `app/services/search_service.py` | pgvector search, then re-ranking |
| `app/services/job_feed.py` | Imports ads from Adzuna or a JSON file |
| `app/api/endpoints/web.py` | Accounts, search, saved jobs, saved searches |
| `demo/` + `scripts/build_demo.py` | A version that runs fully in the browser, using rules generated from the Python code |

### Resume matching

Upload a PDF, Word or text resume. The file is read in the browser and only its text is stored. IntentMatch then:

1. scores the resume itself and points at the weak lines
2. scores every job: skills 40, evidence for each requirement 35, level 25
3. shows which requirements your resume backs up, which are close and which are missing
4. suggests changes you can use or undo with one click, and saves the result as a PDF
5. writes a cover letter you can edit and save

Steps 1 to 3 need no language model. Rewrites and letters use the Anthropic API and appear once `ANTHROPIC_API_KEY` is set. Contact details are left out of what is sent, and any suggestion that adds a listed skill or a number missing from the resume is dropped.

| Path | What it does |
| --- | --- |
| `app/domain/resume_analysis.py` | Reads resumes and ads, scores, finds gaps, holds the writing instructions |
| `app/services/resume_service.py` | Builds the report |
| `app/services/writer_service.py` | Rewrites and cover letters |
| `frontend/resume.js`, `frontend/resume-file.js` | The screens, file reading and PDFs |

### How ranking works

The score is a weighted average of only the things the person asked for: meaning 40, skills 20, level 20, industry 12, work mode 8. Wrong city, avoided industries and (optionally) citizen-only jobs are removed first.

## Setup & Run

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec api python -m scripts.seed_sample_jobs      # four made-up jobs, or:
docker compose exec api python -m scripts.import_jobs --adzuna "software engineer" --where Melbourne --pages 2
```

Then open `http://localhost:8000`. API docs are at `/docs`. Adzuna needs a free key in `.env`.

To run without Docker, start PostgreSQL 16 with pgvector and Redis, put `model.onnx` and `tokenizer.json` for all-MiniLM-L6-v2 in a folder, set `EMBEDDING_ONNX_DIR` to it, then run `uvicorn app.main:app`.

## Testing

```bash
pytest                                                   # rules, feed, services
TEST_DATABASE_URL=postgresql+asyncpg://... pytest        # also accounts, search and saved jobs on a real database
```

The second form deletes everything in the database it is given, so use a separate one.

## Known limits

- Level, work mode and citizenship are read from the ad with rules, so some ads will be read wrongly.
- Only the skills in `TECH_PATTERNS` are recognised, in both resumes and the check on AI suggestions. Always read a rewrite or letter before sending it.
- Tables are created at startup. Add Alembic migrations before changing them on a live database.

## Deployment

- Run **Uvicorn** behind **nginx** or a managed load balancer; set `WORKERS` > 1 for CPU-bound embedding (consider a dedicated embedding service at scale).
- Use managed **PostgreSQL** with **pgvector** and **Redis**.
- Provide `DATABASE_URL` and `REDIS_URL` via secrets; never commit `.env`.

---

## Challenges Overcome

- **Cold-start latency** from sentence-transformers mitigated with **Redis** caching of embeddings and search payloads.
- **Imprecise user text** handled with **hybrid** retrieval and explicit **metadata filters** to reduce false positives.
- **Operational simplicity** for a portfolio: **CPU** embeddings, **single** embedding model end-to-end, clear extension points (swap model, add reranker).

---

## Key Learnings

- **Vector search shines with structured filters** — pure kNN can drift without location/experience gates.
- **Explainability** matters for trust: users accept scores when tied to **concrete overlaps**.
- **Cache keys** must balance **stability** (same intent → same key) and **precision** (avoid over-broad hits).

---

## Future Improvements

- **Cross-encoder reranking** on the top 50 for sharper ordering.
- **User feedback loop** (clicks, saves) for lightweight learning-to-rank.
- **Dedicated inference** service with GPU batching and model versioning.
- **Full Alembic migration history** checked in for all environments.
- **Authn/z** and per-user rate limits for a public product.

---

## Why This Project Demonstrates SEEK-Ready Skills

- **Customer-centric problem framing**: bridges messy human intent and structured job data — aligned with marketplace products.
- **Sound engineering trade-offs**: explains **why MiniLM**, **why pgvector + HNSW**, **why Redis**, and what you would do **at scale**.
- **Reliability & safety**: validation, logging, rate limits, health checks — production-minded habits.
- **Testing**: not only happy paths; includes edge cases and API failures.
- **Clarity**: README and code structure communicate intent to **technical stakeholders** — a core graduate engineer skill at SEEK.

---

## License

MIT (portfolio use).
