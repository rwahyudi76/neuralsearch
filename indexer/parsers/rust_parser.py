"""
Rust parser — regex-based extraction of fn items.
For production use, the syn crate via a compiled Rust subprocess
would be more accurate; this handles the common cases cleanly.
"""
from __future__ import annotations

import re
from typing import Iterator

from indexer.embedder.chunker import ParseResult

_FN_RE = re.compile(
    r"^(?P<comment>(?:\s*///[^\n]*\n|\s*//[^\n]*\n)*)?"
    r"(?:pub(?:\s*\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:extern\s+\"[^\"]*\"\s+)?"
    r"fn\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
    r"(?:<[^>]*>)?"          # optional generics
    r"\s*(?P<params>\([^)]*(?:\([^)]*\)[^)]*)*\))"
    r"(?:\s*->\s*[^{]+)?"    # optional return type
    r"\s*\{",
    re.MULTILINE,
)


def parse(file_path: str, content: str) -> Iterator[ParseResult]:
    lines = content.splitlines()

    for m in _FN_RE.finditer(content):
        name       = m.group("name")
        params     = m.group("params")
        comment    = (m.group("comment") or "").strip().lstrip("/").strip()
        start_line = content[: m.start("name")].count("\n") + 1
        end_line   = _find_block_end(lines, start_line - 1)
        body       = "\n".join(lines[start_line - 1 : end_line])

        yield ParseResult(
            name=name,
            signature=f"fn {name}{params}",
            body=body,
            file_path=file_path,
            start_line=start_line,
            end_line=end_line,
            language="rust",
            docstring=comment,
        )


def _find_block_end(lines: list[str], start_idx: int) -> int:
    depth = 0
    for i in range(start_idx, len(lines)):
        depth += lines[i].count("{") - lines[i].count("}")
        if depth == 0 and i > start_idx:
            return i + 1
    return len(lines)
