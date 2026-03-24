# NeuralSearch — Architecture

> **Self-hosted. No data leaves your machine.**
> All embeddings, indexes, and search results are computed and stored locally.
> No telemetry, no cloud sync, no third-party model API calls.

---

## System Overview

NeuralSearch is a semantic code search engine built for engineering teams that need
fast, private, AI-powered search across their own codebases. It uses CodeBERT to embed
source files into 768-dimensional vectors and stores them in Qdrant for sub-millisecond
approximate nearest-neighbor retrieval.

---

## Architecture Diagram

```
┌─────────────────────┐     ┌─────────────────────┐
│   VSCode Extension  │     │    Web Dashboard     │
│  (TypeScript/VSIX)  │     │  (FastAPI + HTMX)   │
└──────────┬──────────┘     └──────────┬──────────┘
           │  HTTP / WebSocket          │  HTTP
           └──────────────┬────────────┘
                          │
                 ┌────────▼────────┐
                 │   Go API GW     │
                 │   :8090 (chi)   │
                 │  Rate Limit     │
                 │  Auth (Bearer)  │
                 │  Redis Cache    │
                 └────────┬────────┘
                          │
          ┌───────────────┼───────────────┐
          │               │               │
 ┌────────▼───────┐ ┌─────▼──────┐ ┌─────▼──────┐
 │ Python Indexer │ │   Qdrant   │ │ PostgreSQL │
 │   :8091        │ │   :6333    │ │ +pgvector  │
 │  CodeBERT 768d │ │  Vector DB │ │   :5432    │
 │  sentence-xf   │ │  HNSW m=16 │ │            │
 └────────────────┘ └────────────┘ └────────────┘
                                         │
                                  ┌──────▼──────┐
                                  │    Redis    │
                                  │    :6379    │
                                  │  Cache/Jobs │
                                  └─────────────┘
```

---

## Component Descriptions

### 1. VSCode Extension (TypeScript)
- Provides inline search via Command Palette (`NeuralSearch: Search`)
- Streams results via WebSocket to show live matches as they arrive
- Triggers re-index on file save (debounced 5 s) or manual command
- Stores workspace token in VS Code SecretStorage (never in settings.json)

### 2. Web Dashboard (FastAPI + HTMX)
- Browser UI for managing workspaces, viewing index status, and running searches
- HTMX partial updates — no JavaScript framework required
- Server-sent events (SSE) feed index progress bars in real time
- Design tokens: Electric Indigo `#7B6AF7`, Cyan `#22D3EE`, dark BG `#0A0C14`

### 3. Go API Gateway (:8090)
- Single entry point for all clients; built with `chi` router
- JWT / Bearer token auth middleware on every route
- Redis-backed response cache (TTL 60 s for search, 10 s for status)
- Token-bucket rate limiter: 60 req/min per API key (burst 10)
- Forwards indexing jobs to Python Indexer via internal HTTP
- Exposes WebSocket endpoint for streaming index events

### 4. Python Indexer (:8091)
- Crawls a directory tree, respects `.gitignore` and `.neuralignore`
- Parses source files into logical chunks (function / class boundaries)
- Encodes chunks with `microsoft/codebert-base` via `sentence-transformers`
  (768-dimensional dense vectors, normalized to unit length)
- Upserts vectors into Qdrant collection; stores chunk metadata in PostgreSQL
- Publishes progress events to Redis pub/sub channel `index:progress:<job_id>`

### 5. Qdrant (:6333)
- Stores all code-chunk vectors in a single collection `code_chunks`
- HNSW index parameters: `m=16`, `ef_construction=100`
- Cosine similarity metric (vectors pre-normalized, equivalent to dot product)
- Payload filters enable per-workspace and per-language scope at query time

### 6. PostgreSQL + pgvector (:5432)
- Stores relational metadata: workspaces, file hashes, chunk metadata, API keys
- `pgvector` extension available for optional hybrid BM25 + dense re-ranking
- File hashes allow incremental re-indexing (skip unchanged files)

### 7. Redis (:6379)
- API response cache (search results, health probes)
- Job queue: indexer pulls tasks from `index:queue` list
- Pub/sub: progress events broadcast to WebSocket clients
- Session store for web dashboard (cookie → Redis key)

---

## Indexing Flow

