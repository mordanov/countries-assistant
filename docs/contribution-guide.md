# countries-assistant contribution guide

Purpose: This guide explains how a developer sets up, changes, tests and submits code for countries-assistant.

Prerequisites:

- You have Git, Python 3.12 and uv installed.
- You have Docker when you work on the database or the image.

## Development environment setup

Prerequisites:

- You cloned the repository.

1. Copy `.env.example` to `.env` and fill in the required values.
2. Install the dependencies: `uv sync`.
3. Install the Git hooks: `uv run pre-commit install`.
4. Install pango for PDF rendering. On macOS run `brew install pango`. `scripts/check.sh` sets `DYLD_FALLBACK_LIBRARY_PATH` for you. In other shells export `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`. On Debian install `libpango-1.0-0`, `libpangoft2-1.0-0`, `libharfbuzz-subset0` and `fonts-dejavu-core`.
5. Start a test database and export `TEST_DATABASE_URL` (the name must end with `_test`). Without it the database tests are skipped.
6. Run all checks: `./scripts/check.sh`.

The same checks run in CI. Do not push code that fails them.

## Repository structure

| Path | Content |
|---|---|
| `app/` | Application code. |
| `app/config.py` | The only module that reads environment variables. |
| `app/api/` | FastAPI routers and the planner key check. |
| `app/bot/` | The Telegram bot: handlers, keyboards, texts, views. Start it with `python -m app.bot`. |
| `app/services/` | Business logic and the clients of external systems. |
| `app/models/`, `app/schemas/` | SQLAlchemy models and Pydantic response models. |
| `migrations/` | Alembic migrations. `0003` seeds the 249 countries. |
| `tests/unit`, `tests/integration` | Tests with the markers `unit` and `integration`. |
| `deploy/web-folders/` | Files for the shared server. They are not application code. |
| `docs/` | The three guides, the glossary and the decision log. |
| `.github/` | Workflow, deployment script and dependency updates. |

## Architecture and module boundaries

The application has two processes that share the code and the database: `api` and `bot`. Both call the same services.

| Service module | Responsibility |
|---|---|
| `country_service` | List, search and filter the countries. |
| `lesson_service` | Create lessons, choose the next country, and change status through one transition table. |
| `upload_service` | Validate the Markdown files and keep them in PostgreSQL until both files exist. |
| `processing_service` | Render both PDF files, store the bundle in the archive, upload the PDF files, and only then set `READY`. Any failure sets `FAILED` and keeps the files. |
| `pdf_service` | Markdown to PDF with markdown-it-py and WeasyPrint. No browser. |
| `archive_service` | Archive Bundle API client. It retries server errors and fails fast on key and validation errors. |
| `storage_service` | Upload to S3 and create presigned links. The database stores object keys only. |
| `artifact_service` | List documents and create download links. |

Limits of the PDF rendering: raw HTML is ignored; only `https` and `data:` images from public hosts load, with no redirects; a slide that is taller than its page continues on the next page; there is no size limit on a downloaded image except the timeout.

One active lesson at a time is enforced by the partial unique index `uq_lessons_one_active`. The current lesson is the newest lesson unless it is `COMPLETED`.

- The entry module only builds and wires the application.
- Handlers or routers contain no business logic.
- Services contain the business logic. They do not import the web framework.
- Only `app/config.py` reads environment variables.
- The application returns stable error codes. It never returns exception text to users.

## Coding conventions

- Add type hints. mypy runs in strict mode.
- Do not block the event loop. Use async libraries or `asyncio.to_thread`.
- Secrets use `SecretStr` and have no default value.
- Log with the standard `logging` module. Never log a secret.
- User-facing text of the bot is in `app/bot/texts.py` and `app/bot/keyboards.py`. Handlers contain no business rules.
- Callback data of buttons has the form `prefix:value` and stays under 64 bytes.

## Dependency management

- Dependencies are in `pyproject.toml`. Commit the file `uv.lock`.
- Add a dependency: `uv add <package>`. Add a development dependency: `uv add --dev <package>`.
- Do not add a dependency for a few lines of code.
- Run `uv run pip-audit` after dependency changes.

## Git workflow

1. Update `main`: `git switch main && git pull`.
2. Create a branch: `git switch -c feat/<short-name>`.
3. Commit small, focused changes.
4. Push the branch and open a pull request into `main`.
5. Merge after review and a passing CI run.

## Branch conventions

- `feat/<name>` for features.
- `fix/<name>` for bug fixes.
- `docs/<name>` for documentation.
- `chore/<name>` for maintenance.

## Commit conventions

Use Conventional Commits: `<type>(<scope>): <summary>`. Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`.

- Write the summary in the imperative mood, at most 72 characters.
- Explain the reason in the body when it is not obvious.
- Never put a secret in a commit.

## Pull request requirements

- The pull request has one purpose.
- CI is green: quality, test and build.
- The description states what changed and why.
- Documentation changes are in the same pull request as the code change.
- New behavior has tests.

## Testing requirements

- Run `uv run pytest -m unit` for fast checks and `uv run pytest` for all tests.
- Unit tests use no network and no real services. Bot tests use mocked updates.
- Archive tests use `httpx.MockTransport`. S3 tests use `moto`. Bot tests call the handlers with fake updates.
- Database tests use real PostgreSQL. Set `TEST_DATABASE_URL` to a database whose name ends with `_test`.
- CI reports coverage but has no gate. Test business rules, permission boundaries and migrations first.
- Do not use SQLite in place of PostgreSQL.

## Ruff and linting

- Check: `uv run ruff check .`.
- Format: `uv run ruff format .`.
- Types: `uv run mypy app tests`.
- The line length is 100. The rule set is in `pyproject.toml`.
- Fix findings. Add an ignore only with a comment that gives the reason.

## Database migration development

Not applicable when the project has no `alembic.ini`: the application then has no database.

Prerequisites:

- A PostgreSQL database is running and `DATABASE_URL` is set.

WARNING: Never change a migration that is already on `main`. Add a new one.

1. Change the model in `app/models/`.
2. Create the migration: `uv run alembic revision --autogenerate --rev-id 0005 -m "short description"`.
3. Read the generated file and correct it.
4. Apply it: `uv run alembic upgrade head`.
5. Run `uv run alembic check`. It must report no changes.

One schema change goes in one migration. Do not run migrations in the container start command.

## Adding features

1. Write the test that describes the behavior.
2. Add the smallest code that passes the test.
3. Add the user-visible text to every locale file, when the application has locales.
4. Update the user guide when behavior changes.
5. Run `./scripts/check.sh`.

## Adding integrations

- Keep each external system behind one module with a small interface.
- Read keys and URLs from the settings module.
- Mock the external system in tests. Never call it from the test suite.
- Use an allow list for any URL that a user can supply.
- Record the new variables in `.env.example` and in the administration guide.

## Updating documentation

- Each topic has one owner document. Link to the owner instead of copying text.
- Use the terms of the glossary.
- Run `scripts/validate-docs.sh .` from the platform repository against this project.
- Record decisions in the decision log.

## Code review requirements

- The reviewer reads the tests first.
- The reviewer checks error handling, secrets, access control and migrations.
- The author answers each comment before the merge.
- A decision to break a platform rule needs an entry in the decision log.

## Topics owned by other documents

- Using the application: see the [user guide](user-guide.md).
- Deployment, operation, backup and rollback: see the [deployment and administration guide](deployment-administration-guide.md).
- Terms: see the [glossary](glossary.md).
