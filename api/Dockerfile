# ── Builder ───────────────────────────────────────────────────────────────
FROM golang:1.23-alpine AS builder

WORKDIR /build

COPY go.mod go.sum ./
RUN go mod download

COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build \
    -ldflags="-s -w -X main.version=$(git describe --tags --always 2>/dev/null || echo dev)" \
    -o neuralsearch-api \
    ./cmd/server

# ── Dev stage (with air for hot reload) ──────────────────────────────────
FROM golang:1.23-alpine AS dev
WORKDIR /app
RUN go install github.com/air-verse/air@v1.61.7
COPY go.mod go.sum ./
RUN go mod download
COPY . .
CMD ["air", "-c", ".air.toml"]

# ── Production (distroless) ───────────────────────────────────────────────
FROM gcr.io/distroless/static-debian12:nonroot AS production

COPY --from=builder /build/neuralsearch-api /neuralsearch-api

USER nonroot:nonroot
EXPOSE 8090
ENTRYPOINT ["/neuralsearch-api"]
