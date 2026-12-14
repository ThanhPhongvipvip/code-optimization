---
name: code-optimization
description: >-
  Read, audit, clean up dead code, simplify complexity hotspots, and optimize
  performance with profiler verification and cross-platform helper scripts.
  Applies the 97% vs. 3% rule: prioritize clarity and maintainability by default,
  remove unused code safely by confidence tiers, and optimize performance only
  through the 6-step scientific loop (Run -> Right -> Profile -> Optimize ->
  Verify Right -> Re-profile). Use when the user asks to "audit this codebase",
  "clean up dead code", "remove unused code and optimize", "refactor for readability",
  "fix performance bottleneck", "đọc, clean và tối ưu lại code", "loại bỏ phần thừa",
  "xóa code thừa", or "tối ưu hiệu năng".
---

# Code Optimization

Read a codebase systematically, remove verified unused code in confidence tiers,
simplify complex hotspots for readability, and optimize only confirmed bottlenecks
backed by profiler measurements.

## Non-Negotiable Guardrails

1. **Map before editing**: Identify architecture, entrypoints, package manifests, and build/test/lint commands before changing any file.
2. **Clarity over premature speed (97% vs. 3%)**: Optimize readability and maintainability by default; never trade clarity for unmeasured micro-optimizations.
3. **Profile before optimizing**: Never guess bottlenecks by reading syntax. Follow *Run -> Right -> Profile -> Optimize the 3% -> Verify Right -> Re-profile*, and revert if measured gains do not justify added complexity.
4. **Verify dynamic and external references**: Never delete code without checking reflection, dependency injection, framework routing, public exports, config files, and CI/build scripts.
5. **Separate passes and gate every wave**: Keep dead-code deletion, readability refactoring, and performance optimization in separate passes; re-run linter, typecheck, build, and tests after each wave and revert immediately on regression.

---

## Operating Modes

Select the mode matching the user's request (default to **`safe-auto`** when tests
exist, or **`report-only`** when no test/build safety net exists):

| Mode | Behavior |
| :--- | :--- |
| **`report-only`** | Run Phase 0, Phase 1 audit, and Phase 2 dry-run dead-code scan only. Deliver a prioritized plan without modifying files. |
| **`safe-auto`** | Apply verified **Tier 1** and **Tier 2** dead-code cleanups and **Track A** readability refactors automatically; require explicit approval for **Tier 3** deletions and **Track B** complexity trade-offs. |
| **`targeted`** | Restrict edits to a specified directory, module, or `git diff` scope while still resolving cross-repo symbol references globally before deleting anything. |
| **`audit-only` / `dead-code-only` / `optimize-only`** | Jump directly to the requested phase while still executing Phase 0 baseline checks and post-edit verification gates. |

> **Script portability**: Run the bundled helpers under `<skill_dir>/scripts/` (the
> `scripts/` folder next to this `SKILL.md`) using `python3` on Linux/macOS or
> `python` / `py -3` on Windows. All three scripts use the Python 3.8+ standard
> library with zero external dependencies.

---

## Phase 0 — Scope & Baseline

