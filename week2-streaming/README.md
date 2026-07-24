# Week 2 — Streaming FastAPI Backend (+ Week 4 Document Q&A capstone)

A FastAPI backend that streams Claude responses over Server-Sent Events (SSE), backed by the reusable `APIClient` wrapper that every later week imports. This is the foundation project of the 13-week plan: prompt caching, retry/backoff, cost tracking, and tool-use streaming all get built here once and reused everywhere else.

**The Week 4 capstone (Document Q&A) is not a separate project.** It extends this same FastAPI app in place — `DOC_QA_SPEC.md`, the `/documents/*` endpoints in `main.py`, and `modules/document_store.py` were all added directly to `week2-streaming/` rather than a `week4-*/` directory. This README covers both.

## Quick start

```bash
cd /Users/samueljeanlys/Documents/summer-AI/week2-streaming
source ../venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
uvicorn main:app --reload --port 8000
```

Then open `http://localhost:8000` (redirects to `static/index.html`), or hit the API directly:

```bash
curl -N -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What is prompt caching?"}'

# Document Q&A (Week 4 capstone)
curl -X POST http://localhost:8000/documents/upload -F "file=@report.pdf"
curl -N -X POST http://localhost:8000/documents/1/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Summarize page 1"}'
```

Run tests: `pytest tests/ -v` (must be run from `week2-streaming/` — `PromptRegistry`'s `data/prompts.json` path is CWD-relative).

## Architecture / how it works

- `modules/api_client.py` — `APIClient` wraps the sync `anthropic.Anthropic` client: `complete()`, `stream()` (yields string tokens then a final usage dict), `complete_with_tools()`, retry with backoff+jitter (`_retry_with_backoff`), and cost calculation. This is the class every later week is required to call instead of the raw SDK.
- `main.py` — the FastAPI app. Two SSE code paths exist: the older sync `_sse_generator()` (kept for reference, uses `APIClient.stream()`, no tools) and the current `_sse_generator_tools()` used by both `/chat` and `/documents/{id}/chat`, which drives `modules/streaming_tool_loop.stream_with_tools()` against an `AsyncAnthropic` client with the shared `TOOLS`/`TOOL_FUNCTIONS` from repo-root `modules/tool_assistant.py`.
- `modules/document_store.py` — `DocumentStore`: validates PDF magic bytes (`%PDF`), estimates tokens (`file_size/1000 * 1.5`) and pages (`tokens/500`), saves the file as `doc_{id}_{filename}` under `data/uploads/`, and tracks metadata in `data/documents.db`.
- `modules/prompt_registry.py` — `PromptRegistry`: versioned system prompts in `data/prompts.json`, guarded by both a `threading.Lock` (intra-process) and `fcntl.flock` (cross-process). Reads use `LOCK_SH`, writes use `LOCK_EX`.
- `modules/prompt_evaluator.py` — `PromptEvaluator`: runs `EvalCase`s against a system prompt N times each, scores each response with a separate Haiku-model `APIClient` instance as an objective judge, and returns aggregate stats (`mean_score`, `passed = mean_score >= 0.7`). `compare_prompts()` runs two prompts head-to-head and picks a winner.
- Data flow for `/documents/{id}/chat`: load the PDF bytes from disk → base64-encode → build a `user` message with a `document` content block (cached via `cache_control`) + the question text → hand off to `_sse_generator_tools()` → `stream_with_tools()` streams tokens/tool events over SSE, persisting the turn to `ConversationStore` with `document_id` once `[DONE]` fires.
- `ConversationStore.create_session()` takes an optional `document_id` (a schema addition made specifically for Week 4) so document-chat sessions can be queried back via `get_sessions_for_document()`.

## Configuration & usage

- Env var: `ANTHROPIC_API_KEY` (required — `main.py` raises `RuntimeError` at import time if missing).
- Model: `claude-sonnet-4-5` (`MODEL` constant in `main.py`); eval scoring in `prompt_evaluator.py` always uses `claude-haiku-4-5-20251001`.
- Upload limits: 10 MB max file size, ~50 pages / 50,000 estimated tokens max (`_MAX_UPLOAD_BYTES`, `_MAX_TOKEN_ESTIMATE` in `main.py`).
- CORS is currently locked to `http://localhost:3000` and `http://localhost:8000`.
- SSE wire format: `data: <token>\n\n`, plus `[SESSION]`, `[USAGE]`, `[TOOL_USE]`, `[TOOL_RESULT]`, `[DONE]`, `[ERROR]` sentinel events (double newline is required — a single `\n` will not flush in some clients).
- `PromptRegistry(data_path="data/prompts.json")` is CWD-relative — always launch uvicorn from inside `week2-streaming/`.

## Known gotchas

- `_sse_generator_tools()` (not the old sync `_sse_generator()`) is what both `/chat` and `/documents/{id}/chat` actually use — the sync path is legacy.
- `stream_with_tools` requires `AsyncAnthropic`, not the sync `Anthropic` client `APIClient` wraps — `main.py` keeps a separate `async_client` alongside `api_client` for this reason.
- `APIClient.stream()` uses the sync `Anthropic` client on purpose — Starlette runs sync generators in a thread pool, so don't wrap it in an async function.
- SSE format is `f"data: {token}\n\n"` — the double newline is load-bearing.
- `PromptRegistry` data path is CWD-relative, so the server must always be launched from `week2-streaming/`.
- `pricing.py` exists in both repo-root `modules/` and `week2-streaming/modules/` — they must be kept in sync manually; there's no single source of truth enforced by code.
- `DocumentStore` has no `_migrate()` method yet — any schema change to the `documents` table requires deleting `data/documents.db` in dev, unlike `ConversationStore` which does have `_migrate()`.
- `total_tokens` does not exist on the SDK's `Usage` object anywhere in this codebase — always compute `input_tokens + output_tokens`.

## Status

Both the Week 2 streaming backend and the Week 4 Document Q&A capstone are complete and live in this same directory/app — there is no separate `week4-*` folder by design. `modules/agent_utils.py` is also present here (mirrored from Week 5) but is not used by anything in `main.py`.
