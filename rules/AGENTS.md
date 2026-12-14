# Code Optimization Guardrails

When reading, cleaning, refactoring, or optimizing a codebase, follow these five rules:

1. **Map before editing**: Identify architecture, entrypoints, package manifests, and build/test/lint commands before changing any file.
2. **Clarity over premature speed (97% vs. 3%)**: Optimize readability and maintainability by default; never trade clarity for unmeasured micro-optimizations.
3. **Profile before optimizing**: Never guess bottlenecks ("thầy bói xem voi"). Follow *Run → Right → Profile → Optimize the 3% → Verify Right → Re-profile*, and revert if measured gains do not justify added complexity.
4. **Verify dynamic and external references**: Never delete code without checking reflection, dependency injection, framework routing, public exports, config files, and CI/build scripts.
5. **Separate passes and gate every wave**: Keep dead-code deletion, readability refactoring, and performance optimization in separate passes; re-run linter, typecheck, build, and tests after each wave and revert immediately on regression.
