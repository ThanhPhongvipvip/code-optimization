#!/usr/bin/env python3
"""Read-only codebase metrics, complexity, and bloat scanner.

Zero external dependencies; supports Python 3.8+.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

DEFAULT_EXCLUDED_DIRS: Set[str] = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".output",
    "target",
    "vendor",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "coverage",
    ".idea",
    ".vscode",
    "out",
    "bin",
    "obj",
    ".tox",
    ".eggs",
}

LOCKFILES: Set[str] = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    "Cargo.lock",
    "poetry.lock",
    "Pipfile.lock",
    "go.sum",
    "composer.lock",
    "Gemfile.lock",
}

MINIFIED_SUFFIXES: Tuple[str, ...] = (".min.js", ".min.css", ".bundle.js", ".min.mjs")

EXT_LANGUAGE: Dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".c": "C",
    ".h": "C/C++ Header",
    ".cpp": "C++",
    ".hpp": "C++",
    ".cc": "C++",
    ".cs": "C#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".sql": "SQL",
    ".css": "CSS",
    ".scss": "SCSS",
    ".html": "HTML",
    ".vue": "Vue",
    ".svelte": "Svelte",
}

HASH_LINE_LANGS: Set[str] = {"Python", "Ruby", "Shell"}
SLASH_COMMENT_LANGS: Set[str] = {
    "JavaScript",
    "TypeScript",
    "Go",
    "Rust",
    "Java",
    "Kotlin",
    "C",
    "C/C++ Header",
    "C++",
    "C#",
    "PHP",
    "Swift",
    "CSS",
    "SCSS",
}

BRACE_LANGS: Set[str] = {
    "JavaScript",
    "TypeScript",
    "Go",
    "Rust",
    "Java",
    "Kotlin",
    "C",
    "C++",
    "C#",
    "PHP",
    "Swift",
}

CONTROL_KEYWORDS: Set[str] = {
    "if",
    "else",
    "for",
    "while",
    "switch",
    "catch",
    "try",
    "finally",
    "synchronized",
    "using",
    "lock",
    "match",
    "select",
    "return",
    "throw",
    "new",
}

DEBT_RE = re.compile(r"\b(TODO|FIXME|HACK|XXX|DEPRECATED)\b(?:\s*[:\-]?\s*(.*))?")

CODE_COMMENT_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(r"^\s*(?:import|from|export|const|let|var|def|class|fn|func|function|return|await|yield)\b"),
    re.compile(r"^\s*(?:if|elif|else|for|while|switch|case|try|catch)\b\s*[\(\{:]"),
    re.compile(r"[;\{\}]\s*$"),
    re.compile(r"^[A-Za-z_][\w\.\[\]]*\s*(?:=|\+=|-=|\*=|:=)\s*.+"),
    re.compile(r"^[A-Za-z_][\w\.]*\([^)]*\)\s*;?\s*$"),
    re.compile(r"=>|->"),
)

LICENSE_HINT_RE = re.compile(r"\b(copyright|spdx-license-identifier|license|mit|apache|gnu|bsd)\b", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+")

JS_FUNC_RE = re.compile(
    r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\*?\s+([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\("
)
JS_ARROW_RE = re.compile(
    r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)(?:\s*:\s*[^=]+)?\s*=>"
)
GO_FUNC_RE = re.compile(r"^\s*func\s+(?:\([^)]+\)\s+)?([A-Za-z_]\w*)\s*\(")
RUST_FUNC_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)\s*(?:<[^>]*>)?\s*\("
)
GENERIC_METHOD_RE = re.compile(
    r"^\s*(?:(?:public|private|protected|internal|static|final|virtual|override|async|suspend|inline)\s+)*"
    r"(?:(?:fun|function|func)\s+)?(?:[\w<>\[\],\s\?]+\s+)?([A-Za-z_]\w*)\s*\([^;]*\)\s*(?::\s*[\w<>\[\],\.\?\|& ]+)?\s*\{"
)


def is_excluded(rel_path: Path, exclude_patterns: Sequence[str], is_dir: bool = False) -> bool:
    """Return True if path matches built-in exclusions or user exclude patterns."""
    parts = rel_path.parts
    for part in parts:
        if part in DEFAULT_EXCLUDED_DIRS:
            return True
    name = rel_path.name
    if not is_dir:
        if name in LOCKFILES or any(name.endswith(sfx) for sfx in MINIFIED_SUFFIXES):
            return True
    rel_posix = rel_path.as_posix()
    for pat in exclude_patterns:
        if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(rel_posix, pat):
            return True
        if any(fnmatch.fnmatch(part, pat) for part in parts):
            return True
    return False


def is_binary_file(file_path: Path) -> bool:
    """Detect binary files by inspecting the first chunk for null bytes."""
    try:
        with file_path.open("rb") as fh:
            chunk = fh.read(4096)
        return b"\x00" in chunk
    except OSError:
        return True


def count_lines(text: str, language: str) -> Tuple[int, int, int]:
    """Count (code_lines, comment_lines, blank_lines) using lightweight per-language rules."""
    code = 0
    comment = 0
    blank = 0
    in_block = False
    block_delim = ""

    lines = text.splitlines()
    for line in lines:
        stripped = line.strip()
        if not stripped:
            blank += 1
            continue

        if language in SLASH_COMMENT_LANGS:
            if in_block:
                comment += 1
                if "*/" in stripped:
                    in_block = False
                continue
            if stripped.startswith("//"):
                comment += 1
                continue
            if stripped.startswith("/*"):
                comment += 1
                if "*/" not in stripped[2:]:
                    in_block = True
                continue
            code += 1
        elif language in HASH_LINE_LANGS:
            if language == "Python":
                if in_block:
                    comment += 1
                    if block_delim in stripped:
                        in_block = False
                    continue
                if stripped.startswith("#"):
                    comment += 1
                    continue
                if stripped.startswith(('"""', "'''")):
                    delim = stripped[:3]
                    comment += 1
                    if stripped.count(delim) == 1:
                        in_block = True
                        block_delim = delim
                    continue
                code += 1
            else:
                if stripped.startswith("#"):
                    comment += 1
                else:
                    code += 1
        elif language in {"HTML", "Vue", "Svelte"}:
            if in_block:
                comment += 1
                if "-->" in stripped:
                    in_block = False
                continue
            if stripped.startswith("<!--"):
                comment += 1
                if "-->" not in stripped[4:]:
                    in_block = True
                continue
            code += 1
        elif language == "SQL":
            if in_block:
                comment += 1
                if "*/" in stripped:
                    in_block = False
                continue
            if stripped.startswith("--"):
                comment += 1
                continue
            if stripped.startswith("/*"):
                comment += 1
                if "*/" not in stripped[2:]:
                    in_block = True
                continue
            code += 1
        else:
            code += 1

    return code, comment, blank


