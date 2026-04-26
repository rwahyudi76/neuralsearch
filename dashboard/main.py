"""
NeuralSearch Web Dashboard — FastAPI + HTMX
Serves the web UI for search, index management, and settings.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR    = Path(__file__).parent
TEMPLATES   = Jinja2Templates(directory=str(BASE_DIR / "templates"))
API_URL     = os.getenv("API_URL", "http://localhost:8090")
CONFIG_PATH = BASE_DIR / ".neuralsearch.json"

# ── Config helpers ────────────────────────────────────────────────────────

_DEFAULT_CONFIG: dict[str, Any] = {
    "api_url": "http://localhost:8090",
    "api_key": "",
    "embed_model": "microsoft/codebert-base",
    "chunk_size": 512,
    "rerank_enabled": False,
    "languages": ["python", "go", "typescript", "javascript", "rust", "java"],
    "cache_ttl": 3600,
}


def load_config() -> dict[str, Any]:
    if CONFIG_PATH.exists():
        try:
            return {**_DEFAULT_CONFIG, **json.loads(CONFIG_PATH.read_text())}
        except (json.JSONDecodeError, OSError):
            logging.warning(
                "Failed to load config from %s, using defaults",
                CONFIG_PATH,
            )
    return dict(_DEFAULT_CONFIG)


def save_config(data: dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(data, indent=2))


app = FastAPI(title="NeuralSearch Dashboard", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


# ── Routes ────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    ctx = {"request": request, "title": "Search"}
    return TEMPLATES.TemplateResponse("search.html", ctx)


@app.get("/indexes", response_class=HTMLResponse)
async def indexes(request: Request):
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{API_URL}/api/v1/workspaces", timeout=5)
            workspaces = resp.json().get("workspaces", [])
        except Exception:
            workspaces = []
    return TEMPLATES.TemplateResponse(
        "index_manager.html",
        {
            "request": request,
            "title": "Index Manager",
            "workspaces": workspaces,
        },
    )


@app.get("/settings", response_class=HTMLResponse)
async def settings_get(request: Request):
    config = load_config()
    flash  = request.query_params.get("saved")
    return TEMPLATES.TemplateResponse(
        "settings.html",
        {"request": request, "title": "Settings", "config": config, "flash": flash},
    )


@app.post("/settings", response_class=HTMLResponse)
async def settings_post(request: Request):
    """Persist settings to .neuralsearch.json and return
    the settings page with a flash."""
    form = await request.form()

    config = load_config()
    config["api_url"]        = str(form.get("api_url", config["api_url"])).strip()
    config["api_key"]        = str(form.get("api_key", config["api_key"])).strip()
    config["embed_model"]    = str(form.get("embed_model", config["embed_model"]))
    config["rerank_enabled"] = "rerank_enabled" in form
    config["languages"]      = list(form.getlist("languages")) or config["languages"]

    try:
        config["chunk_size"] = int(form.get("chunk_size", config["chunk_size"]))
        config["chunk_size"] = max(128, min(1024, config["chunk_size"]))
    except (TypeError, ValueError):
        pass

    try:
        config["cache_ttl"] = int(form.get("cache_ttl", config["cache_ttl"]))
        config["cache_ttl"] = max(0, min(86400, config["cache_ttl"]))
    except (TypeError, ValueError):
        pass

    try:
        save_config(config)
        flash = "saved"
    except Exception as exc:
        flash = f"error:{exc}"

    # Propagate updated API URL for subsequent dashboard requests
    global API_URL
    API_URL = config["api_url"]

    return TEMPLATES.TemplateResponse(
        "settings.html",
        {"request": request, "title": "Settings", "config": config, "flash": flash},
    )


# ── HTMX partial endpoints ────────────────────────────────────────────────

@app.get("/htmx/health", response_class=HTMLResponse)
async def htmx_health(request: Request):
    """Ping the Go API and return a small status fragment."""
    config = load_config()
    api_url = config.get("api_url", API_URL)
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{api_url}/api/v1/health", timeout=4)
            if resp.status_code == 200:
                return HTMLResponse(
                    "<span style='color:#22C55E'>&#10003; Connected</span>"
                )
            return HTMLResponse(
                f"<span style='color:#EF4444'>&#10007; HTTP {resp.status_code}</span>"
            )
        except httpx.ConnectError:
            return HTMLResponse(
                "<span style='color:#EF4444'>&#10007; Service unreachable</span>"
            )
        except Exception as exc:
            return HTMLResponse(
                f"<span style='color:#EF4444'>&#10007; {exc}</span>"
            )


@app.post("/htmx/search", response_class=HTMLResponse)
async def htmx_search(request: Request):
    """Proxy search to Go API, return rendered results partial."""
    form  = await request.form()
    query = str(form.get("query", "")).strip()
    lang  = str(form.get("language", "")).strip()

    if not query:
        return TEMPLATES.TemplateResponse(
            "components/empty_state.html",
            {"request": request, "message": "Enter a query to search"},
        )

    config  = load_config()
    api_url = config.get("api_url", API_URL)
    api_key = config.get("api_key") or os.getenv("NEURALSEARCH_API_KEY", "")

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{api_url}/api/v1/search",
                json={"query": query, "language": lang or None, "limit": 10},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=10,
            )
            if resp.status_code >= 400:
                detail = resp.text[:200]
                return TEMPLATES.TemplateResponse(
                    "components/error_state.html",
                    {
                        "request": request,
                        "error": f"API returned {resp.status_code}",
                        "detail": detail,
                    },
                )
            data = resp.json()
        except httpx.ConnectError:
            return TEMPLATES.TemplateResponse(
                "components/error_state.html",
                {
                    "request": request,
                    "error": "Service unavailable",
                    "detail": (
                        "Cannot reach the NeuralSearch API."
                        " Make sure the Go server is running."
                    ),
                },
            )
        except Exception as exc:
            return TEMPLATES.TemplateResponse(
                "components/error_state.html",
                {"request": request, "error": "Unexpected error", "detail": str(exc)},
            )

    return TEMPLATES.TemplateResponse(
        "components/results.html",
        {
            "request": request,
            "results": data.get("results", []),
            "elapsed_ms": data.get("elapsed_ms", 0),
        },
    )


@app.post("/htmx/index", response_class=HTMLResponse)
async def htmx_index(request: Request):
    """Trigger indexing for a workspace path."""
    form      = await request.form()
    path      = str(form.get("path", "")).strip()
    workspace = str(form.get("workspace", path)).strip() or path

    config  = load_config()
    api_url = config.get("api_url", API_URL)
    api_key = config.get("api_key") or os.getenv("NEURALSEARCH_API_KEY", "")

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{api_url}/api/v1/index",
                json={"path": path, "workspace": workspace},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=5,
            )
            if resp.status_code >= 400:
                detail = resp.text[:200]
                return TEMPLATES.TemplateResponse(
                    "components/error_state.html",
                    {
                        "request": request,
                        "error": f"API returned {resp.status_code}",
                        "detail": detail,
                    },
                )
            data = resp.json()
        except httpx.ConnectError:
            return TEMPLATES.TemplateResponse(
                "components/error_state.html",
                {
                    "request": request,
                    "error": "Service unavailable",
                    "detail": (
                        "Cannot reach the NeuralSearch API."
                        " Make sure the Go server is running."
                    ),
                },
            )
        except Exception as exc:
            return TEMPLATES.TemplateResponse(
                "components/error_state.html",
                {"request": request, "error": "Unexpected error", "detail": str(exc)},
            )

    return TEMPLATES.TemplateResponse(
        "components/index_started.html",
        {"request": request, "job_id": data.get("job_id"), "path": path},
    )


@app.delete("/htmx/index", response_class=HTMLResponse)
async def htmx_index_delete(request: Request):
    """Delete a workspace index."""
    workspace_id = request.query_params.get("workspace_id", "")
    config  = load_config()
    api_url = config.get("api_url", API_URL)
    api_key = config.get("api_key") or os.getenv("NEURALSEARCH_API_KEY", "")

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.delete(
                f"{api_url}/api/v1/workspaces/{workspace_id}",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=5,
            )
            if resp.status_code >= 400:
                return TEMPLATES.TemplateResponse(
                    "components/error_state.html",
                    {
                        "request": request,
                        "error": f"Delete failed: HTTP {resp.status_code}",
                        "detail": resp.text[:200],
                    },
                )
        except httpx.ConnectError:
            return TEMPLATES.TemplateResponse(
                "components/error_state.html",
                {
                    "request": request,
                    "error": "Service unavailable",
                    "detail": "Cannot reach the NeuralSearch API.",
                },
            )
        except Exception as exc:
            return TEMPLATES.TemplateResponse(
                "components/error_state.html",
                {"request": request, "error": "Unexpected error", "detail": str(exc)},
            )
    # Return empty string so HTMX removes the workspace card (outerHTML swap)
    return HTMLResponse("")
