# countries-assistant

World Countries Assistant Bot

FastAPI service. Start with `./scripts/check.sh` to run all checks.

## Quick start

```bash
cp .env.example .env        # fill in the values
uv sync                     # install dependencies
uv run uvicorn app.main:create_app --factory --reload
```

Docker: `docker compose up --build` (the override file publishes port 8000 on localhost).

## Documentation

- `docs/user-guide.md` - how to use the application
- `docs/deployment-administration-guide.md` - how to deploy and operate it
- `docs/contribution-guide.md` - how to change it
- `CLAUDE.md` - rules for AI assistants and developers
