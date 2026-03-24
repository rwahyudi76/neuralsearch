"""
JavaScript / TypeScript parser — regex-based extraction of functions,
arrow functions, methods, and class methods.
"""
from __future__ import annotations

import re
from typing import Iterator

from indexer.embedder.chunker import ParseResult

# Named function declarations: function name(...) {
_NAMED_FUNC = re.compile(
    r"^(?:export\s+)?(?:async\s+)?function\s+(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*"
    r"(?P<params>\([^)]*(?:\([^)]*\)[^)]*)*\))"
    r"(?::\s*[^{]+)?"    # optional TypeScript return type
    r"\s*\{",
    re.MULTILINE,
)

# Class methods: name(...) { or async name(...) {
_CLASS_METHOD = re.compile(
    r"^\s{2,}(?:(?:public|private|protected|static|async|override|abstract)\s+)*"
    r"(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*"
    r"(?P<params>\([^)]*(?:\([^)]*\)[^)]*)*\))"
    r"(?::\s*[^{]+)?"
    r"\s*\{",
    re.MULTILINE,
)

# Arrow functions assigned to const: const name = (...) => {
_ARROW_FUNC = re.compile(
    r"^(?:export\s+)?const\s+(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*="
    r"\s*(?:async\s+)?"
    r"(?P<params>\([^)]*(?:\([^)]*\)[^)]*)*\)|\w+)"
    r"\s*(?::\s*[^=]+)?\s*=>\s*\{",
    re.MULTILINE,
)


def parse(file_path: str, content: str) -> Iterator[ParseResult]:
    lines = content.splitlines()
    lang  = "typescript" if file_path.endswith((".ts", ".tsx")) else "javascript"

    patterns = [_NAMED_FUNC, _CLASS_METHOD, _ARROW_FUNC]
    seen_lines: set[int] = set()

    for pattern in patterns:
        for m in pattern.finditer(content):
            name       = m.group("name")
            params     = m.group("params")
            start_line = content[: m.start()].count("\n") + 1

            if start_line in seen_lines:
                continue
            seen_lines.add(start_line)

            end_line = _find_block_end(lines, start_line - 1)
            body     = "\n".join(lines[start_line - 1 : end_line])

            yield ParseResult(
                name=name,
                signature=f"function {name}{params}",
                body=body,
                file_path=file_path,
                start_line=start_line,
                end_line=end_line,
                language=lang,
            )


def _find_block_end(lines: list[str], start_idx: int) -> int:
    depth = 0
    for i in range(start_idx, len(lines)):
        line = lines[i]
        # Simple brace counting (ignores strings/comments for brevity)
        depth += line.count("{") - line.count("}")
        if depth == 0 and i > start_idx:
            return i + 1
    return len(lines)
