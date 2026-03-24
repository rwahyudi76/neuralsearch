package middleware

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"

	"gitlab.com/w11ga/neuralsearch/api/internal/cache"
)

// searchRoutes are subject to RATE_LIMIT_SEARCH limit.
var searchRoutes = map[string]bool{
	"/api/v1/search": true,
}

// RateLimiter returns a sliding-window rate limiter middleware.
// Limits per API key: search routes = RATE_LIMIT_SEARCH/min,
// all other routes = RATE_LIMIT_INDEX/min.
func RateLimiter(redis *cache.Client) func(http.Handler) http.Handler {
	searchLimit := envIntOr("RATE_LIMIT_SEARCH", 100)
	indexLimit  := envIntOr("RATE_LIMIT_INDEX", 10)

	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			key   := extractKey(r)
			limit := indexLimit
			if searchRoutes[r.URL.Path] {
				limit = searchLimit
			}

			count, ttl, err := slidingWindow(r.Context(), redis, "rl:"+key+":"+r.URL.Path, limit)
			if err != nil {
				// Redis failure → allow through (fail open)
				next.ServeHTTP(w, r)
				return
			}

			w.Header().Set("X-RateLimit-Limit",     strconv.Itoa(limit))
			w.Header().Set("X-RateLimit-Remaining", strconv.Itoa(max(0, limit-count)))

			if count > limit {
				w.Header().Set("Retry-After", strconv.Itoa(int(ttl.Seconds())))
				w.Header().Set("Content-Type", "application/json")
				w.WriteHeader(http.StatusTooManyRequests)
				_ = json.NewEncoder(w).Encode(map[string]string{
					"error":       "rate limit exceeded",
					"code":        "RATE_LIMITED",
					"retry_after": strconv.Itoa(int(ttl.Seconds())),
				})
				return
			}

			next.ServeHTTP(w, r)
		})
	}
}

func extractKey(r *http.Request) string {
	auth := r.Header.Get("Authorization")
	if strings.HasPrefix(auth, "Bearer ") {
		return fmt.Sprintf("%x", []byte(strings.TrimPrefix(auth, "Bearer ")))[:16]
	}
	return r.RemoteAddr
}

// slidingWindow increments a per-minute counter in Redis.
// Returns (current count, TTL until reset, error).
func slidingWindow(ctx interface{ Deadline() (time.Time, bool) }, redis *cache.Client, key string, _ int) (int, time.Duration, error) {
	// Simplified: use Redis INCR with 60s TTL
	return redis.IncrWithTTL(ctx.(interface {
		Deadline() (time.Time, bool)
		Done() <-chan struct{}
		Err() error
		Value(key any) any
	}), key, time.Minute)
}

func envIntOr(key string, fallback int) int {
	if v := os.Getenv(key); v != "" {
		if i, err := strconv.Atoi(v); err == nil && i > 0 {
			return i
		}
	}
	return fallback
}

func max(a, b int) int {
	if a > b {
		return a
	}
	return b
}
