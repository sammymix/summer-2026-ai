# Summer 2026 AI Learning Repo

## What this is
Python learning repo — Anthropic API, Claude Code, Agentic AI, AWS.
13-week plan. Currently: Week 2, Month 1 (Anthropic API deep dive).

## Stack
See @docs/stack.md

## Conventions
See @docs/conventions.md

## Rules (always follow these)
- All API calls go through APIClient — never call anthropic SDK directly
- Never hardcode API keys — always use os.getenv("ANTHROPIC_API_KEY")
- Always print/log token usage after every API call: input, output, and total
- Always run `source venv/bin/activate` before executing Python scripts
- New weekly projects go in their own subdirectory: week2-streaming/, week3-tools/, week4-capstone/, etc.
- modules/ contains only importable classes — no if __name__ == "__main__" blocks

## Project structure (addition)
.claude/hooks/check_dangerous_patterns.py — blocks eval/exec/compile/
  os.system in week3-tools/**/*.py before any write
.claude/agents/tool-reviewer.md — read-only subagent reviewing 
  tool definitions for description quality, schema alignment, 
  error handling, security boundaries

## Workflow for adding any new tool
1. Write the tool definition + function
2. PreToolUse hook runs automatically — blocks dangerous patterns
3. Run tool-reviewer subagent on the file
4. Fix flagged issues, re-run subagent until clean
5. Add to tool_eval_suite.py if it changes Claude's tool-selection 
   behavior in testable ways

## File structure

```
api_call/                        ← Week 1 chatbot experiments
  api_call.py, api_call1.py, api_call2.py

modules/                         ← Top-level shared modules (used across all weeks)
  conversation_store.py          ← SQLite-backed session/message logger with cost estimation
  pricing.py                     ← Pricing constants (INPUT_PER_TOKEN, OUTPUT_PER_TOKEN, etc.)

week2-streaming/                 ← Week 2 FastAPI streaming backend
  main.py                        ← FastAPI server; SSE streaming via APIClient; prompt caching on system block;
                                    CORS for localhost:3000 and localhost:8000; run from THIS directory
  static/index.html              ← Chat UI, served at http://localhost:8000/
  modules/                       ← Week 2 local modules (NOT shared with other weeks)
    api_client.py                ← Production Anthropic wrapper — use this for all API calls
    prompt_registry.py           ← Prompt versioning and rollback; stores data at data/prompts.json (CWD-relative)
    prompt_evaluator.py          ← Automated prompt quality scoring (Haiku as judge)
    pricing.py                   ← Pricing constants (duplicate of top-level for week2 import isolation)
  scripts/
    run_evals.py                 ← Runs prompt comparison evals; must be run from week2-streaming/
  data/
    prompts.json                 ← Auto-created by PromptRegistry (CWD-relative, see known mistakes)

tests/                           ← pytest test suite (run from repo root)
  test_conversation_store.py     ← 25 tests for ConversationStore (uses :memory: DB)

docs/                            ← Reference docs linked from CLAUDE.md
```


## Known mistakes

### Anthropic SDK
- `total_tokens` does not exist on the Usage object — calculate manually: `input_tokens + output_tokens`
- 529 is not a named exception in the SDK — catch it via `APIStatusError` + `status_code == 529` check
- Never retry 400, 401, 403, 404, or 413 errors — these are permanent failures; retrying wastes money
- Always check `Retry-After` header before computing exponential backoff
- Jitter must be added to backoff wait times — prevents thundering herd
- APIClient must wrap all SDK exceptions — never expose raw SDK errors to callers
- `stream()` must yield a final dict with `type="usage"` so callers can track cost
- Use `logging` module, not `print()`, for retry warnings — `print()` pollutes stdout in production
- - SQLite schema changes require either deleting the database (dev) 
  or running ALTER TABLE migrations (production)
- Never change column names or add columns without a migration plan
- DocumentStore._migrate() should run on every startup to self-heal schema
- Multiple tool_use blocks in one response → ALL results go in 
  ONE tool_result message, not separate messages
- File path security: use Path.resolve() + is_relative_to(), 
  never string matching on ".."
- Sandboxed tool functions must return error STRINGS not raise — 
  Claude needs to see errors as tool_results to reason about them
- Server-side tools (web_search) bypass your tool execution loop 
  entirely — don't write execution code for them
