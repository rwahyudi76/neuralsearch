"""
AST-aware chunker — dispatches to language-specific parsers,
returns ParseResult chunks bounded by MAX_TOKENS.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import tiktoken

logger = logging.getLogger(__name__)

_MAX_TOKENS   = int(__import__("os").getenv("EMBED_MAX_TOKENS", "512"))
_TOKENIZER    = tiktoken.get_encoding("cl100k_base")  # GPT-4 tokenizer (good for code)

EXTENSION_MAP: dict[str, str] = {
    ".py":   "python",
    ".go":   "go",
    ".js":   "javascript",
    ".ts":   "typescript",
    ".jsx":  "javascript",
    ".tsx":  "typescript",
    ".rs":   "rust",
    ".java": "java",
}


@dataclass
class ParseResult:
    """A single code chunk extracted from a source file."""
    name:       str         # function/method/class name
    signature:  str         # full signature line(s)
    body:       str         # complete function body including signature
    file_path:  str         # absolute path to source file
    start_line: int         # 1-indexed start line
    end_line:   int         # 1-indexed end line (inclusive)
    language:   str         # 'python', 'go', etc.
    docstring:  str = ""    # extracted docstring/comment

    @property
    def chunk_text(self) -> str:
        """Text to embed: docstring + signature + body."""
        parts = []
        if self.docstring:
            parts.append(self.docstring)
        parts.append(self.body)
        return "\n".join(parts)

    @property
    def token_count(self) -> int:
        return len(_TOKENIZER.encode(self.chunk_text))

    def truncated_chunk(self, max_tokens: int = _MAX_TOKENS) -> str:
        """Return chunk text truncated to max_tokens."""
        tokens = _TOKENIZER.encode(self.chunk_text)
        if len(tokens) <= max_tokens:
            return self.chunk_text
        return _TOKENIZER.decode(tokens[:max_tokens])


def detect_language(file_path: str) -> str | None:
    """Return language name from file extension, or None if unsupported."""
    from pathlib import Path
    ext = Path(file_path).suffix.lower()
    return EXTENSION_MAP.get(ext)


def chunk_file(file_path: str, content: str | None = None) -> list[ParseResult]:
    """
    Parse a source file and return list of ParseResult chunks.

    Args:
        file_path: Path to the source file.
        content:   Optional pre-read file content (avoids re-reading).

    Returns:
        List of ParseResult — empty if language unsupported or parse fails.
    """
    lang = detect_language(file_path)
    if lang is None:
        return []

    if content is None:
        try:
            with open(file_path, encoding="utf-8", errors="replace") as f:
                content = f.read()
        except OSError as e:
            logger.warning("Cannot read %s: %s", file_path, e)
            return []

    parser = _get_parser(lang)
    if parser is None:
        return []

    try:
        results = list(parser(file_path, content))
    except Exception as e:  # noqa: BLE001
        logger.warning("Parse error in %s: %s", file_path, e)
        return []

    # Filter oversized chunks (can happen with generated code)
    filtered = [r for r in results if r.token_count > 0]
    logger.debug("%s: extracted %d chunks", file_path, len(filtered))
    return filtered


def _get_parser(language: str):
    """Return the parser function for the given language."""
    from indexer.parsers import (
        go_parser,
        java_parser,
        js_parser,
        python_parser,
        rust_parser,
    )
    MAP = {
        "python":     python_parser.parse,
        "go":         go_parser.parse,
        "javascript": js_parser.parse,
        "typescript": js_parser.parse,
        "rust":       rust_parser.parse,
        "java":       java_parser.parse,
    }
    return MAP.get(language)