def _python_nesting_and_complexity(node: ast.AST) -> Tuple[int, int]:
    """Compute (max_control_depth, cyclomatic_complexity) for a Python function AST node."""
    match_cls = getattr(ast, "Match", None)
    try_star_cls = getattr(ast, "TryStar", None)
    branch_nodes: List[type] = [
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.With,
        ast.AsyncWith,
        ast.Try,
    ]
    if match_cls is not None:
        branch_nodes.append(match_cls)
    if try_star_cls is not None:
        branch_nodes.append(try_star_cls)
    branch_tuple = tuple(branch_nodes)

    max_depth = 0
    complexity = 1

    def walk(stmt: ast.AST, depth: int, is_elif: bool = False) -> None:
        nonlocal max_depth, complexity

        # Do not recurse into nested function/class definitions as part of outer depth
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and stmt is not node:
            return

        current_depth = depth
        if isinstance(stmt, branch_tuple):
            if isinstance(stmt, ast.If) and is_elif:
                # An `elif` stays at the same logical depth as its parent `if`
                current_depth = depth
            else:
                current_depth = depth + 1
            if current_depth > max_depth:
                max_depth = current_depth

        if isinstance(stmt, (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler)):
            complexity += 1
        elif isinstance(stmt, ast.BoolOp):
            complexity += max(0, len(stmt.values) - 1)
        elif isinstance(stmt, ast.comprehension):
            complexity += 1 + len(stmt.ifs)
        elif match_cls is not None and isinstance(stmt, match_cls):
            complexity += len(getattr(stmt, "cases", []))

        if isinstance(stmt, ast.If):
            for child in stmt.test if isinstance(stmt.test, list) else [stmt.test]:
                walk(child, current_depth)
            for child in stmt.body:
                walk(child, current_depth)
            if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
                walk(stmt.orelse[0], current_depth, is_elif=True)
            else:
                for child in stmt.orelse:
                    walk(child, current_depth)
            return

        for child in ast.iter_child_nodes(stmt):
            walk(child, current_depth)

    for child in getattr(node, "body", []):
        walk(child, 0)

    return max_depth, complexity


