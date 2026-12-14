# Code Optimization Skill

A self-contained, cross-platform agent skill for **reading, auditing, dead-code
elimination, clarity-first refactoring, and profiler-driven performance optimization**.
Built with pure Python 3.8+ standard-library scripts so it runs on Linux, macOS, and
Windows without external dependencies.

> **Tiếng Việt:** Skill độc lập, dùng được trên mọi máy (Linux/macOS/Windows, không cần cài thêm thư viện ngoài) giúp agent đọc hiểu kiến trúc, dọn dẹp code thừa theo tầng rủi ro, refactor ưu tiên sự rõ ràng (97%) và tối ưu hiệu năng có đo đạc qua profiler (3%: *Chạy được → Chạy đúng → Đo Profiler → Tối ưu → Kiểm tra lại đúng → Đo lại để giữ hay revert*). Hỗ trợ kích hoạt bằng cả tiếng Việt và tiếng Anh.

---

## Core Principles

1. **Understand Before Editing**: Map entrypoints, manifests, and test/build commands before touching files.
2. **Clarity First (97% vs. 3%)**: Optimize readability and maintainability by default; reserve runtime micro-tuning for the critical ~3% where measurement justifies it.
3. **6-Step Scientific Loop**: *Run → Right → Profile → Optimize → Verify Right → Re-profile*. Revert if measured gains are marginal and readability worsened.
4. **Tiered Dead-Code Safety**: Separate mechanical cleanup (Tier 1) from cross-file internal symbols (Tier 2) and public/dependency changes requiring confirmation (Tier 3).

---

## Skill Layout

```text
code-optimization/
├── SKILL.md                             # Main skill workflow & guardrails
├── README.md                            # Cross-platform install & CLI usage
├── references/
│   ├── verification-playbook.md         # Baseline checks, test discovery & rollback
│   ├── metrics-and-smells.md            # Thresholds, code smells & priority matrix
│   ├── language-tools.md                # Ecosystem dead-code analyzers (JS/TS, Py, Go, Rust, Java)
│   ├── false-positives.md               # Dynamic dispatch, framework & export safeguards
│   ├── refactoring-patterns.md          # Readability refactors & micro-opt anti-patterns
│   ├── profiling-and-bottlenecks.md     # End-to-end bottleneck pyramid & stack profilers
│   ├── performance-patterns.md          # Caching, I/O, concurrency, Big-O & keep/revert gate
│   └── language-optimizations.md        # Data structure matrix & Python/JS/Java/C++/Go/Rust tips
├── scripts/
│   ├── scan_codebase.py                 # Read-only metrics, nesting, duplicate & debt scanner
│   ├── find_unused.py                   # Read-only Tier 1-3 dead-code dry-run scanner
│   └── profile_check.py                 # CLI benchmarker + Python cProfile & tracemalloc helpers
└── tests/
    └── test_scripts.py                  # Automated unittest self-tests
```

---

## Installation (Any Machine)

Copy or clone this directory directly into an agent skill root—no build step required.

### Option A: Global Skill (Available Across All Projects)

**macOS / Linux:**

```bash
git clone <repository-url> ~/.gemini/config/skills/code-optimization
# Or copy a downloaded folder:
cp -R ./code-optimization ~/.gemini/config/skills/code-optimization
```

**Windows (PowerShell):**

```powershell
git clone <repository-url> "$env:USERPROFILE\.gemini\config\skills\code-optimization"
# Or copy a downloaded folder:
Copy-Item -Recurse .\code-optimization "$env:USERPROFILE\.gemini\config\skills\code-optimization"
```

### Option B: Workspace-Shared Skill (Checked Into a Team Repo)

Place the folder inside `<your-project>/.agents/skills/code-optimization` so every
developer cloning that repository gets the skill automatically.

---

## Usage Examples

### Prompting the Agent

- **Full cleanup (English):** `"Audit this codebase, remove verified dead code, simplify complex functions for readability, and verify tests after each pass."`
- **Full cleanup (Vietnamese):** `"Hãy đọc, clean và tối ưu lại code trong repo này, loại bỏ phần thừa không dùng tới và chạy test để verify."`
- **Profiled bottleneck fix:** `"Profile this workflow to find the real bottleneck first, optimize only what measurement justifies, and compare before/after latency."`
- **Dry-run audit only:** `"Audit the src folder and give me a report-only cleanup plan without editing any files."`

### Running Helper Scripts Directly

Use `python3` on Linux/macOS (or `python` / `py -3` on Windows) from the skill folder:

```bash
# 1. Audit codebase structure, file sizes, long functions, deep nesting, duplicates
python3 scripts/scan_codebase.py <target_project_path>

# 2. Dry-run scan for Tier 1-3 unused imports, locals, functions, orphan files, and deps
python3 scripts/find_unused.py <target_project_path>

# 3. Benchmark baseline before optimizing (Step 3) and compare after optimizing (Step 6)
python3 scripts/profile_check.py bench --cmd "python3 app.py" --runs 5 --save baseline.json
python3 scripts/profile_check.py bench --cmd "python3 app.py" --runs 5 --compare baseline.json

# 4. Profile a Python script with cProfile (CPU) or tracemalloc (memory)
python3 scripts/profile_check.py py-profile <path_to_script.py> --top 15
python3 scripts/profile_check.py py-mem <path_to_script.py> --top 15
```

---

## Self-Tests

Run from the root of this skill directory:

```bash
python3 -m unittest discover -s tests -v
```
