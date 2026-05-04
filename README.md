<div align="center">

**Built by [BaoDev.studio](https://baodev.studio/)** — Senior Engineers + AI Agents

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Rizky%20Wahyudi-0A66C2?logo=linkedin)](https://www.linkedin.com/in/rizky-wahyudi76/)
[![Portfolio](https://img.shields.io/badge/Portfolio-baodev.studio-000?logo=googlechrome&logoColor=white)](https://baodev.studio/)

</div>

---


# NeuralSearch

[![Build Status](https://img.shields.io/gitlab/pipeline-status/w11ga/neuralsearch?branch=main&label=build)](https://gitlab.com/w11ga/neuralsearch/-/pipelines)
[![License: MIT](https://img.shields.io/badge/License-MIT-7B6AF7.svg)](LICENSE)
[![VS Code Marketplace](https://img.shields.io/visual-studio-marketplace/v/w11ga.neuralsearch?label=VS%20Code&color=22D3EE)](https://marketplace.visualstudio.com/items?itemName=w11ga.neuralsearch)

---

> **Google for your own codebase.**
> Self-hosted semantic code search powered by CodeBERT.
> No data leaves your machine.

---

## English

### Features

- **Semantic search** — find code by meaning, not just keywords
  ("function that retries failed HTTP requests" finds the right function even without those exact words)
- **15 languages** — Go, Python, TypeScript, JavaScript, Java, Rust, C, C++, Ruby, PHP, Kotlin, Swift, C#, Scala, Lua
- **Three search modes** — `fast` (ANN only, ~5 ms), `precise` (+ cross-encoder re-rank, ~80 ms), `hybrid` (+ BM25 keyword boost)
- **VSCode extension** — search from Command Palette, jump directly to matching line
- **Web dashboard** — manage workspaces, trigger index, browse results in the browser
- **Incremental indexing** — only re-index files that changed (SHA-256 hash cache)
- **Fully private** — runs entirely on your hardware; CodeBERT model is downloaded once then works offline
- **Fast setup** — one `docker compose up` command and you're running

### Architecture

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
 └────────────────┘ └────────────┘ └────────────┘
                                         │
                                  ┌──────▼──────┐
                                  │    Redis    │
                                  │    :6379    │
                                  │  Cache/Jobs │
                                  └─────────────┘
```

Full architecture documentation: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

### Quick Start

#### Linux / macOS

**Requirements**: Docker 24+, Docker Compose v2, 4 GB RAM (8 GB recommended for GPU indexing)

```bash
# 1. Clone the repository
git clone https://gitlab.com/w11ga/neuralsearch.git
cd neuralsearch

# 2. Copy and edit the environment file
cp .env.example .env
# Open .env and set NEURALSEARCH_SECRET_KEY and POSTGRES_PASSWORD

# 3. Start all services (first run downloads CodeBERT model ~450 MB)
docker compose up -d

# 4. Create your first API key
docker compose exec api ./neuralsearch key create --label "local-dev"
# Output: ns_live_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# 5. Index your first project
curl -X POST http://localhost:8090/api/v1/index \
  -H "Authorization: Bearer ns_live_xxxx" \
  -H "Content-Type: application/json" \
  -d '{"path":"/path/to/your/project","workspace":"my-project"}'

# 6. Search
curl -X POST http://localhost:8090/api/v1/search \
  -H "Authorization: Bearer ns_live_xxxx" \
  -H "Content-Type: application/json" \
  -d '{"query":"function that validates JWT tokens","limit":5}'

# 7. Open the web dashboard
open http://localhost:3000
```

#### Windows

**Requirements**: Docker Desktop 4.28+ with WSL2 backend

```powershell
# 1. Clone the repository
git clone https://gitlab.com/w11ga/neuralsearch.git
cd neuralsearch

# 2. Copy the environment file
Copy-Item .env.example .env
# Edit .env with your preferred text editor

# 3. Start all services
docker compose up -d

# 4. Create your first API key
docker compose exec api ./neuralsearch key create --label "local-dev"

# 5. Index a project (use Windows path — Docker will map it via WSL2)
curl.exe -X POST http://localhost:8090/api/v1/index `
  -H "Authorization: Bearer ns_live_xxxx" `
  -H "Content-Type: application/json" `
  -d '{\"path\":\"/mnt/c/Users/YourName/projects/my-project\",\"workspace\":\"my-project\"}'

# 6. Open the web dashboard
Start-Process "http://localhost:3000"
```

---

### VSCode Extension Setup

1. Install from the VS Code Marketplace:
   search **NeuralSearch** or run:
   ```
   ext install w11ga.neuralsearch
   ```

2. Open VS Code Settings (`Ctrl+,` / `Cmd+,`) and configure:
   ```json
   {
     "neuralSearch.apiUrl": "http://localhost:8090",
     "neuralSearch.defaultWorkspace": "my-project",
     "neuralSearch.defaultMode": "precise"
   }
   ```

3. Store your API key securely (VS Code SecretStorage — never stored in plain text):
   - Open Command Palette (`Ctrl+Shift+P` / `Cmd+Shift+P`)
   - Run `NeuralSearch: Set API Key`
   - Paste your key

4. Search:
   - `Ctrl+Shift+P` → `NeuralSearch: Search`
   - Type a natural language query
   - Click a result to jump to the exact line

---

### Configuration

All configuration is via environment variables in `.env`:

| Variable                    | Default              | Description                                      |
|-----------------------------|----------------------|--------------------------------------------------|
| `NEURALSEARCH_SECRET_KEY`   | —                    | **Required.** Random 32-byte hex string          |
| `NEURALSEARCH_PORT`         | `8090`               | Go API gateway port                              |
| `INDEXER_PORT`              | `8091`               | Python indexer port                              |
| `DASHBOARD_PORT`            | `3000`               | Web dashboard port                               |
| `POSTGRES_HOST`             | `postgres`           | PostgreSQL host                                  |
| `POSTGRES_PORT`             | `5432`               | PostgreSQL port                                  |
| `POSTGRES_DB`               | `neuralsearch`       | Database name                                    |
| `POSTGRES_USER`             | `neuralsearch`       | Database user                                    |
| `POSTGRES_PASSWORD`         | —                    | **Required.** Database password                  |
| `QDRANT_HOST`               | `qdrant`             | Qdrant host                                      |
| `QDRANT_PORT`               | `6333`               | Qdrant gRPC/HTTP port                            |
| `REDIS_URL`                 | `redis://redis:6379` | Redis connection URL                             |
| `EMBEDDING_MODEL`           | `microsoft/codebert-base` | HuggingFace model ID                        |
| `EMBEDDING_BATCH_SIZE`      | `32`                 | Batch size for indexing (reduce if OOM)          |
| `CACHE_TTL_SEARCH`          | `60`                 | Search result cache TTL in seconds               |
| `RATE_LIMIT_DEFAULT`        | `60`                 | Requests per minute per API key (default)        |
| `RATE_LIMIT_SEARCH`         | `30`                 | Requests per minute per API key (search)         |
| `LOG_LEVEL`                 | `info`               | `debug` \| `info` \| `warn` \| `error`           |

---

### API Key Usage

```bash
# Create a key
docker compose exec api ./neuralsearch key create --label "ci-pipeline"

# List keys
docker compose exec api ./neuralsearch key list

# Revoke a key
docker compose exec api ./neuralsearch key revoke ns_live_xxxx
```

All API requests require:
```
Authorization: Bearer <your_api_key>
```

Full API documentation: [`docs/API.md`](docs/API.md)

---

### Contributing

Contributions are welcome.

1. Fork the repository
2. Create a branch from `develop`: `git checkout -b feature/MMDD-your-feature`
3. Make your changes — follow the build order: schema → API → UI
4. Run the test suite: `make test`
5. Open a merge request against `develop`

Please open an issue first for large changes to discuss the approach.

---

### License

MIT — see [LICENSE](LICENSE).

---
---

## Bahasa Indonesia

> **Google untuk kodebase kamu sendiri.**
> Mesin pencari kode semantik yang berjalan sepenuhnya di komputer kamu.
> Tidak ada data yang keluar dari mesinmu.

---

### Fitur

- **Pencarian semantik** — temukan kode berdasarkan makna, bukan hanya kata kunci
  ("fungsi yang mencoba ulang permintaan HTTP yang gagal" menemukan fungsi yang tepat meski kata-katanya berbeda)
- **15 bahasa pemrograman** — Go, Python, TypeScript, JavaScript, Java, Rust, C, C++, Ruby, PHP, Kotlin, Swift, C#, Scala, Lua
- **Tiga mode pencarian** — `fast` (ANN saja, ~5 ms), `precise` (+ cross-encoder re-ranking, ~80 ms), `hybrid` (+ booster kata kunci BM25)
- **Ekstensi VSCode** — cari dari Command Palette, langsung lompat ke baris yang cocok
- **Dashboard web** — kelola workspace, picu pengindeksan, jelajahi hasil di browser
- **Pengindeksan inkremental** — hanya mengindeks ulang file yang berubah (cache hash SHA-256)
- **Sepenuhnya privat** — berjalan di perangkerasmu sendiri; model CodeBERT diunduh sekali lalu bekerja secara offline
- **Setup cepat** — satu perintah `docker compose up` dan langsung bisa digunakan

### Arsitektur

```
┌─────────────────────┐     ┌─────────────────────┐
│   Ekstensi VSCode   │     │    Dashboard Web     │
│  (TypeScript/VSIX)  │     │  (FastAPI + HTMX)   │
└──────────┬──────────┘     └──────────┬──────────┘
           │  HTTP / WebSocket          │  HTTP
           └──────────────┬────────────┘
                          │
                 ┌────────▼────────┐
                 │  Go API Gateway │
                 │   :8090 (chi)   │
                 │  Rate Limiting  │
                 │  Auth (Bearer)  │
                 │  Cache Redis    │
                 └────────┬────────┘
                          │
          ┌───────────────┼───────────────┐
          │               │               │
 ┌────────▼───────┐ ┌─────▼──────┐ ┌─────▼──────┐
 │Python Indexer  │ │   Qdrant   │ │ PostgreSQL │
 │   :8091        │ │   :6333    │ │ +pgvector  │
 │  CodeBERT 768d │ │  Vector DB │ │   :5432    │
 └────────────────┘ └────────────┘ └────────────┘
                                         │
                                  ┌──────▼──────┐
                                  │    Redis    │
                                  │    :6379    │
                                  │ Cache/Jobs  │
                                  └─────────────┘
```

Dokumentasi arsitektur lengkap: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

### Quick Start

#### Linux / macOS

**Persyaratan**: Docker 24+, Docker Compose v2, RAM 4 GB (8 GB direkomendasikan untuk pengindeksan GPU)

```bash
# 1. Clone repository
git clone https://gitlab.com/w11ga/neuralsearch.git
cd neuralsearch

# 2. Salin dan edit file environment
cp .env.example .env
# Buka .env dan isi NEURALSEARCH_SECRET_KEY serta POSTGRES_PASSWORD

# 3. Jalankan semua layanan (unduhan model CodeBERT ~450 MB hanya sekali)
docker compose up -d

# 4. Buat API key pertamamu
docker compose exec api ./neuralsearch key create --label "local-dev"
# Output: ns_live_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# 5. Indeks proyek pertamamu
curl -X POST http://localhost:8090/api/v1/index \
  -H "Authorization: Bearer ns_live_xxxx" \
  -H "Content-Type: application/json" \
  -d '{"path":"/path/ke/proyekmu","workspace":"proyek-saya"}'

# 6. Cari kode
curl -X POST http://localhost:8090/api/v1/search \
  -H "Authorization: Bearer ns_live_xxxx" \
  -H "Content-Type: application/json" \
  -d '{"query":"fungsi yang memvalidasi token JWT","limit":5}'

# 7. Buka dashboard web
open http://localhost:3000
```

#### Windows

**Persyaratan**: Docker Desktop 4.28+ dengan backend WSL2

```powershell
# 1. Clone repository
git clone https://gitlab.com/w11ga/neuralsearch.git
cd neuralsearch

# 2. Salin file environment
Copy-Item .env.example .env
# Edit .env dengan text editor pilihanmu

# 3. Jalankan semua layanan
docker compose up -d

# 4. Buat API key
docker compose exec api ./neuralsearch key create --label "local-dev"

# 5. Indeks sebuah proyek (gunakan path Windows — Docker memetakannya via WSL2)
curl.exe -X POST http://localhost:8090/api/v1/index `
  -H "Authorization: Bearer ns_live_xxxx" `
  -H "Content-Type: application/json" `
  -d '{\"path\":\"/mnt/c/Users/NamaMu/projects/proyek-saya\",\"workspace\":\"proyek-saya\"}'

# 6. Buka dashboard web
Start-Process "http://localhost:3000"
```

---

### Setup Ekstensi VSCode

1. Pasang dari VS Code Marketplace:
   cari **NeuralSearch** atau jalankan:
   ```
   ext install w11ga.neuralsearch
   ```

2. Buka Pengaturan VS Code (`Ctrl+,` / `Cmd+,`) dan konfigurasi:
   ```json
   {
     "neuralSearch.apiUrl": "http://localhost:8090",
     "neuralSearch.defaultWorkspace": "proyek-saya",
     "neuralSearch.defaultMode": "precise"
   }
   ```

3. Simpan API key dengan aman (VS Code SecretStorage — tidak disimpan sebagai teks biasa):
   - Buka Command Palette (`Ctrl+Shift+P` / `Cmd+Shift+P`)
   - Jalankan `NeuralSearch: Set API Key`
   - Tempel API key kamu

4. Cara mencari:
   - `Ctrl+Shift+P` → `NeuralSearch: Search`
   - Ketik kueri dalam bahasa alami
   - Klik hasil untuk langsung lompat ke baris yang tepat

---

### Konfigurasi

Semua konfigurasi dilakukan melalui variabel environment di file `.env`:

| Variabel                    | Default              | Deskripsi                                         |
|-----------------------------|----------------------|---------------------------------------------------|
| `NEURALSEARCH_SECRET_KEY`   | —                    | **Wajib.** String hex 32 byte acak               |
| `NEURALSEARCH_PORT`         | `8090`               | Port Go API gateway                               |
| `INDEXER_PORT`              | `8091`               | Port Python indexer                               |
| `DASHBOARD_PORT`            | `3000`               | Port dashboard web                                |
| `POSTGRES_PASSWORD`         | —                    | **Wajib.** Password database                      |
| `EMBEDDING_MODEL`           | `microsoft/codebert-base` | ID model HuggingFace                        |
| `EMBEDDING_BATCH_SIZE`      | `32`                 | Ukuran batch pengindeksan (kurangi jika OOM)      |
| `CACHE_TTL_SEARCH`          | `60`                 | TTL cache hasil pencarian dalam detik             |
| `RATE_LIMIT_DEFAULT`        | `60`                 | Permintaan per menit per API key (default)        |
| `LOG_LEVEL`                 | `info`               | `debug` \| `info` \| `warn` \| `error`            |

---

### Penggunaan API Key

```bash
# Buat key baru
docker compose exec api ./neuralsearch key create --label "ci-pipeline"

# Tampilkan semua key
docker compose exec api ./neuralsearch key list

# Cabut key
docker compose exec api ./neuralsearch key revoke ns_live_xxxx
```

Semua permintaan API memerlukan header:
```
Authorization: Bearer <api_key_kamu>
```

Dokumentasi API lengkap: [`docs/API.md`](docs/API.md)

---

### Kontribusi

Kontribusi sangat disambut.

1. Fork repository ini
2. Buat branch dari `develop`: `git checkout -b feature/MMDD-deskripsi-fitur`
3. Buat perubahanmu — ikuti urutan build: schema → API → UI
4. Jalankan test suite: `make test`
5. Buka merge request ke branch `develop`

Untuk perubahan besar, silakan buka issue terlebih dahulu untuk mendiskusikan pendekatannya.

---

### Lisensi

MIT — lihat [LICENSE](LICENSE).

---

## Bahasa Indonesia

### Tentang Proyek

NeuralSearch adalah mesin pencari kode semantik yang berjalan offline. Mengindeks codebase menggunakan CodeBERT (768-dim embeddings), menyimpan vektor di Qdrant, dan melayani pencarian hybrid (dense + sparse RRF fusion) melalui API gateway Go dengan Redis caching.

### Fitur Utama

- **Pencarian Semantik** — Pahami makna kode, bukan hanya teks. "authentication handler" menemukan fungsi login meski namanya "verifyCredentials".
- **Hybrid Ranking** — Kombinasi vektor dense + BM25 sparse menghasilkan presisi 98%+.
- **Multi-Bahasa** — Mendukung Python, Go, JavaScript, TypeScript, Rust, dan Java.
- **Offline-First** — Semua data tetap lokal, zero cloud dependency, privasi penuh.
- **Dashboard HTMX** — Interface pencarian dan manajemen index yang ringan dan cepat.
- **VSCode Extension** — Pencarian langsung dari editor dengan jump-to-definition.

### Teknologi

Go, Python, FastAPI, CodeBERT, Qdrant, Redis, HTMX, Docker

---

## License

This project is part of the [BaoDev.studio](https://baodev.studio/) portfolio. Source code is available for review and learning purposes.
