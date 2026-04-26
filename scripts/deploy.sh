#!/usr/bin/env bash
# =============================================================
# NeuralSearch — One-command installer (Linux / macOS)
# Usage:  bash scripts/deploy.sh
# Idempotent: safe to run multiple times
# =============================================================
set -euo pipefail

# ── Colors ───────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

ok()   { echo -e "${GREEN}✓${RESET}  $*"; }
info() { echo -e "${BLUE}→${RESET}  $*"; }
warn() { echo -e "${YELLOW}⚠${RESET}  $*"; }
err()  { echo -e "${RED}✗${RESET}  $*" >&2; exit 1; }
step() { echo -e "\n${CYAN}${BOLD}── $* ──────────────────────────────────${RESET}"; }

# ── OS Detection ─────────────────────────────────────────────
OS="$(uname -s)"
ARCH="$(uname -m)"
case "$OS" in
  Linux*)  PLATFORM="linux" ;;
  Darwin*) PLATFORM="macos" ;;
  *)       err "Unsupported OS: $OS" ;;
esac
info "Platform: $PLATFORM ($ARCH)"

# ── Package manager helpers ──────────────────────────────────
pkg_install() {
  if [ "$PLATFORM" = "macos" ]; then
    if command -v brew &>/dev/null; then
      brew install "$@"
    else
      warn "Homebrew not found. Install it from https://brew.sh then re-run."
      exit 1
    fi
  else
    if command -v apt-get &>/dev/null; then
      sudo apt-get install -y "$@"
    elif command -v yum &>/dev/null; then
      sudo yum install -y "$@"
    elif command -v dnf &>/dev/null; then
      sudo dnf install -y "$@"
    else
      err "No supported package manager found (apt/yum/dnf)"
    fi
  fi
}

require_cmd() {
  local cmd="$1"; local install_name="${2:-$1}"
  if ! command -v "$cmd" &>/dev/null; then
    info "Installing $install_name..."
    pkg_install "$install_name"
  fi
  ok "$cmd found ($(command -v "$cmd"))"
}

# ── Step 1: System Dependencies ──────────────────────────────
step "1/8  Checking system dependencies"

require_cmd git git
require_cmd curl curl

# Docker
if ! command -v docker &>/dev/null; then
  info "Installing Docker..."
  if [ "$PLATFORM" = "linux" ]; then
    curl -fsSL https://get.docker.com | bash
    sudo usermod -aG docker "$USER"
    warn "Added $USER to docker group — you may need to log out and back in."
  else
    err "Please install Docker Desktop from https://docker.com/products/docker-desktop"
  fi
fi
ok "docker $(docker --version | cut -d' ' -f3 | tr -d ',')"

# Docker Compose
if ! docker compose version &>/dev/null; then
  err "Docker Compose plugin not found. Update Docker to v20.10+"
fi
ok "docker compose $(docker compose version --short)"

# Python 3.10+
if ! command -v python3 &>/dev/null; then
  info "Installing Python 3..."
  if [ "$PLATFORM" = "macos" ]; then
    pkg_install python@3.12
  else
    pkg_install python3 python3-pip
  fi
fi
PY_VER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
if python3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"; then
  ok "python3 $PY_VER"
else
  err "Python 3.10+ required, found $PY_VER"
fi

# Go 1.21+
if ! command -v go &>/dev/null; then
  info "Installing Go 1.23..."
  if [ "$PLATFORM" = "linux" ]; then
    GO_VER="1.23.0"
    GO_ARCH="amd64"
    [ "$ARCH" = "aarch64" ] && GO_ARCH="arm64"
    curl -fsSL "https://go.dev/dl/go${GO_VER}.linux-${GO_ARCH}.tar.gz" | sudo tar -C /usr/local -xz
    export PATH="$PATH:/usr/local/go/bin"
    # shellcheck disable=SC2016
    echo 'export PATH="$PATH:/usr/local/go/bin"' >> ~/.bashrc
  else
    pkg_install go
  fi
fi
GO_VER=$(go version | awk '{print $3}' | tr -d 'go')
ok "go $GO_VER"

# Node.js 18+
if ! command -v node &>/dev/null; then
  info "Installing Node.js 20..."
  if [ "$PLATFORM" = "linux" ]; then
    curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
    sudo apt-get install -y nodejs
  else
    pkg_install node
  fi
fi
NODE_VER=$(node --version | tr -d 'v')
if node -e "process.exit(parseInt(process.version.slice(1)) >= 18 ? 0 : 1)"; then
  ok "node v$NODE_VER"
else
  err "Node.js 18+ required, found $NODE_VER"
fi

# ── Step 2: Repository ────────────────────────────────────────
step "2/8  Repository"

REPO_DIR="${NEURALSEARCH_DIR:-$HOME/neuralsearch}"
if [ -d "$REPO_DIR/.git" ]; then
  info "Pulling latest changes in $REPO_DIR..."
  git -C "$REPO_DIR" pull --rebase --autostash
  ok "Repository up to date"
