# NeuralSearch — API Reference

Base URL: `http://localhost:8090`
All endpoints require `Authorization: Bearer <api_key>` unless noted.

---

## Authentication

Generate an API key from the web dashboard or via the CLI:

```bash
docker compose exec api ./neuralsearch key create --label "my-vscode"
```

Pass the key in every request:

```bash
-H "Authorization: Bearer ns_live_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

---

## Rate Limits

| Tier        | Requests / min | Burst | Scope        |
|-------------|---------------|-------|--------------|
| Default     | 60            | 10    | per API key  |
| Search      | 30            | 5     | per API key  |
| Index write | 10            | 2     | per API key  |

Rate limit headers are returned on every response:

```
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 57
X-RateLimit-Reset: 1711234567
```

When the limit is exceeded the API returns `429 Too Many Requests`.

---

## Error Format

All errors share a consistent envelope:

```json
{
  "error": "human-readable description",
  "code": "ERROR_CODE"
}
```

Common error codes:

| Code                  | HTTP | Meaning                              |
|-----------------------|------|--------------------------------------|
| `UNAUTHORIZED`        | 401  | Missing or invalid Bearer token      |
| `FORBIDDEN`           | 403  | Token lacks permission for resource  |
| `NOT_FOUND`           | 404  | Resource does not exist              |
| `VALIDATION_ERROR`    | 422  | Request body failed validation       |
| `RATE_LIMITED`        | 429  | Too many requests                    |
| `INDEX_NOT_READY`     | 409  | Workspace has no completed index yet |
| `JOB_NOT_FOUND`       | 404  | Job ID does not exist                |
| `INTERNAL_ERROR`      | 500  | Unexpected server error              |

---

## Endpoints

### GET /api/v1/health

Health check. No authentication required.

**Response 200**
```json
{
  "status": "ok",
  "version": "0.1.0",
  "services": {
    "qdrant": "ok",
    "postgres": "ok",
    "redis": "ok",
    "indexer": "ok"
  }
}
```

**Example**
```bash
curl http://localhost:8090/api/v1/health
```

---

### POST /api/v1/index

Start an indexing job for a local directory.

**Request body**

| Field           | Type    | Required | Description                                      |
|-----------------|---------|----------|--------------------------------------------------|
| `path`          | string  | yes      | Absolute path to the directory to index          |
| `workspace`     | string  | yes      | Human-readable workspace name                    |
| `force_rebuild` | boolean | no       | If true, re-index all files ignoring hash cache  |

```json
{
  "path": "/home/user/projects/my-service",
  "workspace": "my-service",
  "force_rebuild": false
}
```

**Response 202**
```json
{
  "job_id": "job_9f3a2b1c",
  "workspace_id": "ws_4e7d8a01",
  "status": "queued",
  "message": "Index job queued. Stream progress at /api/v1/index/stream?job_id=job_9f3a2b1c"
}
```

**Example**
```bash
curl -X POST http://localhost:8090/api/v1/index \
  -H "Authorization: Bearer ns_live_xxxx" \
  -H "Content-Type: application/json" \
  -d '{"path":"/home/user/projects/my-service","workspace":"my-service","force_rebuild":false}'
```

---

### GET /api/v1/index/status

Poll the status of an indexing job.

**Query parameters**

| Param    | Required | Description  |
|----------|----------|--------------|
| `job_id` | yes      | Job ID from POST /api/v1/index response |

**Response 200**
```json
{
  "job_id": "job_9f3a2b1c",
  "workspace_id": "ws_4e7d8a01",
  "status": "running",
  "progress": {
    "files_total": 312,
    "files_done": 180,
    "chunks_indexed": 5412,
    "elapsed_ms": 8340
  }
}
```

`status` values: `queued` | `running` | `done` | `failed`

**Example**
```bash
curl "http://localhost:8090/api/v1/index/status?job_id=job_9f3a2b1c" \
  -H "Authorization: Bearer ns_live_xxxx"
