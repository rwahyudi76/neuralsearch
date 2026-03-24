// Package search implements Reciprocal Rank Fusion (RRF) over
// dense (Qdrant) and sparse (pgvector BM25 full-text) results.
package search

import (
	"context"
	"fmt"
	"sort"
)

// Result is a normalised search hit returned to the caller.
type Result struct {
	ID           string  `json:"id"`
	WorkspaceID  string  `json:"workspace_id"`
	FilePath     string  `json:"file_path"`
	Language     string  `json:"language"`
	FunctionName string  `json:"function_name"`
	Signature    string  `json:"signature,omitempty"`
	Snippet      string  `json:"snippet"`
	StartLine    int     `json:"start_line"`
	EndLine      int     `json:"end_line"`
	Score        float64 `json:"score"`
	Source       string  `json:"source"` // "dense" | "sparse" | "hybrid"
}

// Provider is implemented by Qdrant and pgvector backends.
type Provider interface {
	Search(ctx context.Context, req Request) ([]Result, error)
}

// Request carries query parameters shared across providers.
type Request struct {
	QueryVector []float32
	QueryText   string
	WorkspaceID string
	Language    string
	Limit       int
}

// rrfK is the smoothing constant for Reciprocal Rank Fusion.
// k=60 is the standard value from the original Cormack et al. paper.
const rrfK = 60

// Fuse merges results from multiple providers using RRF and returns
// the top-limit hits ordered by fused score descending.
//
//   fused_score(d) = Σ_r 1 / (k + rank_r(d))
//
// where rank_r(d) is the 1-based rank of document d in result list r.
func Fuse(limit int, resultSets ...[]Result) []Result {
	// Map from document ID → accumulated RRF score
	scores := make(map[string]float64)
	// Keep one copy of each result for the final slice
	docs := make(map[string]Result)

	for _, results := range resultSets {
		for rank, r := range results {
			scores[r.ID] += 1.0 / float64(rrfK+rank+1)
			if _, seen := docs[r.ID]; !seen {
				docs[r.ID] = r
			}
		}
	}

	// Build output slice
	merged := make([]Result, 0, len(scores))
	for id, score := range scores {
		r := docs[id]
		r.Score = score
		if len(resultSets) > 1 {
			r.Source = "hybrid"
		}
		merged = append(merged, r)
	}

	// Sort descending by fused score
	sort.Slice(merged, func(i, j int) bool {
		return merged[i].Score > merged[j].Score
	})

	if limit > 0 && len(merged) > limit {
		merged = merged[:limit]
	}
	return merged
}

// NormaliseDense scales Qdrant cosine scores (0–1) to [0,1] and
// annotates the source field.
func NormaliseDense(results []Result) []Result {
	out := make([]Result, len(results))
	for i, r := range results {
		r.Source = "dense"
		out[i] = r
	}
	return out
}

// NormaliseSparse scales BM25 scores to [0,1] via min-max and
// annotates the source field.
func NormaliseSparse(results []Result) []Result {
	if len(results) == 0 {
		return results
	}
	min, max := results[len(results)-1].Score, results[0].Score
	rng := max - min
	out := make([]Result, len(results))
	for i, r := range results {
		if rng > 0 {
			r.Score = (r.Score - min) / rng
		} else {
			r.Score = 1.0
		}
		r.Source = "sparse"
		out[i] = r
	}
	return out
}

// HybridSearch runs dense + sparse search in parallel via goroutines,
// then fuses the results with RRF.
func HybridSearch(
	ctx context.Context,
	req Request,
	dense Provider,
	sparse Provider,
) ([]Result, error) {
	type provResult struct {
		results []Result
		err     error
	}

	denseC := make(chan provResult, 1)
	sparseC := make(chan provResult, 1)

	go func() {
		r, err := dense.Search(ctx, req)
		denseC <- provResult{NormaliseDense(r), err}
	}()

	go func() {
		r, err := sparse.Search(ctx, req)
		sparseC <- provResult{NormaliseSparse(r), err}
	}()

	dr := <-denseC
	sr := <-sparseC

	if dr.err != nil && sr.err != nil {
		return nil, fmt.Errorf("hybrid search failed — dense: %w; sparse: %v", dr.err, sr.err)
	}
	// Degrade gracefully: if one side errors, return the other
	if dr.err != nil {
		return sr.results, nil
	}
	if sr.err != nil {
		return dr.results, nil
	}

	return Fuse(req.Limit, dr.results, sr.results), nil
}
