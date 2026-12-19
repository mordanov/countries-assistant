#!/usr/bin/env bash
# Run the same checks as CI: lint, format, types, tests.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
uv run pytest
