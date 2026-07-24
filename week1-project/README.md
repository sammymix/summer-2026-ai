# Week 1 — CLI Chatbot

A terminal chatbot: multi-turn conversation, streaming output, prompt caching, retry handling, and SQLite persistence via the shared `ConversationStore`. This is the entry point for the 13-week plan — it originally established the patterns (retry logic, token/cost accounting, session persistence) that Week 2 formalized into `APIClient`. It has since been migrated onto `APIClient` itself, once that module existed, so the whole repo actually follows the "never call the SDK directly outside `api_client.py`" rule rather than Week 1 being a permanent exception to it.

## Quick start

```bash
cd /Users/samueljeanlys/Documents/summer-AI
source venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
python week1-project/chatbot.py
```

Example session:

```
Startup Advisor ready. Type /help for commands.

You: What's the fastest way to validate a SaaS idea?
Assistant: ...(streamed response)...
[tokens] input=142 output=210 cache_read=0 cache_creation=142 total=352 | est. cost=$0.003576

You: /cost
Session totals:
  ...
You: /quit
```

## Architecture / how it works

- `chatbot.py` is a single-file script (not a `modules/` class). It imports `APIClient`/`APIError` from `week2-streaming/modules/api_client.py` via `sys.path.insert` (hyphenated directory, can't import as a package — see `docs/architecture.md`), and a single module-level `client = APIClient()` instance is reused across the whole session.
- `call_stream(history)` consumes `client.stream(...)`, a generator that yields string tokens (printed as they arrive) and then a final `{"type": "usage", ...}` dict. All retry/backoff/jitter happens inside `APIClient._retry_with_backoff` — `chatbot.py` no longer implements its own retry loop.
- `history` is a plain list of `{"role", "content"}` dicts held in `main()`'s loop; on a failed call, `history.pop()` removes the just-added user turn so history stays consistent with what was actually sent.
- `ConversationStore` (from repo-root `modules/conversation_store.py`) persists every turn to `data/conversations.db`. `chatbot.py` reaches it via `sys.path.insert(0, str(Path(__file__).parent.parent))` since `week1-project` isn't a package.
- Slash commands (`/help`, `/save`, `/history`, `/cost`, `/quit`) are handled inline in the `main()` REPL loop — `/save` writes the in-memory history to `conversations/conversation_<timestamp>.json`.

## Configuration & usage

- Env var: `ANTHROPIC_API_KEY` — the script calls `sys.exit()` immediately if it's missing, rather than failing on the first API call.
- Model, retry count, and pricing are all `APIClient` defaults (`claude-sonnet-4-5`, `max_retries=4`) — nothing is hardcoded or duplicated in `chatbot.py` anymore.
- `max_tokens=1024` per turn (the default `APIClient.stream()` uses if not overridden).
- Cost tracking: each turn's `estimated_cost_usd` (computed by `APIClient` from `modules/pricing.py`'s rates) is summed into `totals["cost"]` for the `/cost` display — no local pricing math.

## Known gotchas

- `total_tokens` does not exist on the raw SDK's `Usage` object, but `APIClient`'s usage dict already computes it (`input_tokens + output_tokens`) — don't reach for `usage.total_tokens` if you ever touch the raw SDK response.
- Mid-stream retry isn't meaningful: `APIClient` only retries before the stream opens. A failure after streaming has started propagates as a raised `APIError` from the generator, not a silent retry.
- Prompt caching requires `system` to be a list of content blocks with `cache_control`, not a plain string — `APIClient._build_system_block()` handles this automatically when `use_cache=True` (the default), so `chatbot.py` just passes a plain string.
- Test mocking of `input()` uses `inputs = iter([...]); monkeypatch.setattr("builtins.input", lambda _: next(inputs))` if you're adding tests here (none exist yet for this file).

## Status

Complete, and migrated onto `APIClient` after the fact (originally written before `APIClient` existed — see `docs/PROJECT_REGISTRY.md`'s closed gaps). `ConversationStore.create_session()` now accepts an optional `document_id` parameter (added later for Week 4's Document Q&A), but `chatbot.py` doesn't pass one, so its sessions have `document_id = NULL`. No later week extends this file directly — Week 2 rebuilds the same streaming/cost-tracking capabilities as the reusable `APIClient` class this file now depends on.
