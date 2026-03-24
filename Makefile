# =============================================================
# NeuralSearch — Makefile
# =============================================================
.PHONY: dev prod index search test bench build deploy logs clean model \
        ext-build ext-publish migrate help

COMPOSE_BASE = docker compose -f docker-compose.yml
COMPOSE_DEV  = $(COMPOSE_BASE) -f docker-compose.dev.yml
COMPOSE_PROD = $(COMPOSE_BASE) -f docker-compose.prod.yml

API_URL  ?= http://localhost:8090
API_KEY  ?= $(shell grep NEURALSEARCH_API_KEY .env 2>/dev/null | cut -d= -f2)
PATH     ?= .
Q        ?= ""

# ─── Development ──────────────────────────────────────────────

## dev: Start all services in development mode (hot reload)
dev:
	@cp -n .env.example .env 2>/dev/null || true
	$(COMPOSE_DEV) up -d
	@echo ""
	@echo "✅  NeuralSearch running:"
	@echo "   Dashboard → http://localhost:8080"
	@echo "   API       → http://localhost:8090"
	@echo "   Qdrant    → http://localhost:6333/dashboard"
	@echo ""

## prod: Start all services in production mode
prod:
	$(COMPOSE_PROD) up -d

## infra: Start only infrastructure services (postgres, qdrant, redis)
infra:
	$(COMPOSE_DEV) up -d postgres qdrant redis
	@echo "Waiting for services to be healthy..."
	@sleep 5
	$(MAKE) migrate

## stop: Stop all services
stop:
	$(COMPOSE_DEV) stop

# ─── Indexing & Search ────────────────────────────────────────

## index PATH=./path: Index a codebase directory
index:
	@echo "🔍 Indexing $(PATH)..."
	@curl -sf -X POST "$(API_URL)/api/v1/index" \
		-H "Authorization: Bearer $(API_KEY)" \
		-H "Content-Type: application/json" \
		-d '{"path": "$(PATH)"}' | python3 -m json.tool

## search Q="query": Semantic search from terminal
search:
	@curl -sf -X POST "$(API_URL)/api/v1/search" \
		-H "Authorization: Bearer $(API_KEY)" \
		-H "Content-Type: application/json" \
		-d '{"query": "$(Q)", "limit": 5}' | python3 -m json.tool

# ─── Testing ──────────────────────────────────────────────────

## test: Run all tests (Python + Go + TypeScript)
test: test-py test-go test-ext

## test-py: Run Python tests
test-py:
	cd indexer && python -m pytest tests/ -v --tb=short

## test-go: Run Go tests with race detector
test-go:
	cd api && go test -race -coverprofile=coverage.out ./...
	cd api && go tool cover -html=coverage.out -o coverage.html
	@echo "Coverage: api/coverage.html"

## test-ext: Run VSCode extension tests
test-ext:
	cd vscode-extension && npm test

## test-integration: Run full pipeline integration tests
test-integration:
	$(COMPOSE_DEV) up -d
	sleep 5
	cd tests/integration && python -m pytest -v --tb=short

# ─── Benchmarks ───────────────────────────────────────────────

## bench: Run performance benchmarks (indexing speed + query latency)
bench:
	@echo "🏎  Running benchmarks..."
	cd tests/benchmarks && python benchmark.py
	@echo "Results: tests/benchmarks/results.md"

# ─── Build ────────────────────────────────────────────────────

## build: Build all Docker images
build:
	$(COMPOSE_BASE) build --no-cache

## build-api: Build Go API Docker image
build-api:
	docker build -t neuralsearch-api:dev ./api

## build-indexer: Build Python indexer Docker image
build-indexer:
	docker build -t neuralsearch-indexer:dev ./indexer

## build-dashboard: Build dashboard Docker image
build-dashboard:
	docker build -t neuralsearch-dashboard:dev ./dashboard

# ─── Database ─────────────────────────────────────────────────

## migrate: Run database migrations
migrate:
	@echo "🗄  Running migrations..."
	docker exec ns_postgres psql -U neuralsearch -d neuralsearch -f /migrations/init.sql 2>/dev/null || \
	cd api && go run ./cmd/migrate/...

## migrate-down: Rollback last migration
migrate-down:
	cd api && go run ./cmd/migrate/... down

# ─── Model Download ───────────────────────────────────────────

## model: Download embedding and re-ranking models
model:
	@echo "📥 Downloading embedding model..."
	mkdir -p models
	python3 -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('microsoft/codebert-base', cache_folder='./models')"
	@echo "📥 Downloading re-ranker model..."
	python3 -c "from sentence_transformers import CrossEncoder; CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2', max_length=512)"
	@echo "✅ Models downloaded to ./models/"

# ─── VSCode Extension ─────────────────────────────────────────

## ext-build: Build VSCode extension .vsix package
ext-build:
	cd vscode-extension && npm install && npm run compile && npx vsce package
	@echo "✅ Extension: vscode-extension/*.vsix"

## ext-publish: Publish VSCode extension to Marketplace
ext-publish:
	cd vscode-extension && npx vsce publish

## ext-install: Install extension in local VS Code
ext-install:
	cd vscode-extension && npx vsce package && code --install-extension *.vsix

# ─── Deploy ───────────────────────────────────────────────────

## deploy: Deploy to production VPS (requires SSH_HOST env var)
deploy:
	@test -n "$(SSH_HOST)" || (echo "Set SSH_HOST=user@your-vps-ip"; exit 1)
	rsync -avz --exclude='.git' --exclude='data/' --exclude='models/' \
		. $(SSH_HOST):/opt/neuralsearch/
	ssh $(SSH_HOST) "cd /opt/neuralsearch && $(COMPOSE_PROD) pull && $(COMPOSE_PROD) up -d"

# ─── Operations ───────────────────────────────────────────────

## logs: Tail all service logs
logs:
	$(COMPOSE_DEV) logs -f

## logs-api: Tail Go API logs only
logs-api:
	$(COMPOSE_DEV) logs -f api

## ps: Show service status
ps:
	$(COMPOSE_DEV) ps

## clean: Stop and remove all containers + volumes (⚠ destroys data)
clean:
	@echo "⚠  This will delete all containers and volumes. Ctrl-C to cancel."
	@sleep 3
	$(COMPOSE_DEV) down -v --remove-orphans

# ─── Help ─────────────────────────────────────────────────────

## help: Print this help message
help:
	@echo ""
	@echo "NeuralSearch — Available Commands"
	@echo "────────────────────────────────────────────────────────"
	@grep -E '^## ' $(MAKEFILE_LIST) | sed 's/## //' | column -t -s ':'
	@echo ""
