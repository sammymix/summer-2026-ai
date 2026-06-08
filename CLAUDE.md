# Summer 2025 AI Repo

## Rules (always follow these)
- Never hardcode API keys — always use os.getenv("ANTHROPIC_API_KEY")
- Always print token usage after every API call: input, output, and total
- Always run `source venv/bin/activate` before executing Python scripts
- New weekly projects go in their own subdirectory: week2-streaming/, week3-tools/, etc.

## File structure
- `api_call/` — Week 1 chatbot experiments (api_call.py, api_call1.py, api_call2.py)
- `week2-streaming/` — Week 2 FastAPI streaming backend
  - `main.py` — Async FastAPI server with SSE streaming via `anthropic.AsyncAnthropic`; uses prompt caching on the system block; CORS configured for localhost:3000 and localhost:8000
  - `static/` — Frontend assets served by the backend
- `modules/` — Reusable modules shared across weekly projects
  - `conversation_store.py` — SQLite-backed session/message logger with cost estimation
- `scripts/` — Standalone runnable demos
  - `demo_conversation_store.py` — Demo of the ConversationStore lifecycle
- `tests/` — pytest test suite
  - `test_conversation_store.py` — 25 tests for ConversationStore (uses :memory: DB)

## Known mistakes (add after every session)
- api_call1.py intentionally imports load_dotenv without calling it — do not add load_dotenv()
- total_tokens does not exist on the Usage object — calculate manually: input + output
- 529 is not a named exception in the SDK — catch it via APIStatusError + status_code check
- pytest is not pre-installed in venv — run `pip install pytest` before writing any test files

- Tests in api_call/ must use `import api_call` not `from api_call import api_call` —
  pytest adds the subdirectory to sys.path when there is no __init__.py

- Patching the module-level client: use monkeypatch.setattr(api_call, "client", mock_client) —
  not patch("api_call.api_call.client")

- Patching datetime: `from datetime import datetime` in api_call.py means the patch target
  is `api_call.datetime` not `datetime.datetime` — patch where it is used not where defined

- Mocking input() sequences: use `inputs = iter([...]); monkeypatch.setattr("builtins.input",
  lambda _: next(inputs))` — do not use side_effect directly on builtins.input

- Project requires `git init` before any git commands — repo was not initialized at project start
- Always check .gitignore exists before first commit — venv/ and .env must be excluded

- sqlite3 :memory: opens a fresh blank DB on every connect() call — when a class wraps
  SQLite and accepts db_path=":memory:", store a single persistent connection as an instance
  variable and reuse it; never call _get_connection(":memory:") on each method call

- Test methods inside a class must have `self` as the first parameter — omitting it causes
  pytest to pass the instance as a positional argument and raise TypeError

- week2 streaming uses `anthropic.AsyncAnthropic` (not the sync client) — all API calls must
  be `await`ed or used with `async with`/`async for`

- SSE token format in week2: `f"data: {token}\n\n"` — each SSE event needs the double newline;
  special sentinels are `[DONE]` and `[ERROR] ...` and `[USAGE] inp,out`

- Prompt caching in week2: system prompt is passed as a list of content blocks with
  `"cache_control": {"type": "ephemeral"}` — not a plain string

- `call_with_retry` in week2 is an async generator (`yield`-based), not a regular async function —
  it cannot be called with `await`; wrap it in `StreamingResponse(...)`

- Mid-stream retry is not meaningful once tokens have been sent — week2 only retries before
  the stream starts; errors after streaming begins are surfaced as `[ERROR]` events

## Commands
- Run chatbot: `python api_call/api_call.py`
- Run experiments: `python api_call/api_call2.py`
- Run week2 server: `uvicorn week2-streaming.main:app --reload --port 8000`
- Install dependencies: `pip install -r requirements.txt`
- Update after installing new package: `pip freeze > requirements.txt`
- Run tests: `pytest tests/ -v`