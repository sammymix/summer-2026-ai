import json
import re
from unittest.mock import MagicMock, patch

import pytest

import api_call
from api_call import SYSTEM, run_chat


def fake_response(text="ok", input_tokens=10, output_tokens=5):
    """Build a minimal mock that looks like an anthropic Messages response."""
    r = MagicMock()
    r.content[0].text = text
    r.usage.input_tokens = input_tokens
    r.usage.output_tokens = output_tokens
    return r


@pytest.fixture(autouse=True)
def no_api(monkeypatch):
    """Replace the module-level client so no real API calls are made."""
    mock_client = MagicMock()
    mock_client.messages.create.return_value = fake_response()
    monkeypatch.setattr(api_call, "client", mock_client)
    return mock_client


# ── /save with empty history ──────────────────────────────────────────────────

def test_save_empty_history_prints_nothing_to_save(capsys, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda _: iter(["/save", "quit"]).__next__.__func__(
        # simpler: just use side_effect below
        None
    ))
    inputs = iter(["/save", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    run_chat()

    out = capsys.readouterr().out
    assert "[Nothing to save.]" in out
    assert not (tmp_path / "conversations").exists()


# ── /save creates folder and file ─────────────────────────────────────────────

def test_save_creates_conversations_folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    inputs = iter(["hello", "/save", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    run_chat()

    assert (tmp_path / "conversations").is_dir()


def test_save_creates_one_json_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    inputs = iter(["hello", "/save", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    run_chat()

    files = list((tmp_path / "conversations").glob("*.json"))
    assert len(files) == 1


def test_save_filename_is_timestamped(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    inputs = iter(["hello", "/save", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    run_chat()

    files = list((tmp_path / "conversations").glob("*.json"))
    assert re.match(r"conversation_\d{8}_\d{6}\.json", files[0].name)


# ── JSON contents ─────────────────────────────────────────────────────────────

def test_save_file_contains_system_and_messages(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    inputs = iter(["hello", "/save", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    run_chat()

    files = list((tmp_path / "conversations").glob("*.json"))
    data = json.loads(files[0].read_text())

    assert data["system"] == SYSTEM
    assert any(m["role"] == "user" and m["content"] == "hello" for m in data["messages"])
    assert any(m["role"] == "assistant" for m in data["messages"])


# ── multiple saves ─────────────────────────────────────────────────────────────

def test_two_saves_create_two_files(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    # freeze time so the two filenames differ even within the same second
    from datetime import datetime
    timestamps = iter(["20260604_100000", "20260604_100001"])

    def fake_strftime(_fmt):
        return next(timestamps)

    fake_dt = MagicMock()
    fake_dt.strftime.side_effect = fake_strftime

    inputs = iter(["hello", "/save", "/save", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr("api_call.datetime", MagicMock(now=MagicMock(return_value=fake_dt)))

    run_chat()

    files = list((tmp_path / "conversations").glob("*.json"))
    assert len(files) == 2


# ── conversation continues after /save ────────────────────────────────────────

def test_conversation_continues_after_save(monkeypatch, tmp_path, no_api):
    monkeypatch.chdir(tmp_path)
    inputs = iter(["first message", "/save", "second message", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    run_chat()

    # API should have been called twice (once per real message)
    assert no_api.messages.create.call_count == 2
