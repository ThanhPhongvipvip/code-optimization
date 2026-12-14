# Data Structures & Language-Specific Optimization Playbook

Use this playbook during **Step 4 (Optimize Only the Confirmed Bottleneck)** once
Step 3 profiling proves a data-structure, loop, event-loop, or memory issue.

---

## 1. Data Structure Selection Matrix

Choosing the right data structure often yields an order-of-magnitude speedup without
making code harder to read:

| Structure | Lookup | Insert / Delete | Best Workload | Memory / Cache Trade-Off |
| :--- | :--- | :--- | :--- | :--- |
| **Contiguous Array / `Vec` / `list`** | $O(1)$ by index, $O(n)$ scan | $O(1)$ amortized tail, $O(n)$ middle | Sequential iteration, index access, cache-hot loops | Compact contiguous layout; very CPU-cache friendly |
| **`HashMap` / `HashSet` / `dict` / `set`** | $O(1)$ avg | $O(1)$ avg | Membership checks, joins, deduplication, frequency counting | Higher memory overhead per entry; unordered |
| **`Deque` / `LinkedList`** | $O(n)$ by index | $O(1)$ ends (or cursor node) | FIFO queues, sliding windows (`collections.deque`, `ArrayDeque`) | Pointer-based `LinkedList` suffers poor CPU cache locality—prefer `ArrayDeque`/ring buffers |
| **Binary Heap / `PriorityQueue`** | $O(1)$ peek min/max | $O(\log n)$ | Top-K selection ($O(n \log k)$), event schedulers, Dijkstra | Compact array-backed tree; far cheaper than re-sorting |
| **Sorted Array / `B-Tree` / `Trie`** | $O(\log n)$ or $O(L)$ prefix | $O(\log n)$ (`B-Tree`) / $O(n)$ (array) | Range queries, ordered iteration, autocomplete prefixes | Sorted array + binary search beats trees for static read-mostly data |

---

## 2. Python (Loops, Vectorization & Memory)

- **Prefer C-level builtins & comprehensions over raw loops**: Use `sum`, `any`, `all`, `min`, `max`, `"".join(...)`, and list/dict/generator comprehensions instead of manual accumulation loops.
- **Avoid `O(n^2)` list membership checks**: Convert lookup lists to `set` or `dict` before looping.
- **Vectorize numerical/tabular heavy workloads**: For large arrays or DataFrames, replace pure-Python `for` loops and `df.iterrows()` with **NumPy** vectorized operations or **Pandas** column expressions.
- **Stream large data with generators**: Yield items (`(fn(x) for x in stream)`) instead of materializing huge intermediate lists to keep peak RAM low.
- **Profile before tuning**:
  - CPU hotspots: `python3 skills/code-optimize/scripts/profile_check.py py-profile <script.py>` (`cProfile`).
  - Memory peaks & retained lines: `python3 skills/code-optimize/scripts/profile_check.py py-mem <script.py>` (`tracemalloc`).

---

## 3. JavaScript / TypeScript (Event Loop, Non-Blocking UI & Native APIs)

- **Protect the single-threaded Event Loop**:
  - Never call synchronous I/O (`fs.readFileSync`, `crypto.pbkdf2Sync`) inside active Node.js request handlers.
  - Avoid long synchronous CPU loops (> 50ms Long Tasks) on the browser main thread—they freeze scrolling and input.
- **Offload or chunk heavy work**:
  - Move CPU-heavy parsing, image processing, or crypto into **Web Workers** / Node `worker_threads`.
  - Chunk large UI renders across frames (`requestAnimationFrame` / virtualization) and debounce/throttle high-frequency scroll/resize/input listeners.
- **Use fast native structures & avoid copy churn**:
  - Use `Set`/`Map`, `Math`, and `TypedArray` (`Float64Array`, `Uint8Array`) for dense numeric buffers.
  - Never spread-copy arrays inside loops (`acc = [...acc, item]` in `reduce` turns $O(n)$ into $O(n^2)$ allocations—use `.push()` on a local array or `.map()`).

---

## 4. Java / Kotlin (Stream API, Autoboxing & VisualVM)

- **Stream API with short-circuiting**: Use declarative `.stream()` pipelines with `.filter()`, `.map()`, `.findFirst()`, `.anyMatch()`, and `.limit()` to avoid scanning or allocating unused tail elements.
- **Avoid autoboxing on numeric hot paths**: Prefer `IntStream`, `LongStream`, and `DoubleStream` over `Stream<Integer>` / `List<Integer>` when summing or transforming large primitive datasets.
- **Use `parallelStream()` carefully**: Only apply it to CPU-bound work on large, cleanly splittable collections (`ArrayList`, arrays). Never use it for blocking I/O or small lists because it contends on the shared global `ForkJoinPool`.
- **Pre-size collections & builders**: Initialize `new ArrayList<>(expectedSize)`, `new HashMap<>(capacity)`, and `StringBuilder` inside loops.
- **Profile with VisualVM / JFR**: Inspect CPU self-time, thread blocking, and heap retention/GC pauses using **VisualVM**, Java Flight Recorder, or `async-profiler`.

---

## 5. C++ (Memory Discipline, Move Semantics & STL)

- **Eliminate leaks with RAII & Smart Pointers**: Prefer stack allocation, `std::unique_ptr`, and `std::shared_ptr` over raw `new`/`delete` ownership.
- **Prevent unnecessary deep copies**:
  - Pass read-only parameters by `const T&` or `std::string_view` / `std::span`.
  - Transfer ownership with **`std::move`** and construct in-place via `emplace_back` / `try_emplace`.
- **Pre-allocate capacity**: Call `.reserve(n)` on `std::vector` and `std::unordered_map` before bulk inserts to avoid repeated heap reallocations and rehashing.
- **Leverage STL algorithms & profile**: Prefer `<algorithm>` (`std::sort`, `std::lower_bound`, `std::transform`) over ad-hoc loops, and measure with **`gprof`** (`g++ -pg`), `perf`, or Valgrind (`callgrind` / `massif`).

---

## 6. Go & Rust (Concise Companion Notes)

- **Go**: Pre-allocate slices/maps (`make([]T, 0, n)`, `make(map[K]V, n)`), use `strings.Builder` instead of `+` in loops, apply `sync.Pool` only for verified allocation spikes, and inspect with `go tool pprof`.
- **Rust**: Borrow slices (`&str`, `&[T]`) instead of `.clone()`, use `Vec::with_capacity(n)` and zero-cost iterator chains, and verify with `cargo bench` / `cargo flamegraph`.
