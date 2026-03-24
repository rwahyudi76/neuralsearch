"""
Go parser — uses regex-based approach to extract func declarations.
A subprocess call to `go/parser` would require a Go binary on the
indexer image; regex handles the 95% case cleanly.
For AST-accurate parsing, install the go binary and use subprocess.
"""
from __future__ import annotations

import re
import textwrap
from typing import Iterator

from indexer.embedder.chunker import ParseResult

# Match Go function signatures:  func (receiver) Name(params) (returns) {
_FUNC_RE = re.compile(
    r"^(?P<comment>(?:// .*\n)*)?"          # preceding line comments
    r"^func\s+"
    r"(?:\((?P<receiver>[^)]*)\)\s*)?"       # optional receiver
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)"     # function name
    r"\s*(?P<params>\([^)]*(?:\([^)]*\)[^)]*)*\))"  # params (allow nested parens)
    r"(?P<returns>[^{]*)"                    # return types
    r"\s*\{",
    re.MULTILINE,
)


def parse(file_path: str, content: str) -> Iterator[ParseResult]:
    lines   = content.splitlines()
    n_lines = len(lines)

    for m in _FUNC_RE.finditer(content):
        # Locate start line (1-indexed)
        start_line = content[: m.start()].count("\n") + 1
        func_start = content[: m.start("name")].count("\n") + 1

        name     = m.group("name")
        receiver = (m.group("receiver") or "").strip()
        params   = m.group("params") or "()"
        returns  = (m.group("returns") or "").strip()
        comment  = (m.group("comment") or "").strip()

        signature = f"func {name}{params}"
        if receiver:
            signature = f"func ({receiver}) {name}{params}"
        if returns:
            signature += f" {returns}"

        # Find matching closing brace
        end_line = _find_block_end(lines, func_start - 1)  # 0-indexed

        body = "\n".join(lines[func_start - 1 : end_line])

        yield ParseResult(
            name=name,
            signature=signature.strip(),
            body=body,
            file_path=file_path,
            start_line=func_start,
            end_line=end_line,
            language="go",
            docstring=comment,
        )


def _find_block_end(lines: list[str], start_idx: int) -> int:
    """Walk lines from start_idx counting braces to find the closing }."""
    depth = 0
    for i in range(start_idx, len(lines)):
        depth += lines[i].count("{") - lines[i].count("}")
        if depth == 0 and i > start_idx:
            return i + 1  # 1-indexed inclusive
    return len(lines)
