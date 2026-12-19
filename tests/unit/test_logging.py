import json
import logging

import pytest

from app.logging import JsonFormatter, redact, request_id_var

pytestmark = pytest.mark.unit


def test_redacts_secret_like_keys_and_pairs() -> None:
    assert redact({"password": "x", "name": "a"}) == {"password": "***", "name": "a"}
    assert redact("login token=abc123 ok") == "login token=*** ok"


def test_json_line_has_request_id() -> None:
    record = logging.LogRecord("t", logging.INFO, "f", 1, "hello", None, None)
    token = request_id_var.set("rid-1")
    try:
        data = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert data["request_id"] == "rid-1"
    assert data["message"] == "hello"
