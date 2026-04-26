"""
Qdrant storage client — manages the vector collection and provides
upsert, search, and delete operations.
"""
from __future__ import annotations

import logging
import os
import uuid
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    HnswConfigDiff,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

logger = logging.getLogger(__name__)

_HOST       = os.getenv("QDRANT_HOST", "localhost")
_PORT       = int(os.getenv("QDRANT_PORT", "6333"))
_COLLECTION = os.getenv("QDRANT_COLLECTION", "neuralsearch_chunks")
_HNSW_M     = int(os.getenv("QDRANT_HNSW_M", "16"))
_HNSW_EF    = int(os.getenv("QDRANT_HNSW_EF", "100"))


class NeuralQdrant:
    """Thin wrapper around qdrant_client.QdrantClient."""

    def __init__(self) -> None:
        self.client     = QdrantClient(host=_HOST, port=_PORT)
        self.collection = _COLLECTION

    def ensure_collection(self, vector_size: int) -> None:
        """Create collection if it doesn't exist. Idempotent."""
        existing = {c.name for c in self.client.get_collections().collections}
        if self.collection in existing:
            logger.info("Collection '%s' already exists", self.collection)
            return

        self.client.create_collection(
            collection_name=self.collection,
            vectors_config=VectorParams(
                size=vector_size,
                distance=Distance.COSINE,
            ),
            hnsw_config=HnswConfigDiff(
                m=_HNSW_M,
                ef_construct=_HNSW_EF,
                on_disk=False,
            ),
        )

        # Payload indexes for fast filtered search
        for field, ftype in [
            ("language",      PayloadSchemaType.KEYWORD),
            ("file_path",     PayloadSchemaType.KEYWORD),
            ("function_name", PayloadSchemaType.KEYWORD),
            ("workspace",     PayloadSchemaType.KEYWORD),
        ]:
            self.client.create_payload_index(
                collection_name=self.collection,
                field_name=field,
                field_schema=ftype,
            )

        logger.info("Collection '%s' created (dim=%d, m=%d, ef=%d)",
                    self.collection, vector_size, _HNSW_M, _HNSW_EF)

    def upsert(
        self,
        embeddings: list[list[float]],
        payloads: list[dict[str, Any]],
        point_ids: list[str] | None = None,
    ) -> None:
        """Upsert vectors with payloads. Generates UUIDs if point_ids not provided."""
        if not embeddings:
            return

        ids = point_ids or [str(uuid.uuid4()) for _ in embeddings]
        points = [
            PointStruct(id=pid, vector=vec, payload=payload)
            for pid, vec, payload in zip(ids, embeddings, payloads)
        ]
        self.client.upsert(collection_name=self.collection, points=points)

    def search(
        self,
        query_vector: list[float],
        limit: int = 10,
        language: str | None = None,
        workspace: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Search for nearest vectors. Returns list of result dicts with
        keys: id, score, file_path, start_line, end_line, function_name,
              language, snippet, workspace.
        """
        must_conditions = []
        if language:
            must_conditions.append(
                FieldCondition(key="language", match=MatchValue(value=language))
            )
        if workspace:
            must_conditions.append(
                FieldCondition(key="workspace", match=MatchValue(value=workspace))
            )

        query_filter = Filter(must=must_conditions) if must_conditions else None

        hits = self.client.search(
            collection_name=self.collection,
            query_vector=query_vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )

        return [
            {
                "id":            str(hit.id),
                "score":         round(hit.score, 4),
                "file_path":     hit.payload.get("file_path", ""),
                "start_line":    hit.payload.get("start_line", 0),
                "end_line":      hit.payload.get("end_line", 0),
                "function_name": hit.payload.get("function_name", ""),
                "language":      hit.payload.get("language", ""),
                "snippet":       hit.payload.get("snippet", ""),
                "workspace":     hit.payload.get("workspace", ""),
            }
            for hit in hits
        ]

    def delete_workspace(self, workspace: str) -> int:
        """Delete all points for a given workspace. Returns count deleted."""
        result = self.client.delete(
            collection_name=self.collection,
            points_selector=Filter(
                must=[FieldCondition(
                    key="workspace",
                    match=MatchValue(value=workspace),
                )]
            ),
        )
        logger.info("Deleted workspace '%s' from Qdrant", workspace)
        return result.status

    def count_workspace(self, workspace: str) -> int:
        """Return total vectors for a given workspace."""
        result = self.client.count(
            collection_name=self.collection,
            count_filter=Filter(
                must=[FieldCondition(
                    key="workspace",
                    match=MatchValue(value=workspace),
                )]
            ),
        )
        return result.count
