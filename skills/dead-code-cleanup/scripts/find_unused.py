#!/usr/bin/env python3
"""Read-only multi-language dead code dry-run scanner.

Zero external dependencies; supports Python 3.8+.
Reports confidence-tiered candidates (Tier 1, Tier 2, Tier 3) without modifying files.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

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
JS_EXTS: Tuple[str, ...] = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")

TEXT_REF_EXTS: Set[str] = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".sh",
    ".bash",
    ".zsh",
    ".xml",
    ".html",
    ".vue",
    ".svelte",
    ".css",
    ".scss",
    ".gradle",
}

TEXT_REF_FILENAMES: Set[str] = {
    "Dockerfile",
    "Makefile",
    "justfile",
    "Procfile",
    "Jenkinsfile",
}

JS_ENTRYPOINT_STEMS: Set[str] = {
    "index",
    "main",
    "app",
    "server",
    "cli",
    "entry",
    "setup",
    "layout",
    "page",
    "route",
    "loading",
    "error",
    "middleware",
}

JS_ENTRYPOINT_DIRS: Set[str] = {
    "pages",
    "app",
    "routes",
    "api",
    "bin",
    "scripts",
    "migrations",
    "seeds",
    "fixtures",
    "public",
    "__tests__",
    "__mocks__",
}

TEST_DIR_NAMES: Set[str] = {"tests", "test", "__tests__", "__mocks__", "spec", "specs", "e2e"}

COMMENT_NOQA_RE = re.compile(r"#\s*(?:noqa|pylint:\s*disable|pyright:\s*ignore|type:\s*ignore)")
ESLINT_DISABLE_RE = re.compile(r"eslint-disable")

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
WORD_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")

JS_NAMED_IMPORT_RE = re.compile(
    r"(?m)^[ \t]*import\s+(?:type\s+)?(?:([A-Za-z_$][\w$]*)\s*,\s*)?\{([^}]*)\}\s*from\s*['\"]([^'\"]+)['\"]\s*;?"
)
JS_DEFAULT_IMPORT_RE = re.compile(
    r"(?m)^[ \t]*import\s+(?:type\s+)?([A-Za-z_$][\w$]*)\s+from\s*['\"]([^'\"]+)['\"]\s*;?"
)
JS_SPECIFIER_RE = re.compile(
    r"""(?:import|export)\s+[^'";]*?\s+from\s+['"]([^'"]+)['"]"""
    r"""|\bimport\s+['"]([^'"]+)['"]"""
    r"""|\b(?:require|import)\(\s*['"]([^'"]+)['"]\s*\)"""
)


def is_excluded(rel_path: Path, exclude_patterns: Sequence[str], is_dir: bool = False) -> bool:
    """Return True if path matches default exclusions or user exclude patterns."""
    parts = rel_path.parts
    for part in parts:
        if part in DEFAULT_EXCLUDED_DIRS:
            return True
    name = rel_path.name
    if not is_dir and (name in LOCKFILES or any(name.endswith(sfx) for sfx in MINIFIED_SUFFIXES)):
        return True
    rel_posix = rel_path.as_posix()
    for pat in exclude_patterns:
        if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(rel_posix, pat):
            return True
        if any(fnmatch.fnmatch(part, pat) for part in parts):
            return True
    return False


def is_binary_file(file_path: Path) -> bool:
    """Check whether file appears binary via null byte sniffing."""
    try:
        with file_path.open("rb") as fh:
            return b"\x00" in fh.read(4096)
    except OSError:
        return True


def is_test_path(rel_path: Path) -> bool:
    """Heuristically identify test files by directory or filename conventions."""
    parts_lower = {p.lower() for p in rel_path.parts[:-1]}
    if parts_lower & TEST_DIR_NAMES:
        return True
    name = rel_path.name.lower()
    if name.startswith("test_") or name == "conftest.py":
        return True
    if name.endswith(("_test.py", "_test.go")):
        return True
    return any(
        marker in name
        for marker in (".test.", ".spec.", ".stories.", ".story.", ".cy.", ".e2e.")
    )


def _extract_python_all(tree: ast.Module) -> Set[str]:
    """Extract statically declared symbol names from module-level __all__."""
    exported: Set[str] = set()
    for node in tree.body:
        target_ok = False
        value_node: Optional[ast.AST] = None
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "__all__":
                    target_ok = True
                    value_node = node.value
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "__all__":
                target_ok = True
                value_node = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "__all__":
                target_ok = True
                value_node = node.value

        if target_ok and isinstance(value_node, (ast.List, ast.Tuple, ast.Set)):
            for elt in value_node.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    exported.add(elt.value)
    return exported


