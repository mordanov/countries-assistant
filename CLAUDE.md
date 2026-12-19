# countries-assistant

World Countries Assistant Bot

## Stack

Python 3.12, FastAPI, pydantic-settings, uv (`uv.lock` is committed), ruff, mypy strict, pytest.
PostgreSQL with SQLAlchemy async and Alembic exists only when the project was scaffolded with `--db` (look for `app/db.py`).

## Commands

| Task | Command |
|---|---|
| Install | `uv sync` |
| Run (reload) | `uv run uvicorn app.main:create_app --factory --reload` |
| All checks (same as CI) | `./scripts/check.sh` |
| Lint / format | `uv run ruff check .` / `uv run ruff format .` |
| Types | `uv run mypy app tests` |
| Unit tests only | `uv run pytest -m unit` |
| Local stack | `docker compose up --build` |
| New migration | `uv run alembic revision --autogenerate --rev-id 0002 -m "short description"` |
| Apply migrations | `uv run alembic upgrade head` |

The migration commands exist only when `alembic.ini` exists.

## Structure

- `app/main.py` - `create_app()` factory, wiring only
- `app/config.py` - the only module that reads environment variables
- `app/api/` - routers, no business logic
- `app/services/` - business logic, never imports FastAPI
- `app/errors.py` - stable error codes
- `app/logging.py` - JSON logs, request id, redaction
- `tests/unit`, `tests/integration` - markers `unit` and `integration`
- `deploy/web-folders/` - snippets for the shared VPS (nothing here runs in the app)
- `docs/` - the three guides, glossary, decision log

## Hard rules

1. Never commit a secret. `.env` is ignored. Update `.env.example` when you add a variable (names only).
2. Secrets use `SecretStr` with no default. Read settings only through `app.config.get_settings()`.
3. APIs return error codes (`{"error": "CODE"}`), never exception text. Log the exception instead.
4. No blocking I/O in async handlers.
5. Schema changes only through Alembic migrations. No `create_all`, no startup DDL. Never run migrations in the container `CMD`.
6. Database tests use real PostgreSQL, never SQLite. The test database name ends with `_test`.
7. Never run `docker compose down -v`, `docker volume prune` or `docker system prune --volumes`.
8. Change a shared infra file only by adding new files for this app. Never edit another app's files.
9. Do not reverse a decision in `docs/decision-log.md` without asking the owner.
10. Documentation has one owner per topic. See `docs/`. Link to the owner instead of copying.

## Behaviour rules

1. **Think before coding.** State assumptions. Ask when the request is ambiguous. Present options when there are several.
2. **Simplicity first.** Write the minimum code that solves the task. Add no feature, option or abstraction that nobody asked for.
3. **Surgical changes.** Touch only what the task needs. Match the surrounding style. Mention unrelated problems, do not fix them.
4. **Goal-driven execution.** Turn the task into a check that can pass or fail. Loop until `./scripts/check.sh` passes. Report real results.

## Standards

This project follows the Personal Engineering Platform standards: python-fastapi, testing, database, docker, ci-cd, security, documentation. Project-specific exceptions go to `docs/decision-log.md`.
