---
name: code-audit
description: >-
  Read, map, and diagnose a codebase for structural complexity, oversized files,
  deeply nested functions, technical debt, dead-code candidates, and optimization
  opportunities without modifying code. Use when the user asks to "audit this codebase",
  "analyze code health", "map the architecture", "đọc và phân tích code",
  "kiểm tra độ phức tạp và code thừa", or "review tổng thể codebase".
---

# Code Audit & Architecture Diagnostic

Read a codebase efficiently by combining fast quantitative scanning with targeted
inspection of entrypoints and top complexity hotspots. Never read every file blindly
into context when a structured scan can focus attention first.

## Step 1 — Map Topology & Entrypoints

1. Inspect top-level directory layout and package/build manifests (`package.json`,
   `tsconfig.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`, `build.gradle`,
   `Dockerfile`, `Makefile`).
2. Record:
   - Primary runtime/framework(s) and language distribution.
   - Application entrypoints (`main`, `cli`, `server`, `app`, route directories, exported barrels).
   - Automated test, lint, typecheck, and build commands.

## Step 2 — Run Quantitative Scanner

Execute the read-only dry-run scanner from the repository root (or target directory):

```bash
python3 skills/code-audit/scripts/scan_codebase.py <target_path>
```

Useful flags:
- `--format json` for machine-readable output.
- `--max-file-lines 400`, `--max-func-lines 60`, `--max-depth 5` to tune thresholds.
- `--top 15` to adjust how many hotspots appear per section.
- `--exclude <pattern>` to skip additional generated or fixture directories.

(Adjust the script path to the installed skill directory when running from another workspace.)

## Step 3 — Targeted Deep Read

Read only the highest-signal files surfaced by Steps 1–2:
1. Entrypoints and core routing/wiring modules.
2. Top 3–5 oversized files, long functions, or deeply nested hotspots.
3. Duplicate files or modules flagged with concentrated `TODO`/`FIXME` debt.

Look specifically for architectural and runtime smells defined in
[metrics-and-smells.md](./references/metrics-and-smells.md):
- God modules mixing I/O, transport parsing, and domain logic.
- Unnecessary pass-through wrappers or premature abstractions.
- Repeated code blocks or diverging copies of the same helper.
- Likely performance suspects (N+1 queries, nested linear scans, serial `await` loops).
- Critical domain paths lacking test coverage.

## Step 4 — Produce Prioritized Audit Report

Present a concise, actionable report with four sections:

1. **Architecture & Baseline**: Entrypoints, stack summary, language/LOC breakdown, and verified test/build health.
2. **Dead & Redundant Candidates**: Commented-out code blocks, exact duplicate files, and areas to hand off to [dead-code-cleanup](../dead-code-cleanup/SKILL.md).
3. **Complexity & Design Hotspots**: Ranked list (`file:line`, metric, smell, recommended refactor) using the Impact × Risk matrix.
4. **Performance & Coverage Gaps**: Suspected bottlenecks requiring profiling/benchmarking and critical modules needing tests before refactoring.
