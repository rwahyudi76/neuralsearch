// Package middleware provides HTTP middleware for the NeuralSearch API.
package middleware

import (
	"crypto/sha256"
	"crypto/subtle"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"strings"
)

// APIKeyAuth validates the Authorization: Bearer <key> header.
// Key is compared against NEURALSEARCH_API_KEY env var (hashed comparison).
func APIKeyAuth(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		header := r.Header.Get("Authorization")
		if header == "" {
			apiError(w, http.StatusUnauthorized, "MISSING_AUTH", "Authorization header required")
			return
		}

		if !strings.HasPrefix(header, "Bearer ") {
			apiError(w, http.StatusUnauthorized, "INVALID_AUTH", "Authorization must use Bearer scheme")
			return
		}

		provided := strings.TrimPrefix(header, "Bearer ")
		expected := os.Getenv("NEURALSEARCH_API_KEY")

		if expected == "" {
			// No key configured — in dev mode, allow all (warn in logs)
			if os.Getenv("API_ENV") != "production" {
				next.ServeHTTP(w, r)
				return
			}
			apiError(w, http.StatusInternalServerError, "AUTH_NOT_CONFIGURED", "API key not configured")
			return
		}

		// Constant-time comparison (prevents timing attacks)
		providedHash := sha256.Sum256([]byte(provided))
		expectedHash := sha256.Sum256([]byte(expected))
		if subtle.ConstantTimeCompare(providedHash[:], expectedHash[:]) != 1 {
			apiError(w, http.StatusUnauthorized, "INVALID_API_KEY", "Invalid API key")
			return
		}

		next.ServeHTTP(w, r)
	})
}

func apiError(w http.ResponseWriter, status int, code, msg string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]string{"error": msg, "code": code})
}

// ──────────────────────────────────────────────────────────────────────────
// Structured Logger middleware
// ──────────────────────────────────────────────────────────────────────────

import (
	"log/slog"
	"time"

	"github.com/go-chi/chi/v5/middleware"
)

// StructuredLogger returns a chi middleware that logs each request as JSON.
func StructuredLogger(logger *slog.Logger) func(http.Handler) http.Handler {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			ww    := middleware.NewWrapResponseWriter(w, r.ProtoMajor)
			start := time.Now()

			defer func() {
				logger.Info("request",
					"method",     r.Method,
					"path",       r.URL.Path,
					"status",     ww.Status(),
					"bytes",      ww.BytesWritten(),
					"duration_ms", time.Since(start).Milliseconds(),
					"request_id", middleware.GetReqID(r.Context()),
					"remote_ip",  r.RemoteAddr,
				)
			}()

			next.ServeHTTP(ww, r)
		})
	}
}
