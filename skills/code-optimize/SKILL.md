---
name: code-optimize
description: >-
  Clarity-first code refactoring and profiler-driven performance optimization.
  Applies the 97% vs. 3% rule: simplify code for readability by default, and only
  optimize performance through the 6-step scientific loop (Run -> Right -> Profile ->
  Use when the user asks to "optimize code", "fix performance bottleneck",
  "profile and speed up", "refactor for readability", "fix memory leak",
  "optimize data structure", "unblock event loop", "tối ưu code",
  "tối ưu hiệu năng", "tìm bottleneck", "tối ưu bộ nhớ", "tối ưu vòng lặp",
  "cấu trúc dữ liệu", or "clean và refactor code".
---

# Clarity-First Refactoring & Profiler-Driven Optimization

> *"We should forget about small efficiencies, say about 97% of the time: premature
> optimization is the root of all evil. Yet we should not pass up our opportunities
> in that critical 3%."* — Donald Knuth

A good developer knows how to write fast code; an experienced engineer knows **when
to optimize and when NOT to**. Because code is read and maintained by humans far
more often than it runs in a hot loop, **clarity, correctness, and maintainability
win by default** over unmeasured micro-optimizations.

## Philosophy: Separate the 97% from the 3%

| Track | When to Use | Goal | Rule |
| :--- | :--- | :--- | :--- |
| **Track A — Readability & Simplicity (97% Default)** | Everyday cleanup, complex/nested hotspots, hard-to-read functions | Make code obvious, flat, and easy to change without changing behavior | Never sacrifice clarity for cleverness or speculative speed |
| **Track B — Performance Optimization (Critical 3%)** | User reports slowness, failing SLA/latency budget, high CPU/RAM/DB bill, or massive-scale hot path | Measurably speed up or reduce resources on a **proven** bottleneck | Must follow the 6-step loop below—never guess ("thầy bói xem voi") |

### Push-Back / Gate Rule (Prevent Premature Optimization)

When asked to *"make this code faster"* on a cold path or without evidence of a
performance problem:
1. Do **not** immediately obfuscate clean code with manual loops, bit-tricks, or speculative caches.
2. Explain the readability vs. performance trade-off briefly, recommend **Track A** readability cleanup first, or run a profiler/benchmark (`profile_check.py`) to test whether a real bottleneck exists before adding complexity.

---

## Track A — Readability & Simplicity Refactoring (97% Default)

Apply behavior-preserving patterns from [refactoring-patterns.md](./references/refactoring-patterns.md)
on complexity hotspots surfaced by `code-audit` or requested files:

1. **Lock down tests first** (or add minimal characterization tests if coverage is missing).
2. **Simplify control flow**: Flatten deep nesting with guard clauses; replace long `if/elif` or `switch` chains with lookup tables.
3. **Right-size abstractions**: Apply Rule of Three (extract only at 3+ genuine repetitions) and collapse single-use pass-through wrappers.
4. **Separate pure logic from I/O**: Keep business rules pure and easy to test; isolate side effects at boundaries.
5. **Undo harmful micro-optimizations**: Replace unreadable manual micro-tweaks on non-hot paths with idiomatic, clear code.
6. Run linter, typecheck, and tests after the pass.

---

## Track B — The 6-Step Scientific Performance Loop (Critical 3%)

Execute these six steps strictly in order. Never skip directly to Step 4.

### Step 1 — Make It Run (*Chạy được*)
Confirm the target app, service, or script builds, starts, and executes cleanly end-to-end.

### Step 2 — Make It Right (*Chạy đúng*)
Run the existing test suite (or write minimal characterization tests covering inputs, edge cases, and expected errors). **Correctness always precedes speed**—a fast wrong answer is worthless.

### Step 3 — Profile End-to-End (No Guessing)
Use [profiling-and-bottlenecks.md](./references/profiling-and-bottlenecks.md) to inspect the **entire system pyramid** (Network/Assets/Caching → DB/I/O → Algorithms → CPU) rather than guessing at code syntax:

```bash
# Measure command baseline latency and save baseline.json
python3 skills/code-optimize/scripts/profile_check.py bench --cmd "<command>" --runs 5 --save /tmp/baseline.json

# Profile Python script CPU hotspots (cProfile)
python3 skills/code-optimize/scripts/profile_check.py py-profile <script.py> --top 15

# Profile Python script peak memory & retained allocation lines (tracemalloc)
python3 skills/code-optimize/scripts/profile_check.py py-mem <script.py> --top 15
```

**Bottleneck Share Check (Amdahl's Law)**: Estimate what percentage of total latency the target component actually consumes. If a layer accounts for only 25ms out of a 2,000ms request (e.g., rewriting ORM calls when uncached assets or N+1 network requests dominate), **do not rewrite that layer**—target the dominant bottleneck instead.

### Step 4 — Optimize Only the Confirmed Bottleneck
Apply the highest-leverage fix from [performance-patterns.md](./references/performance-patterns.md),
and consult [language-optimizations.md](./references/language-optimizations.md) for
data-structure selection and stack-specific techniques (Python, JS/TS, Java, C++, Go, Rust):
1. Network, HTTP/Asset bundling, and Caching
2. Database queries, N+1 elimination, indexes, and I/O streaming
3. Bounded concurrency & Event Loop responsiveness
4. Data structures & algorithmic complexity ($O(n^2) \to O(n)$) when $N$ is genuinely large
5. Memory discipline, eliminating redundant copies/leaks, and CPU hot-loop tuning (last resort)

If an optimization makes code less obvious, add a concise inline comment stating **why** and citing the measured bottleneck.

### Step 5 — Re-Verify Run & Right
Re-run the full test suite, typechecker, linter, and edge-case checks to guarantee zero behavioral regression.

### Step 6 — Re-Profile & Keep-or-Revert Gate
Re-run the exact same profiler or benchmark against the saved baseline:

```bash
python3 skills/code-optimize/scripts/profile_check.py bench --cmd "<command>" --runs 5 --compare /tmp/baseline.json
```

Present a before/after verification table (`Metric`, `Before`, `After`, `Delta`, `Readability Impact`).

**Hard Revert Rule**: If measured improvement is negligible (e.g., `< 10%` on a non-massive-scale path, verdict `MARGINAL` or `REGRESSION`) **and** code readability/maintainability worsened, **revert the optimization** and keep the simpler code.
