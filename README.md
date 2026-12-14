# Code Optimization Plugin for Antigravity

A multi-language Antigravity plugin built around **clarity-first engineering and
profiler-driven optimization** (*"97% readability vs. 3% proven bottlenecks"*). It
guides the agent to systematically read and map a repository, eliminate verified dead
code, simplify complex hotspots, and optimize performance **only** through a strict
6-step scientific loop: **Run → Right → Profile → Optimize → Verify Right → Re-profile**.

> **Tiếng Việt (Tóm tắt nhanh):** Bộ plugin kết hợp tư duy *"Luận về Optimize Code"* (Tôi Đi Code Dạo: 97% ưu tiên code rõ ràng vs. 3% tối ưu theo vòng lặp 6 bước *Chạy được → Chạy đúng → Đo Profiler → Tối ưu → Kiểm tra lại đúng → Đo lại để giữ hay revert*) cùng *"Nghệ Thuật Tối Ưu Hóa"* (CyberSoft: chọn đúng cấu trúc dữ liệu, chống memory leak/copy thừa, tối ưu vòng lặp Python, Event Loop JS, Stream API Java, bộ nhớ/STL C++). Hỗ trợ trigger tự nhiên bằng cả tiếng Việt và tiếng Anh.

---

## Core Philosophy

1. **Know When NOT to Optimize (97% vs. 3%)**: A good developer knows how to optimize code; an experienced engineer knows when to leave it simple and readable.
2. **No Blind Guessing (*"Thầy bói xem voi"*)**: Inspect the full bottleneck pyramid (Network/Assets/Caching → DB/I/O → Algorithms → CPU) before rewriting code.
3. **Hard Keep-or-Revert Gate**: Re-measure after optimizing. If speed gains are marginal (`< 10%` on standard paths) and code became harder to read, **revert** to the simpler version.

---

## What's Included

| Component | Path | Purpose |
| :--- | :--- | :--- |
| **Plugin Manifest** | `plugin.json` | Antigravity plugin metadata, logo, and starter prompts |
| **Safety Guardrails** | `rules/AGENTS.md` | Always-on rules enforcing clarity-first refactoring, profiling before tuning, dynamic-ref checks, and test gates |
| **Orchestrator Skill** | `skills/code-cleanup/SKILL.md` | End-to-end 5-phase workflow (`report-only`, `safe-auto`, `targeted`) |
| **Audit Skill** | `skills/code-audit/SKILL.md` | Architecture mapping, targeted deep reading, and complexity hotspot diagnostics |
| **Dead Code Skill** | `skills/dead-code-cleanup/SKILL.md` | Tiered unused symbol/file/dependency cleanup with false-positive gate |
| **Optimize Skill** | `skills/code-optimize/SKILL.md` | Track A (97% readability refactoring) + Track B (6-step profiled performance loop) |
| **Audit Scanner** | `skills/code-audit/scripts/scan_codebase.py` | Zero-dependency Python 3.8+ read-only metrics & complexity scanner |
| **Unused Scanner** | `skills/dead-code-cleanup/scripts/find_unused.py` | Zero-dependency Python 3.8+ tiered dead-code dry-run scanner |
| **Profiler & Bench** | `skills/code-optimize/scripts/profile_check.py` | Zero-dependency Python 3.8+ CLI benchmarker (`bench`), `cProfile` CPU hotspot reporter (`py-profile`), & `tracemalloc` memory profiler (`py-mem`) |
| **Stack Playbooks** | `skills/code-optimize/references/language-optimizations.md` | Data structure selection matrix + Python, JS/TS Event Loop, Java Stream API/VisualVM, C++ RAII/move/`gprof`, Go, Rust guides |

---

## Workflow Architecture

```text
  [Phase 0: Scope & Baseline]
     Verify git status, discover lint/typecheck/test/build commands
                |
                v
  [Phase 1: code-audit]
     Map entrypoints + run scan_codebase.py + inspect top hotspots
                |
        (report-only / no tests?) ---> Stop & report plan
                |
                v
  [Phase 2: dead-code-cleanup]
     Native analyzers + find_unused.py -> False-positive gate
       Wave 1 (Tier 1: mechanical)  ---> verify
       Wave 2 (Tier 2: internal)    ---> cascade re-scan -> verify
       Wave 3 (Tier 3: public/deps) ---> confirm with user -> verify
                |
                v
  [Phase 3: code-optimize]
     Pass 3A (97% Default): Readability refactor (guard clauses, Rule of Three) -> verify
     Pass 3B (3% Only, if needed): Run -> Right -> Profile -> Optimize -> Verify -> Re-profile
       (gain < threshold & less readable? ---> Revert)
                |
                v
  [Phase 4: Final Report]
     Full verification suite + git diff --stat + concise before/after summary
```

---

## Installation in Antigravity

Choose one of the following options:

### Option 1: Install Globally (All Workspaces)

```bash
ln -s /home/phongvt/workspace/code-optimization ~/.gemini/config/plugins/code-optimization
```

### Option 2: Install Per-Workspace (Team Shared)

Place or link the directory inside `.agents/plugins/code-optimization` in a project repository.

### Option 3: Register via `plugins.json`

Add the repository path to your workspace or global `plugins.json` configuration.

---

## Usage Examples

### Prompting the Agent

- **Full cleanup (English):** `"Audit this codebase, remove verified dead code, simplify complex functions for readability, and verify tests after each pass."`
- **Full cleanup (Vietnamese):** `"Hãy đọc, clean và tối ưu lại code trong repo này, loại bỏ phần thừa không dùng tới và chạy test để verify."`
- **Profiled performance fix:** `"Profile this service to find the real bottleneck first, optimize only what measurement justifies, and compare before/after latency."`
- **Dry-run audit only:** `"Audit the src/ folder and give me a report-only cleanup plan without editing any files."`

### Running the Built-In CLI Scanners & Profiler Directly

All three scripts require only Python 3.8+ (standard library):

```bash
# 1. Audit codebase structure, file sizes, long functions, deep nesting, duplicates
python3 skills/code-audit/scripts/scan_codebase.py /path/to/repo

# 2. Dry-run scan for Tier 1-3 unused imports, locals, functions, orphan files, and deps
python3 skills/dead-code-cleanup/scripts/find_unused.py /path/to/repo

# 3. Benchmark baseline before optimizing (Step 3) and compare after optimizing (Step 6)
python3 skills/code-optimize/scripts/profile_check.py bench --cmd "python3 app.py" --runs 5 --save /tmp/baseline.json
python3 skills/code-optimize/scripts/profile_check.py bench --cmd "python3 app.py" --runs 5 --compare /tmp/baseline.json

# 4. Profile a Python script with cProfile (CPU) or tracemalloc (memory)
python3 skills/code-optimize/scripts/profile_check.py py-profile /path/to/script.py --top 15
python3 skills/code-optimize/scripts/profile_check.py py-mem /path/to/script.py --top 15
```

---

## Running Plugin Self-Tests

```bash
python3 -m unittest discover -s tests -v
```