def analyze_python_functions(text: str, rel_file: str) -> List[Dict[str, Any]]:
    """Extract function line spans, nesting depth, and complexity via Python AST."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []

    results: List[Dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_line = getattr(node, "end_lineno", None)
            if end_line is None:
                continue
            span = end_line - node.lineno + 1
            max_depth, complexity = _python_nesting_and_complexity(node)
            results.append(
                {
                    "file": rel_file,
                    "name": node.name,
                    "line": node.lineno,
                    "end_line": end_line,
                    "lines": span,
                    "max_depth": max_depth,
                    "complexity": complexity,
                }
            )
    return results


def _strip_comments_and_strings(lines: Sequence[str]) -> List[str]:
    """Return brace-safe sanitized lines with comments and string contents blanked out."""
    sanitized: List[str] = []
    in_block_comment = False

    for raw in lines:
        out: List[str] = []
        i = 0
        n = len(raw)
        in_quote: Optional[str] = None
        while i < n:
            ch = raw[i]
            nxt = raw[i + 1] if i + 1 < n else ""

            if in_block_comment:
                if ch == "*" and nxt == "/":
                    in_block_comment = False
                    i += 2
                    continue
                i += 1
                continue

            if in_quote is not None:
                if ch == "\\":
                    i += 2
                    continue
                if ch == in_quote:
                    in_quote = None
                    out.append(ch)
                    i += 1
                    continue
                i += 1
                continue

            if ch == "/" and nxt == "/":
                break
            if ch == "/" and nxt == "*":
                in_block_comment = True
                i += 2
                continue
            if ch in ('"', "'", "`"):
                in_quote = ch
                out.append(ch)
                i += 1
                continue
            out.append(ch)
            i += 1

        sanitized.append("".join(out))
    return sanitized


def _match_brace_func(line: str, language: str) -> Optional[str]:
    """Identify a function declaration header on a sanitized line."""
    if language in {"JavaScript", "TypeScript"}:
        m = JS_FUNC_RE.match(line) or JS_ARROW_RE.match(line)
        if m:
            return m.group(1)
    elif language == "Go":
        m = GO_FUNC_RE.match(line)
        if m:
            return m.group(1)
    elif language == "Rust":
        m = RUST_FUNC_RE.match(line)
        if m:
            return m.group(1)

    m = GENERIC_METHOD_RE.match(line)
    if m:
        name = m.group(1)
        if name not in CONTROL_KEYWORDS:
            return name
    return None


def analyze_brace_functions(text: str, language: str, rel_file: str) -> List[Dict[str, Any]]:
    """Lightweight scanner for function spans and brace nesting depth in C-like languages."""
    raw_lines = text.splitlines()
    clean_lines = _strip_comments_and_strings(raw_lines)
    results: List[Dict[str, Any]] = []

    brace_depth = 0
    # Stack of active functions: (name, start_line, entry_depth, peak_rel_depth, branch_count)
    active: List[Dict[str, Any]] = []
    pending: Optional[Tuple[str, int]] = None

    branch_token_re = re.compile(r"\b(?:if|else\s+if|for|while|case|catch)\b|&&|\|\|")

    for idx, clean in enumerate(clean_lines, start=1):
        stripped = clean.strip()
        if pending is None:
            fn_name = _match_brace_func(clean, language)
            if fn_name:
                pending = (fn_name, idx)

        if active and stripped:
            active[-1]["branches"] += len(branch_token_re.findall(clean))

        opens = clean.count("{")
        closes = clean.count("}")

        if pending is not None and opens > 0:
            fn_name, start_line = pending
            pending = None
            entry_depth = brace_depth + 1
            active.append(
                {
                    "name": fn_name,
                    "start_line": start_line,
                    "entry_depth": entry_depth,
                    "max_depth": 0,
                    "branches": 1,
                }
            )
        elif pending is not None and ";" in stripped:
            # Declaration/prototype without body
            pending = None

        # Update brace depth cleanly character by character for accurate peak depth
        for ch in clean:
            if ch == "{":
                brace_depth += 1
                for fn in active:
                    rel_d = brace_depth - fn["entry_depth"]
                    if rel_d > fn["max_depth"]:
                        fn["max_depth"] = rel_d
            elif ch == "}":
                brace_depth = max(0, brace_depth - 1)
                while active and brace_depth < active[-1]["entry_depth"]:
                    finished = active.pop()
                    results.append(
                        {
                            "file": rel_file,
                            "name": finished["name"],
                            "line": finished["start_line"],
                            "end_line": idx,
                            "lines": idx - finished["start_line"] + 1,
                            "max_depth": finished["max_depth"],
                            "complexity": finished["branches"],
                        }
                    )

        if closes and not active and pending is not None and brace_depth == 0:
            pending = None

    return results


def _looks_like_code_comment(body: str) -> bool:
    """Heuristic check whether a single comment body looks like commented-out code."""
    stripped = URL_RE.sub("", body).strip()
    if not stripped:
        return False
    if stripped.startswith(("@", "*", "-", "•", "#", "NOTE:", "TODO:", "FIXME:", "http")):
        return False
    return any(pat.search(stripped) for pat in CODE_COMMENT_PATTERNS)


def detect_commented_out_blocks(text: str, language: str, rel_file: str) -> List[Dict[str, Any]]:
    """Detect blocks of >=3 consecutive comment lines containing code-like syntax."""
    prefix = "#" if language in HASH_LINE_LANGS else "//" if language in SLASH_COMMENT_LANGS else None
    if prefix is None:
        return []

    blocks: List[Dict[str, Any]] = []
    run: List[Tuple[int, str]] = []

    def flush_run() -> None:
        if len(run) < 3:
            return
        joined = " ".join(txt for _, txt in run)
        if run[0][0] <= 15 and LICENSE_HINT_RE.search(joined):
            return
        code_hits = sum(1 for _, txt in run if _looks_like_code_comment(txt))
        if code_hits >= max(2, int(len(run) * 0.6)):
            blocks.append(
                {
                    "file": rel_file,
                    "start_line": run[0][0],
                    "end_line": run[-1][0],
                    "line_count": len(run),
                    "preview": run[0][1].strip()[:80],
                }
            )

    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if stripped.startswith(prefix):
            if prefix == "#" and idx == 1 and stripped.startswith("#!"):
                continue
            body = stripped[len(prefix) :].strip()
            run.append((idx, body))
        else:
            flush_run()
            run = []

    flush_run()
    return blocks


def _extract_comment_text(line: str, language: str, in_block: bool) -> Tuple[Optional[str], bool]:
    """Extract comment body from a single line while ignoring string literals."""
    if language == "SQL":
        stripped = line.strip()
        if "--" in stripped:
            return stripped.split("--", 1)[1], in_block
        return None, in_block
    if language in {"HTML", "Vue", "Svelte"}:
        stripped = line.strip()
        if "<!--" in stripped:
            return stripped.split("<!--", 1)[1], in_block
        return None, in_block

    quote_chars = ('"', "'") if language in HASH_LINE_LANGS else ('"', "'", "`")
    in_quote: Optional[str] = None
    i = 0
    n = len(line)

    if language in SLASH_COMMENT_LANGS and in_block:
        end_idx = line.find("*/")
        if end_idx != -1:
            return line[:end_idx], False
        return line, True

    while i < n:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < n else ""
        if in_quote is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in quote_chars:
            in_quote = ch
            i += 1
            continue

        if language in HASH_LINE_LANGS and ch == "#":
            return line[i + 1 :], False
        if language in SLASH_COMMENT_LANGS:
            if ch == "/" and nxt == "/":
                return line[i + 2 :], False
            if ch == "/" and nxt == "*":
                end_idx = line.find("*/", i + 2)
                if end_idx != -1:
                    return line[i + 2 : end_idx], False
                return line[i + 2 :], True
        i += 1

    return None, False


def detect_debt_markers(text: str, language: str, rel_file: str) -> List[Dict[str, Any]]:
    """Extract TODO/FIXME/HACK/XXX/DEPRECATED markers from comments with line numbers."""
    markers: List[Dict[str, Any]] = []
    in_block = False

    for idx, line in enumerate(text.splitlines(), start=1):
        comment_text, in_block = _extract_comment_text(line, language, in_block)
        if comment_text is None:
            continue

        m = DEBT_RE.search(comment_text)
        if m:
            markers.append(
                {
                    "file": rel_file,
                    "line": idx,
                    "marker": m.group(1),
                    "text": (m.group(2) or "").strip()[:100],
                }
            )
    return markers


def normalized_content_hash(text: str) -> Optional[Tuple[str, int]]:
    """Compute SHA-256 of normalized non-trivial file contents (>= 5 non-empty lines)."""
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").splitlines()]
    non_empty = [ln for ln in lines if ln.strip()]
    if len(non_empty) < 5:
        return None
    normalized = "\n".join(non_empty)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest(), len(non_empty)


def scan_directory(
    root: Path,
    max_file_lines: int = 400,
    max_func_lines: int = 60,
    max_depth: int = 5,
    top: int = 15,
    exclude: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Walk root directory and compute codebase health metrics."""
    exclude_patterns = list(exclude or [])
    lang_stats: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"files": 0, "code": 0, "comment": 0, "blank": 0}
    )

    oversized_files: List[Dict[str, Any]] = []
    long_functions: List[Dict[str, Any]] = []
    deep_nesting: List[Dict[str, Any]] = []
    commented_blocks: List[Dict[str, Any]] = []
    debt_markers: List[Dict[str, Any]] = []
    debt_counts: Counter = Counter()
    hash_groups: Dict[Tuple[str, int], List[str]] = defaultdict(list)

    total_files = 0
    total_code = 0
    total_comment = 0
    total_blank = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dir_rel = Path(dirpath).relative_to(root)
        dirnames[:] = sorted(
            d for d in dirnames if not is_excluded(dir_rel / d, exclude_patterns, is_dir=True)
        )

        for filename in sorted(filenames):
            file_path = Path(dirpath) / filename
            rel_path = file_path.relative_to(root)
            if is_excluded(rel_path, exclude_patterns, is_dir=False):
                continue

            ext = file_path.suffix.lower()
            language = EXT_LANGUAGE.get(ext)
            if language is None or is_binary_file(file_path):
                continue

            try:
                text = file_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue

            rel_str = rel_path.as_posix()
            code, comment, blank = count_lines(text, language)
            total_lines = code + comment + blank

            total_files += 1
            total_code += code
            total_comment += comment
            total_blank += blank

            bucket = lang_stats[language]
            bucket["files"] += 1
            bucket["code"] += code
            bucket["comment"] += comment
            bucket["blank"] += blank

            if code > max_file_lines:
                oversized_files.append(
                    {
                        "file": rel_str,
                        "language": language,
                        "code_lines": code,
                        "total_lines": total_lines,
                    }
                )

            funcs: List[Dict[str, Any]] = []
            if language == "Python":
                funcs = analyze_python_functions(text, rel_str)
            elif language in BRACE_LANGS:
                funcs = analyze_brace_functions(text, language, rel_str)

            for fn in funcs:
                if fn["lines"] > max_func_lines:
                    long_functions.append(fn)
                if fn["max_depth"] > max_depth:
                    deep_nesting.append(fn)

            commented_blocks.extend(detect_commented_out_blocks(text, language, rel_str))

            markers = detect_debt_markers(text, language, rel_str)
            for mk in markers:
                debt_counts[mk["marker"]] += 1
            debt_markers.extend(markers)

            hashed = normalized_content_hash(text)
            if hashed is not None:
                hash_groups[hashed].append(rel_str)

    oversized_files.sort(key=lambda x: x["code_lines"], reverse=True)
    long_functions.sort(key=lambda x: x["lines"], reverse=True)
    deep_nesting.sort(key=lambda x: (x["max_depth"], x["lines"]), reverse=True)
    commented_blocks.sort(key=lambda x: x["line_count"], reverse=True)

    duplicate_files = [
        {"hash": h[:12], "line_count": line_cnt, "files": sorted(files)}
        for (h, line_cnt), files in hash_groups.items()
        if len(files) > 1
    ]
    duplicate_files.sort(key=lambda x: (len(x["files"]), x["line_count"]), reverse=True)

    limit = top if top > 0 else None

    return {
        "summary": {
            "root": str(root.resolve()),
            "total_files": total_files,
            "total_lines": total_code + total_comment + total_blank,
            "total_code_lines": total_code,
            "total_comment_lines": total_comment,
            "total_blank_lines": total_blank,
            "languages": dict(
                sorted(lang_stats.items(), key=lambda kv: kv[1]["code"], reverse=True)
            ),
            "thresholds": {
                "max_file_lines": max_file_lines,
                "max_func_lines": max_func_lines,
                "max_depth": max_depth,
            },
        },
        "oversized_files": oversized_files[:limit],
        "long_functions": long_functions[:limit],
        "deep_nesting": deep_nesting[:limit],
        "commented_out_blocks": commented_blocks[:limit],
        "duplicate_files": duplicate_files[:limit],
        "debt_summary": dict(debt_counts),
        "debt_markers": debt_markers[:limit],
    }


