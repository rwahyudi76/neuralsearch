"""Tests for language-specific AST parsers."""

import sys
import os
from pathlib import Path

# Add indexer root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from parsers.python_parser import parse_python
from parsers.go_parser import parse_go
from parsers.js_parser import parse_js

FIXTURES = Path(__file__).parent.parent.parent / "tests" / "fixtures"


# ── Python Parser ────────────────────────────────────────────────────────────

class TestPythonParser:
    def test_parses_sample_file(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        results = parse_python(str(FIXTURES / "python" / "sample.py"), content)
        assert len(results) >= 4, f"Expected ≥4 functions, got {len(results)}"

    def test_extracts_function_names(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        results = parse_python(str(FIXTURES / "python" / "sample.py"), content)
        names = {r.name for r in results}
        assert "validate_jwt_token" in names
        assert "hash_password" in names
        assert "paginate_query" in names

    def test_extracts_docstrings(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        results = parse_python(str(FIXTURES / "python" / "sample.py"), content)
        fn = next(r for r in results if r.name == "validate_jwt_token")
        assert fn.docstring is not None
        assert "JWT" in fn.docstring

    def test_extracts_line_numbers(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        results = parse_python(str(FIXTURES / "python" / "sample.py"), content)
        for r in results:
            assert r.start_line > 0
            assert r.end_line >= r.start_line

    def test_class_methods_extracted(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        results = parse_python(str(FIXTURES / "python" / "sample.py"), content)
        names = {r.name for r in results}
        assert "is_allowed" in names

    def test_empty_file_returns_empty(self):
        results = parse_python("empty.py", "")
        assert results == []

    def test_syntax_error_returns_empty(self):
        results = parse_python("broken.py", "def broken(: pass")
        assert results == []

    def test_language_field_is_python(self):
        content = (FIXTURES / "python" / "sample.py").read_text()
        results = parse_python(str(FIXTURES / "python" / "sample.py"), content)
        for r in results:
            assert r.language == "python"


# ── Go Parser ────────────────────────────────────────────────────────────────

class TestGoParser:
    def test_parses_sample_file(self):
        content = (FIXTURES / "go" / "sample.go").read_text()
        results = parse_go(str(FIXTURES / "go" / "sample.go"), content)
        assert len(results) >= 3, f"Expected ≥3 functions, got {len(results)}"

    def test_extracts_function_names(self):
        content = (FIXTURES / "go" / "sample.go").read_text()
        results = parse_go(str(FIXTURES / "go" / "sample.go"), content)
        names = {r.name for r in results}
        assert "ValidateAPIKey" in names
        assert "WriteJSON" in names
        assert "CacheKey" in names

    def test_extracts_line_numbers(self):
        content = (FIXTURES / "go" / "sample.go").read_text()
        results = parse_go(str(FIXTURES / "go" / "sample.go"), content)
        for r in results:
            assert r.start_line > 0
            assert r.end_line >= r.start_line

    def test_language_field_is_go(self):
        content = (FIXTURES / "go" / "sample.go").read_text()
        results = parse_go(str(FIXTURES / "go" / "sample.go"), content)
        for r in results:
            assert r.language == "go"

    def test_empty_file_returns_empty(self):
        results = parse_go("empty.go", "package empty")
        assert results == []


# ── JS Parser ────────────────────────────────────────────────────────────────

class TestJSParser:
    def test_parses_sample_file(self):
        content = (FIXTURES / "typescript" / "sample.ts").read_text()
        results = parse_js(str(FIXTURES / "typescript" / "sample.ts"), content)
        assert len(results) >= 2, f"Expected ≥2 functions, got {len(results)}"

    def test_extracts_arrow_functions(self):
        content = """
const debounce = (fn, delay) => {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
};
"""
        results = parse_js("test.js", content)
        names = {r.name for r in results}
        assert "debounce" in names

    def test_language_detection_ts(self):
        content = (FIXTURES / "typescript" / "sample.ts").read_text()
        results = parse_js(str(FIXTURES / "typescript" / "sample.ts"), content)
        for r in results:
            assert r.language in ("javascript", "typescript")
