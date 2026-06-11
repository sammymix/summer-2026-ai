"""Prompt versioning and management system."""

import fcntl
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class PromptRegistry:
    """Versioned prompt storage backed by a JSON file.

    JSON schema:
        {
          "prompts": { "<name>_v<n>": { name, version, system, notes, created_at } },
          "active":  { "<name>": "<name>_v<n>" }
        }
    """

    def __init__(self, data_path: str = "data/prompts.json") -> None:
        self._path = Path(data_path)
        self._thread_lock = threading.Lock()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self._path.write_text(json.dumps({"prompts": {}, "active": {}}, indent=2))

    # ------------------------------------------------------------------ #
    # Internal helpers                                                      #
    # ------------------------------------------------------------------ #

    def _read(self) -> dict:
        """Read the JSON file under a shared lock."""
        with open(self._path) as f:
            fcntl.flock(f, fcntl.LOCK_SH)
            try:
                return json.load(f)
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def _read_write(self, updater) -> Any:
        """Exclusively lock the file, apply updater(data) -> result, flush.

        Uses a threading.Lock for intra-process safety and fcntl.flock for
        cross-process safety (fcntl.flock alone is per-process on macOS/Linux
        and does not block threads within the same process).
        """
        with self._thread_lock:
            with open(self._path, "r+") as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                try:
                    data = json.load(f)
                    result = updater(data)
                    f.seek(0)
                    f.truncate()
                    json.dump(data, f, indent=2)
                    return result
                finally:
                    fcntl.flock(f, fcntl.LOCK_UN)

    def _sorted_versions(self, data: dict, name: str) -> list[str]:
        """Return version strings for `name` sorted oldest→newest by version number."""
        prefix = f"{name}_v"
        versions = [v for v in data["prompts"] if v.startswith(prefix)]
        versions.sort(key=lambda v: int(v[len(prefix):]))
        return versions

    # ------------------------------------------------------------------ #
    # Public API                                                            #
    # ------------------------------------------------------------------ #

    def save_prompt(self, name: str, system: str, notes: str = "") -> str:
        """Save a new version of a prompt and return the version string.

        The version string is ``"{name}_v{n}"`` where n increments from 1.

        Args:
            name:   Logical prompt name (e.g. "coding_assistant").
            system: System-prompt text.
            notes:  Optional human-readable notes about this version.

        Returns:
            The generated version string (e.g. "coding_assistant_v3").
        """
        def _update(data: dict) -> str:
            existing = self._sorted_versions(data, name)
            n = len(existing) + 1
            version = f"{name}_v{n}"
            data["prompts"][version] = {
                "name": name,
                "version": version,
                "system": system,
                "notes": notes,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            logger.info("Saved prompt %s", version)
            return version

        return self._read_write(_update)

    def get_prompt(self, version_string: str) -> dict:
        """Return the full prompt dict for an exact version string.

        Args:
            version_string: e.g. "coding_assistant_v2"

        Returns:
            Dict with keys: name, version, system, notes, created_at.

        Raises:
            KeyError: If version_string does not exist.
        """
        data = self._read()
        if version_string not in data["prompts"]:
            raise KeyError(version_string)
        return data["prompts"][version_string]

    def get_latest(self, name: str) -> dict:
        """Return the most recently saved version of a named prompt.

        Args:
            name: Logical prompt name.

        Returns:
            Full prompt dict for the latest version.

        Raises:
            KeyError: If no prompt with that name exists.
        """
        data = self._read()
        versions = self._sorted_versions(data, name)
        if not versions:
            raise KeyError(name)
        return data["prompts"][versions[-1]]

    def list_versions(self, name: str) -> list[dict]:
        """Return summary dicts for all versions of a prompt, oldest first.

        Args:
            name: Logical prompt name.

        Returns:
            List of dicts each with: version, created_at, notes.
            Empty list if the prompt name has never been saved.
        """
        data = self._read()
        versions = self._sorted_versions(data, name)
        return [
            {
                "version": v,
                "created_at": data["prompts"][v]["created_at"],
                "notes": data["prompts"][v]["notes"],
            }
            for v in versions
        ]

    def set_active(self, name: str, version_string: str) -> None:
        """Mark a specific version as the active one for a prompt name.

        Args:
            name:           Logical prompt name.
            version_string: Version to activate (must already exist).

        Raises:
            KeyError: If version_string does not exist in storage.
        """
        def _update(data: dict) -> None:
            if version_string not in data["prompts"]:
                raise KeyError(version_string)
            data["active"][name] = version_string
            logger.info("Set active version for '%s' → %s", name, version_string)

        self._read_write(_update)

    def get_active(self, name: str) -> dict:
        """Return the active version, falling back to the latest if none set.

        Args:
            name: Logical prompt name.

        Returns:
            Full prompt dict for the active (or latest) version.

        Raises:
            KeyError: If no prompt with that name exists at all.
        """
        data = self._read()
        version_string = data["active"].get(name)
        if version_string and version_string in data["prompts"]:
            return data["prompts"][version_string]
        # Fall back to latest (single read — no second _read() call)
        versions = self._sorted_versions(data, name)
        if not versions:
            raise KeyError(name)
        return data["prompts"][versions[-1]]

    def rollback(self, name: str) -> dict:
        """Roll the active version back one step to the previous version.

        Args:
            name: Logical prompt name.

        Returns:
            Full prompt dict for the version that was rolled back to.

        Raises:
            KeyError:   If no prompt with that name exists.
            ValueError: If the active version is already the first (v1).
        """
        def _update(data: dict) -> dict:
            versions = self._sorted_versions(data, name)
            if not versions:
                raise KeyError(name)

            current = data["active"].get(name, versions[-1])
            if current not in versions:
                current = versions[-1]

            idx = versions.index(current)
            if idx == 0:
                raise ValueError(
                    f"Cannot roll back '{name}': already at version 1 ({current})"
                )

            previous = versions[idx - 1]
            data["active"][name] = previous
            logger.info("Rolled back '%s': %s → %s", name, current, previous)
            return data["prompts"][previous]

        return self._read_write(_update)
