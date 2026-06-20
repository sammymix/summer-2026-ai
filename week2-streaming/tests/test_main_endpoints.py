"""Tests for main.py FastAPI endpoints.

Covers:
  - GET  /health
  - POST /chat  (registry system prompt + req.system override)
  - GET  /prompt/active
  - POST /prompt/rollback
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))

# Import after sys.path is set up.
import main  # noqa: E402  (module-level seed runs here)
from main import app

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_prompt(name="startup_advisor", version="startup_advisor_v2",
                 system="You are a test advisor.", created_at="2026-06-11T00:00:00+00:00"):
    return {
        "name": name,
        "version": version,
        "system": system,
        "notes": "",
        "created_at": created_at,
    }


def _stream_tokens(*tokens, inp=10, out=5):
    """Yield string tokens then a usage dict, like APIClient.stream()."""
    yield from tokens
    yield {"type": "usage", "input_tokens": inp, "output_tokens": out}


async def _async_sse_stream(*tokens, inp=10, out=5):
    """Async generator yielding SSE-formatted events, like stream_with_tools()."""
    for t in tokens:
        yield f"data: {t}\n\n"
    yield f"data: [USAGE] {inp},{out}\n\n"
    yield "data: [DONE]\n\n"


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------

def test_health_returns_ok():
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["model"] == main.MODEL


# ---------------------------------------------------------------------------
# GET /prompt/active
# ---------------------------------------------------------------------------

def test_get_active_prompt_returns_expected_fields():
    prompt = _make_prompt()
    mock_registry = MagicMock()
    mock_registry.get_active.return_value = prompt

    with patch.object(main, "registry", mock_registry):
        with TestClient(app) as client:
            r = client.get("/prompt/active")

    assert r.status_code == 200
    body = r.json()
    assert body["version"] == "startup_advisor_v2"
    assert body["name"] == "startup_advisor"
    assert body["created_at"] == "2026-06-11T00:00:00+00:00"
    mock_registry.get_active.assert_called_once_with(main.PROMPT_NAME)


def test_get_active_prompt_does_not_expose_system_text():
    prompt = _make_prompt()
    mock_registry = MagicMock()
    mock_registry.get_active.return_value = prompt

    with patch.object(main, "registry", mock_registry):
        with TestClient(app) as client:
            r = client.get("/prompt/active")

    assert "system" not in r.json()


# ---------------------------------------------------------------------------
# POST /prompt/rollback
# ---------------------------------------------------------------------------

def test_rollback_returns_rolled_back_version():
    previous = _make_prompt(version="startup_advisor_v1", created_at="2026-06-10T00:00:00+00:00")
    mock_registry = MagicMock()
    mock_registry.rollback.return_value = previous

    with patch.object(main, "registry", mock_registry):
        with TestClient(app) as client:
            r = client.post("/prompt/rollback")

    assert r.status_code == 200
    body = r.json()
    assert body["rolled_back_to"] == "startup_advisor_v1"
    assert body["name"] == "startup_advisor"
    assert body["created_at"] == "2026-06-10T00:00:00+00:00"
    mock_registry.rollback.assert_called_once_with(main.PROMPT_NAME)


def test_rollback_at_v1_returns_400():
    mock_registry = MagicMock()
    mock_registry.rollback.side_effect = ValueError(
        "Cannot roll back 'startup_advisor': already at version 1 (startup_advisor_v1)"
    )

    with patch.object(main, "registry", mock_registry):
        with TestClient(app) as client:
            r = client.post("/prompt/rollback")

    assert r.status_code == 400
    assert "already at version 1" in r.json()["detail"]


def test_rollback_for_unknown_name_propagates_as_500():
    """KeyError from registry (no such prompt) is an unexpected server error."""
    mock_registry = MagicMock()
    mock_registry.rollback.side_effect = KeyError("startup_advisor")

    with patch.object(main, "registry", mock_registry):
        with TestClient(app, raise_server_exceptions=False) as client:
            r = client.post("/prompt/rollback")

    assert r.status_code == 500


# ---------------------------------------------------------------------------
# POST /chat — system prompt sourcing
# ---------------------------------------------------------------------------

def test_chat_uses_active_registry_prompt_when_no_override():
    prompt = _make_prompt(system="Registry system prompt.")
    mock_registry = MagicMock()
    mock_registry.get_active.return_value = prompt

    captured = {}

    async def fake_stream_with_tools(client, messages, system_block, **kwargs):
        captured["system"] = system_block[0]["text"]
        async for event in _async_sse_stream("hello"):
            yield event

    with patch.object(main, "registry", mock_registry):
        with patch("main.stream_with_tools", fake_stream_with_tools):
            with TestClient(app) as client:
                r = client.post("/chat", json={"message": "hi"})

    assert r.status_code == 200
    assert captured["system"] == "Registry system prompt."
    mock_registry.get_active.assert_called_with(main.PROMPT_NAME)


def test_chat_uses_req_system_override_when_provided():
    mock_registry = MagicMock()

    captured = {}

    async def fake_stream_with_tools(client, messages, system_block, **kwargs):
        captured["system"] = system_block[0]["text"]
        async for event in _async_sse_stream("hello"):
            yield event

    with patch.object(main, "registry", mock_registry):
        with patch("main.stream_with_tools", fake_stream_with_tools):
            with TestClient(app) as client:
                r = client.post("/chat", json={"message": "hi", "system": "Override prompt."})

    assert r.status_code == 200
    assert captured["system"] == "Override prompt."
    mock_registry.get_active.assert_not_called()


def test_chat_sse_stream_contains_done_sentinel():
    mock_registry = MagicMock()
    mock_registry.get_active.return_value = _make_prompt()

    async def fake_stream_with_tools(client, messages, system_block, **kwargs):
        async for event in _async_sse_stream("word"):
            yield event

    with patch.object(main, "registry", mock_registry):
        with patch("main.stream_with_tools", fake_stream_with_tools):
            with TestClient(app) as client:
                r = client.post("/chat", json={"message": "hi"})

    assert "data: [DONE]" in r.text


def test_chat_sse_stream_contains_usage_event():
    mock_registry = MagicMock()
    mock_registry.get_active.return_value = _make_prompt()

    async def fake_stream_with_tools(client, messages, system_block, **kwargs):
        async for event in _async_sse_stream("word", inp=42, out=7):
            yield event

    with patch.object(main, "registry", mock_registry):
        with patch("main.stream_with_tools", fake_stream_with_tools):
            with TestClient(app) as client:
                r = client.post("/chat", json={"message": "hi"})

    assert "data: [USAGE] 42,7" in r.text


def test_chat_propagates_history_to_stream():
    mock_registry = MagicMock()
    mock_registry.get_active.return_value = _make_prompt()

    captured = {}

    async def fake_stream_with_tools(client, messages, system_block, **kwargs):
        captured["messages"] = messages
        async for event in _async_sse_stream():
            yield event

    history = [{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "yes"}]

    with patch.object(main, "registry", mock_registry):
        with patch("main.stream_with_tools", fake_stream_with_tools):
            with TestClient(app) as client:
                client.post("/chat", json={"message": "now", "history": history})

    assert captured["messages"][0] == {"role": "user", "content": "earlier"}
    assert captured["messages"][-1] == {"role": "user", "content": "now"}
