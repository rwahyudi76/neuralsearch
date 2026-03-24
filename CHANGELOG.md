# Changelog

All notable changes to NeuralSearch will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [0.1.0] — 2026-03-24

### Added

#### Core Infrastructure
- Docker Compose stack: Go API gateway, Python indexer, Qdrant, PostgreSQL+pgvector, Redis
- Environment-based configuration via `.env` file with full variable reference
- Makefile with `up`, `down`, `build`, `logs`, `shell`, `test`, and `migrate` targets
- Database migrations via `golang-migrate` (PostgreSQL schema v1)

#### Go API Gateway (:8090)
- `chi` router with structured middleware chain (logger, recoverer, CORS, rate limiter)
- Bearer token authentication middleware validating against hashed keys in PostgreSQL
- Redis-backed response cache: 60 s TTL for search, 10 s for index status
- Token-bucket rate limiter: 60 req/min default, 30 req/min for search endpoints
- `GET /api/v1/health` — dependency health probe for Qdrant, PostgreSQL, Redis, indexer
- `POST /api/v1/index` — enqueue indexing job, returns job ID
- `GET /api/v1/index/status` — poll job progress
- `DELETE /api/v1/index` — delete all vectors and chunks for a workspace
- `POST /api/v1/search` — semantic search with `fast`, `precise`, and `hybrid` modes
- `GET /api/v1/workspaces` — list registered workspaces with chunk counts
- `WS /api/v1/index/stream` — WebSocket stream for real-time index progress events

#### Python Indexer (:8091)
- Directory crawler with `.gitignore` and `.neuralignore` exclusion support
- tree-sitter AST parser for 15 languages (Go, Python, TypeScript, JavaScript, Java, Rust, C, C++, Ruby, PHP, Kotlin, Swift, C#, Scala, Lua)
- Fallback 256-token sliding window chunker (50-token overlap) for unsupported languages
- `microsoft/codebert-base` embeddings via `sentence-transformers` (768d, L2-normalized)
- Qdrant bulk upsert with HNSW index (m=16, ef_construction=100, cosine similarity)
- Incremental re-indexing via SHA-256 file hash cache in PostgreSQL
- Redis pub/sub progress publisher (`index:progress:<job_id>` channel)
- Cross-encoder re-ranking for `precise` mode
- BM25 keyword scoring integration for `hybrid` mode

#### Web Dashboard (FastAPI + HTMX)
- Workspace management: create, list, delete workspaces
- One-click index trigger with live progress bar via Server-Sent Events
- Semantic search UI with language filter, mode selector, and syntax-highlighted results
- API key management: create, label, revoke keys
- Design system: Electric Indigo `#7B6AF7`, Cyan `#22D3EE`, dark background `#0A0C14`
- Responsive layout with no JavaScript framework dependency

#### VSCode Extension
- `NeuralSearch: Search` command in Command Palette
- Inline result panel with file path, symbol name, line range, and syntax-highlighted snippet
- `Open in Editor` action jumps directly to the matching line
- Automatic re-index on file save (5 s debounce, respects `.neuralignore`)
- Secure API key storage via VS Code `SecretStorage` API
- Settings: `neuralSearch.apiUrl`, `neuralSearch.defaultWorkspace`, `neuralSearch.defaultMode`

#### Documentation
- `docs/ARCHITECTURE.md` — full system architecture, data model, ML model details
- `docs/API.md` — complete API reference with curl examples and WebSocket event format
- `README.md` — bilingual (English + Bahasa Indonesia) quick-start guide
- `CHANGELOG.md` — this file

[Unreleased]: https://github.com/yourusername/neuralsearch/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/yourusername/neuralsearch/releases/tag/v0.1.0
