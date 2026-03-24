"""
NeuralSearch Web Dashboard — FastAPI + HTMX
Serves the web UI for search, index management, and settings.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import httpx

BASE_DIR   = Path(__file__).parent
TEMPLATES  = Jinja2Templates(directory=str(BASE_DIR / "templates"))
API_URL    = os.getenv("API_URL", "http://localhost:8090")

app = FastAPI(title="NeuralSearch Dashboard", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


# ── Routes ────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return TEMPLATES.TemplateResponse("search.html", {"request": request, "title": "Search"})


@app.get("/indexes", response_class=HTMLResponse)
async def indexes(request: Request):
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{API_URL}/api/v1/workspaces", timeout=5)
            workspaces = resp.json().get("workspaces", [])
        except Exception:
            workspaces = []
    return TEMPLATES.TemplateResponse(
        "index_manager.html", {"request": request, "title": "Index Manager", "workspaces": workspaces}
    )


@app.get("/settings", response_class=HTMLResponse)
async def settings(request: Request):
    return TEMPLATES.TemplateResponse("settings.html", {"request": request, "title": "Settings"})


# ── HTMX partial endpoints ────────────────────────────────────────────────

@app.post("/htmx/search", response_class=HTMLResponse)
async def htmx_search(request: Request):
    """Proxy search to Go API, return rendered results partial."""
    form    = await request.form()
    query   = form.get("query", "")
    lang    = form.get("language", "")

    if not query.strip():
        return TEMPLATES.TemplateResponse(
            "components/empty_state.html",
            {"request": request, "message": "Enter a query to search"},
        )

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{API_URL}/api/v1/search",
                json={"query": query, "language": lang or None, "limit": 10},
                headers={"Authorization": f"Bearer {os.getenv('NEURALSEARCH_API_KEY', '')}"},
                timeout=10,
            )
            data = resp.json()
        except Exception as e:
            return TEMPLATES.TemplateResponse(
                "components/error_state.html",
                {"request": request, "error": str(e)},
            )

    return TEMPLATES.TemplateResponse(
        "components/results.html",
        {"request": request, "results": data.get("results", []), "elapsed_ms": data.get("elapsed_ms", 0)},
    )


@app.post("/htmx/index", response_class=HTMLResponse)
async def htmx_index(request: Request):
    """Trigger indexing for a workspace path."""
    form      = await request.form()
    path      = form.get("path", "")
    workspace = form.get("workspace", path)

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{API_URL}/api/v1/index",
                json={"path": path, "workspace": workspace},
                headers={"Authorization": f"Bearer {os.getenv('NEURALSEARCH_API_KEY', '')}"},
                timeout=5,
            )
            data = resp.json()
        except Exception as e:
            return HTMLResponse(f"<p class='error'>Error: {e}</p>")

    return TEMPLATES.TemplateResponse(
        "components/index_started.html",
        {"request": request, "job_id": data.get("job_id"), "path": path},
    )
