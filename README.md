# countries-assistant

World Countries Assistant Bot

A personal assistant for a parent who teaches two children (5 and 9) about the countries of the world. It creates a lesson for a country, receives `presentation.md` and `speech.md` through Telegram, stores them with the existing Archive Bundle API, creates two PDF documents, uploads them to Hetzner Object Storage and sends download links. It has a REST API and a Telegram bot, and no web frontend. It does not create content and does not talk to ChatGPT.

Stack: Python 3.12, FastAPI, python-telegram-bot, PostgreSQL, SQLAlchemy 2, Alembic, WeasyPrint, boto3.

## Quick start

```bash
cp .env.example .env        # fill in the values
uv sync                     # install dependencies
uv run alembic upgrade head # needs DATABASE_URL
uv run uvicorn app.main:create_app --factory --reload   # REST API, docs at /docs
uv run python -m app.bot                                # Telegram bot
./scripts/check.sh          # all checks; set TEST_DATABASE_URL (name ends with _test) for the database tests
```

Docker: set `ARCHIVE_NETWORK` to the network of `archive-backend`, then run `docker compose up --build`. It starts `api`, `bot`, `migrate` and `db`. The override file publishes port 8000 on localhost.

## Documentation

- `docs/user-guide.md` - how to use the application
- `docs/deployment-administration-guide.md` - how to deploy and operate it
- `docs/contribution-guide.md` - how to change it
- `CLAUDE.md` - rules for AI assistants and developers
