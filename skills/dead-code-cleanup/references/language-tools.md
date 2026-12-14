# Ecosystem-Native Dead Code Analyzers

Prefer running compiler-backed or AST-backed tools already available in the target
repository before relying purely on generic static scans.

## JavaScript / TypeScript

- **Whole-project unused files, exports & deps (best all-in-one)**:
  ```bash
  npx knip
  ```
- **Compiler unused locals & parameters (dry-run)**:
  ```bash
  npx tsc --noEmit --noUnusedLocals --noUnusedParameters
  ```
- **Unused exports in TypeScript**:
  ```bash
  npx ts-prune
  ```
- **Unused imports & vars via ESLint**:
  ```bash
  npx eslint . --rule 'no-unused-vars: warn' --rule '@typescript-eslint/no-unused-vars: warn'
  ```
- **Unused npm dependencies**:
  ```bash
  npx depcheck
  ```

## Python

- **Unused imports (`F401`) and unused locals (`F841`)**:
  ```bash
  ruff check --select F401,F841 .
  # Auto-fix Tier-1 unused imports after review:
  ruff check --select F401 --fix .
  ```
- **Unreachable / unreferenced functions, classes, attributes**:
  ```bash
  vulture . --min-confidence 80
  ```
- **Unused / missing dependencies in `pyproject.toml` or `requirements*.txt`**:
  ```bash
  deptry .
  ```

## Go

- **Reachability-based dead function detector (official Go tool)**:
  ```bash
  go run golang.org/x/tools/cmd/deadcode@latest -test ./...
  ```
- **Static analysis (`U1000` unused symbols) & vet**:
  ```bash
  staticcheck ./...
  go vet ./...
  ```
- **Prune unused `go.mod` dependencies**:
  ```bash
  go mod tidy
  ```

## Rust

- **Compiler & Clippy dead-code / unused-import diagnostics**:
  ```bash
  cargo clippy --all-targets --all-features -- -W dead_code -W unused_imports -W unused_variables
  ```
- **Unused crate dependencies in `Cargo.toml`**:
  ```bash
  cargo machete
  # or (nightly): cargo udeps --all-targets
  ```

## Java / Kotlin

- **Maven dependency audit**:
  ```bash
  mvn dependency:analyze
  ```
- **Gradle dependency analysis** (when `com.autonomousapps.dependency-analysis` is configured):
  ```bash
  ./gradlew buildHealth
  ```
- **Static checks**:
  - Java: SpotBugs / PMD (`UnusedPrivateMethod`, `UnusedLocalVariable`, `UnusedImports`).
  - Kotlin: Detekt (`UnusedPrivateMember`, `UnusedImports`) or IntelliJ/ktlint inspections.
