# False-Positive Verification Checklist

Static scanners cannot always observe runtime dispatch or external consumers. Check
every Tier-2 and Tier-3 candidate against these categories before deleting.

## 1. Dynamic Dispatch & Reflection

- **Python**: `getattr(obj, name)`, `globals()[name]`, `locals()`, `importlib.import_module(...)`, `pkgutil.iter_modules`, `eval`/`exec`, `__subclasses__()`.
- **JS / TS**: `obj[dynamicKey]`, `window[name]`, dynamic `import(\`./plugins/${name}\`)`, `require(variable)`, `require.context(...)`.
- **Java / Kotlin / C#**: `@Autowired`, `@Inject`, `@Component`, `@Bean`, `Class.forName(...)`, reflection scanners, serialization DTO fields used only by Jackson/Gson/System.Text.Json.
- **Go / Rust**: `reflect` field/method lookup, `database/sql` drivers, `linkname` / FFI `extern "C"` / `#[no_mangle]`.

## 2. Framework Conventions & Auto-Discovery

- **File-system routers**: Next.js (`pages/`, `app/`), Nuxt, Remix, SvelteKit, Astro (`page.*`, `layout.*`, `route.*`, `middleware.*`, `+page.*`).
- **Python frameworks**:
  - Django: `models.py`, `admin.py`, `apps.py`, `signals.py`, `migrations/`, `management/commands/`, `templatetags/`.
  - FastAPI / Flask / Click / Typer / Celery / Pytest: decorated endpoints, CLI commands, tasks, fixtures, `conftest.py`.
- **Web / UI tooling**: Storybook `*.stories.*`, Playwright/Cypress E2E specs, Vite/Webpack/Tailwind/PostCSS/ESLint config files.

## 3. Public & Library Entrypoints

- **JS / TS**: Anything exported from paths listed in `package.json` (`main`, `module`, `types`, `bin`, `exports`), workspace monorepo packages, or `index.ts` public barrels.
- **Python**: Symbols listed in `__all__`, re-exported in `__init__.py`, or referenced in `pyproject.toml` `[project.scripts]` / `entry-points`.
- **Go / Rust**: Exported symbols in library crates/packages consumed by external repositories, `init()` functions, `pub` items in `src/lib.rs`.

## 4. Non-Code & Infrastructure References

Before deleting an "orphan" file or script, search for its filename or symbol across:
- `Dockerfile`, `docker-compose*.yml`, `Makefile`, `justfile`, `Procfile`
- `.github/workflows/*.yml`, `.gitlab-ci.yml`, `Jenkinsfile`, `terraform/`
- `package.json` `"scripts"`, `crontab`, shell/PowerShell wrappers, HTML `<script>` tags, JSON/YAML manifests.

## 5. Side-Effect Imports & Intentional Placeholders

- **Side-effect imports**: `import './polyfills'`, `import './styles.css'`, `import 'reflect-metadata'`, Python `import my_app.signals`, Go blank imports `_ "github.com/lib/pq"`.
- **Intentional unused bindings**: `_`-prefixed parameters/variables (`_req`, `_unused`), interface-required callback parameters (`(_err, res) => ...`), React JSX runtime `import React` in legacy JSX configs.