def format_markdown(report: Dict[str, Any]) -> str:
    """Render scan report as readable Markdown tables."""
    s = report["summary"]
    t = s["thresholds"]
    lines: List[str] = [
        "# Codebase Audit Scan",
        "",
        f"- **Root**: `{s['root']}`",
        f"- **Source files**: {s['total_files']}",
        f"- **Lines**: {s['total_lines']} total ({s['total_code_lines']} code, {s['total_comment_lines']} comment, {s['total_blank_lines']} blank)",
        "",
        "## Language Breakdown",
        "",
        "| Language | Files | Code LOC | Comment LOC | Blank LOC |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for lang, st in s["languages"].items():
        lines.append(
            f"| {lang} | {st['files']} | {st['code']} | {st['comment']} | {st['blank']} |"
        )
    if not s["languages"]:
        lines.append("| (none) | 0 | 0 | 0 | 0 |")

    lines.extend(["", f"## Oversized Files (> {t['max_file_lines']} code LOC)", ""])
    if report["oversized_files"]:
        lines.append("| File | Language | Code LOC | Total LOC |")
        lines.append("| :--- | :--- | ---: | ---: |")
        for item in report["oversized_files"]:
            lines.append(
                f"| `{item['file']}` | {item['language']} | {item['code_lines']} | {item['total_lines']} |"
            )
    else:
        lines.append("None detected.")

    lines.extend(["", f"## Long Functions (> {t['max_func_lines']} lines)", ""])
    if report["long_functions"]:
        lines.append("| Location | Function | Lines | Max Depth | Complexity |")
        lines.append("| :--- | :--- | ---: | ---: | ---: |")
        for fn in report["long_functions"]:
            lines.append(
                f"| `{fn['file']}:{fn['line']}` | `{fn['name']}` | {fn['lines']} | {fn['max_depth']} | {fn['complexity']} |"
            )
    else:
        lines.append("None detected.")

    lines.extend(["", f"## Deeply Nested Functions (> depth {t['max_depth']})", ""])
    if report["deep_nesting"]:
        lines.append("| Location | Function | Max Depth | Lines | Complexity |")
        lines.append("| :--- | :--- | ---: | ---: | ---: |")
        for fn in report["deep_nesting"]:
            lines.append(
                f"| `{fn['file']}:{fn['line']}` | `{fn['name']}` | {fn['max_depth']} | {fn['lines']} | {fn['complexity']} |"
            )
    else:
        lines.append("None detected.")

    lines.extend(["", "## Commented-Out Code Blocks", ""])
    if report["commented_out_blocks"]:
        lines.append("| Location | Lines | Preview |")
        lines.append("| :--- | ---: | :--- |")
        for blk in report["commented_out_blocks"]:
            preview = blk["preview"].replace("|", "\\|")
            lines.append(
                f"| `{blk['file']}:{blk['start_line']}-{blk['end_line']}` | {blk['line_count']} | `{preview}` |"
            )
    else:
        lines.append("None detected.")

    lines.extend(["", "## Exact Duplicate Files", ""])
    if report["duplicate_files"]:
        lines.append("| Hash | Non-Empty Lines | Files |")
        lines.append("| :--- | ---: | :--- |")
        for grp in report["duplicate_files"]:
            files_str = ", ".join(f"`{f}`" for f in grp["files"])
            lines.append(f"| `{grp['hash']}` | {grp['line_count']} | {files_str} |")
    else:
        lines.append("None detected.")

    lines.extend(["", "## Technical Debt Markers", ""])
    if report["debt_summary"]:
        summary_str = ", ".join(f"{k}: {v}" for k, v in sorted(report["debt_summary"].items()))
        lines.append(f"**Counts**: {summary_str}")
        lines.append("")
        lines.append("| Location | Marker | Note |")
        lines.append("| :--- | :--- | :--- |")
        for mk in report["debt_markers"]:
            note = mk["text"].replace("|", "\\|")
            lines.append(f"| `{mk['file']}:{mk['line']}` | `{mk['marker']}` | {note} |")
    else:
        lines.append("None detected.")

    return "\n".join(lines) + "\n"


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only codebase metrics, complexity, and bloat scanner."
    )
    parser.add_argument("path", nargs="?", default=".", help="Target directory to scan (default: .)")
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown)",
    )
    parser.add_argument(
        "--max-file-lines",
        type=int,
        default=400,
        help="Flag files exceeding this many code lines (default: 400)",
    )
    parser.add_argument(
        "--max-func-lines",
        type=int,
        default=60,
        help="Flag functions exceeding this many lines (default: 60)",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=5,
        help="Flag functions exceeding this nesting depth (default: 5)",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=15,
        help="Maximum items per finding list (0 for unlimited, default: 15)",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Additional directory/file glob patterns to exclude (repeatable)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    target = Path(args.path)
    if not target.exists():
        print(f"Error: path does not exist: {target}", file=sys.stderr)
        return 2
    if not target.is_dir():
        print(f"Error: path is not a directory: {target}", file=sys.stderr)
        return 2

    report = scan_directory(
        root=target,
        max_file_lines=args.max_file_lines,
        max_func_lines=args.max_func_lines,
        max_depth=args.max_depth,
        top=args.top,
        exclude=args.exclude,
    )
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(format_markdown(report), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
