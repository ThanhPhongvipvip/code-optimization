---
name: dead-code-cleanup
description: >-
  Detect and safely remove unused imports, local variables, unreferenced functions
  or classes, orphan files, commented-out code blocks, and obsolete dependencies using
  confidence tiers and false-positive verification. Use when the user asks to
  "remove dead code", "find unused files or functions", "prune unused imports or
  dependencies", "xóa code thừa", "loại bỏ phần không được sử dụng", or "dọn dead code".
---

# Dead Code Elimination

Remove truly unused code in confidence-ordered passes while guarding against dynamic
dispatch, framework conventions, and external callers.

## Confidence Tier System

| Tier | Scope | Policy |
| :--- | :--- | :--- |
| **Tier 1 — Safe Mechanical** | Unused non-side-effect imports, unused local variables, unreachable branches, verified commented-out code blocks | Remove directly when compiler/linter agrees; verify tests after batch. |
| **Tier 2 — Cross-File Internal** | Unreferenced internal functions, classes, types, private methods, orphan internal modules | Must pass cross-repo search + false-positive gate before deletion. Delete in small batches. |
| **Tier 3 — High Blast Radius** | Public/exported APIs, HTTP/RPC/CLI handlers, unused manifest dependencies, stale feature flags, infra/config files | **Never delete silently.** Present evidence and ask user confirmation first. |

---

## Step 1 — Run Ecosystem Native Analyzers (Preferred)

If the project already configures or has language-native dead-code tooling installed,
run those first because compiler-backed type graphs resolve cross-file imports and
barrels more precisely than regex heuristics. See [language-tools.md](./references/language-tools.md)
for exact dry-run commands across JS/TS, Python, Go, Rust, and Java/Kotlin.

## Step 2 — Run Built-In Dry-Run Scanner

Run the read-only scanner from the repository root (adjusting the script path if the
plugin is installed globally):

```bash
python3 skills/dead-code-cleanup/scripts/find_unused.py <target_path>
```

Useful flags:
- `--tier 1` / `--tier 2` / `--tier 3` to cap reported findings by confidence tier.
- `--format json` for structured output.
- `--include-tests` to include test directories in Tier-2 symbol/helper scans.
- `--exclude <pattern>` to ignore generated code or sample fixtures.

## Step 3 — False-Positive Gate (Mandatory for Tier 2 & Tier 3)

Before deleting **any** Tier 2 or Tier 3 candidate, search the entire repository
(including configs, templates, CI workflows, Dockerfiles, and docs) and check every
item against [false-positives.md](./references/false-positives.md):
- Dynamic references (`getattr`, `importlib`, `eval`, bracket indexing, string registries).
- Framework discovery (file-system routers, decorators, DI containers, migrations, ORM models).
- Library/CLI exports (`package.json` `exports`/`bin`, Python `__all__`/`__init__.py`, `pub`).
- Side-effect imports (polyfills, CSS, database driver registrations).

If any doubt remains, promote the candidate to **Tier 3** and ask the user.

## Step 4 — Cascading Incremental Deletion & Verification

1. **Wave 1 (Tier 1)**: Remove confirmed Tier-1 dead imports, locals, and commented-out code blocks. Run lint, typecheck, build, and tests.
2. **Wave 2 (Tier 2)**: Delete verified orphan files and unreferenced internal symbols in small logical batches (3–10 items).
   - **Cascade pass**: Deleting a Tier-2 function or file often orphans imports and helpers it previously used. Re-run `find_unused.py` (or the native analyzer) after Wave 2 to prune newly orphaned Tier-1 items.
   - Re-run verification after each batch; revert immediately if anything breaks.
3. **Wave 3 (Tier 3)**: Present remaining Tier-3 candidates (e.g., unused `package.json` dependencies, unreferenced exports, deprecated flags) with verification evidence and wait for explicit user sign-off before removing.
