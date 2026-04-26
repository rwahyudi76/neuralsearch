"""Tests for the code chunker."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from embedder.chunker import ParseResult, chunk_file

FIXTURES = Path(__file__).parent.parent.parent / "tests" / "fixtures"

MAX_TOKENS = 512


class TestChunker:
    def _make_result(
        self, name="fn", body="x = 1\n" * 10, language="python",
    ) -> ParseResult:
        return ParseResult(
            name=name,
            signature=f"def {name}():",
            body=body,
            file_path="test.py",
            start_line=1,
            end_line=10,
            language=language,
        )

    def test_chunk_file_python(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        chunks = chunk_file(str(FIXTURES / "python" / "sample.py"), content)
        assert len(chunks) > 0

    def test_chunk_file_go(self):
        content = (FIXTURES / "go" / "sample.go").read_text()
        chunks = chunk_file(str(FIXTURES / "go" / "sample.go"), content)
        assert len(chunks) > 0

    def test_token_limit_respected(self):
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        content = (FIXTURES / "python" / "sample.py").read_text()
        chunks = chunk_file(str(FIXTURES / "python" / "sample.py"), content)
        for chunk in chunks:
            tokens = len(enc.encode(chunk.body))
            assert tokens <= MAX_TOKENS, (
                f"Chunk '{chunk.name}' has {tokens} tokens, exceeds {MAX_TOKENS}"
            )

    def test_each_chunk_has_metadata(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        chunks = chunk_file(str(FIXTURES / "python" / "sample.py"), content)
        for chunk in chunks:
            assert chunk.name, "chunk.name should not be empty"
            assert chunk.file_path, "chunk.file_path should not be empty"
            assert chunk.start_line > 0
            assert chunk.end_line >= chunk.start_line
            assert chunk.language in (
                "python", "go", "javascript",
                "typescript", "rust", "java",
            )

    def test_unknown_extension_returns_empty(self):
        chunks = chunk_file("test.xyz", "some content here")
        assert chunks == []

    def test_no_duplicate_chunks(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        chunks = chunk_file(str(FIXTURES / "python" / "sample.py"), content)
        names_with_lines = [(c.name, c.start_line) for c in chunks]
        assert (
            len(names_with_lines) == len(set(names_with_lines))
        ), "Duplicate chunks detected"
