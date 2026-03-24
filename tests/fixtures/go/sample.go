// Package sample provides test fixture functions for NeuralSearch.
package sample

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"time"
)

// ValidateAPIKey checks a bearer token against the stored SHA-256 hash.
// Returns nil if valid, error otherwise.
func ValidateAPIKey(token, storedHash string) error {
	h := sha256.Sum256([]byte(token))
	computed := hex.EncodeToString(h[:])
	if computed != storedHash {
		return errors.New("invalid API key")
	}
	return nil
}

// SearchResult represents a single code search hit returned by the API.
type SearchResult struct {
	ID           string  `json:"id"`
	FilePath     string  `json:"file_path"`
	Language     string  `json:"language"`
	FunctionName string  `json:"function_name"`
	Snippet      string  `json:"snippet"`
	StartLine    int     `json:"start_line"`
	EndLine      int     `json:"end_line"`
	Score        float64 `json:"score"`
}

// WriteJSON writes v as a JSON response with the given HTTP status code.
func WriteJSON(w http.ResponseWriter, status int, v any) error {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	return json.NewEncoder(w).Encode(v)
}

// WriteError writes a standard error response envelope.
func WriteError(w http.ResponseWriter, status int, code, message string) {
	_ = WriteJSON(w, status, map[string]string{
		"error": message,
		"code":  code,
	})
}

// CacheKey generates a deterministic Redis cache key from search parameters.
// Format: search:<sha256(query|lang|workspace)>
func CacheKey(query, language, workspace string) string {
	raw := fmt.Sprintf("%s|%s|%s", query, language, workspace)
	h := sha256.Sum256([]byte(raw))
	return "search:" + hex.EncodeToString(h[:])
}

// SlidingWindowRateLimiter implements a Redis-backed sliding window counter.
type SlidingWindowRateLimiter struct {
	redis      RedisClient
	maxReqs    int
	windowSecs int
}

// RedisClient is the minimal interface used by the rate limiter.
type RedisClient interface {
	Incr(key string) (int64, error)
	ExpireNX(key string, ttl time.Duration) (bool, error)
}

// Allow returns true if the key is within the rate limit window.
func (rl *SlidingWindowRateLimiter) Allow(key string) (bool, error) {
	count, err := rl.redis.Incr(key)
	if err != nil {
		return false, fmt.Errorf("rate limiter redis error: %w", err)
	}
	if count == 1 {
		_, err = rl.redis.ExpireNX(key, time.Duration(rl.windowSecs)*time.Second)
		if err != nil {
			return false, err
		}
	}
	return int(count) <= rl.maxReqs, nil
}

// ParseQueryParams extracts search parameters from an HTTP request.
func ParseQueryParams(r *http.Request) (query, language, workspace string, limit int, err error) {
	q := r.URL.Query()
	query = q.Get("q")
	if query == "" {
		err = errors.New("query parameter 'q' is required")
		return
	}
	language = q.Get("lang")
	workspace = q.Get("workspace")
	limit = 10
	if ls := q.Get("limit"); ls != "" {
		if _, scanErr := fmt.Sscanf(ls, "%d", &limit); scanErr != nil {
			err = fmt.Errorf("invalid limit: %s", ls)
			return
		}
		if limit < 1 || limit > 50 {
			err = errors.New("limit must be between 1 and 50")
		}
	}
	return
}