- PreToolUse hooks receive JSON via stdin — must parse correctly 
  or hook silently does nothing (fails open, not closed — DANGEROUS)
- Hook regex must use word boundaries — "evaluate" must not 
  match "eval" pattern
- Subagent review is not a substitute for the hook — hook is 
  certain/fast, subagent is judgment/slower — use both
### Streaming / SSE (week2)
- SSE token format: `f"data: {token}\n\n"` — each event needs the double newline
- Special sentinels: `[DONE]`, `[ERROR] ...`, `[USAGE] inp,out`
- Mid-stream retry is not meaningful once tokens have been sent — only retry before the stream opens; errors after streaming begins are surfaced as `[ERROR]` events
- APIClient uses the sync `anthropic.Anthropic` client (not `AsyncAnthropic`) — its `stream()` is a regular `Generator`, not an async generator; Starlette's `StreamingResponse` runs sync generators in a thread pool via `iterate_in_threadpool`, so passing a sync generator is correct and won't block the event loop — do not write an async wrapper around it

### Prompt caching (week2)
- System prompt must be passed as a list of content blocks with `"cache_control": {"type": "ephemeral"}` — not a plain string

### PromptRegistry (week2)
- `data_path` defaults to `"data/prompts.json"` and is **CWD-relative** — if you run `uvicorn` from the repo root, it writes to `<root>/data/prompts.json`; if from `week2-streaming/`, it writes to `week2-streaming/data/prompts.json`. Always run the server from `week2-streaming/` to be consistent with eval scripts.
- Must use file locking — concurrent writes corrupt the JSON; `fcntl.flock` handles cross-process safety, `threading.Lock` handles intra-process safety (both are needed on macOS/Linux)
- `fcntl` is Unix-only — will not work on Windows

### Prompt evaluation (week2)
- Eval scoring must use Haiku, not Sonnet — evals run many times; cost adds up
- `compare_prompts` winner field is `"system_a"`, `"system_b"`, or `"tie"` — not `"a"` or `"b"`
- `EvalCase.expected_not` traits must be specific — vague traits produce inconsistent Haiku scores
- Always run evals before changing the active prompt — never change a live prompt without data

### Images (Anthropic URL source)
- Anthropic URL image source fails on URLs with bot protection (Wikipedia, some CDNs) — use base64 encoding instead for reliability
- The URL must be directly accessible by Anthropic's servers with no auth, redirects, or bot detection

### Pricing module
- `pricing.py` exists in both `modules/` (top-level) and `week2-streaming/modules/` — both must be kept in sync; `conversation_store.py` imports from the top-level one, `api_client.py` imports from the week2 one

### pytest / testing
- pytest is not pre-installed in venv — run `pip install pytest` before writing any test files
- Tests in `api_call/` must use `import api_call`, not `from api_call import api_call` — pytest adds the subdirectory to `sys.path` when there is no `__init__.py`
- Patching the module-level client: use `monkeypatch.setattr(api_call, "client", mock_client)` — not `patch("api_call.api_call.client")`
- Patching datetime: `from datetime import datetime` in `api_call.py` means the patch target is `api_call.datetime`, not `datetime.datetime` — patch where it is used, not where it is defined
- Mocking `input()` sequences: use `inputs = iter([...]); monkeypatch.setattr("builtins.input", lambda _: next(inputs))` — do not use `side_effect` directly on `builtins.input`
- Test methods inside a class must have `self` as the first parameter — omitting it causes pytest to pass the instance as a positional argument and raise `TypeError`

### SQLite / ConversationStore
- `sqlite3 :memory:` opens a fresh blank DB on every `connect()` call — store a single persistent connection as an instance variable and reuse it; never call `_get_connection(":memory:")` on each method call

### api_call1.py (week1)
- Intentionally imports `load_dotenv` without calling it — do not add `load_dotenv()`


## Commands

```bash
# Activate environment (always first)
source venv/bin/activate

# Week 1
python api_call/api_call.py        # Multi-turn CLI chatbot
python api_call/api_call2.py       # System prompt / temperature experiments

# Week 2 (run from week2-streaming/ directory)
cd week2-streaming
uvicorn main:app --reload --port 8000   # Start server → http://localhost:8000
python scripts/run_evals.py             # Run prompt comparison evals

# Tests (run from repo root)
pytest tests/ -v

# Dependencies
pip install -r requirements.txt
pip freeze > requirements.txt      # Update after installing new packages
```
