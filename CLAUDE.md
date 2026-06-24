# Summer 2026 AI Learning Repo

## What this is
Python learning repo — Anthropic API, Claude Code, Agentic AI, AWS.
13-week plan. Currently: Week 3 complete (tool use + async streaming loop); Week 4 upcoming.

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
  os.system before any Write or Edit. Guarded paths (keep this list narrow
  and explicit — don't add whole directories without documenting why):
    - week3-tools/**/*.py  — sandboxed tool implementations
    - modules/tool_assistant.py  — contains calculate(), which processes
        user-supplied math expressions; same eval/exec attack surface as
        week3-tools/. Listed explicitly rather than guarding all of modules/
        because no other file in modules/ has this exposure.
    - week2-streaming/modules/**/*.py  — Week 2 backend modules that may
        integrate tool-execution code during Day 7's integration work;
        guarded proactively because any tool dispatch added here has the
        same eval/exec attack surface as the Week 3 tools.
.claude/agents/tool-reviewer.md — read-only subagent reviewing 
  tool definitions for description quality, schema alignment, 
  error handling, security boundaries

## Project structure (Week 3 addition)
modules/tool_assistant.py — consolidated tool implementations (get_current_time,
  calculate, read_file, word_count, get_file_size), tool schemas (TOOLS),
  TOOL_FUNCTIONS dispatch map, run_conversation loop, and extract_structured.
  _process_tool_use_blocks() is the pure-logic core — no API calls, testable
  with SimpleNamespace fakes.

modules/streaming_tool_loop.py — async streaming tool-use loop for SSE.
  stream_with_tools(client, messages, system_block, tools, tool_functions,
  model, max_tokens, max_rounds) → AsyncGenerator[str, None].
  Uses anthropic.AsyncAnthropic. Yields data: events (token, [TOOL_USE],
  [TOOL_RESULT], [USAGE], [DONE], [ERROR]). Retry logic (RateLimitError,
  529, APIConnectionError) only fires before the stream opens — mid-stream
  errors surface as [ERROR] to avoid duplicate tokens. max_rounds=5 guards
  against infinite tool-use loops.

week3-tools/ — per-day demo scripts (not importable):
  tool_loop_demo.py, multi_tool_demo.py, file_tools_demo.py,
  web_search_demo.py, tool_failures_demo.py, research_assistant.py,
  structured_extraction.py, tool_eval_suite.py,
  streaming_tool_demo.py  ← Day 6: live demo of stream_with_tools

tests/test_tool_assistant.py — 54 tests covering:
  - Pure tool function tests (no mocking)
  - Adversarial calculate() tests (regression guard for AST injection attempts)
  - Sandboxed file tests (path traversal, size limits)
  - run_conversation loop tests (mocked API responses, no API cost)
  - extract_structured tests (mocked)

tests/test_process_tool_use_blocks.py — 24 focused tests for
  _process_tool_use_blocks() alone: single block, multiple blocks,
  unknown tool, text-only content, empty content

tests/test_streaming_tool_loop.py — 41 tests for stream_with_tools:
  - SSE format (prefix, double-newline, sentinel strings)
  - Direct answer (no tool calls), single tool round, multi-round
  - max_rounds guard (error emitted, API not called beyond limit)
  - Tool execution: unknown tool, tool exception, multiple blocks,
    multiple results in one user message, text blocks skipped
  - Usage accumulation across rounds (cumulative, emitted exactly once)
  - Retry: RateLimitError/529/connection retry; 400/401 no-retry;
    retries exhausted; mid-stream error → [ERROR] not retry; Retry-After header
  - Tool result truncation: SSE ≤ 500 chars; full result sent to Claude
  - Input messages list not mutated across rounds

## Week 2 + Week 3 integration (Day 7)
/chat now supports tool use. Tools execute server-side within a single request via
modules/streaming_tool_loop.py. [TOOL_USE]/[TOOL_RESULT] SSE events provide UI
feedback only — client history remains plain text pairs (only text tokens are
collected into assistant_chunks for ConversationStore persistence).

Timeout: 60 000 ms (increased from 30 000 ms in index.html to accommodate
web_search and multi-round tool calls).

_sse_generator (sync, no tools) is kept in main.py but no longer used by any
route — /documents/{id}/chat was migrated to _sse_generator_tools() in Week 4
Day 2. Do not remove it yet; it serves as a reference for the sync path.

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
  tool_assistant.py              ← Tool implementations, schemas, TOOL_FUNCTIONS dispatch, run_conversation, extract_structured
  streaming_tool_loop.py         ← Async SSE streaming tool-use loop (stream_with_tools)

week2-streaming/                 ← Week 2 FastAPI streaming backend
  main.py                        ← FastAPI server; both /chat and /documents/{id}/chat use
                                    _sse_generator_tools + stream_with_tools (tool-enabled, async);
                                    prompt caching on system block and document block; CORS for
                                    localhost:3000 and localhost:8000; run from THIS directory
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
  test_tool_assistant.py         ← 54 tests: tool functions, run_conversation, extract_structured
  test_process_tool_use_blocks.py← 24 tests: _process_tool_use_blocks() in isolation
  test_streaming_tool_loop.py    ← 41 tests: stream_with_tools (MockClient, no API calls)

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
- SQLite schema changes require either deleting the database (dev) 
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

### Tool use / tool_assistant.py (week3)
- Eval/judgment tests (week3-tools/tool_eval_suite.py) are SEPARATE from unit
  tests — they cost API calls and measure Claude's tool-selection behavior, not
  code correctness. Run unit tests on every change; run the eval suite occasionally.
- _process_tool_use_blocks() must handle: single block, multiple blocks,
  unknown tool name, text-only content (no tool_use), empty content —
  test all five explicitly
- Timezone tests must account for daylight saving time — don't hardcode "CST"
  if the test date could fall in CDT period; assert on "CST" or "CDT" together

### Async streaming tool loop / streaming_tool_loop.py (week3 day6)
- Use `anthropic.AsyncAnthropic`, not `anthropic.Anthropic` — stream_with_tools
  is an async generator; passing a sync client will break at runtime
- The `opened` flag pattern: set `opened = True` as the first line inside
  `async with client.messages.stream() as stream:`. Exceptions before that line
  (context manager failed to open) → retry is safe. Exceptions after → tokens
  may already be sent, so retry would duplicate output; surface as [ERROR] instead
- `@asynccontextmanager` propagates exceptions from the `with` body: if no
  try/except surrounds the `yield`, exceptions thrown inside the block (e.g. from
  `get_final_message()`) propagate normally to the outer `try/except` — do not
  add a bare `except` unless you intend to suppress them
- `[USAGE]` accumulates tokens across ALL rounds and is emitted ONCE at the end —
  never use the last round's usage alone; tool-use rounds consume tokens too
- max_rounds is not optional safety; without it Claude can loop indefinitely
  if a tool's error string confuses it into retrying with slightly different args
- Testing async generators without pytest-asyncio: wrap in `asyncio.run(_collect(gen))`
  where `_collect` drains the generator into a list — simpler than pytest-asyncio
  and consistent with the rest of the test suite
- Patch `asyncio.sleep` (not `streaming_tool_loop.asyncio.sleep`) for retry tests —
  the module references `asyncio.sleep` at call time, so patching the global works;
  use `patch("asyncio.sleep", new=AsyncMock(return_value=None))`
- In test payload helpers, use `.rstrip("\n")` not `.strip()` to strip SSE
  trailing newlines — `.strip()` silently eats leading spaces from text tokens,
  causing token-content assertions to fail on tokens like `" world"`

### api_call1.py (week1)
- Intentionally imports `load_dotenv` without calling it — do not add `load_dotenv()`
- MCP server access can default broader than intended — always 
  explicitly verify read-only scoping with a rejected write 
  attempt before trusting the connection
  
## Architecture update (Week 4 Day 2)
/documents/{id}/chat is being migrated from _sse_generator() 
(old sync non-tool path) to _sse_generator_tools() (Week 3 tool 
path) as part of the June capstone. The previous CLAUDE.md note 
accepting the simpler sync path is now superseded — capstone 
scope requires tools in document conversations.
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

# Week 3 (run from repo root)
python week3-tools/streaming_tool_demo.py   # Live async streaming tool-use demo

# Tests (run from repo root)
pytest tests/ -v

# Dependencies
pip install -r requirements.txt
pip freeze > requirements.txt      # Update after installing new packages
```
