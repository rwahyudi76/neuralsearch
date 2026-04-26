// NeuralSearch — Go API Gateway
// High-performance query layer: auth, rate limiting, Redis cache, search proxy.
package main

import (
	"context"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/go-chi/chi/v5"
	"github.com/go-chi/chi/v5/middleware"
	"github.com/go-chi/cors"
	"github.com/joho/godotenv"

	"gitlab.com/w11ga/neuralsearch/api/internal/cache"
	"gitlab.com/w11ga/neuralsearch/api/internal/db"
	"gitlab.com/w11ga/neuralsearch/api/internal/handlers"
	mw "gitlab.com/w11ga/neuralsearch/api/internal/middleware"
	"gitlab.com/w11ga/neuralsearch/api/internal/reqtrace"
)

func main() {
	// Load .env (best-effort, not required in Docker where env is injected)
	_ = godotenv.Load()

	port    := envOr("API_PORT", "8090")
	logLevel := envOr("LOG_LEVEL", "info")

	// Structured logger
	var level slog.Level
	_ = level.UnmarshalText([]byte(logLevel))
	logger := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{Level: level}))
	slog.SetDefault(logger)

	// Initialize Redis cache
	redisClient, err := cache.NewRedisClient()
	if err != nil {
		slog.Error("Failed to connect to Redis", "error", err)
		os.Exit(1)
	}
	defer redisClient.Close()
	slog.Info("Redis connected")

	// Initialize PostgreSQL (non-fatal — workspaces endpoint degrades gracefully)
	pgDB, pgErr := db.Open()
	if pgErr != nil {
		slog.Warn("PostgreSQL unavailable; workspaces endpoint will return empty list", "error", pgErr)
	} else {
		defer pgDB.Close()
		slog.Info("PostgreSQL connected")
	}

	// Request tracing (APM)
	traceStore := reqtrace.NewJSONFileStore(".logs/traces.jsonl")

	// Router
	r := chi.NewRouter()
	r.Use(middleware.RequestID)
	r.Use(middleware.RealIP)
	r.Use(mw.StructuredLogger(logger))
	r.Use(middleware.Recoverer)
	r.Use(reqtrace.Middleware(traceStore))
	r.Use(cors.Handler(cors.Options{
		AllowedOrigins:   []string{"*"},
		AllowedMethods:   []string{"GET", "POST", "PUT", "DELETE", "OPTIONS"},
		AllowedHeaders:   []string{"Accept", "Authorization", "Content-Type", "X-Request-ID"},
		ExposedHeaders:   []string{"X-Request-ID"},
		AllowCredentials: false,
		MaxAge:           300,
	}))

	// Public routes (no auth)
	r.Get("/api/v1/health",   handlers.Health)
	r.Get("/api/v1/metrics",  handlers.Metrics)

	// Protected routes
	r.Group(func(r chi.Router) {
		r.Use(mw.APIKeyAuth)
		r.Use(mw.RateLimiter(redisClient))

		h := handlers.New(redisClient, pgDB)
		r.Post("/api/v1/index",            h.TriggerIndex)
		r.Get("/api/v1/index/status",      h.IndexStatus)
		r.Delete("/api/v1/index",          h.DeleteIndex)
		r.Post("/api/v1/search",           h.Search)
		r.Get("/api/v1/workspaces",        h.ListWorkspaces)
		r.HandleFunc("/api/v1/index/stream", h.IndexStream) // WebSocket
	})

	srv := &http.Server{
		Addr:         fmt.Sprintf(":%s", port),
		Handler:      r,
		ReadTimeout:  15 * time.Second,
		WriteTimeout: 60 * time.Second,
		IdleTimeout:  120 * time.Second,
	}

	// Graceful shutdown
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)

	go func() {
		slog.Info("NeuralSearch API starting", "port", port)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			slog.Error("Server error", "error", err)
			os.Exit(1)
		}
	}()

	<-quit
	slog.Info("Shutting down gracefully...")
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := srv.Shutdown(ctx); err != nil {
		slog.Error("Forced shutdown", "error", err)
	}
	slog.Info("Server stopped")
}

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
