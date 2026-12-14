# Metrics, Code Smells & Prioritization Matrix

Use these baseline thresholds and smell patterns to turn raw scanner output into
high-leverage cleanup and refactoring decisions.

## 1. Quantitative Thresholds

Thresholds are heuristics, not hard laws—generated schemas, lookup tables, or
declarative router files may legitimately exceed line counts.

| Metric | Healthy | Review | Refactor Candidate |
| :--- | :--- | :--- | :--- |
| **File code lines** | <= 250 | 251–400 | > 400 |
| **Function code lines** | <= 40 | 41–60 | > 60 |
| **Control-flow nesting depth** | <= 3 | 4–5 | > 5 |
| **Cyclomatic complexity** | <= 10 | 11–15 | > 15 |
| **Function parameters** | <= 4 | 5–6 | > 6 (use options/config struct) |

## 2. Structural Code Smells

| Smell | Signal | Recommended Action |
| :--- | :--- | :--- |
| **God Module / Class** | > 400 LOC mixing HTTP/CLI parsing, DB queries, and business rules | Split pure domain logic from I/O adapters; keep boundaries thin. |
| **Arrowhead / Pyramid Code** | Nesting depth > 4 due to stacked `if`/`try`/loop conditions | Invert conditions into early-return guard clauses; extract cohesive sub-steps. |
| **Speculative Generality** | Abstract factory/interface/base class with only 1 concrete implementation | Inline or collapse single-use layers unless an explicit extension seam is needed. |
| **Pass-Through Wrapper** | Functions or classes that only forward args to another function | Remove wrapper and call the underlying function directly (unless forming a public API contract). |
| **Copy-Paste Divergence** | Exact duplicate files or nearly identical blocks repeated >= 3 times | Delete exact duplicates; parameterize shared logic only at 3+ real uses (Rule of Three). |
| **Commented-Out Graveyard** | Multi-line commented code blocks left behind "just in case" | Delete after confirming git history preserves older implementations if needed. |
| **Mixed Side Effects** | Pure data transformations interleaved with DB/network calls or `Date.now()` | Extract pure functions so core rules are easy to test without mocks. |

## 3. Impact × Risk Prioritization Matrix

Prioritize work in this order during cleanup waves:

1. **Quick Wins (High/Medium Impact, Low Risk)**
   - Unused imports, unused local variables, commented-out code blocks, exact duplicate helper files.
   - Local guard-clause flattening inside well-tested functions.
2. **Strategic Refactors (High Impact, Medium Risk)**
   - Splitting god functions (> 80 LOC) with test coverage, eliminating N+1 queries, replacing O(n^2) loops with indexed lookups.
3. **Defer or Confirm First (Uncertain ROI / High Risk)**
   - Changing public library exports, deleting unused dependencies or API endpoints, rewriting working legacy code that has zero tests and rarely changes.
