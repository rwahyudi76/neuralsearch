"""
Python AST parser — extracts functions and classes at top-level
and nested within classes, preserving docstrings.
"""
from __future__ import annotations

import ast
import textwrap
from typing import Iterator

from indexer.embedder.chunker import ParseResult


def parse(file_path: str, content: str) -> Iterator[ParseResult]:
    """
    Parse Python source and yield ParseResult for each function/method.
    Uses the built-in `ast` module — no external dependencies.
    """
    try:
        tree = ast.parse(content, filename=file_path)
    except SyntaxError:
        return

    lines = content.splitlines()

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue

        name      = node.name
        start     = node.lineno          # 1-indexed
        end       = node.end_lineno      # 1-indexed
        body_text = "\n".join(lines[start - 1 : end])

        # Build signature string
        try:
            sig = ast.unparse(node.args)
            is_async = isinstance(node, ast.AsyncFunctionDef)
            prefix = "async def" if is_async else "def"
            signature = f"{prefix} {name}({sig})"
            if node.returns:
                signature += f" -> {ast.unparse(node.returns)}"
        except Exception:  # noqa: BLE001
            signature = f"def {name}(...)"

        # Extract docstring
        docstring = ""
        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            docstring = node.body[0].value.value.strip()

        yield ParseResult(
            name=name,
            signature=signature,
            body=textwrap.dedent(body_text),
            file_path=file_path,
            start_line=start,
            end_line=end,
            language="python",
            docstring=docstring,
        )
