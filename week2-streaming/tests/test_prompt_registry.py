"""Tests for modules/prompt_registry.py."""

import json
import sys
import threading
from pathlib import Path

import pytest

# Make sure the repo root is importable regardless of where pytest is run from.
sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.prompt_registry import PromptRegistry


# --------------------------------------------------------------------------- #
# Fixture                                                                       #
# --------------------------------------------------------------------------- #

@pytest.fixture
def registry(tmp_path):
    """Return a PromptRegistry backed by an isolated tmp_path file."""
    return PromptRegistry(data_path=str(tmp_path / "prompts.json"))


# --------------------------------------------------------------------------- #
# save_prompt — version numbering                                               #
# --------------------------------------------------------------------------- #

def test_save_prompt_first_version_is_v1(registry):
    version = registry.save_prompt("assistant", "You are helpful.")
    assert version == "assistant_v1"


def test_save_prompt_increments_to_v2_v3(registry):
    v1 = registry.save_prompt("assistant", "System v1.")
    v2 = registry.save_prompt("assistant", "System v2.")
    v3 = registry.save_prompt("assistant", "System v3.")
    assert v1 == "assistant_v1"
    assert v2 == "assistant_v2"
    assert v3 == "assistant_v3"


def test_save_prompt_different_names_version_independently(registry):
    va = registry.save_prompt("alpha", "Alpha system.")
    vb = registry.save_prompt("beta", "Beta system.")
    va2 = registry.save_prompt("alpha", "Alpha system v2.")
    assert va == "alpha_v1"
    assert vb == "beta_v1"
    assert va2 == "alpha_v2"


def test_save_prompt_stores_all_fields(registry):
    registry.save_prompt("assistant", "System text.", notes="initial draft")
    prompt = registry.get_prompt("assistant_v1")
    assert prompt["name"] == "assistant"
    assert prompt["version"] == "assistant_v1"
    assert prompt["system"] == "System text."
    assert prompt["notes"] == "initial draft"
    assert "created_at" in prompt


def test_save_prompt_notes_defaults_to_empty_string(registry):
    registry.save_prompt("assistant", "System text.")
    prompt = registry.get_prompt("assistant_v1")
    assert prompt["notes"] == ""


def test_save_prompt_persists_to_json_file(tmp_path):
    path = tmp_path / "prompts.json"
    registry = PromptRegistry(data_path=str(path))
    registry.save_prompt("assistant", "System text.")
    raw = json.loads(path.read_text())
    assert "assistant_v1" in raw["prompts"]


# --------------------------------------------------------------------------- #
# get_prompt                                                                    #
# --------------------------------------------------------------------------- #

def test_get_prompt_returns_correct_version(registry):
    registry.save_prompt("assistant", "Version one.")
    registry.save_prompt("assistant", "Version two.")
    assert registry.get_prompt("assistant_v1")["system"] == "Version one."
    assert registry.get_prompt("assistant_v2")["system"] == "Version two."


def test_get_prompt_raises_keyerror_for_missing_version(registry):
    with pytest.raises(KeyError):
        registry.get_prompt("assistant_v99")


def test_get_prompt_raises_keyerror_for_unknown_name(registry):
    with pytest.raises(KeyError):
        registry.get_prompt("nonexistent_v1")


# --------------------------------------------------------------------------- #
# get_latest                                                                    #
# --------------------------------------------------------------------------- #

def test_get_latest_returns_most_recent_version(registry):
    registry.save_prompt("assistant", "v1 system.")
    registry.save_prompt("assistant", "v2 system.")
    registry.save_prompt("assistant", "v3 system.")
    latest = registry.get_latest("assistant")
    assert latest["version"] == "assistant_v3"
    assert latest["system"] == "v3 system."


def test_get_latest_with_single_version(registry):
    registry.save_prompt("assistant", "Only version.")
    assert registry.get_latest("assistant")["version"] == "assistant_v1"


def test_get_latest_raises_keyerror_for_unknown_name(registry):
    with pytest.raises(KeyError):
        registry.get_latest("nonexistent")


# --------------------------------------------------------------------------- #
# list_versions                                                                 #
# --------------------------------------------------------------------------- #

def test_list_versions_returns_oldest_first(registry):
    registry.save_prompt("assistant", "v1.", notes="first")
    registry.save_prompt("assistant", "v2.", notes="second")
    registry.save_prompt("assistant", "v3.", notes="third")
    versions = registry.list_versions("assistant")
    assert [v["version"] for v in versions] == [
        "assistant_v1", "assistant_v2", "assistant_v3"
    ]


def test_list_versions_contains_required_keys(registry):
    registry.save_prompt("assistant", "System.", notes="a note")
    entry = registry.list_versions("assistant")[0]
    assert set(entry.keys()) == {"version", "created_at", "notes"}


def test_list_versions_notes_are_correct(registry):
    registry.save_prompt("assistant", "v1.", notes="alpha")
    registry.save_prompt("assistant", "v2.", notes="beta")
    versions = registry.list_versions("assistant")
    assert versions[0]["notes"] == "alpha"
    assert versions[1]["notes"] == "beta"