else
  CLONE_URL="${NEURALSEARCH_REPO:-https://gitlab.com/w11ga/neuralsearch.git}"
  info "Cloning $CLONE_URL → $REPO_DIR..."
  git clone "$CLONE_URL" "$REPO_DIR"
  ok "Cloned to $REPO_DIR"
fi
cd "$REPO_DIR"

# ── Step 3: Environment Config ────────────────────────────────
step "3/8  Environment configuration"

if [ ! -f .env ]; then
  cp .env.example .env
  # Generate a random API key
  API_KEY=$(python3 -c "import secrets; print('ns-' + secrets.token_urlsafe(32))")
  if [ "$OS" = "Darwin" ]; then
    sed -i '' "s/NEURALSEARCH_API_KEY=change-me-please/NEURALSEARCH_API_KEY=${API_KEY}/" .env
  else
    sed -i "s/NEURALSEARCH_API_KEY=change-me-please/NEURALSEARCH_API_KEY=${API_KEY}/" .env
  fi
  ok ".env created with generated API key"
else
  ok ".env already exists — keeping existing configuration"
fi

# ── Step 4: Download Embedding Model ─────────────────────────
step "4/8  Embedding model"

MODEL_DIR="./models"
mkdir -p "$MODEL_DIR"

if [ -d "$MODEL_DIR/codebert-base" ]; then
  ok "CodeBERT model already downloaded"
else
  info "Downloading microsoft/codebert-base (~440MB)..."
  python3 - <<'PYEOF'
from sentence_transformers import SentenceTransformer
import os
model = SentenceTransformer('microsoft/codebert-base')
model.save('./models/codebert-base')
print("Model saved to ./models/codebert-base")
PYEOF
  ok "Model downloaded"
fi

# ── Step 5: Build Docker Images ───────────────────────────────
step "5/8  Building Docker images"

info "Building all service images..."
docker compose build --parallel
ok "Images built"

# ── Step 6: Start Services ────────────────────────────────────
step "6/8  Starting services"

info "Starting infrastructure (PostgreSQL, Qdrant, Redis)..."
docker compose up -d postgres qdrant redis
info "Waiting for infrastructure to be healthy..."

wait_healthy() {
  local svc="$1"; local max=30; local i=0
  while ! docker compose ps "$svc" | grep -q "healthy"; do
    i=$((i+1))
    [ $i -ge $max ] && err "$svc did not become healthy in time"
    sleep 2
  done
  ok "$svc is healthy"
}
wait_healthy postgres
wait_healthy redis
wait_healthy qdrant

info "Starting application services..."
docker compose up -d
ok "All services started"

# ── Step 7: Database Migrations ───────────────────────────────
step "7/8  Database migrations"

info "Running migrations..."
docker compose exec postgres psql -U neuralsearch -d neuralsearch -f /docker-entrypoint-initdb.d/init.sql 2>/dev/null \
  || info "Migration may already be applied — continuing"

# Wait for Go API to be ready
info "Waiting for API server..."
for i in $(seq 1 20); do
  if curl -sf http://localhost:8090/api/v1/health &>/dev/null; then
    ok "API server is up"
    break
  fi
  sleep 2
  [ "$i" -eq 20 ] && warn "API server took long to start — check: docker compose logs ns_api"
done

# ── Step 8: Summary ───────────────────────────────────────────
step "8/8  Setup complete!"

API_KEY=$(grep NEURALSEARCH_API_KEY .env | cut -d= -f2)

echo -e ""
echo -e "  ${GREEN}${BOLD}🚀 NeuralSearch is running!${RESET}"
echo -e ""
echo -e "  ${BOLD}Services:${RESET}"
echo -e "  • Go API Server    → ${CYAN}http://localhost:8090/api/v1/health${RESET}"
echo -e "  • Web Dashboard    → ${CYAN}http://localhost:8092${RESET}"
echo -e "  • Qdrant Dashboard → ${CYAN}http://localhost:6333/dashboard${RESET}"
echo -e ""
echo -e "  ${BOLD}API Key:${RESET}  ${YELLOW}${API_KEY}${RESET}"
echo -e ""
echo -e "  ${BOLD}VSCode Extension:${RESET}"
echo -e "  1. Open VS Code"
echo -e "  2. Extensions → search 'NeuralSearch' → Install"
echo -e "  3. Set Server URL: http://localhost:8090"
echo -e "  4. Set API Key: ${API_KEY}"
echo -e ""
echo -e "  ${BOLD}Index your first project:${RESET}"
echo -e "  ${YELLOW}curl -X POST http://localhost:8090/api/v1/index \\${RESET}"
echo -e "  ${YELLOW}  -H 'Authorization: Bearer ${API_KEY}' \\${RESET}"
echo -e "  ${YELLOW}  -H 'Content-Type: application/json' \\${RESET}"
echo -e "  ${YELLOW}  -d '{\"path\":\"/path/to/your/project\"}'${RESET}"
echo -e ""
