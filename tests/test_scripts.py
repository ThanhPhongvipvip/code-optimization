"""Automated verification suite for the code-optimization plugin and scanners."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
SCAN_SCRIPT = REPO_ROOT / "skills" / "code-audit" / "scripts" / "scan_codebase.py"
UNUSED_SCRIPT = REPO_ROOT / "skills" / "dead-code-cleanup" / "scripts" / "find_unused.py"
PROFILE_SCRIPT = REPO_ROOT / "skills" / "code-optimize" / "scripts" / "profile_check.py"

ALLOWED_PLUGIN_FIELDS = {
    "name",
    "displayName",
    "version",
    "description",
    "logo",
    "suggestedPrompts",
    "author",
    "homepage",
    "repository",
    "disabled",
}


def run_cli(script: Path, args: List[str]) -> subprocess.CompletedProcess:
    """Execute a plugin Python CLI script and capture stdout/stderr."""
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def write_fixture(base: Path, rel_path: str, content: str) -> Path:
    """Create a fixture file inside a temporary directory."""
    target = base / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def parse_frontmatter(md_text: str) -> Dict[str, str]:
    """Extract basic YAML frontmatter keys (name, description) from SKILL.md."""
    lines = md_text.splitlines()
    if len(lines) < 3 or lines[0].strip() != "---":
        return {}
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}

    fm: Dict[str, str] = {}
    current_key = ""
    buf: List[str] = []
    for raw in lines[1:end_idx]:
        if re.match(r"^[a-zA-Z0-9_-]+\s*:", raw):
            if current_key:
                fm[current_key] = " ".join(buf).strip()
            key, val = raw.split(":", 1)
            current_key = key.strip()
            cleaned = val.strip()
            buf = [] if cleaned in {">-", "|", ">", "|-"} else [cleaned]
        elif current_key:
            buf.append(raw.strip())
    if current_key:
        fm[current_key] = " ".join(buf).strip()
    return fm


class TestPluginStructure(unittest.TestCase):
    """Validate Antigravity plugin manifest, rules, skills, links, and CLI permissions."""

    def test_plugin_manifest_valid(self) -> None:
        manifest_path = REPO_ROOT / "plugin.json"
        self.assertTrue(manifest_path.is_file(), "plugin.json must exist")
        data = json.loads(manifest_path.read_text(encoding="utf-8"))

        unknown = set(data.keys()) - ALLOWED_PLUGIN_FIELDS
        self.assertEqual(unknown, set(), f"Unsupported plugin.json keys: {unknown}")
        self.assertEqual(data.get("name"), "code-optimization")
        self.assertEqual(data.get("version"), "1.2.0")
        self.assertTrue(data.get("description"))

        logo_rel = data.get("logo", "")
        self.assertTrue(logo_rel, "logo field must be set")
        self.assertTrue((REPO_ROOT / logo_rel).is_file(), "logo asset must exist")

        prompts = data.get("suggestedPrompts", [])
        self.assertTrue(1 <= len(prompts) <= 3, "suggestedPrompts should have 1-3 entries")
        for prompt in prompts:
            self.assertIsInstance(prompt, str)
            self.assertTrue(prompt.strip())

    def test_rules_have_no_frontmatter(self) -> None:
        rules_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(rules_path.is_file(), "rules/AGENTS.md must exist")
        text = rules_path.read_text(encoding="utf-8").lstrip()
        self.assertFalse(text.startswith("---"), "Plugin rules/AGENTS.md must not have YAML frontmatter")

    def test_skills_frontmatter_and_relative_links(self) -> None:
        skills_dir = REPO_ROOT / "skills"
        skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir())
        self.assertGreaterEqual(len(skill_dirs), 4)

        link_re = re.compile(r"\[[^\]]+\]\((\.\.?/[^)#\s]+)\)")
        for sdir in skill_dirs:
            skill_md = sdir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing SKILL.md in {sdir}")
            fm = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
            self.assertEqual(fm.get("name"), sdir.name)
            self.assertRegex(fm.get("name", ""), r"^[a-z0-9-]+$")
            self.assertTrue(fm.get("description"), f"Empty description in {skill_md}")

            md_files = [skill_md]
            refs_dir = sdir / "references"
            if refs_dir.is_dir():
                md_files.extend(refs_dir.glob("*.md"))

            for md_file in md_files:
                content = md_file.read_text(encoding="utf-8")
                for rel_target in link_re.findall(content):
                    resolved = (md_file.parent / rel_target).resolve()
                    self.assertTrue(
                        resolved.exists(),
                        f"Broken relative link `{rel_target}` in {md_file}",
                    )

        lang_ref = REPO_ROOT / "skills" / "code-optimize" / "references" / "language-optimizations.md"
        self.assertTrue(lang_ref.is_file(), "language-optimizations.md must exist")

    def test_scripts_executable_and_help(self) -> None:
        for script in (SCAN_SCRIPT, UNUSED_SCRIPT, PROFILE_SCRIPT):
            self.assertTrue(script.is_file())
            self.assertTrue(os.access(script, os.X_OK), f"{script} must be executable")
            res = run_cli(script, ["--help"])
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("usage:", res.stdout.lower())


class TestScanCodebase(unittest.TestCase):
    """Functional tests for skills/code-audit/scripts/scan_codebase.py."""

    def test_metrics_ignore_vendor_and_detect_hotspots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Ignored directories
            write_fixture(root, "node_modules/pkg/index.js", "const a = 1;\n" * 50)
            write_fixture(root, "__pycache__/mod.py", "x = 1\n")

            # Oversized + long + deeply nested Python file
            deep_py = "\n".join(
                [
                    "def giant_nested(items):",
                    "    total = 0",
                    "    for item in items:",
                    "        if item > 0:",
                    "            if item % 2 == 0:",
                    "                for sub in range(item):",
                    "                    if sub > 1:",
                    "                        if sub < 10:",
                    "                            total += sub",
                    "    return total",
                ]
                + ["x_pad = 1" for _ in range(30)]
            )
            write_fixture(root, "app/heavy.py", deep_py + "\n")

            # Long JS function + debt marker + commented-out code block
            js_lines = ["function longHandler(arr) {"]
            js_lines.extend(f"  const v{i} = {i};" for i in range(25))
            js_lines.append("  // " + "FIXME" + ": replace linear scan")
            js_lines.extend(
                [
                    "  // const legacy = arr.filter(Boolean);",
                    "  // const mapped = legacy.map(x => x * 2);",
                    "  // return mapped.length;",
                    "  return arr.length;",
                    "}",
                ]
            )
            write_fixture(root, "web/handler.js", "\n".join(js_lines) + "\n")

            # Exact duplicate files (>= 5 non-empty lines)
            dup_body = "\n".join(
                [
                    "def shared_helper(val):",
                    "    step_one = val + 1",
                    "    step_two = step_one * 2",
                    "    step_three = step_two - 3",
                    "    return step_three",
                ]
            )
            write_fixture(root, "dup_a.py", dup_body + "\n")
            write_fixture(root, "dup_b.py", dup_body + "   \n")

            res = run_cli(
                SCAN_SCRIPT,
                [
                    str(root),
                    "--format",
                    "json",
                    "--max-file-lines",
                    "25",
                    "--max-func-lines",
                    "15",
                    "--max-depth",
                    "4",
                ],
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            report = json.loads(res.stdout)

            self.assertEqual(report["summary"]["total_files"], 4)
            oversized = {f["file"] for f in report["oversized_files"]}
            self.assertIn("app/heavy.py", oversized)
            self.assertIn("web/handler.js", oversized)

            long_names = {f["name"] for f in report["long_functions"]}
            self.assertIn("longHandler", long_names)

            deep_names = {f["name"] for f in report["deep_nesting"]}
            self.assertIn("giant_nested", deep_names)

            self.assertTrue(report["commented_out_blocks"])
            self.assertEqual(report["debt_summary"].get("FIXME"), 1)
            self.assertEqual(len(report["duplicate_files"]), 1)
            self.assertEqual(report["duplicate_files"][0]["files"], ["dup_a.py", "dup_b.py"])

            md_res = run_cli(SCAN_SCRIPT, [str(root), "--format", "markdown"])
            self.assertEqual(md_res.returncode, 0, md_res.stderr)
            self.assertIn("# Codebase Audit Scan", md_res.stdout)
            self.assertIn("Exact Duplicate Files", md_res.stdout)


class TestFindUnused(unittest.TestCase):
    """Functional tests for skills/dead-code-cleanup/scripts/find_unused.py."""

    def test_python_dead_code_and_false_positive_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_fixture(
                root,
                "pkg/__init__.py",
                "from .api import public_fn\n",
            )
            write_fixture(
                root,
                "pkg/api.py",
                "\n".join(
                    [
                        "import json",
                        "import os  # noqa: F401",
                        "import sys",
                        "from pathlib import Path",
                        "",
                        "__all__ = ['exported_fn']",
                        "",
                        "def route(path):",
                        "    return lambda fn: fn",
                        "",
                        "@route('/health')",
                        "def health_check():",
                        "    return 'ok'",
                        "",
                        "def exported_fn():",
                        "    return Path('.').name",
                        "",
                        "def public_fn():",
                        "    _ignored = 1",
                        "    unused_local = 42",
                        "    used_val = sys.version_info[0]",
                        "    return used_val",
                        "",
                        "def truly_dead_fn():",
                        "    return 99",
                        "",
                        "# dead_a = 1",
                        "# dead_b = dead_a + 2",
                        "# return dead_b",
                    ]
                )
                + "\n",
            )
            write_fixture(
                root,
                "pkg/caller.py",
                "from pkg.api import public_fn\nprint(public_fn())\n",
            )

            res = run_cli(UNUSED_SCRIPT, [str(root), "--format", "json"])
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            findings = data["findings"]
            keys = {(f["tier"], f["category"], f["file"], f["symbol"]) for f in findings}

            # Expected detections
            self.assertIn((1, "unused-import", "pkg/api.py", "json"), keys)
            self.assertIn((1, "unused-local", "pkg/api.py", "unused_local"), keys)
            self.assertIn((2, "unused-function", "pkg/api.py", "truly_dead_fn"), keys)
            self.assertTrue(
                any(f["category"] == "commented-out-code" and f["file"] == "pkg/api.py" for f in findings)
            )

            # Guarded false positives must NOT appear
            symbols_flagged = {(f["file"], f["symbol"]) for f in findings}
            self.assertNotIn(("pkg/__init__.py", "public_fn"), symbols_flagged)
            self.assertNotIn(("pkg/api.py", "os"), symbols_flagged)
            self.assertNotIn(("pkg/api.py", "_ignored"), symbols_flagged)
            self.assertNotIn(("pkg/api.py", "health_check"), symbols_flagged)
            self.assertNotIn(("pkg/api.py", "exported_fn"), symbols_flagged)
            self.assertNotIn(("pkg/api.py", "public_fn"), symbols_flagged)

            # Tier 1 filter excludes Tier 2+
            t1_res = run_cli(UNUSED_SCRIPT, [str(root), "--tier", "1", "--format", "json"])
            self.assertEqual(t1_res.returncode, 0, t1_res.stderr)
            t1_findings = json.loads(t1_res.stdout)["findings"]
            self.assertTrue(all(f["tier"] == 1 for f in t1_findings))

    def test_jsts_dead_code_and_false_positive_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_fixture(
                root,
                "package.json",
                json.dumps(
                    {
                        "name": "sample-web",
                        "main": "src/index.ts",
                        "dependencies": {
                            "used-lib": "^1.0.0",
                            "unused-lib": "^2.0.0",
                        },
                    },
                    indent=2,
                ),
            )
            write_fixture(
                root,
                "src/index.ts",
                "\n".join(
                    [
                        "import './polyfills';",
                        "import { helperUsed, helperUnused } from './utils';",
                        "import { runWidget } from 'used-lib';",
                        "export const out = helperUsed() + runWidget();",
                    ]
                )
                + "\n",
            )
            write_fixture(
                root,
                "src/polyfills.ts",
                "export const poly = true;\n",
            )
            write_fixture(
                root,
                "src/utils.ts",
                "export const helperUsed = () => 1;\nexport const helperUnused = () => 2;\n",
            )
            write_fixture(
                root,
                "src/orphan.ts",
                "export const lonely = () => 'never imported';\n",
            )
            write_fixture(
                root,
                "src/App.tsx",
                "import React from 'react';\nexport const App = () => <div />;\n",
            )
            write_fixture(
                root,
                "src/utils.test.ts",
                "import { helperUsed } from './utils';\nconsole.log(helperUsed());\n",
            )

            res = run_cli(UNUSED_SCRIPT, [str(root), "--format", "json"])
            self.assertEqual(res.returncode, 0, res.stderr)
            findings = json.loads(res.stdout)["findings"]
            keys = {(f["tier"], f["category"], f["file"], f["symbol"]) for f in findings}

            # Expected detections
            self.assertIn((1, "unused-import", "src/index.ts", "helperUnused"), keys)
            self.assertIn((2, "orphan-file", "src/orphan.ts", "orphan.ts"), keys)
            self.assertIn((3, "unused-dependency", "package.json", "unused-lib"), keys)

            # Guarded false positives must NOT appear
            flagged_pairs = {(f["category"], f["file"], f["symbol"]) for f in findings}
            self.assertNotIn(("unused-import", "src/App.tsx", "React"), flagged_pairs)
            self.assertNotIn(("orphan-file", "src/index.ts", "index.ts"), flagged_pairs)
            self.assertNotIn(("orphan-file", "src/polyfills.ts", "polyfills.ts"), flagged_pairs)
            self.assertNotIn(("orphan-file", "src/utils.ts", "utils.ts"), flagged_pairs)
            self.assertNotIn(("orphan-file", "src/utils.test.ts", "utils.test.ts"), flagged_pairs)
            self.assertNotIn(("unused-dependency", "package.json", "used-lib"), flagged_pairs)


class TestProfileCheck(unittest.TestCase):
    """Functional tests for skills/code-optimize/scripts/profile_check.py."""

    def test_bench_save_compare_and_verdicts(self) -> None:
        spec = importlib.util.spec_from_file_location("profile_check", PROFILE_SCRIPT)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Deterministic verdict logic checks
        self.assertEqual(mod.evaluate_comparison(100.0, 80.0, 10.0)["verdict"], "IMPROVED")
        self.assertEqual(mod.evaluate_comparison(100.0, 95.0, 10.0)["verdict"], "MARGINAL")
        self.assertEqual(mod.evaluate_comparison(100.0, 115.0, 10.0)["verdict"], "REGRESSION")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline_file = root / "baseline.json"
            fast_cmd = f'"{sys.executable}" -c "sum(range(1000))"'

            save_res = run_cli(
                PROFILE_SCRIPT,
                ["bench", "--cmd", fast_cmd, "--runs", "3", "--warmup", "1", "--save", str(baseline_file), "--format", "json"],
            )
            self.assertEqual(save_res.returncode, 0, save_res.stderr)
            saved_data = json.loads(save_res.stdout)
            stats = saved_data["stats"]
            self.assertEqual(stats["runs"], 3)
            self.assertLessEqual(stats["min_ms"], stats["median_ms"])
            self.assertLessEqual(stats["median_ms"], stats["max_ms"])
            self.assertTrue(baseline_file.is_file())

            # Compare against deterministic synthetic slow baseline -> IMPROVED
            slow_base = root / "slow_base.json"
            slow_base.write_text(json.dumps({"stats": {"median_ms": 5000.0}}), encoding="utf-8")
            imp_res = run_cli(
                PROFILE_SCRIPT,
                ["bench", "--cmd", fast_cmd, "--runs", "2", "--warmup", "0", "--compare", str(slow_base), "--format", "json"],
            )
            self.assertEqual(imp_res.returncode, 0, imp_res.stderr)
            self.assertEqual(json.loads(imp_res.stdout)["comparison"]["verdict"], "IMPROVED")

            # Compare against deterministic synthetic fast baseline -> REGRESSION
            fast_base = root / "fast_base.json"
            fast_base.write_text(json.dumps({"stats": {"median_ms": 0.0001}}), encoding="utf-8")
            reg_res = run_cli(
                PROFILE_SCRIPT,
                ["bench", "--cmd", fast_cmd, "--runs", "2", "--warmup", "0", "--compare", str(fast_base), "--format", "json"],
            )
            self.assertEqual(reg_res.returncode, 0, reg_res.stderr)
            self.assertEqual(json.loads(reg_res.stdout)["comparison"]["verdict"], "REGRESSION")

    def test_bench_fails_on_nonzero_command(self) -> None:
        fail_cmd = f'"{sys.executable}" -c "import sys; sys.exit(1)"'
        res = run_cli(PROFILE_SCRIPT, ["bench", "--cmd", fail_cmd, "--runs", "2", "--warmup", "1"])
        self.assertEqual(res.returncode, 1)

    def test_py_profile_detects_hotspot_and_isolates_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = write_fixture(
                Path(tmp),
                "work.py",
                "\n".join(
                    [
                        "import sys",
                        "",
                        "def heavy_work(n):",
                        "    total = 0",
                        "    for i in range(n):",
                        "        total += i * i",
                        "    return total",
                        "",
                        "def main():",
                        "    print('noisy stdout from target script')",
                        "    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100000",
                        "    return heavy_work(count)",
                        "",
                        "if __name__ == '__main__':",
                        "    main()",
                    ]
                )
                + "\n",
            )
            json_res = run_cli(
                PROFILE_SCRIPT,
                ["py-profile", str(script), "--top", "10", "--format", "json", "--", "80000"],
            )
            self.assertEqual(json_res.returncode, 0, json_res.stderr)
            payload = json.loads(json_res.stdout)
            fn_names = [item["function"] for item in payload["hotspots"]]
            self.assertIn("heavy_work", fn_names)

            md_res = run_cli(PROFILE_SCRIPT, ["py-profile", str(script), "--sort", "tottime", "--format", "markdown"])
            self.assertEqual(md_res.returncode, 0, md_res.stderr)
            self.assertIn("# Python cProfile Hotspots", md_res.stdout)
            self.assertIn("heavy_work", md_res.stdout)

    def test_py_mem_tracks_peak_and_retained_allocations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = write_fixture(
                Path(tmp),
                "work_mem.py",
                "\n".join(
                    [
                        "import sys",
                        "",
                        "count = int(sys.argv[1]) if len(sys.argv) > 1 else 60000",
                        "print('stdout noise during memory run')",
                        "RETAINED = [i * 2 for i in range(count)]",
                    ]
                )
                + "\n",
            )
            json_res = run_cli(
                PROFILE_SCRIPT,
                ["py-mem", str(script), "--top", "10", "--format", "json", "--", "80000"],
            )
            self.assertEqual(json_res.returncode, 0, json_res.stderr)
            payload = json.loads(json_res.stdout)
            self.assertGreater(payload["current_kb"], 100.0)
            self.assertGreaterEqual(payload["peak_kb"], payload["current_kb"])
            files = [Path(item["file"]).name for item in payload["top_allocations"]]
            self.assertIn("work_mem.py", files)

            md_res = run_cli(PROFILE_SCRIPT, ["py-mem", str(script), "--format", "markdown"])
            self.assertEqual(md_res.returncode, 0, md_res.stderr)
            self.assertIn("# Python Memory Profile (tracemalloc)", md_res.stdout)
            self.assertIn("work_mem.py", md_res.stdout)


if __name__ == "__main__":
    unittest.main()
