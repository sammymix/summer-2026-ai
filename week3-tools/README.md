# Week 3 — Tool-Use Research Assistant

A progression of tool-use demos culminating in `research_assistant.py`, an interactive CLI assistant with five client-side tools (time lookup, safe math, sandboxed file reading, word counting, file size). This week teaches the manual tool loop that every later agent (Week 5 onward) builds on: think → act → observe → loop, plus tool-calling evals, structured extraction via forced tool use, and graceful tool failure handling.

## Quick start

```bash
cd /Users/samueljeanlys/Documents/summer-AI
source venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
python week3-tools/research_assistant.py
```

Example:

```
Research Assistant  —  tools: get_current_time, calculate, read_file, word_count, get_file_size
Type 'quit' to exit.

You: What time is it in Tokyo, and what's 15% of 200?
  [API call #1]
  [stop_reason=tool_use]
  [2 tool(s) requested]
  [tool] get_current_time({'timezone': 'Asia/Tokyo'})
  [tool] calculate({'expression': '0.15 * 200'})
  [API call #2]
  [stop_reason=end_turn]

Assistant: It's currently ... in Tokyo, and 15% of 200 is 30.0.
```

Other scripts in this directory are standalone demos, not part of the assistant — run any of them directly the same way (`python week3-tools/<file>.py`):

| File | Demonstrates |
|---|---|
| `tool_loop_demo.py` | The minimal single-tool loop (`get_current_time`) — Day 1 |
| `multi_tool_demo.py` | `tool_choice` modes: `auto`, forced `tool`, and no-tool-needed |
| `web_search_demo.py` | Anthropic's server-side `web_search_20250305` tool — uses the raw SDK directly because `APIClient.complete()` has no `tools` parameter |
| `file_tools_demo.py` | Sandboxed `read_file` + parallel tool calls + a path-traversal security test |
| `structured_extraction.py` | Forced tool use for structured extraction (job postings, feedback, meeting notes) — `response.content[0].input` is already a dict, no `json.loads()` needed |
| `tool_eval_suite.py` | Exact-match tool-calling eval: did Claude call the right tool with the right args (no LLM judge) |
| `tool_failures_demo.py` | Three deliberately unreliable tools (`flaky_api_call`, `slow_api_call`, `missing_file_read`) that return error strings instead of raising |
| `streaming_tool_demo.py` | Standalone driver for `modules/streaming_tool_loop.stream_with_tools()`, printing every SSE event live |

## Architecture / how it works

- None of these scripts have a local `modules/` package yet — every file does `sys.path.insert(0, .../week2-streaming)` and imports `APIClient`/`APIError` from `week2-streaming/modules/api_client.py`.
- `research_assistant.py`'s `run_conversation()` is the generalized tool loop: call `APIClient.complete_with_tools()` → if `stop_reason == "tool_use"`, collect **all** `tool_use` blocks in the response (Claude may request several in parallel), execute each via a `tool_functions` dict, and append one `assistant` turn plus **one** `user` turn containing all `tool_result` blocks → loop again. If `stop_reason != "tool_use"`, return the final text.
- `calculate()` is a safe AST-based evaluator (`ast.parse(..., mode="eval")` + a recursive `_eval_node()` walker) — no `eval()`/`exec()` anywhere, and it explicitly caps exponents at 1000 to prevent a `**` bomb.
- `read_file()` / `get_file_size()` enforce a sandbox: `(SANDBOX_DIR / filepath).resolve()` then `resolved.is_relative_to(SANDBOX_DIR)` — pure string matching on the path is never used, since that's the classic way sandbox escapes slip through.
- Every tool function returns an **error string** on failure (`"Error: ..."`) rather than raising — this is a hard rule carried into every later week so Claude sees failures as `tool_result` content it can reason about, not a crashed process.

## Configuration & usage

- Env var: `ANTHROPIC_API_KEY` (validated inside `APIClient.__init__`).
- Model: whatever `APIClient()` defaults to (`claude-sonnet-4-5`); tool-eval scoring, where applicable, follows the repo convention of using Haiku.
- Sandbox root: `week3-tools/sandbox/` (contains `project_notes.txt`) — `read_file`/`get_file_size` reject anything outside it, including `../` traversal and absolute paths.
- File size limit for `read_file`: 10,240 bytes (10 KB).
- Run everything from the repo root so the `sys.path.insert` relative-path math resolves correctly.

## Known gotchas

- Multiple `tool_use` blocks in a single Claude response must all be answered in **one** `tool_result`-bearing user message, not one message per tool — the API rejects split responses.
- Sandbox path checks must use `Path.resolve()` + `is_relative_to()`, never string prefix matching — string matching is trivially bypassed by symlinks or `..` sequences that still start with the right prefix.
- Server-side tools like `web_search` bypass your own execution loop entirely — the response comes back with `stop_reason="end_turn"` already, not `tool_use`, so `web_search_demo.py` uses the raw `anthropic` SDK client rather than `APIClient` (which has no `tools` param on `complete()`).
- Tool functions must return error strings, never raise — `flaky_api_call`, `slow_api_call`, and `missing_file_read` in `tool_failures_demo.py` all follow this, and the system prompt explicitly tells Claude not to blindly retry a failed call.
- `_process_tool_use_blocks`-style logic (in the shared `streaming_tool_loop.py` this week's assistant does not use directly, but the successor to `research_assistant.py`'s loop) must handle five cases explicitly: single tool, multiple tools, unknown tool, text-only response, and empty content.

## Status

Complete. `research_assistant.py` is the most complete artifact of the week; the other `*_demo.py` files are incremental teaching scripts (Day 1–3) that are superseded by it but kept for reference. The manual `while True` tool loop pattern here is what `modules/streaming_tool_loop.py` (introduced in Week 2/4) and every Week 5+ agent generalizes into an async, SSE-aware version.