```
Step 1 — CRAWL
  Walk directory tree; apply .gitignore + .neuralignore exclusions.
  Collect all source file paths with last-modified timestamps.

Step 2 — PARSE
  Split each file into logical chunks:
    • Functions / methods (tree-sitter AST, 15 supported languages)
    • Fallback: fixed-size 256-token sliding window (50-token overlap)
  Attach metadata: file path, language, start/end line, symbol name.

Step 3 — EMBED
  Batch encode chunks with CodeBERT (batch size 32).
  Output: float32[768] per chunk, L2-normalized.

Step 4 — UPSERT
  Bulk upsert vectors + payload into Qdrant collection `code_chunks`.
  Point ID = SHA-256(workspace_id + file_path + chunk_index)[:16] as UUID.

Step 5 — HASH
  Persist file-level SHA-256 hashes in PostgreSQL `file_hashes`.
  On next index run, skip files whose hash is unchanged.

Step 6 — EVENT
  Publish JSON progress event to Redis:
    {"job_id":"…","status":"done","files":124,"chunks":3812,"elapsed_ms":4210}
  WebSocket clients receive this and update the UI.
```

---

## Search Flow

```
Client query: "function that calculates compound interest"

1. Cache check  → Redis GET cache:search:<sha256(query+params)>
                   HIT  → return cached JSON immediately
                   MISS → continue

2. Embed query  → Python Indexer encodes query string with same CodeBERT model
                   Output: float32[768] normalized vector

3. Qdrant search → ANN search on collection `code_chunks`
                   Filter: workspace_id + language (if provided)
                   ef=50, top-k = limit * 3 (over-fetch for re-ranking)

4. Re-rank      → Cross-encoder re-scores top candidates
                   (optional, enabled when mode="precise")
                   BM25 keyword boost applied if mode="hybrid"

5. Return       → Top `limit` results serialized as JSON
                   Cache written to Redis with 60 s TTL
```

---

## Data Model

### Qdrant Collection: `code_chunks`

| Field         | Type          | Description                              |
|---------------|---------------|------------------------------------------|
| id            | UUID          | SHA-256 of workspace+path+chunk_index    |
| vector        | float32[768]  | CodeBERT embedding, L2-normalized        |
| workspace_id  | string        | Payload filter key                       |
| file_path     | string        | Relative path from workspace root        |
| language      | string        | e.g. `python`, `go`, `typescript`        |
| symbol        | string        | Function/class name if detected          |
| start_line    | int           | Chunk start line in source file          |
| end_line      | int           | Chunk end line in source file            |
| content       | string        | Raw source text of the chunk             |

### PostgreSQL Tables

**workspaces**
```sql
id          UUID PRIMARY KEY
name        TEXT NOT NULL
root_path   TEXT NOT NULL
created_at  TIMESTAMPTZ DEFAULT now()
updated_at  TIMESTAMPTZ DEFAULT now()
```

**file_hashes**
```sql
id            UUID PRIMARY KEY
workspace_id  UUID REFERENCES workspaces(id) ON DELETE CASCADE
file_path     TEXT NOT NULL
sha256        CHAR(64) NOT NULL
indexed_at    TIMESTAMPTZ DEFAULT now()
UNIQUE (workspace_id, file_path)
```

**code_chunks**
```sql
id            UUID PRIMARY KEY  -- same as Qdrant point ID
workspace_id  UUID REFERENCES workspaces(id) ON DELETE CASCADE
file_path     TEXT NOT NULL
language      TEXT
symbol        TEXT
start_line    INT
end_line      INT
content       TEXT
created_at    TIMESTAMPTZ DEFAULT now()
```

**api_keys**
```sql
id            UUID PRIMARY KEY
workspace_id  UUID REFERENCES workspaces(id) ON DELETE CASCADE
key_hash      CHAR(64) NOT NULL UNIQUE  -- SHA-256 of raw key
label         TEXT
last_used_at  TIMESTAMPTZ
created_at    TIMESTAMPTZ DEFAULT now()
revoked       BOOLEAN DEFAULT false
```

---

## ML Model Details

| Property            | Value                                  |
|---------------------|----------------------------------------|
| Model               | `microsoft/codebert-base`              |
| Framework           | `sentence-transformers` 2.x            |
| Embedding dimension | 768                                    |
| Similarity metric   | Cosine (vectors normalized → dot prod) |
| HNSW m              | 16                                     |
| HNSW ef_construction| 100                                    |
| Batch size          | 32 (GPU) / 16 (CPU)                    |
| Max token length    | 512 (CLS pooling)                      |
| Approximate latency | ~8 ms/chunk on CPU, ~1.5 ms on GPU     |

Models are downloaded once on first run and cached in `~/.cache/huggingface/`.
No internet access is required after initial download.
