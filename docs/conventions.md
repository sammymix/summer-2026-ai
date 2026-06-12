# Conventions

Patterns consistently used across this repo. Follow these when writing new code.

---

## Naming

| Thing | Convention | Example |
|-------|-----------|---------|
| Files | `snake_case.py` | `api_client.py`, `conversation_store.py` |
| Classes | `PascalCase` | `APIClient`, `ConversationStore`, `PromptRegistry` |
| Functions / methods | `snake_case` | `get_active()`, `count_tokens()` |
| Private methods | `_snake_case` (leading underscore) | `_retry_with_backoff()`, `_build_system_block()` |
| Constants | `ALL_CAPS` | `_NO_RETRY_CODES`, `_HAIKU_MODEL`, `INPUT_PER_MILLION` |
| Module-level loggers | `logger = logging.getLogger(__name__)` | same in every module |

---

## Module structure

- **`modules/`** contains only importable classes and functions — never a `if __name__ == "__main__"` block
- **`scripts/`** are the runnable entry points — they import from `modules/`
- **Weekly projects** live in their own subdirectory: `week2-streaming/`, `week3-tools/`, etc.
- Each weekly project has its own local `modules/` for code that isn't shared

---

## Imports

Order: stdlib → third-party → local. One blank line between each group.

```python
import json
import logging
import os
from pathlib import Path

import anthropic
from pydantic import BaseModel

from modules.api_client import APIClient
from modules.pricing import INPUT_PER_TOKEN
```

Use absolute imports. No relative imports (`from . import ...`).

---

## Type hints

Use them on all public method signatures. Use the modern union syntax (`str | None`, not `Optional[str]`).
Use built-in generics (`list[dict]`, `tuple[str, dict]`, not `List`, `Tuple` from `typing`).

```python
def complete(
    self,
    system: str,
    messages: list[dict],
    max_tokens: int = 1024,
    use_cache: bool = True,
) -> tuple[str, dict]:
```

---

## Docstrings

Google style. Every public method gets a docstring with `Args:`, `Returns:`, and `Raises:` sections.
Private helpers get a one-line docstring only.

```python
def create_session(self, system_prompt: str) -> int:
    """
    Open a new conversation session.

    Args:
        system_prompt: The system prompt used for this session.

    Returns:
        The integer session_id of the newly created session.
    """
```

---

## Logging vs print

- **Use `logging`** for all operational output inside modules (retries, usage stats, errors)
- **Use `print()`** only in scripts (`scripts/`, `api_call/`) that are designed to produce terminal output
- Never use `print()` inside anything under `modules/` — it pollutes stdout in production

```python
# modules/ — correct
logger = logging.getLogger(__name__)
logger.warning("RateLimitError on attempt %d/%d", attempt + 1, self.max_retries)
logger.info("stream() OK — input=%d output=%d cost=$%.6f", ...)

# scripts/ — correct
print(f"Winner: {comparison['winner']}")
```

---

## API calls

- **Always go through `APIClient`** — never call `anthropic.Anthropic` directly outside of `api_client.py`
- **Always log token usage** after every call: input, output, cache read/write, and estimated cost
- `APIClient.complete()` returns `(response_text, usage_dict)`
- `APIClient.stream()` yields string tokens then a final `{"type": "usage", ...}` dict

```python
# Correct
text, usage = api_client.complete(system=system, messages=messages)
logger.info("input=%d output=%d cost=$%.6f", usage["input_tokens"], usage["output_tokens"], usage["estimated_cost_usd"])

# Wrong — never do this
client = anthropic.Anthropic(api_key=...)
response = client.messages.create(...)
```

---

## Environment variables

- API key: always `os.getenv("ANTHROPIC_API_KEY")` — never hardcoded, never in source
- Validate at startup: raise `RuntimeError` if the key is missing
- Load from `.env` only in week1 scripts via `python-dotenv`; week2+ validates at `APIClient.__init__`

---

## Error handling

- `APIClient` raises `APIError` (not raw SDK exceptions) — wrap everything at the boundary
- Catch `anthropic.RateLimitError`, `anthropic.APIStatusError`, `anthropic.APIConnectionError` inside `api_client.py` only
- Never retry: 400, 401, 403, 404, 413 — raise immediately
- Always retry with jitter: 429 (RateLimitError), 529 (overloaded), connection errors

---

## Streaming (SSE)

Wire format — every event ends with `\n\n`:

```
data: <token>\n\n
data: [USAGE] <input>,<output>\n\n
data: [DONE]\n\n
data: [ERROR] <message>\n\n
```

- Use a **sync generator** — `APIClient.stream()` is a regular `Generator`, not async
- Pass it directly to `StreamingResponse`; Starlette handles thread-pool offloading

---

## Prompt caching

Pass system as a list of content blocks, not a plain string:

```python
[{"type": "text", "text": system_text, "cache_control": {"type": "ephemeral"}}]
```

`APIClient._build_system_block()` handles this — always use `use_cache=True` (default) for the main server.

---

## SQLite / ConversationStore

- File-backed DB: use a context manager on each call (`with _get_connection(path) as conn`)
- In-memory DB (`:memory:`): store **one** persistent connection as `self._mem_conn` — never call `connect(":memory:")` more than once or you get a blank DB each time
- Always call `conn.commit()` explicitly after writes (row factory is set, auto-commit is off)

---

## PromptRegistry

- JSON file at `data/prompts.json` (CWD-relative — always run from `week2-streaming/`)
- Writes use both `threading.Lock` (intra-process) and `fcntl.LOCK_EX` (cross-process)
- Reads use `fcntl.LOCK_SH`
- Version strings: `"{name}_v{n}"` — e.g. `"startup_advisor_v2"`

---

## Pricing

Single source of truth: `modules/pricing.py` and `week2-streaming/modules/pricing.py` (keep in sync).
Never hardcode prices inline — always import from `pricing.py`.

```python
from modules.pricing import INPUT_PER_TOKEN, OUTPUT_PER_TOKEN
```

---

## Testing

- Test runner: `pytest tests/ -v` from the repo root
- Use `:memory:` DB for all `ConversationStore` tests
- Patch at the point of use, not at the definition:
  - Module-level client: `monkeypatch.setattr(module, "client", mock)`
  - datetime: `monkeypatch.setattr(module, "datetime", mock)` (not `datetime.datetime`)
- Mock `input()` sequences: `inputs = iter([...]); monkeypatch.setattr("builtins.input", lambda _: next(inputs))`
- Test methods in a class always take `self` as the first parameter
- Use Haiku for eval scoring in tests — never Sonnet

---

## Model selection

| Use case | Model |
|----------|-------|
| Production / generation | `claude-sonnet-4-5` |
| Eval scoring | `claude-haiku-4-5-20251001` |
| Fast / cheap experiments | `claude-haiku-4-5-20251001` |
