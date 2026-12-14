# Verification & Safety Playbook

Use this checklist in Phase 0 and after every cleanup or optimization wave.

## 1. Baseline Capture

Before editing any file:

```bash
git status --short
git branch --show-current
```

- **Clean tree**: Proceed normally; separate Phase 2 (dead-code removal) from Phase 3 (refactoring/optimization) into distinct commits or reviewable waves.
- **Dirty tree**: Warn the user and confirm whether to stash, scope to clean target files only, or run in `report-only` mode.

## 2. Stack Verification Commands

Run narrow fast checks during incremental batches and the full suite at Phase 0 and Phase 4:

| Ecosystem | Typecheck / Static | Lint | Build | Tests |
| :--- | :--- | :--- | :--- | :--- |
| **JS / TS** | `npx tsc --noEmit` | `npm run lint` / `npx eslint .` | `npm run build` | `npm test` / `npx vitest run` / `npx jest` |
| **Python** | `mypy .` / `pyright` | `ruff check .` / `flake8` | `python3 -m compileall -q .` (or `python -m compileall -q .`) | `pytest` / `python3 -m unittest` |
| **Go** | `go vet ./...` | `golangci-lint run` | `go build ./...` | `go test ./...` |
| **Rust** | `cargo check --all-targets` | `cargo clippy --all-targets` | `cargo build` | `cargo test` |
| **Java (Maven)** | `mvn test-compile` | `mvn checkstyle:check` | `mvn package -DskipTests` | `mvn test` |
| **Java / Kotlin (Gradle)** | `./gradlew compileJava` (`gradlew.bat` on Windows) | `./gradlew check` | `./gradlew build -x test` | `./gradlew test` |

Prefer repository-defined scripts (`package.json`, `Makefile`, `justfile`, CI workflows) when present.

## 3. Handling Missing Test Coverage

When a target module has no automated tests:

1. **Check minimal compile/lint checks**: Verify whether typecheck, byte-compilation, or linting can run.
2. **Mechanical vs. Behavioral**:
   - Tier-1 unused locals and commented-out code blocks are low-risk when compile/lint checks pass.
   - Structural refactoring or Tier-2 deletions on untested business logic are **high-risk**: write minimal characterization tests locking down inputs/outputs first, or stay in `report-only` mode.
3. **Never relax assertions**: Do not delete, skip, or weaken failing tests to force a pass green.

## 4. Rollback & Regression Recovery

- **First failure**: Inspect `git diff` on the current wave, identify the false-positive deletion or broken refactor, and restore/fix it.
- **Second failure on the same wave**: Revert only the files touched by the current wave (`git checkout -- <files>`) without discarding unrelated work, and downgrade the item to a manual recommendation.
- **Separate deletion from refactoring**: Mixing file deletions with logic rewrites complicates debugging and review. Always finish and verify dead-code deletion before starting refactors.
