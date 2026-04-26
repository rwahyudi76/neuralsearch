"""
NeuralSearch Indexer Service
FastAPI app exposing indexing and search endpoints consumed by the Go API.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import time
from pathlib import Path

from fastapi import (
    BackgroundTasks,
    FastAPI,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from indexer.embedder.chunker import chunk_file, detect_language
from indexer.embedder.model import CodeEmbedder
from indexer.storage.qdrant_client import NeuralQdrant

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="NeuralSearch Indexer", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared resources (initialized on startup)
_embedder: CodeEmbedder | None = None
_qdrant:   NeuralQdrant | None = None

# Active indexing jobs: job_id → progress dict
_jobs: dict[str, dict] = {}

# WebSocket connections: job_id → list of connected websockets
_ws_connections: dict[str, list[WebSocket]] = {}


@app.on_event("startup")
async def startup() -> None:
    global _embedder, _qdrant
    _embedder = CodeEmbedder.get_instance()
    _qdrant   = NeuralQdrant()
    _qdrant.ensure_collection(_embedder.dimension)
    logger.info("Indexer service ready on port %s", os.getenv("INDEXER_PORT", "8091"))


# ─── Models ───────────────────────────────────────────────────────────────────

class IndexRequest(BaseModel):
    path:      str
    workspace: str
    job_id:    str
    force:     bool = False   # force full reindex (ignore hash cache)


class SearchRequest(BaseModel):
    query:     str
    workspace: str | None = None
    language:  str | None = None
    limit:     int = 10
    rerank:    bool = True


# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": _embedder.model_name if _embedder else "loading"}


@app.post("/index")
async def index(req: IndexRequest, bg: BackgroundTasks) -> dict:
    """Trigger async indexing of a directory."""
    if not Path(req.path).is_dir():
        raise HTTPException(400, f"Path does not exist: {req.path}")

    _jobs[req.job_id] = {
        "status": "running",
        "total": 0,
        "indexed": 0,
        "current_file": "",
        "started_at": time.time(),
    }
    _ws_connections.setdefault(req.job_id, [])

    bg.add_task(_run_indexing, req)
    return {"job_id": req.job_id, "status": "started"}


@app.get("/index/status/{job_id}")
def index_status(job_id: str) -> dict:
    if job_id not in _jobs:
        raise HTTPException(404, f"Job {job_id!r} not found")
    return _jobs[job_id]


@app.post("/search")
def search(req: SearchRequest) -> dict:
    """Semantic search — embed query → Qdrant search → optional rerank."""
    if _embedder is None or _qdrant is None:
        raise HTTPException(503, "Service not ready")

    t0            = time.perf_counter()
    query_vector  = _embedder.encode_single(req.query).tolist()
    results       = _qdrant.search(
        query_vector=query_vector,
        limit=req.limit,
        language=req.language,
        workspace=req.workspace,
    )

    rerank_on = os.getenv("RERANK_ENABLED", "true").lower() == "true"
    if req.rerank and len(results) > 1 and rerank_on:
        results = _rerank(req.query, results)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    return {"results": results, "elapsed_ms": elapsed_ms, "count": len(results)}


@app.websocket("/index/stream/{job_id}")
async def index_stream(ws: WebSocket, job_id: str) -> None:
    """WebSocket: stream live indexing progress events."""
    await ws.accept()
    _ws_connections.setdefault(job_id, []).append(ws)
    try:
        while True:
            if job_id not in _jobs:
                await ws.send_json({"type": "error", "message": "job not found"})
                break
            job = _jobs[job_id]
            await ws.send_json({"type": "progress", **job})
            if job["status"] in ("complete", "error"):
                break
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        pass  # client disconnected normally
    except Exception:
        logger.warning("WebSocket error for job %s", job_id, exc_info=True)
    finally:
        if ws in _ws_connections.get(job_id, []):
            _ws_connections[job_id].remove(ws)


# ─── Internal: indexing pipeline ──────────────────────────────────────────────

def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

_hash_cache: dict[str, str] = {}  # file_path → sha256


def _should_index(file_path: str, force: bool) -> bool:
    if force:
        return True
    new_hash = _sha256(file_path)
    if _hash_cache.get(file_path) == new_hash:
        return False
    _hash_cache[file_path] = new_hash
    return True


async def _run_indexing(req: IndexRequest) -> None:
    job = _jobs[req.job_id]
    try:
        root  = Path(req.path)
        files = [
            str(p) for p in root.rglob("*")
            if p.is_file() and detect_language(str(p)) and not _is_ignored(p)
        ]
        job["total"] = len(files)

        batch_texts:    list[str]       = []
        batch_payloads: list[dict]      = []
        BATCH = int(os.getenv("EMBED_BATCH_SIZE", "32"))

        for i, fp in enumerate(files):
            if not _should_index(fp, req.force):
                job["indexed"] += 1
                continue

            job["current_file"] = fp
            chunks = chunk_file(fp)
            for c in chunks:
                batch_texts.append(c.truncated_chunk())
                batch_payloads.append({
                    "file_path":     fp,
                    "start_line":    c.start_line,
                    "end_line":      c.end_line,
                    "function_name": c.name,
                    "language":      c.language,
                    "snippet":       c.body[:500],
                    "workspace":     req.workspace,
                })

            if len(batch_texts) >= BATCH:
                await _flush_batch(batch_texts, batch_payloads)
                batch_texts.clear()
                batch_payloads.clear()

            job["indexed"] = i + 1

        if batch_texts:
            await _flush_batch(batch_texts, batch_payloads)

        job["status"]   = "complete"
        job["duration"] = round(time.time() - job["started_at"], 1)
        logger.info(
            "Indexing complete: %d files, workspace=%s",
            len(files), req.workspace,
        )

    except Exception as e:
        logger.exception("Indexing failed: %s", e)
        job["status"]  = "error"
        job["message"] = str(e)


async def _flush_batch(texts: list[str], payloads: list[dict]) -> None:
    loop       = asyncio.get_event_loop()
    embeddings = await loop.run_in_executor(
        None, lambda: _embedder.encode(texts).tolist()
    )
    _qdrant.upsert(embeddings, payloads)


def _is_ignored(path: Path) -> bool:
    IGNORE_DIRS = {
        ".git", "node_modules", "__pycache__",
        ".venv", "vendor", "dist", "build",
    }
    IGNORE_EXTS  = {".min.js", ".min.css", ".map", ".lock", ".sum"}
    if any(p in IGNORE_DIRS for p in path.parts):
        return True
    return any(str(path).endswith(e) for e in IGNORE_EXTS)


def _rerank(query: str, results: list[dict]) -> list[dict]:
    """Cross-encoder re-ranking of top results."""
    try:
        from sentence_transformers import CrossEncoder
        model_name = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
        reranker   = CrossEncoder(model_name, max_length=512)
        pairs      = [(query, r["snippet"]) for r in results]
        scores     = reranker.predict(pairs)
        reranked   = sorted(
            zip(scores, results), key=lambda x: x[0], reverse=True
        )
        return [r for _, r in reranked]
    except Exception as e:
        logger.warning("Re-ranking failed, returning original order: %s", e)
        return results
