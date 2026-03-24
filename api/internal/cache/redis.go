// Package cache provides a Redis client wrapper for NeuralSearch.
package cache

import (
	"context"
	"fmt"
	"net/http"
	"os"
	"time"

	"github.com/redis/go-redis/v9"
)

// Client wraps a go-redis client with helper methods.
type Client struct {
	rdb *redis.Client
}

// NewRedisClient creates and pings a new Redis client.
func NewRedisClient() (*Client, error) {
	host := os.Getenv("REDIS_HOST")
	if host == "" {
		host = "localhost"
	}
	port := os.Getenv("REDIS_PORT")
	if port == "" {
		port = "6379"
	}
	pass := os.Getenv("REDIS_PASSWORD")

	rdb := redis.NewClient(&redis.Options{
		Addr:         fmt.Sprintf("%s:%s", host, port),
		Password:     pass,
		DB:           0,
		PoolSize:     20,
		MinIdleConns: 5,
	})

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	if err := rdb.Ping(ctx).Err(); err != nil {
		return nil, fmt.Errorf("redis ping failed: %w", err)
	}

	return &Client{rdb: rdb}, nil
}

// Close closes the Redis connection pool.
func (c *Client) Close() error {
	return c.rdb.Close()
}

// Get retrieves a cached value. Returns error on miss.
func (c *Client) Get(ctx context.Context, key string) ([]byte, error) {
	return c.rdb.Get(ctx, key).Bytes()
}

// Set stores a value with TTL.
func (c *Client) Set(ctx context.Context, key string, value any, ttl time.Duration) error {
	return c.rdb.Set(ctx, key, value, ttl).Err()
}

// Delete removes a key.
func (c *Client) Delete(ctx context.Context, key string) error {
	return c.rdb.Del(ctx, key).Err()
}

// DeletePattern removes all keys matching a glob pattern.
func (c *Client) DeletePattern(ctx context.Context, pattern string) error {
	keys, err := c.rdb.Keys(ctx, pattern).Result()
	if err != nil || len(keys) == 0 {
		return err
	}
	return c.rdb.Del(ctx, keys...).Err()
}

// IncrWithTTL increments a counter key and sets a TTL if the key is new.
// Returns the new count, remaining TTL, and any error.
func (c *Client) IncrWithTTL(ctx context.Context, key string, window time.Duration) (int, time.Duration, error) {
	pipe := c.rdb.Pipeline()
	incrCmd := pipe.Incr(ctx, key)
	ttlCmd  := pipe.TTL(ctx, key)

	if _, err := pipe.Exec(ctx); err != nil {
		return 0, 0, err
	}

	count := int(incrCmd.Val())
	ttl   := ttlCmd.Val()

	// Set TTL on first increment
	if count == 1 || ttl < 0 {
		_ = c.rdb.Expire(ctx, key, window).Err()
		ttl = window
	}

	return count, ttl, nil
}

// Unwrap returns the underlying *redis.Client for advanced usage.
func (c *Client) Unwrap() *redis.Client {
	return c.rdb
}

// HealthCheck verifies Redis is reachable.
func (c *Client) HealthCheck(ctx context.Context) error {
	return c.rdb.Ping(ctx).Err()
}
