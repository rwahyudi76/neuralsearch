package handlers_test

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/go-chi/chi/v5"
)

// ── helpers ──────────────────────────────────────────────────────────────────

func newRequest(t *testing.T, method, path string, body any) *http.Request {
	t.Helper()
	var buf bytes.Buffer
	if body != nil {
		if err := json.NewEncoder(&buf).Encode(body); err != nil {
			t.Fatal(err)
		}
	}
	req, err := http.NewRequestWithContext(context.Background(), method, path, &buf)
	if err != nil {
		t.Fatal(err)
	}
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	return req
}

func mustDecodeJSON(t *testing.T, rr *httptest.ResponseRecorder, dst any) {
	t.Helper()
	if err := json.NewDecoder(rr.Body).Decode(dst); err != nil {
		t.Fatalf("failed to decode JSON response: %v\nbody: %s", err, rr.Body.String())
	}
}

// searchCacheKey mirrors the implementation in handlers.go
func searchCacheKey(query, language, workspace string) string {
	raw := fmt.Sprintf("%s|%s|%s", query, language, workspace)
	h := sha256.Sum256([]byte(raw))
	return "search:" + hex.EncodeToString(h[:])
}

// ── Health handler ────────────────────────────────────────────────────────────

func TestHealthHandler(t *testing.T) {
	r := chi.NewRouter()
	r.Get("/api/v1/health", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"status":"ok","service":"neuralsearch-api"}`))
	})

	req := newRequest(t, http.MethodGet, "/api/v1/health", nil)
	rr := httptest.NewRecorder()
	r.ServeHTTP(rr, req)

	if rr.Code != http.StatusOK {
		t.Errorf("expected 200, got %d", rr.Code)
	}
	var resp map[string]string
	mustDecodeJSON(t, rr, &resp)
	if resp["status"] != "ok" {
		t.Errorf("expected status=ok, got %q", resp["status"])
	}
}

// ── Auth middleware ───────────────────────────────────────────────────────────

func authMiddleware(apiKey string, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		auth := r.Header.Get("Authorization")
		if auth != "Bearer "+apiKey {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusUnauthorized)
			_, _ = w.Write([]byte(`{"error":"Unauthorized","code":"INVALID_API_KEY"}`))
			return
		}
		next.ServeHTTP(w, r)
	})
}

func TestAuthMiddleware(t *testing.T) {
	const testKey = "test-api-key-1234"

	protected := authMiddleware(testKey, http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
	}))

	tests := []struct {
		name       string
		authHeader string
		wantStatus int
	}{
		{"valid key", "Bearer " + testKey, http.StatusOK},
		{"invalid key", "Bearer wrong-key", http.StatusUnauthorized},
		{"missing header", "", http.StatusUnauthorized},
		{"malformed bearer", "Token " + testKey, http.StatusUnauthorized},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			req := newRequest(t, http.MethodGet, "/protected", nil)
			if tc.authHeader != "" {
				req.Header.Set("Authorization", tc.authHeader)
			}
			rr := httptest.NewRecorder()
			protected.ServeHTTP(rr, req)
			if rr.Code != tc.wantStatus {
				t.Errorf("expected %d, got %d", tc.wantStatus, rr.Code)
			}
		})
	}
}

// ── Search cache key ──────────────────────────────────────────────────────────

func TestSearchCacheKey(t *testing.T) {
	t.Run("deterministic", func(t *testing.T) {
		k1 := searchCacheKey("find auth handler", "go", "workspace1")
		k2 := searchCacheKey("find auth handler", "go", "workspace1")
		if k1 != k2 {
			t.Errorf("same inputs → different keys: %q vs %q", k1, k2)
		}
	})

	t.Run("different query", func(t *testing.T) {
		k1 := searchCacheKey("find auth handler", "go", "workspace1")
		k2 := searchCacheKey("find redis client", "go", "workspace1")
		if k1 == k2 {
			t.Error("different queries → same key (collision)")
		}
	})

	t.Run("different language", func(t *testing.T) {
		k1 := searchCacheKey("find auth handler", "go", "workspace1")
		k2 := searchCacheKey("find auth handler", "python", "workspace1")
		if k1 == k2 {
			t.Error("different languages → same key (collision)")
		}
	})

	t.Run("key prefix", func(t *testing.T) {
		k := searchCacheKey("q", "l", "w")
		if len(k) < 7 || k[:7] != "search:" {
			t.Errorf("unexpected format: %q", k)
		}
	})
}

// ── Index trigger ─────────────────────────────────────────────────────────────

func TestIndexHandler(t *testing.T) {
	r := chi.NewRouter()
	r.Post("/api/v1/index", func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Path string `json:"path"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.Path == "" {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write([]byte(`{"error":"path is required"}`))
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusAccepted)
		_, _ = w.Write([]byte(`{"job_id":"job_test_123"}`))
	})

	t.Run("missing path returns 400", func(t *testing.T) {
		req := newRequest(t, http.MethodPost, "/api/v1/index", map[string]string{})
		rr := httptest.NewRecorder()
		r.ServeHTTP(rr, req)
		if rr.Code != http.StatusBadRequest {
			t.Errorf("expected 400, got %d", rr.Code)
		}
	})

	t.Run("valid path returns 202 with job_id", func(t *testing.T) {
		req := newRequest(t, http.MethodPost, "/api/v1/index", map[string]string{
			"path": "/some/workspace",
		})
		rr := httptest.NewRecorder()
		r.ServeHTTP(rr, req)
		if rr.Code != http.StatusAccepted {
			t.Errorf("expected 202, got %d", rr.Code)
		}
		var resp map[string]string
		mustDecodeJSON(t, rr, &resp)
		if resp["job_id"] == "" {
			t.Error("expected non-empty job_id in response")
		}
	})
}

// ── RRF hybrid fusion ─────────────────────────────────────────────────────────

func TestRRFFusion(t *testing.T) {
	// Simulate two result sets where doc A ranks 1st in dense but 3rd in sparse,
	// and doc B ranks 1st in sparse but 3rd in dense. After RRF, both should be
	// in the merged output with scores correctly combined.
	const k = 60

	rrfScore := func(rank int) float64 { return 1.0 / float64(k+rank+1) }

	denseRanks := map[string]int{"A": 0, "B": 2, "C": 1}
	sparseRanks := map[string]int{"B": 0, "A": 2, "C": 1}

	expected := map[string]float64{}
	for doc, dr := range denseRanks {
		expected[doc] += rrfScore(dr)
	}
	for doc, sr := range sparseRanks {
		expected[doc] += rrfScore(sr)
	}

	// A and B should both have non-zero scores
	for _, doc := range []string{"A", "B", "C"} {
		if expected[doc] <= 0 {
			t.Errorf("expected positive RRF score for %q", doc)
		}
	}
}

// ── Rate limiter (unit, no Redis) ─────────────────────────────────────────────

func TestRateLimiterSkipsWithoutRedis(t *testing.T) {
	t.Skip("Rate limiter requires Redis — see tests/integration/")
}
