# Developer Guide

## Prerequisites

| Tool | Version | Check |
|------|---------|-------|
| Go | 1.23+ | `go version` |
| Python | 3.10+ | `python3 --version` |
| Node.js | 18+ | `node --version` |
| Docker + Compose | 24+ / v2 | `docker compose version` |
| Git | 2.39+ | `git --version` |

## Local Setup (10 steps)

```bash
# 1. Clone
git clone https://gitlab.com/w11ga/neuralsearch.git && cd neuralsearch

# 2. Environment
cp .env.example .env
# Edit .env — set NEURALSEARCH_API_KEY to any string for local dev

# 3. Download embedding model (~440 MB, one-time)
make model

# 4. Start infrastructure
make infra          # postgres + qdrant + redis

# 5. Start all services in dev mode (hot reload)
make dev

# 6. Verify all services are healthy
make ps

# 7. Index a test project
make index PATH=$(pwd)/tests/fixtures

# 8. Run a test search
make search Q="find JWT validation"

# 9. Run all tests
make test

# 10. Open dashboard
open http://localhost:8092
```

## Project Structure

```
neuralsearch/
├── api/                     Go API gateway (port 8090)
│   ├── cmd/server/main.go   Entrypoint: router, middleware, graceful shutdown
│   └── internal/
│       ├── cache/           Redis client wrapper
│       ├── handlers/        HTTP + WebSocket handlers
│       ├── middleware/       Auth, rate limiting, structured logging
│       └── search/          RRF hybrid search fusion
├── indexer/                 Python ML service (port 8091)
│   ├── embedder/            SentenceTransformer wrapper + chunker
│   ├── parsers/             AST parsers per language
│   ├── storage/             Qdrant client
│   └── tests/               pytest test suite
├── dashboard/               FastAPI + HTMX web UI (port 8092)
│   ├── main.py              FastAPI app, routes, HTMX partials
│   ├── templates/           Jinja2 HTML templates
│   └── static/              CSS design system + JS
├── vscode-extension/        TypeScript VS Code extension
│   └── src/
│       ├── extension.ts     Activation, command registration
│       ├── apiClient.ts     HTTP + WebSocket client
│       ├── searchPanel.ts   Sidebar WebviewView
│       ├── navigation.ts    Jump to file + decoration
│       ├── statusBar.ts     Index state status bar item
│       └── commands/        Inline QuickPick search command
├── design/                  Design system
│   ├── poc/index.html       **DESIGN LAW** — all UI must match this
│   └── tokens/              Color palette + typography tokens
├── migrations/              PostgreSQL SQL migrations
├── scripts/                 deploy.sh + deploy.ps1
├── tests/
│   ├── fixtures/            Sample code per language for tests
│   ├── integration/         End-to-end pipeline tests
│   └── benchmarks/          Performance benchmarks
├── docs/                    Architecture, API, deployment docs
├── docker-compose.yml       Base services
├── docker-compose.dev.yml   Dev overrides (hot reload)
├── docker-compose.prod.yml  Production (Caddy HTTPS)
├── Makefile                 Developer commands
└── .gitlab-ci.yml           CI/CD pipeline
```

## Commit Message Conventions

```
feat(indexer): add incremental indexing with SHA-256 hash cache
fix(api): return 429 with Retry-After header on rate limit
test(parsers): add Go fixture with method receivers
docs(api): document WebSocket event format
chore(ci): add arm64 build target to docker buildx
```

Format: `type(scope): short description` (≤72 chars)

Types: `feat` `fix` `test` `docs` `chore` `perf` `refactor`

## Branch Workflow

```
main        ← production (tags trigger extension publish)
  └─ staging    ← pre-production (Docker images built on merge)
       └─ develop  ← integration (all PRs merge here)
              └─ feature/MMDD-description
              └─ fix/MMDD-description
```

## How to Add a New Language Parser

1. **Create** `indexer/parsers/<lang>_parser.py`
2. **Implement** `parse_<lang>(file_path: str, content: str) -> list[ParseResult]`
3. **Register** in `indexer/embedder/chunker.py`:
   ```python
   EXTENSION_MAP = {
     ...
     ".kt": "kotlin",   # add extension → language name
   }
   # Add dispatch in chunk_file():
   elif language == "kotlin":
       from parsers.kotlin_parser import parse_kotlin
       results = parse_kotlin(file_path, content)
   ```
4. **Add fixture** `tests/fixtures/kotlin/sample.kt` with ≥5 functions
5. **Add tests** in `indexer/tests/test_parsers.py`
6. **Add language option** in `vscode-extension/src/searchPanel.ts` and `dashboard/templates/search.html`

## Running Tests

```bash
# Python (indexer)
cd indexer && pytest tests/ -v --cov=. --cov-report=term-missing

# Go (API)
cd api && go test -race ./...

# TypeScript (VSCode extension)
cd vscode-extension && npm test

# All at once
make test

# Integration (requires Docker)
make test-integration

# Benchmarks
make bench
```

## Building the VSCode Extension Locally

```bash
cd vscode-extension
npm install
npm run compile            # compile TypeScript
npm run lint               # ESLint check
code --extensionDevelopmentPath=$(pwd)   # open dev host in VS Code
# Or package as .vsix:
npx vsce package           # produces neuralsearch-x.x.x.vsix
code --install-extension neuralsearch-*.vsix
```

## Environment Variables Quick Reference

| Variable | Default | Description |
|----------|---------|-------------|
| `NEURALSEARCH_API_KEY` | *(required)* | Bearer token for API auth |
| `NEURALSEARCH_PORT` | `8090` | Go API listen port |
| `INDEXER_URL` | `http://ns_indexer:8091` | Python indexer internal URL |
| `QDRANT_URL` | `http://qdrant:6333` | Qdrant REST endpoint |
| `REDIS_URL` | `redis://redis:6379` | Redis connection string |
| `POSTGRES_DSN` | *(see .env.example)* | PostgreSQL connection string |
| `EMBED_MODEL` | `microsoft/codebert-base` | Sentence transformer model |
| `EMBED_BATCH_SIZE` | `32` | Embedding batch size |
| `RERANK_ENABLED` | `true` | Enable cross-encoder re-ranking |
| `CACHE_TTL` | `3600` | Redis search cache TTL (seconds) |
| `RATE_LIMIT_SEARCH` | `100` | Search requests per minute per key |
| `RATE_LIMIT_INDEX` | `10` | Index triggers per minute per key |
