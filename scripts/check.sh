#!/usr/bin/env bash
# Run the same checks as CI: lint, format, types, tests.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# WeasyPrint finds Homebrew's pango only through this variable on macOS.
[ -d /opt/homebrew/lib ] && export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_FALLBACK_LIBRARY_PATH:-}"
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
uv run pytest
