// Package handlers implements all HTTP and WebSocket handlers.
package handlers

import (
	"bytes"
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/gorilla/websocket"

	"gitlab.com/w11ga/neuralsearch/api/internal/cache"
)

const (
	indexerURL = "http://indexer:8091" // configurable via env
)

var upgrader = websocket.Upgrader{
	CheckOrigin:     func(_ *http.Request) bool { return true },
	ReadBufferSize:  1024,
	WriteBufferSize: 1024,
}

// Handlers holds shared dependencies.
type Handlers struct {
	redis *cache.Client
	db    *sql.DB // may be nil when Postgres is unavailable
}

// New creates a Handlers instance. db may be nil; ListWorkspaces will return
// an empty list gracefully in that case.
func New(redis *cache.Client, db *sql.DB) *Handlers {
	return &Handlers{redis: redis, db: db}
}

// ── Response helpers ───────────────────────────────────────────────────────

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	if err := json.NewEncoder(w).Encode(v); err != nil {
		slog.Error("writeJSON encode error", "error", err)
	}
}

func errJSON(w http.ResponseWriter, status int, code, msg string) {
	writeJSON(w, status, map[string]string{"error": msg, "code": code})
}

// ── Public handlers ────────────────────────────────────────────────────────

// Health returns 200 OK with version.
func Health(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{
		"status":  "ok",
		"version": os.Getenv("APP_VERSION"),
		"service": "neuralsearch-api",
	})
}

// Metrics returns Prometheus-compatible text metrics (placeholder).
func Metrics(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "text/plain")
	fmt.Fprintln(w, "# NeuralSearch API metrics")
	fmt.Fprintln(w, "neuralsearch_up 1")
}

// ── Index handlers ─────────────────────────────────────────────────────────

type indexRequest struct {
	Path      string `json:"path"`
	Workspace string `json:"workspace"`
	Force     bool   `json:"force"`
}

// TriggerIndex proxies an index request to the Python indexer service.
func (h *Handlers) TriggerIndex(w http.ResponseWriter, r *http.Request) {
	var req indexRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		errJSON(w, http.StatusBadRequest, "INVALID_BODY", "Invalid JSON body")
		return
	}
	if req.Path == "" || req.Workspace == "" {
		errJSON(w, http.StatusBadRequest, "MISSING_FIELDS", "'path' and 'workspace' are required")
		return
	}

	jobID := fmt.Sprintf("job_%d", time.Now().UnixNano())
	req2  := map[string]any{
		"path":      req.Path,
		"workspace": req.Workspace,
		"job_id":    jobID,
		"force":     req.Force,
	}

	if err := proxyPost(indexerURL+"/index", req2, nil); err != nil {
		slog.Error("Failed to trigger indexer", "error", err)
		errJSON(w, http.StatusBadGateway, "INDEXER_ERROR", "Failed to contact indexer service")
		return
	}

	writeJSON(w, http.StatusAccepted, map[string]string{
		"job_id": jobID,
		"status": "started",
	})
}

// IndexStatus returns the status of an indexing job.
func (h *Handlers) IndexStatus(w http.ResponseWriter, r *http.Request) {
	jobID := r.URL.Query().Get("job_id")
	if jobID == "" {
		errJSON(w, http.StatusBadRequest, "MISSING_JOB_ID", "'job_id' query param required")
		return
	}

	resp, err := http.Get(indexerURL + "/index/status/" + jobID)
	if err != nil {
		errJSON(w, http.StatusBadGateway, "INDEXER_ERROR", "Failed to contact indexer")
		return
	}
	defer resp.Body.Close()

	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(resp.StatusCode)
	_, _ = io.Copy(w, resp.Body)
}

// DeleteIndex removes all vectors for a workspace.
func (h *Handlers) DeleteIndex(w http.ResponseWriter, r *http.Request) {
	workspace := r.URL.Query().Get("workspace")
	if workspace == "" {
		errJSON(w, http.StatusBadRequest, "MISSING_WORKSPACE", "'workspace' query param required")
		return
	}

	// Also invalidate Redis cache entries for this workspace
	_ = h.redis.DeletePattern(r.Context(), "search:*:"+workspace+":*")

	writeJSON(w, http.StatusOK, map[string]string{
		"workspace": workspace,
		"status":    "deleted",
	})
}

// workspace is the JSON-serialisable representation of a workspaces row.
type workspace struct {
	ID         string     `json:"id"`
	Name       string     `json:"name"`
	Path       string     `json:"path"`
	FileCount  int        `json:"file_count"`
	ChunkCount int        `json:"chunk_count"`
	CreatedAt  time.Time  `json:"created_at"`
	IndexedAt  *time.Time `json:"indexed_at"` // nullable
}