def test_list_versions_returns_empty_for_unknown_name(registry):
    assert registry.list_versions("nonexistent") == []


# --------------------------------------------------------------------------- #
# set_active / get_active                                                       #
# --------------------------------------------------------------------------- #

def test_set_active_and_get_active_return_pinned_version(registry):
    registry.save_prompt("assistant", "v1.")
    registry.save_prompt("assistant", "v2.")
    registry.set_active("assistant", "assistant_v1")
    active = registry.get_active("assistant")
    assert active["version"] == "assistant_v1"
    assert active["system"] == "v1."


def test_set_active_can_pin_any_version(registry):
    registry.save_prompt("assistant", "v1.")
    registry.save_prompt("assistant", "v2.")
    registry.save_prompt("assistant", "v3.")
    registry.set_active("assistant", "assistant_v2")
    assert registry.get_active("assistant")["version"] == "assistant_v2"


def test_set_active_raises_keyerror_for_nonexistent_version(registry):
    registry.save_prompt("assistant", "v1.")
    with pytest.raises(KeyError):
        registry.set_active("assistant", "assistant_v99")


def test_get_active_raises_keyerror_for_unknown_name(registry):
    with pytest.raises(KeyError):
        registry.get_active("nonexistent")


# --------------------------------------------------------------------------- #
# get_active — fallback to latest                                               #
# --------------------------------------------------------------------------- #

def test_get_active_falls_back_to_latest_when_no_active_set(registry):
    registry.save_prompt("assistant", "v1.")
    registry.save_prompt("assistant", "v2.")
    # No set_active call — should return latest.
    active = registry.get_active("assistant")
    assert active["version"] == "assistant_v2"


def test_get_active_falls_back_after_set_active_is_overridden(registry):
    registry.save_prompt("assistant", "v1.")
    registry.save_prompt("assistant", "v2.")
    registry.set_active("assistant", "assistant_v1")
    # Override back to v2 explicitly, then check
    registry.set_active("assistant", "assistant_v2")
    assert registry.get_active("assistant")["version"] == "assistant_v2"


# --------------------------------------------------------------------------- #
# rollback                                                                      #
# --------------------------------------------------------------------------- #

def test_rollback_returns_previous_version(registry):
    registry.save_prompt("assistant", "v1.")
    registry.save_prompt("assistant", "v2.")
    registry.save_prompt("assistant", "v3.")
    rolled = registry.rollback("assistant")
    assert rolled["version"] == "assistant_v2"


def test_rollback_updates_active_pointer(registry):
    registry.save_prompt("assistant", "v1.")
    registry.save_prompt("assistant", "v2.")
    registry.rollback("assistant")
    assert registry.get_active("assistant")["version"] == "assistant_v1"


def test_rollback_from_explicitly_set_active(registry):
    registry.save_prompt("assistant", "v1.")
    registry.save_prompt("assistant", "v2.")
    registry.save_prompt("assistant", "v3.")
    registry.set_active("assistant", "assistant_v3")
    rolled = registry.rollback("assistant")
    assert rolled["version"] == "assistant_v2"


def test_rollback_raises_valueerror_at_version_1(registry):
    registry.save_prompt("assistant", "v1.")
    with pytest.raises(ValueError, match="already at version 1"):
        registry.rollback("assistant")


def test_rollback_raises_valueerror_when_pinned_at_v1(registry):
    registry.save_prompt("assistant", "v1.")
    registry.save_prompt("assistant", "v2.")
    registry.set_active("assistant", "assistant_v1")
    with pytest.raises(ValueError):
        registry.rollback("assistant")


def test_rollback_raises_keyerror_for_unknown_name(registry):
    with pytest.raises(KeyError):
        registry.rollback("nonexistent")


# --------------------------------------------------------------------------- #
# Thread safety                                                                 #
# --------------------------------------------------------------------------- #

def test_concurrent_saves_produce_unique_versions(tmp_path):
    """50 threads each saving once must yield 50 unique, gapless version strings."""
    registry = PromptRegistry(data_path=str(tmp_path / "prompts.json"))
    results = []
    errors = []
    lock = threading.Lock()

    def save():
        try:
            version = registry.save_prompt("concurrent", "system text.")
            with lock:
                results.append(version)
        except Exception as exc:
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=save) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == [], f"Threads raised exceptions: {errors}"
    assert len(results) == 50
    assert len(set(results)) == 50  # all unique

    # Version numbers must be gapless 1..50
    nums = sorted(int(v.split("_v")[1]) for v in results)
    assert nums == list(range(1, 51))


def test_concurrent_saves_leave_valid_json(tmp_path):
    """After concurrent writes the file must still be valid JSON."""
    path = tmp_path / "prompts.json"
    registry = PromptRegistry(data_path=str(path))

    threads = [
        threading.Thread(target=registry.save_prompt, args=("concurrent", f"system {i}."))
        for i in range(20)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    raw = json.loads(path.read_text())
    assert "prompts" in raw
    assert "active" in raw
    assert len(raw["prompts"]) == 20
