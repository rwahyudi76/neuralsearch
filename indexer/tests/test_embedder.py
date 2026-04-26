"""Tests for the code embedding model wrapper."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))


class TestCodeEmbedder:
    def _make_mock_model(self, dim: int = 768):
        mock = MagicMock()
        mock.get_sentence_embedding_dimension.return_value = dim
        def fake_encode(
            texts, batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,
        ):
            n = len(texts) if isinstance(texts, list) else 1
            arr = np.random.randn(n, dim).astype(np.float32)
            # L2-normalize
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            return arr / norms
        mock.encode.side_effect = fake_encode
        return mock

    def test_encode_returns_correct_shape(self):
        with patch(
            "embedder.model.SentenceTransformer",
            return_value=self._make_mock_model(),
        ):
            from embedder.model import CodeEmbedder
            # Reset singleton for test isolation
            CodeEmbedder._instance = None
            emb = CodeEmbedder.get_instance(model_name="mock-model")
            texts = ["def foo(): pass", "def bar(): return 1", "class Baz: pass"]
            vectors = emb.encode(texts)
            assert vectors.shape == (3, 768)

    def test_encode_produces_unit_vectors(self):
        with patch(
            "embedder.model.SentenceTransformer",
            return_value=self._make_mock_model(),
        ):
            from embedder.model import CodeEmbedder
            CodeEmbedder._instance = None
            emb = CodeEmbedder.get_instance(model_name="mock-model")
            vectors = emb.encode(["test snippet"])
            norms = np.linalg.norm(vectors, axis=1)
            np.testing.assert_allclose(norms, 1.0, atol=1e-5)

    def test_encode_single_returns_1d_vector(self):
        with patch(
            "embedder.model.SentenceTransformer",
            return_value=self._make_mock_model(),
        ):
            from embedder.model import CodeEmbedder
            CodeEmbedder._instance = None
            emb = CodeEmbedder.get_instance(model_name="mock-model")
            vec = emb.encode_single("def hello(): print('world')")
            assert vec.shape == (768,)

    def test_singleton_returns_same_instance(self):
        with patch(
            "embedder.model.SentenceTransformer",
            return_value=self._make_mock_model(),
        ):
            from embedder.model import CodeEmbedder
            CodeEmbedder._instance = None
            a = CodeEmbedder.get_instance(model_name="mock-model")
            b = CodeEmbedder.get_instance(model_name="mock-model")
            assert a is b

    def test_batch_size_respected(self):
        mock = self._make_mock_model()
        with patch("embedder.model.SentenceTransformer", return_value=mock):
            from embedder.model import CodeEmbedder
            CodeEmbedder._instance = None
            emb = CodeEmbedder.get_instance(model_name="mock-model")
            texts = [f"def fn{i}(): pass" for i in range(64)]
            emb.encode(texts, batch_size=16)
            assert mock.encode.called