def _collect_python_used_names(subtree: ast.AST) -> Set[str]:
    """Collect identifiers loaded, deleted, or referenced in string annotations."""
    used: Set[str] = set()

    def scan_annotation_node(ann: Optional[ast.AST]) -> None:
        if ann is None:
            return
        for n in ast.walk(ann):
            if isinstance(n, ast.Name):
                used.add(n.id)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                used.update(WORD_RE.findall(n.value))

    for node in ast.walk(subtree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Load, ast.Del)):
            used.add(node.id)
        elif isinstance(node, ast.AnnAssign):
            scan_annotation_node(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scan_annotation_node(node.returns)
            all_args = (
                list(getattr(node.args, "posonlyargs", []))
                + list(node.args.args)
                + list(node.args.kwonlyargs)
            )
            if node.args.vararg:
                all_args.append(node.args.vararg)
            if node.args.kwarg:
                all_args.append(node.args.kwarg)
            for arg in all_args:
                scan_annotation_node(arg.annotation)
        elif isinstance(node, ast.Call):
            # Support typing.cast("TypeName", val) and forward refs in string args
            for arg in node.args[:1]:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    used.update(WORD_RE.findall(arg.value))
    return used


def _line_has_suppression(lines: Sequence[str], start_line: int, end_line: Optional[int]) -> bool:
    """Return True if any line in [start_line, end_line] has a lint suppression comment."""
    end = end_line or start_line
    for ln_no in range(max(1, start_line), min(len(lines), end) + 1):
        if COMMENT_NOQA_RE.search(lines[ln_no - 1]):
            return True
    return False


def _collect_local_scope_data(fn_node: ast.AST) -> Tuple[List[Tuple[str, int]], Set[str]]:
    """Collect (var_name, lineno) assigned directly inside fn_node plus global/nonlocal names."""
    assigned: List[Tuple[str, int]] = []
    ignored_names: Set[str] = set()

    def add_target(tgt: ast.AST, lineno: int) -> None:
        if isinstance(tgt, ast.Name) and isinstance(tgt.ctx, ast.Store):
            assigned.append((tgt.id, lineno))
        elif isinstance(tgt, (ast.Tuple, ast.List)):
            for elt in tgt.elts:
                add_target(elt, lineno)
        elif isinstance(tgt, ast.Starred):
            add_target(tgt.value, lineno)

    def walk_local(stmt: ast.AST) -> None:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and stmt is not fn_node:
            return
        if isinstance(stmt, (ast.Global, ast.Nonlocal)):
            ignored_names.update(stmt.names)
            return
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                add_target(tgt, stmt.lineno)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            add_target(stmt.target, stmt.lineno)
        elif isinstance(stmt, (ast.For, ast.AsyncFor)):
            add_target(stmt.target, stmt.lineno)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            for item in stmt.items:
                if item.optional_vars is not None:
                    add_target(item.optional_vars, stmt.lineno)
        elif isinstance(stmt, ast.NamedExpr):
            add_target(stmt.target, stmt.lineno)

        for child in ast.iter_child_nodes(stmt):
            walk_local(child)

    for child in getattr(fn_node, "body", []):
        walk_local(child)

    return assigned, ignored_names


def analyze_python_file(
    rel_file: str,
    text: str,
    is_test: bool,
) -> Dict[str, Any]:
    """Analyze a single Python file for Tier-1 findings and symbol metadata."""
    findings: List[Dict[str, Any]] = []
    top_level_defs: List[Dict[str, Any]] = []
    referenced_outside_defs: Set[str] = set()
    all_module_tokens: Set[str] = set()

    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {
            "findings": findings,
            "top_level_defs": top_level_defs,
            "same_file_refs": set(),
            "cross_file_tokens": set(WORD_RE.findall(text)),
        }

    lines = text.splitlines()
    exported_all = _extract_python_all(tree)
    module_used_names = _collect_python_used_names(tree)
    is_init = Path(rel_file).name == "__init__.py"

    # Collect AST tokens for cross-file reference lookup (excluding import binding defs)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            all_module_tokens.add(node.id)
        elif isinstance(node, ast.Attribute):
            all_module_tokens.add(node.attr)
        elif isinstance(node, ast.alias):
            for part in node.name.split("."):
                all_module_tokens.add(part)
            if node.asname:
                all_module_tokens.add(node.asname)
        elif isinstance(node, ast.ImportFrom) and node.module:
            for part in node.module.split("."):
                all_module_tokens.add(part)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            all_module_tokens.update(WORD_RE.findall(node.value))

    # Tier 1: Unused imports (module-level & function-level)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if _line_has_suppression(lines, node.lineno, getattr(node, "end_lineno", node.lineno)):
                continue
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if bound in exported_all or is_init:
                    continue
                if bound not in module_used_names:
                    findings.append(
                        {
                            "tier": 1,
                            "category": "unused-import",
                            "file": rel_file,
                            "line": node.lineno,
                            "symbol": bound,
                            "reason": f"Imported module `{alias.name}` (as `{bound}`) is never referenced in this file.",
                        }
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            if _line_has_suppression(lines, node.lineno, getattr(node, "end_lineno", node.lineno)):
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                if bound in exported_all or is_init:
                    continue
                if bound not in module_used_names:
                    findings.append(
                        {
                            "tier": 1,
                            "category": "unused-import",
                            "file": rel_file,
                            "line": node.lineno,
                            "symbol": bound,
                            "reason": f"Imported symbol `{bound}` from `{node.module or '.'}` is never referenced in this file.",
                        }
                    )

    # Tier 1: Unused local variables per function
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        assigned, ignored = _collect_local_scope_data(node)
        if not assigned:
            continue
        fn_used = _collect_python_used_names(node)
        seen_locals: Set[Tuple[str, int]] = set()
        for var_name, lineno in assigned:
            if (var_name, lineno) in seen_locals:
                continue
            seen_locals.add((var_name, lineno))
            if var_name.startswith("_") or var_name in ignored:
                continue
            if _line_has_suppression(lines, lineno, lineno):
                continue
            if var_name not in fn_used:
                findings.append(
                    {
                        "tier": 1,
                        "category": "unused-local",
                        "file": rel_file,
                        "line": lineno,
                        "symbol": var_name,
                        "reason": f"Local variable `{var_name}` in `{node.name}` is assigned but never read.",
                    }
                )

    # Collect top-level unreferenced candidate definitions for Tier 2
    def_spans: List[Tuple[str, int, int]] = []
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            end_ln = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
            def_spans.append((stmt.name, stmt.lineno, end_ln))

            if stmt.decorator_list:
                continue
            if stmt.name == "main" or stmt.name in exported_all:
                continue
            if stmt.name.startswith("__") and stmt.name.endswith("__"):
                continue
            if is_test and (
                stmt.name.startswith(("test_", "Test"))
                or stmt.name in {"setUp", "tearDown", "setUpClass", "tearDownClass"}
            ):
                continue
            top_level_defs.append(
                {
                    "file": rel_file,
                    "line": stmt.lineno,
                    "end_line": end_ln,
                    "symbol": stmt.name,
                    "kind": "class" if isinstance(stmt, ast.ClassDef) else "function",
                    "is_test": is_test,
                }
            )

    # Track same-file references outside a symbol's own body (catches self-only recursion)
    for node in ast.walk(tree):
        lineno = getattr(node, "lineno", None)
        if lineno is None:
            continue
        sym_hit: Optional[str] = None
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            sym_hit = node.id
        elif isinstance(node, ast.Attribute):
            sym_hit = node.attr
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            for word in WORD_RE.findall(node.value):
                for def_name, s_ln, e_ln in def_spans:
                    if word == def_name and not (s_ln <= lineno <= e_ln):
                        referenced_outside_defs.add(word)
            continue

        if sym_hit is not None:
            in_own_def = any(
                def_name == sym_hit and (s_ln <= lineno <= e_ln)
                for def_name, s_ln, e_ln in def_spans
            )
            if not in_own_def:
                referenced_outside_defs.add(sym_hit)

    return {
        "findings": findings,
        "top_level_defs": top_level_defs,
        "same_file_refs": referenced_outside_defs,
        "cross_file_tokens": all_module_tokens,
    }


def _blank_js_comments_preserving_lines(text: str) -> str:
    """Replace JS/TS comments with spaces while preserving line structure."""
    out: List[str] = []
    i = 0
    n = len(text)
    in_quote: Optional[str] = None
    in_line_comment = False
    in_block_comment = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                out.append("\n")
            else:
                out.append(" ")
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                out.append("  ")
                i += 2
                continue
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue

        if in_quote is not None:
            out.append(ch)
            if ch == "\\":
                if i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
            elif ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch == "/" and nxt == "/":
            in_line_comment = True
            out.append("  ")
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            out.append("  ")
            i += 2
            continue
        if ch in ('"', "'", "`"):
            in_quote = ch
        out.append(ch)
        i += 1

    return "".join(out)


def analyze_js_unused_imports(rel_file: str, text: str) -> List[Dict[str, Any]]:
    """Detect unused named/default imports in JS/TS files (Tier 1)."""
    findings: List[Dict[str, Any]] = []
    raw_lines = text.splitlines()
    stripped_text = _blank_js_comments_preserving_lines(text)
    is_jsx = rel_file.endswith((".jsx", ".tsx"))

    import_spans: List[Tuple[int, int]] = []
    candidates: List[Tuple[str, int, str]] = []

    for m in JS_NAMED_IMPORT_RE.finditer(stripped_text):
        import_spans.append((m.start(), m.end()))
        start_line = stripped_text[: m.start()].count("\n") + 1
        end_line = stripped_text[: m.end()].count("\n") + 1
        if any(ESLINT_DISABLE_RE.search(raw_lines[ln - 1]) for ln in range(start_line, min(len(raw_lines), end_line) + 1)):
            continue
        default_ident = m.group(1)
        if default_ident:
            candidates.append((default_ident, start_line, m.group(3)))
        for item in m.group(2).split(","):
            cleaned = re.sub(r"^\s*type\s+", "", item.strip())
            if not cleaned:
                continue
            parts = re.split(r"\s+as\s+", cleaned)
            local_name = parts[-1].strip()
            if re.match(r"^[A-Za-z_$][\w$]*$", local_name):
                candidates.append((local_name, start_line, m.group(3)))

    for m in JS_DEFAULT_IMPORT_RE.finditer(stripped_text):
        # Skip if already captured as default+named
        if any(s <= m.start() < e for s, e in import_spans):
            continue
        import_spans.append((m.start(), m.end()))
        start_line = stripped_text[: m.start()].count("\n") + 1
        if start_line <= len(raw_lines) and ESLINT_DISABLE_RE.search(raw_lines[start_line - 1]):
            continue
        local_name = m.group(1)
        candidates.append((local_name, start_line, m.group(2)))

    if not candidates:
        return findings

    # Build body text with all matched import statements masked out
    body_parts: List[str] = []
    cursor = 0
    for s, e in sorted(import_spans):
        body_parts.append(stripped_text[cursor:s])
        body_parts.append(" " * (e - s))
        cursor = e
    body_parts.append(stripped_text[cursor:])
    body_text = "".join(body_parts)

    for local_name, lineno, source in candidates:
        if is_jsx and local_name == "React":
            continue
        if not re.search(rf"\b{re.escape(local_name)}\b", body_text):
            findings.append(
                {
                    "tier": 1,
                    "category": "unused-import",
                    "file": rel_file,
                    "line": lineno,
                    "symbol": local_name,
                    "reason": f"Imported `{local_name}` from `{source}` is not referenced elsewhere in this file.",
                }
            )
    return findings


def _resolve_js_relative_import(
    importer_rel: Path,
    specifier: str,
    known_files: Set[str],
) -> Optional[str]:
    """Resolve a relative JS/TS import specifier to a known repository file path."""
    raw_target = Path(os.path.normpath((importer_rel.parent / specifier).as_posix()))
    norm_str = raw_target.as_posix()

    candidates: List[str] = [norm_str]
    for ext in JS_EXTS:
        candidates.append(f"{norm_str}{ext}")
    # Support TS ESM imports written as `./foo.js` mapping to `./foo.ts` or `./foo.tsx`
    for js_sfx in (".js", ".jsx", ".mjs", ".cjs"):
        if norm_str.endswith(js_sfx):
            stem = norm_str[: -len(js_sfx)]
            for ts_ext in (".ts", ".tsx", ".mts", ".cts"):
                candidates.append(f"{stem}{ts_ext}")
    for ext in JS_EXTS:
        candidates.append(f"{norm_str}/index{ext}")

    for cand in candidates:
        if cand in known_files:
            return cand
    return None


def _extract_package_json_entry_strings(value: Any) -> Iterable[str]:
    """Recursively yield string values from package.json entrypoint fields."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _extract_package_json_entry_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _extract_package_json_entry_strings(v)


def _is_js_entrypoint(rel_path: Path) -> bool:
    """Return True if a JS/TS file follows standard framework/tooling entrypoint naming."""
    name_lower = rel_path.name.lower()
    if name_lower.endswith(".d.ts"):
        return True
    if ".config." in name_lower or name_lower.startswith("."):
        return True
    if is_test_path(rel_path):
        return True
    stem_base = name_lower.split(".")[0]
    if stem_base in JS_ENTRYPOINT_STEMS:
        return True
    if any(part.lower() in JS_ENTRYPOINT_DIRS for part in rel_path.parts[:-1]):
        return True
    return False


def _looks_like_code_comment(body: str) -> bool:
    """Heuristic check whether a single comment body looks like commented-out code."""
    stripped = URL_RE.sub("", body).strip()
    if not stripped:
        return False
    if stripped.startswith(("@", "*", "-", "•", "#", "NOTE:", "TODO:", "FIXME:", "http")):
        return False
    return any(pat.search(stripped) for pat in CODE_COMMENT_PATTERNS)


def detect_commented_out_blocks(rel_file: str, text: str, ext: str) -> List[Dict[str, Any]]:
    """Detect >=3 contiguous comment lines resembling commented-out code (Tier 1)."""
    if ext in {".py", ".rb", ".sh", ".bash", ".zsh"}:
        prefix = "#"
    elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".c", ".cpp", ".cs", ".php", ".swift"}:
        prefix = "//"
    else:
        return []

    findings: List[Dict[str, Any]] = []
    run: List[Tuple[int, str]] = []

    def flush() -> None:
        if len(run) < 3:
            return
        joined = " ".join(txt for _, txt in run)
        if run[0][0] <= 15 and LICENSE_HINT_RE.search(joined):
            return
        code_hits = sum(1 for _, txt in run if _looks_like_code_comment(txt))
        if code_hits >= max(2, int(len(run) * 0.6)):
            findings.append(
                {
                    "tier": 1,
                    "category": "commented-out-code",
                    "file": rel_file,
                    "line": run[0][0],
                    "symbol": f"lines {run[0][0]}-{run[-1][0]}",
                    "reason": f"Block of {len(run)} commented lines appears to contain dead code (`{run[0][1][:50]}`).",
                }
            )

    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if stripped.startswith(prefix):
            if prefix == "#" and idx == 1 and stripped.startswith("#!"):
                continue
            run.append((idx, stripped[len(prefix) :].strip()))
        else:
            flush()
            run = []

    flush()
    return findings


def _find_json_key_line(text: str, key: str) -> int:
    """Find approximate line number for a dependency key inside package.json."""
    pat = re.compile(rf'"{re.escape(key)}"\s*:')
    for idx, line in enumerate(text.splitlines(), start=1):
        if pat.search(line):
            return idx
    return 1


def scan_unused(
    root: Path,
    tier: int = 3,
    include_tests: bool = False,
    exclude: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Scan root directory for confidence-tiered unused code candidates."""
    exclude_patterns = list(exclude or [])
    findings: List[Dict[str, Any]] = []

    py_files: Dict[str, str] = {}
    js_files: Dict[str, str] = {}
    package_jsons: Dict[str, str] = {}
    non_pkg_ref_chunks: List[str] = []
    non_code_corpus_chunks: List[str] = []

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
            if is_binary_file(file_path):
                continue

            ext = file_path.suffix.lower()
            rel_str = rel_path.as_posix()

            try:
                text = file_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue

            if ext == ".py":
                py_files[rel_str] = text
                findings.extend(detect_commented_out_blocks(rel_str, text, ext))
            elif ext in JS_EXTS:
                js_files[rel_str] = text
                findings.extend(detect_commented_out_blocks(rel_str, text, ext))
            elif ext in {".go", ".rs", ".java", ".kt", ".c", ".cpp", ".cs", ".rb", ".php", ".swift", ".sh"}:
                findings.extend(detect_commented_out_blocks(rel_str, text, ext))

            if filename == "package.json":
                package_jsons[rel_str] = text

            if ext in TEXT_REF_EXTS or filename in TEXT_REF_FILENAMES or ".config." in filename:
                if filename != "package.json":
                    non_pkg_ref_chunks.append(text)
                if ext not in {".py", *JS_EXTS}:
                    non_code_corpus_chunks.append(text)

    # --- Python Analysis ---
    py_analyses: Dict[str, Dict[str, Any]] = {}
    py_cross_file_tokens: Dict[str, Set[str]] = {}
    for rel_str, text in py_files.items():
        res = analyze_python_file(rel_str, text, is_test=is_test_path(Path(rel_str)))
        py_analyses[rel_str] = res
        findings.extend(res["findings"])
        py_cross_file_tokens[rel_str] = res["cross_file_tokens"]

    non_py_word_tokens: Set[str] = set()
    for chunk in non_code_corpus_chunks:
        non_py_word_tokens.update(WORD_RE.findall(chunk))

    if tier >= 2:
        for rel_str, res in py_analyses.items():
            for sym_info in res["top_level_defs"]:
                if sym_info["is_test"] and not include_tests:
                    continue
                sym = sym_info["symbol"]
                if sym in res["same_file_refs"]:
                    continue
                if sym in non_py_word_tokens:
                    continue
                found_other = any(
                    sym in tokens
                    for other_file, tokens in py_cross_file_tokens.items()
                    if other_file != rel_str
                )
                if not found_other:
                    findings.append(
                        {
                            "tier": 2,
                            "category": f"unused-{sym_info['kind']}",
                            "file": rel_str,
                            "line": sym_info["line"],
                            "symbol": sym,
                            "reason": (
                                f"Top-level {sym_info['kind']} `{sym}` has no detected references "
                                "outside its own definition (verify dynamic/external usage)."
                            ),
                        }
                    )

    # --- JS / TS Analysis ---
    known_js_set = set(js_files.keys())
    referenced_js_files: Set[str] = set()
    alias_tails: List[str] = []
    all_js_specifiers: List[str] = []

    for rel_str, text in js_files.items():
        findings.extend(analyze_js_unused_imports(rel_str, text))
        stripped = _blank_js_comments_preserving_lines(text)
        importer_rel = Path(rel_str)
        for m in JS_SPECIFIER_RE.finditer(stripped):
            spec = m.group(1) or m.group(2) or m.group(3)
            if not spec:
                continue
            all_js_specifiers.append(spec)
            if spec.startswith("."):
                resolved = _resolve_js_relative_import(importer_rel, spec, known_js_set)
                if resolved:
                    referenced_js_files.add(resolved)
            elif "/" in spec and not spec.startswith("@types/"):
                # Heuristic support for tsconfig path aliases like `@/utils/foo` or `~/lib/bar`
                cleaned_spec = re.sub(r"^[@~][^/]*/", "", spec)
                alias_tails.append(cleaned_spec)

    # Parse package.json entrypoints & scripts
    non_code_text = "\n".join(non_code_corpus_chunks)
    for pkg_rel, pkg_text in package_jsons.items():
        pkg_dir = Path(pkg_rel).parent
        try:
            pkg_data = json.loads(pkg_text)
        except json.JSONDecodeError:
            continue
        for field in ("main", "module", "types", "typings", "bin", "exports"):
            if field in pkg_data:
                for entry in _extract_package_json_entry_strings(pkg_data[field]):
                    resolved = _resolve_js_relative_import(pkg_dir / "package.json", entry, known_js_set)
                    if resolved:
                        referenced_js_files.add(resolved)

    if tier >= 2 and js_files:
        for rel_str in sorted(js_files.keys()):
            rel_path = Path(rel_str)
            if _is_js_entrypoint(rel_path):
                continue
            if rel_str in referenced_js_files:
                continue
            # Check alias tails or explicit path/stem mentions in non-code/config files
            no_ext = rel_path.with_suffix("").as_posix()
            if any(no_ext.endswith(tail) or f"{no_ext}/index".endswith(tail) for tail in alias_tails):
                continue
            if rel_path.name in non_code_text or no_ext in non_code_text:
                continue
            findings.append(
                {
                    "tier": 2,
                    "category": "orphan-file",
                    "file": rel_str,
                    "line": 1,
                    "symbol": rel_path.name,
                    "reason": "JS/TS module is not imported by any relative path or package.json entrypoint.",
                }
            )

    # --- Tier 3: Unused package.json dependencies ---
    if tier >= 3 and package_jsons:
        non_pkg_code_and_config = "\n".join(non_pkg_ref_chunks)
        dep_sections = {"dependencies", "devDependencies", "peerDependencies", "optionalDependencies"}
        for pkg_rel, pkg_text in sorted(package_jsons.items()):
            try:
                pkg_data = json.loads(pkg_text)
            except json.JSONDecodeError:
                continue
            deps = pkg_data.get("dependencies")
            if not isinstance(deps, dict):
                continue
            non_dep_pkg_blob = json.dumps(
                {k: v for k, v in pkg_data.items() if k not in dep_sections}
            )
            for dep_name in sorted(deps.keys()):
                if dep_name.startswith("@types/"):
                    continue
                used_in_spec = any(
                    spec == dep_name or spec.startswith(f"{dep_name}/")
                    for spec in all_js_specifiers
                )
                if used_in_spec:
                    continue
                if dep_name in non_dep_pkg_blob:
                    continue
                escaped = re.escape(dep_name)
                if re.search(rf"""['"~@]{escaped}(?:['"/]|$)""", non_pkg_code_and_config):
                    continue
                findings.append(
                    {
                        "tier": 3,
                        "category": "unused-dependency",
                        "file": pkg_rel,
                        "line": _find_json_key_line(pkg_text, dep_name),
                        "symbol": dep_name,
                        "reason": (
                            f"Dependency `{dep_name}` in `{pkg_rel}` was not matched in JS/TS imports "
                            "(verify with `knip`/`depcheck` or runtime plugins before removing)."
                        ),
                    }
                )

    filtered = [f for f in findings if f["tier"] <= tier]
    filtered.sort(key=lambda f: (f["tier"], f["file"], f["line"], f["symbol"]))

    by_tier: Dict[str, int] = defaultdict(int)
    for item in filtered:
        by_tier[f"tier_{item['tier']}"] += 1

    return {
        "summary": {
            "root": str(root.resolve()),
            "max_tier": tier,
            "total_findings": len(filtered),
            "counts_by_tier": {
                "tier_1": by_tier["tier_1"],
                "tier_2": by_tier["tier_2"],
                "tier_3": by_tier["tier_3"],
            },
        },
        "findings": filtered,
    }


def format_markdown(report: Dict[str, Any]) -> str:
    """Format dead-code scan report as tiered Markdown tables."""
    s = report["summary"]
    counts = s["counts_by_tier"]
    lines: List[str] = [
        "# Dead Code Dry-Run Report",
        "",
        f"- **Root**: `{s['root']}`",
        f"- **Tier filter**: <= Tier {s['max_tier']}",
        f"- **Findings**: {s['total_findings']} total "
        f"(Tier 1: {counts['tier_1']}, Tier 2: {counts['tier_2']}, Tier 3: {counts['tier_3']})",
    ]

    tier_titles = {
        1: "Tier 1 — Safe Mechanical Candidates",
        2: "Tier 2 — Cross-File Internal Candidates (Verify Before Deleting)",
        3: "Tier 3 — High Blast Radius Candidates (User Approval Required)",
    }

    for t in (1, 2, 3):
        if t > s["max_tier"]:
            continue
        items = [f for f in report["findings"] if f["tier"] == t]
        lines.extend(["", f"## {tier_titles[t]}", ""])
        if not items:
            lines.append("None detected.")
            continue
        lines.append("| Location | Category | Symbol | Details |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for item in items:
            reason = item["reason"].replace("|", "\\|")
            lines.append(
                f"| `{item['file']}:{item['line']}` | `{item['category']}` | `{item['symbol']}` | {reason} |"
            )

    return "\n".join(lines) + "\n"


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only dry-run scanner for unused imports, locals, symbols, orphan files, and deps."
    )
    parser.add_argument("path", nargs="?", default=".", help="Target directory to scan (default: .)")
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown)",
    )
    parser.add_argument(
        "--tier",
        type=int,
        choices=(1, 2, 3),
        default=3,
        help="Include findings up to this confidence tier (default: 3)",
    )
    parser.add_argument(
        "--include-tests",
        action="store_true",
        help="Include test files when reporting Tier-2 unreferenced top-level symbols",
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

    report = scan_unused(
        root=target,
        tier=args.tier,
        include_tests=args.include_tests,
        exclude=args.exclude,
    )
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(format_markdown(report), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