1. **Confirm scope & mode**: Identify target paths, exclusions (generated/vendor directories), and operating mode.
2. **Check VCS state**: Run `git status --short`. If the working tree has unrelated dirty changes, warn the user so cleanup diffs stay cleanly revertible.
3. **Discover verification commands**: Inspect project manifests (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`, `build.gradle`, `Makefile`, CI configs) and record exact test, lint, typecheck, and build commands.
4. **Capture baseline**: Run the verification suite once before editing. See [verification-playbook.md](./references/verification-playbook.md) for stack commands, missing-test protocols, and rollback rules.

---

## Phase 1 — Read, Map & Audit

Read efficiently by scanning quantitatively before deep-reading selected files:

1. **Map topology & entrypoints**: Record runtime/framework(s), package boundaries, CLI/server/route entrypoints, and test setup.
2. **Run codebase scanner**:
   ```bash
   python3 <skill_dir>/scripts/scan_codebase.py <target_path>
   ```
   (Supports `--format json`, `--max-file-lines`, `--max-func-lines`, `--max-depth`, `--top`, `--exclude`; see [scan_codebase.py](./scripts/scan_codebase.py).)
3. **Targeted deep read**: Inspect only entrypoints, top 3–5 oversized/nested hotspots, duplicate files, and boundary modules using [metrics-and-smells.md](./references/metrics-and-smells.md).
4. **Decision gate**:
   - In **`report-only`** or **`audit-only`** mode -> stop and present the prioritized Audit Report (Architecture & Baseline, Dead/Redundant Candidates, Complexity Hotspots, Performance Suspects, Test Gaps).
   - If **no automated tests or build checks exist** -> ask the user whether to add minimal characterization tests first, limit changes to mechanical Tier-1 cleanups, or stop at the report.

---

## Phase 2 — Dead Code Elimination

Prune unused code in confidence-ordered passes without breaking dynamic callers:

| Tier | Scope | Policy |
| :--- | :--- | :--- |
| **Tier 1 — Safe Mechanical** | Unused non-side-effect imports, unused locals, unreachable statements, verified commented-out code blocks | Remove directly when compiler/linter agrees; verify tests after batch. |
| **Tier 2 — Cross-File Internal** | Unreferenced internal functions, classes, types, private methods, orphan internal modules | Must pass cross-repo grep + false-positive gate before deletion in small batches. |
| **Tier 3 — High Blast Radius** | Public/exported APIs, HTTP/RPC/CLI handlers, unused manifest dependencies, stale feature flags, infra/config files | **Never delete silently.** Present evidence and ask user confirmation first. |

1. **Run native analyzers first** (if configured in the target project) using [language-tools.md](./references/language-tools.md).
2. **Run built-in dry-run scanner**:
   ```bash
   python3 <skill_dir>/scripts/find_unused.py <target_path>
   ```
   (Supports `--tier 1|2|3`, `--format json`, `--include-tests`, `--exclude`; see [find_unused.py](./scripts/find_unused.py).)
3. **False-positive gate**: Cross-check every Tier 2/3 candidate against [false-positives.md](./references/false-positives.md) (reflection, DI, file-system/decorator routing, `__all__`/`exports`, CI/Docker/Makefiles, side-effect imports). Promote uncertain items to Tier 3.
4. **Cascading deletion & verification**:
   - **Wave 1 (Tier 1)** -> run verification gate.
   - **Wave 2 (Tier 2)** -> delete verified batches (3–10 items), re-run `find_unused.py` to prune newly orphaned imports/helpers, and run verification gate after each batch.
   - **Wave 3 (Tier 3)** -> present candidates with evidence and apply only after explicit user approval.

---

## Phase 3 — Readability Refactoring & Profiled Optimization

Keep Phase 3 edits in a separate pass/commit from Phase 2 deletions.

### Philosophy — Separate the 97% from the 3%

> *"Premature optimization is the root of all evil"* — skip micro-optimizations ~97% of the time and reserve runtime tuning for the critical ~3% where measurement proves an impact.

- **Push-Back / Gate Rule**: When asked to *"make this code faster"* on a cold path without evidence of slowness, explain the readability trade-off, apply **Track A** readability cleanup first, or benchmark/profile first to check whether an actual bottleneck exists before adding complexity.

### Track A — Readability & Simplicity Refactoring (97% Default)

Apply behavior-preserving patterns from [refactoring-patterns.md](./references/refactoring-patterns.md) on complexity hotspots:
- Flatten deep nesting with early-return guard clauses.
- Replace long condition chains with lookup/dispatch tables.
- Apply Rule of Three (extract only at 3+ genuine uses) and collapse single-use wrappers.
- Separate pure domain logic from I/O side effects.
- Remove obscure micro-optimizations on non-hot paths.
- Re-run tests, typecheck, and linter before moving on.

### Track B — The 6-Step Scientific Performance Loop (Critical 3%)

Execute **only** when slowness, SLA latency, scale cost, or memory growth is confirmed, strictly in order:

1. **Make It Run**: Confirm the target app, service, or script builds and runs cleanly.
2. **Make It Right**: Run tests (or add minimal characterization tests) to lock down exact correctness first.
3. **Profile End-to-End**: Inspect the full system pyramid in [profiling-and-bottlenecks.md](./references/profiling-and-bottlenecks.md) (Network/Assets/Caching -> DB/I/O -> Algorithms -> CPU) and check Amdahl's Law so you do not rewrite a minor layer while another dominates. Measure baseline using ecosystem profilers or [profile_check.py](./scripts/profile_check.py):
   ```bash
   python3 <skill_dir>/scripts/profile_check.py bench --cmd "<command>" --runs 5 --save baseline.json
   python3 <skill_dir>/scripts/profile_check.py py-profile <script.py> --top 15
   python3 <skill_dir>/scripts/profile_check.py py-mem <script.py> --top 15
   ```
   (Save temporary baseline files in the OS temp directory or clean them up before finishing.)
4. **Optimize Only the Confirmed Bottleneck**: Apply highest-leverage patterns from [performance-patterns.md](./references/performance-patterns.md) and stack/data-structure guidance from [language-optimizations.md](./references/language-optimizations.md). Document *why* with a brief inline metric comment if clarity decreases.
5. **Re-Verify Run & Right**: Re-run the full test suite, typechecker, and linter to guarantee zero behavioral regression.
6. **Re-Profile & Keep-or-Revert Gate**:
   ```bash
   python3 <skill_dir>/scripts/profile_check.py bench --cmd "<command>" --runs 5 --compare baseline.json
   ```
   Report a before/after table (`Metric`, `Before`, `After`, `Delta`, `Readability Impact`). **Hard Revert Rule**: if measured improvement is `MARGINAL` (`< 10%` on standard paths) or `REGRESSION` and readability worsened, revert and keep the simpler code.

---

## Phase 4 — Final Verification & Report

1. Run the full verification suite (lint, typecheck, build, tests) after the final edit.
2. Check `git status --short` and `git diff --stat` to verify no stray temp files (such as `baseline.json`) or unintended edits remain.
3. Deliver a concise summary: baseline vs. final delta, dead code pruned, refactors/optimizations applied (with before/after measurements for Track B), exact verification command results, and remaining Tier-3 recommendations.
