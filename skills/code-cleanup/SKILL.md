---
name: code-cleanup
description: >-
  End-to-end orchestrator to read, audit, clean up dead code, refactor complexity
  hotspots, and optimize performance in a repository with staged verification gates.
  Use when the user asks to "clean up this codebase", "remove unused code and optimize",
  "audit and tidy the repo", "dọn dẹp và tối ưu code", "đọc, clean và tối ưu lại code",
  or "loại bỏ phần thừa trong code".
---

# Code Cleanup & Optimization Orchestrator

Coordinate codebase inspection, safe dead-code removal, structural simplification,
and evidence-based optimization as separate, verified passes so regressions are
isolated and easy to revert.

## Operating Modes

Choose the mode matching the user's request (default to **`safe-auto`** when tests
exist, or **`report-only`** when no test/build safety net exists):

| Mode | Behavior |
| :--- | :--- |
| **`report-only`** | Run Phase 0 and Phase 1 + dry-run dead-code scans only. Deliver a prioritized cleanup/optimization plan without editing files. |
| **`safe-auto`** | Apply verified **Tier 1** (mechanical) and **Tier 2** (internal cross-file) cleanups and safe refactors automatically; ask user confirmation before **Tier 3** deletions (public APIs, routes, dependencies). |
| **`targeted`** | Restrict all phases to a specified directory, module, or `git diff` branch/PR scope while still resolving cross-repo references globally before deleting symbols. |

---

## Phase 0 — Scope & Baseline

1. **Define scope**: Identify target directories, exclusions (generated code, vendor), and mode (`report-only`, `safe-auto`, or `targeted`).
2. **Check VCS state**: Run `git status --short`. If the working tree has unrelated dirty changes, warn the user before editing so cleanup diffs stay cleanly revertible.
3. **Discover verification commands**: Inspect project manifests (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`, `Makefile`, CI workflows) and record the exact test, lint, typecheck, and build commands.
4. **Capture baseline**: Run the verification suite once before making changes and record baseline metrics (test pass count, build status, LOC). See [verification-playbook.md](./references/verification-playbook.md) for stack-specific commands and missing-test protocols.

---

## Phase 1 — Read & Audit

Follow the [code-audit](../code-audit/SKILL.md) skill:

1. Map entrypoints, package boundaries, and framework conventions.
2. Run `scan_codebase.py` on the target scope to gather quantitative metrics without dumping whole files into context.
3. Read only top hotspot modules and boundary interfaces to produce a prioritized **Audit Report**.
4. **Decision Gate**:
   - If running in **`report-only`** mode → stop and present the Audit Report and proposed execution plan.
   - If **no automated tests or build checks exist** → pause and ask the user whether to (a) add lightweight characterization tests first, (b) restrict edits to strictly mechanical Tier-1 cleanups, or (c) stop at the report.

---

## Phase 2 — Dead Code Elimination

Follow the [dead-code-cleanup](../dead-code-cleanup/SKILL.md) skill:

1. Run native ecosystem analyzers (if installed) plus `find_unused.py` in dry-run mode.
2. **Pass 2A (Tier 1)**: Remove verified unused imports, unused locals, unreachable statements, and confirmed commented-out code blocks. Run verification gate.
3. **Pass 2B (Tier 2)**: Cross-check internal functions, classes, and orphan files against the false-positive checklist; delete in small batches, re-run `find_unused.py` to catch newly orphaned imports/helpers, and run verification gate after each batch.
4. **Pass 2C (Tier 3)**: Present high-blast-radius candidates (public exports, routes, unused manifest dependencies, stale flags) for explicit user approval before deleting.

---

## Phase 3 — Simplify & Optimize

Follow the [code-optimize](../code-optimize/SKILL.md) skill (keep edits in a separate pass/commit from Phase 2):

1. **Pass 3A (Readability & Simplicity — 97% Default)**: Apply Track A structural simplification (flatten nesting, collapse single-use wrappers, apply Rule of Three, separate pure logic from I/O, and remove obscure premature micro-optimizations) on top hotspots from Phase 1. Run verification gate.
2. **Pass 3B (Profiler-Driven Performance — Critical 3% Only)**: Execute **only** when the user reported a performance problem or Phase 1/profiling confirmed a real bottleneck. Follow the strict 6-step loop (*Run → Right → Profile end-to-end → Optimize confirmed bottleneck → Verify Right → Re-profile*). Revert if measured gains do not justify added complexity.

---

## Phase 4 — Final Verification & Report

1. Run the full verification suite (linter, typecheck, build, tests) after the final edit.
2. Inspect `git diff --stat` and `git status --short` to ensure no stray temporary files or unintended modifications remain.
3. Present a concise summary covering:
   - **Baseline vs. Final**: Files modified/deleted, net LOC delta.
   - **Dead Code Removed**: Summary by category (imports, locals, internal symbols, orphan files, dependencies).
   - **Refactors & Optimizations**: Key modules simplified and measured performance improvements.
   - **Verification Results**: Exact commands executed and observed pass/fail status.
   - **Remaining Recommendations**: Approved-pending Tier 3 items or low-ROI hotspots intentionally left untouched.
