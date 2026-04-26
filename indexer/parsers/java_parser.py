"""
Java parser — uses the `javalang` library to extract method declarations.
Falls back to regex if javalang is unavailable.
"""
from __future__ import annotations

import logging
import re
from typing import Iterator

from indexer.embedder.chunker import ParseResult

logger = logging.getLogger(__name__)

try:
    import javalang
    _HAS_JAVALANG = True
except ImportError:
    _HAS_JAVALANG = False
    logger.warning("javalang not installed — Java parsing uses regex fallback")


def parse(file_path: str, content: str) -> Iterator[ParseResult]:
    if _HAS_JAVALANG:
        yield from _parse_ast(file_path, content)
    else:
        yield from _parse_regex(file_path, content)


def _parse_ast(file_path: str, content: str) -> Iterator[ParseResult]:
    """AST-based parsing using javalang."""
    try:
        tree = javalang.parse.parse(content)
    except javalang.parser.JavaSyntaxError:
        return

    lines = content.splitlines()

    for _, node in tree.filter(javalang.tree.MethodDeclaration):
        name       = node.name
        start_line = node.position.line if node.position else 1
        params_str = ", ".join(
            f"{p.type.name} {p.name}"
            for p in (node.parameters or [])
        )
        return_type = node.return_type.name if node.return_type else "void"
        signature   = f"{return_type} {name}({params_str})"

        # Find end line by brace counting
        end_line = _find_block_end(lines, start_line - 1)
        body     = "\n".join(lines[start_line - 1 : end_line])

        # Extract Javadoc comment from source preceding the method
        docstring = _extract_javadoc(content, start_line)

        yield ParseResult(
            name=name,
            signature=signature,
            body=body,
            file_path=file_path,
            start_line=start_line,
            end_line=end_line,
            language="java",
            docstring=docstring,
        )


_METHOD_RE = re.compile(
    r"(?:public|private|protected|static|final|synchronized|abstract|native|\s)+"
    r"(?:[A-Za-z_$<>[\],\s]+)\s+"
    r"(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*"
    r"(?P<params>\([^)]*(?:\([^)]*\)[^)]*)*\))"
    r"\s*(?:throws\s+[^{]+)?\s*\{",
    re.MULTILINE,
)


def _parse_regex(file_path: str, content: str) -> Iterator[ParseResult]:
    lines = content.splitlines()
    for m in _METHOD_RE.finditer(content):
        name       = m.group("name")
        params     = m.group("params")
        start_line = content[: m.start("name")].count("\n") + 1
        end_line   = _find_block_end(lines, start_line - 1)
        body       = "\n".join(lines[start_line - 1 : end_line])

        yield ParseResult(
            name=name,
            signature=f"void {name}{params}",  # return type not captured
            body=body,
            file_path=file_path,
            start_line=start_line,
            end_line=end_line,
            language="java",
        )


def _find_block_end(lines: list[str], start_idx: int) -> int:
    depth = 0
    for i in range(start_idx, len(lines)):
        depth += lines[i].count("{") - lines[i].count("}")
        if depth == 0 and i > start_idx:
            return i + 1
    return len(lines)


def _extract_javadoc(content: str, start_line: int) -> str:
    """Extract /** ... */ Javadoc comment immediately before start_line."""
    lines  = content.splitlines()
    idx    = start_line - 2  # line before method
    result = []

    while idx >= 0 and lines[idx].strip() in ("", "*", "*/"):
        idx -= 1

    # Walk backwards through the doc comment
    while (
        idx >= 0
        and lines[idx].strip() not in ("",)
        or (idx >= 0 and "*" in lines[idx])
    ):
        line = lines[idx].strip().lstrip("/*").lstrip()
        if line:
            result.insert(0, line)
        idx -= 1
        if lines[idx].strip().startswith("/**"):
            break

    return " ".join(result).strip()
