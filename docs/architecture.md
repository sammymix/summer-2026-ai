# Architecture

How the pieces of this repo actually fit together. Read alongside `docs/stack.md` (what's installed) and `docs/conventions.md` (how code is written) — this file is about *shape*: what depends on what, and why.

## The layering problem this repo solves

Every weekly project lives in its own hyphenated directory (`week2-streaming/`, `week6-memory/`, ...). Hyphenated directory names can't be imported as Python packages, so later weeks that need an earlier week's code use `sys.path.insert(0, path_to_directory)` and import the module directly by filename (see CLAUDE.md known mistakes). This is why you'll see `sys.path` manipulation at the top of files that reach across week boundaries — it's not accidental, it's the only way to share code between hyphenated siblings without turning the whole repo into one installable package.

## Shared code — two tiers

**Repo-root `modules/`** — the oldest shared layer, used by `week1-project/` and anything else that needs conversation persistence or shared pricing:
- `conversation_store.py` — SQLite-backed session/message persistence
- `pricing.py` — single source of truth for token pricing (kept in sync with `week2-streaming/modules/pricing.py` by convention, not by import — see CLAUDE.md)
- `streaming_tool_loop.py`, `tool_assistant.py` — shared tool-loop infrastructure

**`week2-streaming/modules/`** — where `APIClient` lives. Every API call in the repo is supposed to route through `APIClient` (the CLAUDE.md hard rule), which means anything outside `week2-streaming/` that wants to call Claude has to reach into this directory via `sys.path`. Week 1's `chatbot.py` does this; Week 5's capstone does it a heavier way (`importlib.util.spec_from_file_location`, registering a synthetic module name) because it also needs the import to survive being invoked from a different working directory.

**`week6-memory/embeddings.py`** — the shared embedding-model loader (`get_embedding_model()`), reused by Week 7's RAG document store the same `sys.path` way. Never instantiate `SentenceTransformer` directly outside this file — it's expensive to load and every store should share one instance.

## Data flow per major system

**Streaming chat (`week2-streaming/main.py`)** — `/chat` and `/documents/{id}/chat` both go through `_sse_generator_tools()`, an async generator that drives `stream_with_tools()` against an `AsyncAnthropic` client, with `TOOLS`/`TOOL_FUNCTIONS` from root `modules/tool_assistant.py`. There is a second, simpler generator (`_sse_generator()`, sync, no tools, uses `APIClient.stream()` directly) that is *not* wired to any route — kept intentionally as a reference implementation of the pre-tool-use streaming path, not dead code to be confused with an oversight.

**Document Q&A (Week 4 capstone)** — not a separate app. It's `/documents/*` endpoints bolted onto the same `week2-streaming/main.py`, backed by `DocumentStore` (SQLite metadata + PDF on disk) and the same `_sse_generator_tools()` path, with the PDF base64-encoded into the message content block per request.

**Agents (`week5-agents/`)** — each pattern file (`react_agent.py`, `plan_execute_agent.py`, `tree_of_thoughts.py`, ...) is a standalone script, not a shared framework — they don't import each other. What *is* shared is `modules/agent_utils.py` (XML tag extraction, action parsing, stuck detection, token accumulation) — every agent-pattern file imports from there rather than redefining these helpers, which was itself a Week 5 fix after early duplication.

**Memory (`week6-memory/`)** — three independent Chroma-backed stores (`MemoryStore` for raw text chunks, `EpisodeStore` for structured run history, `FactStore` for typed facts with superseding), each resolving its persist directory to an absolute path at init (`Path(persist_directory).resolve()`) to avoid the CWD-relative Chroma bug. `MemoryAgent` composes all three behind `remember`/`recall`/`lookup_fact` tools and handles cross-session injection, capped at ~2000 tokens so memory doesn't crowd out the live conversation.

**RAG (`week7-rag/`)** — `RAGDocumentStore` (chunking + Chroma) feeds `HybridSearcher` (BM25 + vector + reciprocal rank fusion), optionally re-ranked by `reranker.py` (Haiku), assembled into either the basic `rag_pipeline.py` or the agentic `agentic_rag.py` (query decomposition, iterative retrieval, sufficiency evaluation via Haiku). BM25's index is rebuilt from *all* Chroma chunks on ingest, not just chunks added through the hybrid searcher directly — a Week 7 fix after the index and vector store drifted out of sync.

## Infrastructure layer (Claude Code, not the app)

- `.claude/hooks/check_dangerous_patterns.py` — PreToolUse hook, blocks `eval`/`exec`/`compile` before they run (word-boundary matched, so it doesn't false-positive on `evaluate`)
- `.claude/agents/tool-reviewer.md` — subagent used in the "write tool → review → fix" loop for any new tool function
- `.mcp.json`, `dbhub.toml` — MCP server config: SQLite (read-only) and GitHub, both dev-time tooling, never called at application runtime

These are Claude Code's infrastructure, not the product's — they don't ship, they shape how the product gets built.

## Where things are NOT yet unified

Worth knowing rather than smoothing over:
- Pricing constants exist in two files (`modules/pricing.py`, `week2-streaming/modules/pricing.py`) kept in sync by discipline, not by a shared import — a real seam if a third pricing table ever gets added
- Each weekly project has its own local `modules/` for non-shared code, so "where does X live" is answered per-week, not globally — `docs/PROJECT_REGISTRY.md` is the index that makes this navigable
