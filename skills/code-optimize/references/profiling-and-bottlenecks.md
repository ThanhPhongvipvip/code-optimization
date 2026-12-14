# Profiling & End-to-End Bottleneck Triage

Never play *"thầy bói xem voi"* (guessing which function is slow by reading syntax).
Measure the real latency breakdown from the outside in before touching code.

## 1. End-to-End Bottleneck Triage Pyramid

Inspect layers from **highest typical latency share** down to **lowest**:

```text
  [Layer 1: Network, Assets & Caching]   <-- Seconds (HTTP waterfalls, uncached assets, no compression)
                 |
  [Layer 2: Database & Disk / API I/O]   <-- 10s–1000s ms (N+1 queries, missing indexes, serial calls)
                 |
  [Layer 3: Algorithms & Data Structures]<-- ms–seconds at large N (O(n^2) loops, full sorts, re-parsing)
                 |
  [Layer 4: Language / CPU Micro-level]  <-- microseconds (syntax tweaks, allocations — rarely the bottleneck)
```

**Classic Trap (ORM vs. Network)**: Switching an ORM to raw SQL when DB access takes 50ms out of a 2,000ms page load saves at most 25ms (~1.2%) while hurting maintainability. Caching, bundling/minifying assets, or cutting redundant network calls can save > 1,300ms (~65%).

## 2. Amdahl's Law Quick Sanity Check

Before writing an optimization, calculate the **upper bound** on total speedup:

$$\text{Max Total Speedup} = \frac{1}{(1 - p)}$$

where $p$ is the fraction of total runtime spent in the code you plan to change:
- If $p = 0.05$ (5% of total time), even making that function infinitely fast only improves total latency by **5.3%**. **Skip it.**
- If $p = 0.70$ (70% of total time), optimizing it can cut total latency up to **3.3x**. **Target it.**

## 3. Profiler & Measurement Commands by Stack

| Stack | Tool / Command | What It Pinpoints |
| :--- | :--- | :--- |
| **Any CLI / Endpoint** | `python3 skills/code-optimize/scripts/profile_check.py bench --cmd "..." --save base.json` | End-to-end wall-clock min/median/p95/max & before/after comparison |
| **Web / Frontend** | Chrome DevTools (`Network` waterfall, `Performance` Long Tasks > 50ms, `Lighthouse`), `vite-bundle-visualizer` / `@next/bundle-analyzer` | Slow HTTP requests, main-thread Event Loop blocking frames, oversized JS/images, missing compression/cache |
| **Node / JS / TS** | `node --cpu-prof app.js`, `npx clinic flame -- node app.js`, `performance.now()` | CPU flamegraphs, Event Loop blocking, slow async spans |
| **Python (CPU)** | `python3 skills/code-optimize/scripts/profile_check.py py-profile script.py`, `python3 -m cProfile -s cumtime`, `py-spy top` | Top `cumtime`/`tottime` functions, expensive pure-Python loops, unexpected repeated calls |
| **Python (Memory)** | `python3 skills/code-optimize/scripts/profile_check.py py-mem script.py`, `tracemalloc` | Live vs. peak RAM and top retained allocation lines |
| **Java / JVM** | **VisualVM**, Java Flight Recorder (`jcmd <pid> JFR.start`), `async-profiler`, JMH (`@Benchmark`) | Allocation hotspots, Stream/boxing overhead, GC pauses, lock contention, CPU frames |
| **C / C++** | `g++ -pg` + **`gprof`**, `perf record`/`perf report`, Valgrind (`--tool=callgrind` / `--tool=massif`) | CPU hotspots, redundant copies, heap leaks & peak memory growth |
| **Go** | `go test -bench=. -benchmem -cpuprofile=cpu.out`, `go tool pprof -http=:0 cpu.out` | ns/op, B/op allocations, hot CPU functions |
| **Rust** | `cargo bench`, `cargo flamegraph` | Microbenchmarks (Criterion) and CPU call stacks |
| **SQL / Database** | Postgres `EXPLAIN (ANALYZE, BUFFERS) ...`, MySQL `EXPLAIN ANALYZE ...`, slow query logs | Sequential scans on large tables, missing indexes, high row estimates, N+1 volume |