```

---

### DELETE /api/v1/index

Delete the index for a workspace. Removes all Qdrant vectors and PostgreSQL
chunk records for the workspace. The workspace record itself is preserved.

**Query parameters**

| Param          | Required | Description       |
|----------------|----------|-------------------|
| `workspace_id` | yes      | Workspace UUID    |

**Response 200**
```json
{
  "workspace_id": "ws_4e7d8a01",
  "deleted_chunks": 8921,
  "message": "Index deleted successfully."
}
```

**Example**
```bash
curl -X DELETE "http://localhost:8090/api/v1/index?workspace_id=ws_4e7d8a01" \
  -H "Authorization: Bearer ns_live_xxxx"
```

---

### POST /api/v1/search

Search the index using natural language or code snippets.

**Request body**

| Field       | Type    | Required | Default   | Description                                             |
|-------------|---------|----------|-----------|---------------------------------------------------------|
| `query`     | string  | yes      | —         | Natural language or code query string                   |
| `language`  | string  | no       | all       | Filter by language (e.g. `python`, `go`, `typescript`)  |
| `workspace` | string  | no       | all       | Workspace name or ID to scope the search                |
| `limit`     | integer | no       | 10        | Number of results to return (max 50)                    |
| `mode`      | string  | no       | `fast`    | `fast` \| `precise` \| `hybrid`                         |

**Modes**
- `fast` — ANN only, ~5 ms p50
- `precise` — ANN + cross-encoder re-rank, ~80 ms p50
- `hybrid` — ANN + BM25 keyword boost + re-rank, ~120 ms p50

```json
{
  "query": "function that validates JWT tokens",
  "language": "go",
  "workspace": "my-service",
  "limit": 5,
  "mode": "precise"
}
```

**Response 200**
```json
{
  "query": "function that validates JWT tokens",
  "results": [
    {
      "score": 0.9312,
      "file_path": "internal/auth/jwt.go",
      "language": "go",
      "symbol": "ValidateToken",
      "start_line": 42,
      "end_line": 68,
      "content": "func ValidateToken(tokenStr string, secret []byte) (*Claims, error) { ... }",
      "workspace_id": "ws_4e7d8a01"
    }
  ],
  "total": 1,
  "elapsed_ms": 73,
  "cached": false
}
```

**Example**
```bash
curl -X POST http://localhost:8090/api/v1/search \
  -H "Authorization: Bearer ns_live_xxxx" \
  -H "Content-Type: application/json" \
  -d '{"query":"function that validates JWT tokens","language":"go","limit":5,"mode":"precise"}'
```

---

### GET /api/v1/workspaces

List all workspaces registered in this NeuralSearch instance.

**Response 200**
```json
{
  "workspaces": [
    {
      "id": "ws_4e7d8a01",
      "name": "my-service",
      "root_path": "/home/user/projects/my-service",
      "chunks": 8921,
      "last_indexed_at": "2026-03-24T10:15:00Z",
      "created_at": "2026-03-20T08:00:00Z"
    }
  ],
  "total": 1
}
```

**Example**
```bash
curl http://localhost:8090/api/v1/workspaces \
  -H "Authorization: Bearer ns_live_xxxx"
```

---

### WS /api/v1/index/stream

WebSocket endpoint for real-time index progress. Connect immediately after
submitting a POST /api/v1/index job.

**Query parameters**

| Param    | Required | Description |
|----------|----------|-------------|
| `job_id` | yes      | Job ID      |

**Connection example (websocat)**
```bash
websocat "ws://localhost:8090/api/v1/index/stream?job_id=job_9f3a2b1c" \
  --header "Authorization: Bearer ns_live_xxxx"
```

**Event format** — each message is a JSON object:

```json
{ "event": "progress", "job_id": "job_9f3a2b1c", "files_done": 45, "files_total": 312, "chunks": 1350 }
{ "event": "progress", "job_id": "job_9f3a2b1c", "files_done": 90, "files_total": 312, "chunks": 2700 }
{ "event": "done",     "job_id": "job_9f3a2b1c", "files_total": 312, "chunks": 8921, "elapsed_ms": 14220 }
{ "event": "error",    "job_id": "job_9f3a2b1c", "message": "permission denied: /etc/shadow" }
```

The server closes the connection after sending a `done` or `error` event.
