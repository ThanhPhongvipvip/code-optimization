# Performance Optimization Patterns (Track B — Critical 3%)

Apply these only after Step 3 profiling confirms the target layer is a dominant
bottleneck. Ordered from **highest real-world leverage** to **lowest**.

## 1. Network, Assets & Caching (Highest Leverage)

- **Add caching at the right boundary**: HTTP `Cache-Control` / ETags for static & read-heavy responses; short-TTL Redis/app cache for expensive repeated reads with clear invalidation keys.
- **Cut network round trips**: Combine chatty sequential API calls into coarse-grained batch endpoints; drop unused payload fields; preload critical assets.
- **Compress & shrink payloads**: Enable gzip/brotli responses, minify/tree-shake JS/CSS bundles, and resize/compress oversized images before optimizing server CPU microseconds.

## 2. Database & I/O Efficiency

- **Eliminate N+1 queries**: Fetch related records in bulk (`WHERE id IN (...)`, SQL `JOIN`, ORM `select_related`/`prefetch_related`, or DataLoader batching) instead of querying per item inside a loop.
- **Index slow filter/join columns**: Verify query plans with `EXPLAIN ANALYZE` before rewriting application code.
- **Project only needed columns**: Select explicit columns instead of `SELECT *` when tables carry large blobs or wide text columns.
- **Stream & paginate large payloads**: Use cursor pagination, generators, or file/HTTP streams (`fs.createReadStream`, Python chunked iteration, `bufio.Scanner`) instead of loading multi-megabyte datasets into RAM.
- **Reuse clients & pools**: Share HTTP sessions, DB connection pools, and SDK clients across requests.

## 3. Bounded Concurrency & Async

- **Parallelize independent I/O**: Replace sequential `for ... await fetch(...)` loops with bounded concurrency (`Promise.all` over chunks / `p-limit`, Python `asyncio.Semaphore` + `gather`/`TaskGroup`, Go `errgroup.SetLimit`).
- **Always bound fan-out**: Unbounded `Promise.all(10000_items)` exhausts sockets, DB pools, and memory—cap concurrency explicitly (e.g., 5–20 workers).

## 4. Data Structures & Algorithmic Complexity (When N Is Actually Large)

Start by choosing the right data structure (`Array` for index access vs. `HashMap`/`Set` for $O(1)$ lookup vs. `Deque` for queues vs. `Heap` for Top-K)—see [language-optimizations.md](./language-optimizations.md) for the full selection matrix and language-specific idioms (Python vectorization, Java Stream API, JS Event Loop, C++ STL/move).

Only rewrite an algorithm when profiling or production input size $N$ shows asymptotic growth matters (a simple $O(n^2)$ check on $N = 15$ items is often faster and clearer than building a hash index):
- **Replace $O(n^2)$ membership/join scans with $O(1)$ lookups**:
  ```python
  # Before: O(N * M)
  active = [u for u in users if any(b.user_id == u.id for b in banned)]

  # After: O(N + M)
  banned_ids = {b.user_id for b in banned}
  active = [u for u in users if u.id not in banned_ids]
  ```
- **Hoist loop invariants**: Move `re.compile`, config parsing, and invariant lookups outside hot loops.
- **Partial selection**: Use `min`/`max` or `heapq.nlargest` ($O(n \log k)$) instead of sorting the entire collection ($O(n \log n)$) for top-K queries.

## 5. Memory & Allocation Hygiene (Profiled Hot Loops & Leaks)

- **Eliminate redundant copies & temporary churn**: Pass references/views instead of deep-copying, use move semantics (`std::move`) in C++, avoid quadratic string/array copying (`"".join(parts)`, `strings.Builder`, `StringBuilder`, `Vec::with_capacity`), and pre-size buffers when capacity is known.
- **Prevent leaks & stream large datasets**: Prefer RAII / smart pointers (`std::unique_ptr`, `std::shared_ptr`), close handles via context managers (`with` / `try-with-resources`), and stream via generators/iterators rather than materializing entire large datasets in RAM.
- **Bound caches**: Use explicit `maxsize` + TTL (`functools.lru_cache(maxsize=...)`, bounded LRU maps) so caches cannot leak memory.

## 6. Keep vs. Revert Decision Table

Use this gate in **Step 6 (Re-profile)** after comparing `profile_check.py bench --compare`:

| Measured Verdict | Readability Impact | Decision |
| :--- | :--- | :--- |
| **`IMPROVED`** (e.g., $\ge 10\%$ gain or massive-scale CPU/memory savings) | Neutral or cleaner | **Keep** |
| **`IMPROVED`** | More complex / harder to read | **Keep only if** benchmark justifies complexity AND document *why* with inline metric comment; otherwise simplify |
| **`MARGINAL`** ($0\% \le \text{gain} < 10\%$ on standard paths) | Cleaner or unchanged | **Keep** |
| **`MARGINAL`** | Harder to read / added boilerplate | **Revert** — simplicity wins (97% rule) |
| **`REGRESSION`** ($\text{gain} < 0\%$) | Any | **Revert immediately** |
