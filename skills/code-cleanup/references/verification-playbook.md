# Verification & Safety Playbook

Use this checklist in Phase 0 and after every cleanup or optimization wave.

## 1. Baseline Capture

Before editing any file:

```bash
git status --short
git branch --show-current
```

- **Clean tree**: Proceed normally; commit or stage between Phase 2 (dead-code removal) and Phase 3 (refactoring/optimization) when working in a repository where commits are appropriate, or keep logical passes separated.
- **Dirty tree**: Warn the user and confirm whether to stash, work only on clean target files, or proceed in `report-only` mode.

## 2. Stack Verification Commands

Run the narrowest fast checks during incremental batches and the full suite at Phase 0 and Phase 4:

| Ecosystem | Typecheck / Static | Lint | Build | Tests |
| :--- | :--- | :--- | :--- | :--- |
| **JS / TS** | `npx tsc --noEmit` | `npm run lint` / `npx eslint .` | `npm run build` | `npm test` / `npx vitest run` / `npx jest` |
| **Python** | `mypy .` / `pyright` | `ruff check .` / `flake8` | `python3 -m compileall -q .` | `pytest` / `python3 -m unittest` |
| **Go** | `go vet ./...` | `golangci-lint run` | `go build ./...` | `go test ./...` |
| **Rust** | `cargo check --all-targets` | `cargo clippy --all-targets` | `cargo build` | `cargo test` |
| **Java (Maven)** | `mvn test-compile` | `mvn checkstyle:check` | `mvn package -DskipTests` | `mvn test` |
| **Java / Kotlin (Gradle)** | `./gradlew compileJava` | `./gradlew check` | `./gradlew build -x test` | `./gradlew test` |

If a project defines custom wrappers in `Makefile`, `justfile`, `package.json`, or `.github/workflows/`, prefer the repository's own scripts over generic commands.

## 3. Handling Missing Test Coverage

When a target module has no automated tests:

1. **Check for minimal smoke/compile checks**: Can the project still be typechecked, byte-compiled (`python3 -m compileall`, `tsc --noEmit`, `go build`), or linted?
2. **Mechanical vs. Behavioral**:
   - Tier-1 unused local variables and commented-out code blocks are low-risk when compile/lint checks pass.
   - Structural refactoring or Tier-2 deletions on untested business logic are **high-risk**: write a small characterization test locking down current inputs/outputs before refactoring, or stop at `report-only`.
3. **Never silently relax assertions**: Do not delete, skip, or weaken failing tests to force a cleanup pass green.

## 4. Rollback & Regression Recovery

- **First failure**: Inspect `git diff` on the current wave, diagnose whether a false-positive deletion or refactor altered behavior, and fix or restore the specific symbol/file.
- **Second failure on the same wave**: Revert the wave cleanly (`git checkout -- <files>` for touched files only—never wipe unrelated user work) and downgrade the affected item to a manual recommendation.
- **Keep deletion separate from refactoring**: Mixing file deletions with logic rewrites makes `git bisect` and code review painful. Always verify dead-code deletion completely before starting structural refactors.