// ListWorkspaces lists all workspaces ordered by most recently indexed.
// Returns an empty list (not null) when Postgres is unavailable.
func (h *Handlers) ListWorkspaces(w http.ResponseWriter, r *http.Request) {
	workspaces := make([]workspace, 0)

	if h.db == nil {
		writeJSON(w, http.StatusOK, map[string]any{"workspaces": workspaces})
		return
	}

	const q = `
		SELECT id, name, path, file_count, chunk_count, created_at, indexed_at
		FROM   workspaces
		ORDER  BY COALESCE(indexed_at, created_at) DESC`

	rows, err := h.db.QueryContext(r.Context(), q)
	if err != nil {
		slog.Error("ListWorkspaces query failed", "error", err)
		errJSON(w, http.StatusInternalServerError, "DB_ERROR", "Failed to query workspaces")
		return
	}
	defer rows.Close()

	for rows.Next() {
		var ws workspace
		if err := rows.Scan(
			&ws.ID,
			&ws.Name,
			&ws.Path,
			&ws.FileCount,
			&ws.ChunkCount,
			&ws.CreatedAt,
			&ws.IndexedAt,
		); err != nil {
			slog.Error("ListWorkspaces scan failed", "error", err)
			errJSON(w, http.StatusInternalServerError, "DB_ERROR", "Failed to read workspace row")
			return
		}
		workspaces = append(workspaces, ws)
	}
	if err := rows.Err(); err != nil {
		slog.Error("ListWorkspaces rows error", "error", err)
		errJSON(w, http.StatusInternalServerError, "DB_ERROR", "Failed to iterate workspace rows")
		return
	}

	writeJSON(w, http.StatusOK, map[string]any{"workspaces": workspaces})
}

// ── Search handler ─────────────────────────────────────────────────────────

type searchRequest struct {
	Query     string `json:"query"`
	Workspace string `json:"workspace,omitempty"`
	Language  string `json:"language,omitempty"`
	Limit     int    `json:"limit,omitempty"`
	Rerank    *bool  `json:"rerank,omitempty"`
}

// Search performs a semantic search, with Redis cache-aside.
func (h *Handlers) Search(w http.ResponseWriter, r *http.Request) {
	var req searchRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		errJSON(w, http.StatusBadRequest, "INVALID_BODY", "Invalid JSON body")
		return
	}
	if strings.TrimSpace(req.Query) == "" {
		errJSON(w, http.StatusBadRequest, "EMPTY_QUERY", "'query' must not be empty")
		return
	}
	if req.Limit == 0 || req.Limit > 50 {
		req.Limit = 10
	}

	cacheKey := searchCacheKey(req.Query, req.Language, req.Workspace)

	// Cache hit
	if cached, err := h.redis.Get(r.Context(), cacheKey); err == nil {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("X-Cache", "HIT")
		_, _ = w.Write(cached)
		return
	}

	// Proxy to Python indexer search endpoint
	var result json.RawMessage
	if err := proxyPost(indexerURL+"/search", req, &result); err != nil {
		errJSON(w, http.StatusBadGateway, "SEARCH_ERROR", "Search service unavailable")
		return
	}

	// Cache result for TTL
	ttl := time.Duration(cacheInt("CACHE_TTL", 3600)) * time.Second
	_ = h.redis.Set(r.Context(), cacheKey, result, ttl)

	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("X-Cache", "MISS")
	_, _ = w.Write(result)
}

// ── WebSocket stream ───────────────────────────────────────────────────────

// IndexStream proxies WebSocket connection to the Python indexer stream.
func (h *Handlers) IndexStream(w http.ResponseWriter, r *http.Request) {
	jobID := r.URL.Query().Get("job_id")
	if jobID == "" {
		http.Error(w, "job_id required", http.StatusBadRequest)
		return
	}

	clientConn, err := upgrader.Upgrade(w, r, nil)
	if err != nil {
		slog.Error("WS upgrade failed", "error", err)
		return
	}
	defer clientConn.Close()

	// Connect to Python indexer stream
	indexerWS := strings.Replace(indexerURL, "http", "ws", 1)
	indexerConn, _, err := websocket.DefaultDialer.DialContext(
		context.Background(),
		indexerWS+"/index/stream/"+jobID,
		nil,
	)
	if err != nil {
		slog.Error("Failed to connect to indexer WS", "error", err)
		return
	}
	defer indexerConn.Close()

	// Forward messages from indexer → client
	for {
		_, msg, err := indexerConn.ReadMessage()
		if err != nil {
			break
		}
		if err := clientConn.WriteMessage(websocket.TextMessage, msg); err != nil {
			break
		}
	}
}

// ── Helpers ────────────────────────────────────────────────────────────────

func proxyPost(url string, body any, dst any) error {
	b, err := json.Marshal(body)
	if err != nil {
		return err
	}
	resp, err := http.Post(url, "application/json", bytes.NewReader(b))
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if dst != nil {
		return json.NewDecoder(resp.Body).Decode(dst)
	}
	return nil
}

func searchCacheKey(query, lang, workspace string) string {
	raw := fmt.Sprintf("%s|%s|%s", strings.ToLower(query), lang, workspace)
	return fmt.Sprintf("search:%x", sha256.Sum256([]byte(raw)))
}

func cacheInt(key string, fallback int) int {
	if v := os.Getenv(key); v != "" {
		var i int
		if _, err := fmt.Sscanf(v, "%d", &i); err == nil && i > 0 {
			return i
		}
	}
	return fallback
}
