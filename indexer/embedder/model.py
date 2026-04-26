"""
Embedding model wrapper — loads sentence-transformers model once,
provides encode() for batching code chunks.
All inference is LOCAL — no external API calls.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

_DEFAULT_MODEL = os.getenv("EMBED_MODEL", "microsoft/codebert-base")
_MODEL_CACHE   = os.getenv("MODEL_CACHE_DIR", "./models")
_BATCH_SIZE    = int(os.getenv("EMBED_BATCH_SIZE", "32"))


class CodeEmbedder:
    """Singleton wrapper around a sentence-transformers model."""

    _instance: Optional["CodeEmbedder"] = None

    def __init__(
        self,
        model_name: str = _DEFAULT_MODEL,
        cache_dir: str = _MODEL_CACHE,
    ) -> None:
        logger.info("Loading embedding model: %s from %s", model_name, cache_dir)
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        self.model = SentenceTransformer(model_name, cache_folder=cache_dir)
        self.model_name = model_name
        self.dimension = self.model.get_sentence_embedding_dimension()
        logger.info("Model loaded. Embedding dimension: %d", self.dimension)

    @classmethod
    def get_instance(cls) -> "CodeEmbedder":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def encode(
        self,
        texts: list[str],
        batch_size: int = _BATCH_SIZE,
        show_progress: bool = False,
    ) -> np.ndarray:
        """
        Encode a list of strings to L2-normalized float32 embeddings.

        Args:
            texts: List of code strings to embed.
            batch_size: Number of texts per batch.
            show_progress: Show tqdm progress bar.

        Returns:
            numpy array of shape (len(texts), dimension).
        """
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)

        embeddings = self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=show_progress,
            normalize_embeddings=True,  # L2-normalize for cosine similarity
            convert_to_numpy=True,
        )
        return embeddings.astype(np.float32)

    def encode_single(self, text: str) -> np.ndarray:
        """Encode a single string (for search queries)."""
        return self.encode([text])[0]
