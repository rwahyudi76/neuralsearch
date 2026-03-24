# Deployment Guide

## Linux / macOS — One Command

```bash
bash <(curl -fsSL https://gitlab.com/w11ga/neuralsearch/-/raw/main/scripts/deploy.sh)
```

Or from a cloned repo:
```bash
bash scripts/deploy.sh
```

The script automatically installs Docker, Python 3.10+, Go 1.23+, Node.js 18+, downloads the embedding model, and starts all services.

---

## Windows — One Command

Run PowerShell **as Administrator**:

```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force
.\scripts\deploy.ps1
```

The script installs via `winget` (or Chocolatey fallback), configures WSL2 if needed, and opens the dashboard in your browser on completion.

---

## Manual Docker Compose

For advanced users or CI environments:

```bash
# 1. Clone
git clone https://gitlab.com/w11ga/neuralsearch.git
cd neuralsearch

# 2. Configure
cp .env.example .env
# Edit .env: set NEURALSEARCH_API_KEY, POSTGRES_PASSWORD, etc.

# 3. Download model
make model

# 4. Start
docker compose up -d

# 5. Verify
curl http://localhost:8090/api/v1/health
```

---

## Production VPS (Ubuntu 22.04 + Caddy HTTPS)

### 1. Provision server
Minimum specs: 2 vCPU, 4 GB RAM, 20 GB SSD.
The ML model requires ~2 GB RAM for inference.

```bash
# On the server
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-plugin git
sudo usermod -aG docker $USER && newgrp docker
```

### 2. DNS

Point your domain (e.g., `search.yourdomain.com`) to the server IP via an A record.

### 3. Configure environment

```bash
git clone https://gitlab.com/w11ga/neuralsearch.git /opt/neuralsearch
cd /opt/neuralsearch
cp .env.example .env
```

Edit `.env`:
```ini
NEURALSEARCH_API_KEY=your-strong-random-key
PRODUCTION_DOMAIN=search.yourdomain.com
ACME_EMAIL=admin@yourdomain.com
POSTGRES_PASSWORD=strong-db-password
```

### 4. Start production stack

```bash
make prod
# Equivalent to:
# docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

Caddy automatically obtains a Let's Encrypt TLS certificate on first startup.

### 5. Verify

```bash
curl https://search.yourdomain.com/api/v1/health
```

---

## Environment Variables Reference

| Variable | Default | Required | Description |
|----------|---------|----------|-------------|
| `NEURALSEARCH_API_KEY` | — | **Yes** | Bearer token for all API calls |
| `NEURALSEARCH_PORT` | `8090` | No | Go API listen port |
| `INDEXER_URL` | `http://ns_indexer:8091` | No | Internal Python indexer URL |
| `QDRANT_URL` | `http://qdrant:6333` | No | Qdrant REST endpoint |
| `REDIS_URL` | `redis://redis:6379` | No | Redis connection |
| `POSTGRES_HOST` | `postgres` | No | PostgreSQL host |
| `POSTGRES_PORT` | `5432` | No | PostgreSQL port |
| `POSTGRES_USER` | `neuralsearch` | No | Database user |
| `POSTGRES_PASSWORD` | — | **Yes** | Database password |
| `POSTGRES_DB` | `neuralsearch` | No | Database name |
| `EMBED_MODEL` | `microsoft/codebert-base` | No | Embedding model |
| `EMBED_BATCH_SIZE` | `32` | No | Vectors per batch |
| `RERANK_ENABLED` | `true` | No | Cross-encoder re-ranking |
| `CACHE_TTL` | `3600` | No | Search result cache TTL (s) |
| `RATE_LIMIT_SEARCH` | `100` | No | Search requests/minute |
| `RATE_LIMIT_INDEX` | `10` | No | Index triggers/minute |
| `PRODUCTION_DOMAIN` | — | Prod only | Your domain for Caddy TLS |
| `ACME_EMAIL` | — | Prod only | Email for Let's Encrypt |

---

## Backup & Restore

### Backup index data

```bash
# Qdrant vectors
docker run --rm -v neuralsearch_qdrant_data:/data -v $(pwd)/backup:/backup \
  alpine tar czf /backup/qdrant-$(date +%Y%m%d).tar.gz /data

# PostgreSQL metadata
docker compose exec postgres pg_dump -U neuralsearch neuralsearch \
  > backup/postgres-$(date +%Y%m%d).sql
```

### Restore

```bash
# Qdrant
docker run --rm -v neuralsearch_qdrant_data:/data -v $(pwd)/backup:/backup \
  alpine tar xzf /backup/qdrant-20260324.tar.gz -C /

# PostgreSQL
docker compose exec -T postgres psql -U neuralsearch neuralsearch \
  < backup/postgres-20260324.sql
```

---

## Updating

```bash
cd /opt/neuralsearch
git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```
