# Week 6 — Three-Layer Memory System + Personal Assistant Capstone

A memory-augmented agent stack built on ChromaDB: semantic memory (free-text chunks), episodic memory (structured run summaries), and fact memory (entity-attribute-value triples with superseding). The capstone, `PersonalAssistant`, wires all three into a memory-augmented ReAct agent that's observably better across sessions — this is the direct sequel to Week 5's agent patterns, adding persistence across process restarts.

## Quick start

```bash
cd /Users/samueljeanlys/Documents/summer-AI
source venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
export ANONYMIZED_TELEMETRY=False
export CHROMA_TELEMETRY=False

python week6-memory/capstone/assistant.py
```

Example:

```
Personal Assistant (memory: 0 facts, 0 episodes)
Type /help for commands, 'quit' to exit.

You: My name is Samuel and I'm building a document Q&A product in Python
...
You: /memory
╔══════════════════════════════╗
║  MEMORY STATE                ║
╚══════════════════════════════╝
FACTS (N stored): ...
You: quit
```

Restart the process and ask "What am I building?" — it should answer from memory without calling any tool. Other entry points:

```bash
python week6-memory/memory_agent.py      # memory-augmented ReAct agent, no assistant wrapper
python week6-memory/knowledge_query.py   # CLI to inspect the knowledge base directly
python week6-memory/stack_verification.py  # end-to-end smoke test of the Chroma/embedding stack
```

Run tests: `pytest tests/test_memory_store.py tests/test_episode_store.py tests/test_fact_store.py tests/test_fact_extractor.py tests/test_episode_extractor.py tests/test_memory_agent.py -v` (repo-root `tests/` directory).

## Architecture / how it works

- `embeddings.py` — `get_embedding_model()`: a process-wide singleton cache for `SentenceTransformer("all-MiniLM-L6-v2")` so every store loads the model once, not once per instance.
- `memory_store.py` — `MemoryStore`: `save()`/`search()`/`delete()`/`clear()`/`count()`/`format_for_prompt()` over a Chroma collection (`agent_memories`, cosine space). `save_if_new()` skips writes that are >= a similarity threshold (default 0.95) away from an existing memory, to avoid duplicate saves.
- `episode_store.py` — `EpisodeStore` + `Episode` dataclass (goal, timestamp, steps_taken, tools_used, outcome, success, key_facts, duration, tokens). `save_episode()` serializes the full episode into a `episode_json` Chroma metadata field (Chroma metadata values must be str/int/float/bool, so the dataclass can't be stored as native fields) and embeds a derived summary string (`"Goal: X. Outcome: Y. Key facts: Z"`) rather than the JSON itself. `search_episodes()` falls back to a full `get()` metadata scan when Chroma's HNSW index returns zero hits for small collections, and sorts results by a 0.05-distance "bucket" then recency within the bucket.
- `fact_store.py` — `FactStore` + `Fact` dataclass (entity, attribute, value, confidence, source, timestamp, raw_context). `save_fact()` supersedes (not deletes) any prior fact with the exact same entity+attribute pair by flipping a `superseded=1` metadata flag — booleans are stored as `0`/`1` integers throughout because Chroma doesn't reliably preserve Python bools. `search_by_entity_attribute()` combines an exact metadata match with a semantic fuzzy fallback for near-matches.
- `fact_extractor.py` / `episode_extractor.py` — Haiku calls that turn raw text/observations into `Fact`/`Episode` objects; both require explicit "return ONLY raw JSON, no code fences" instructions in their prompts.
- `memory_agent.py` — `MemoryAgent`: extends `react_agent.py`'s loop (imported directly, not reimplemented) with two new tools, `remember()`/`recall()`, plus `lookup_fact()`. Before every goal it builds up to three context blocks — facts, episodes, semantic memory, in that priority order — each capped so the combined injection never exceeds `_MAX_INJECTION_CHARS = 2000`; lower-priority blocks are truncated first if the budget is exceeded. After each observation, a Haiku call (`_auto_save_observation`) decides whether it's worth persisting.
- `capstone/assistant.py` — `PersonalAssistant`: thin CLI shell around `MemoryAgent`, adding slash commands (`/memory`, `/remember`, `/forget`, `/clear`, `/stats`, `/help`) that talk to the three stores directly. `/forget` doesn't delete a fact — it writes a tombstone `Fact` with `value="[deleted]"` that supersedes the old one, consistent with `FactStore`'s no-hard-delete design.

## Configuration & usage

- Env vars: `ANTHROPIC_API_KEY` (required); `ANONYMIZED_TELEMETRY` and `CHROMA_TELEMETRY` should be set to `False` before importing `chromadb` (the capstone entry point sets them at the top of its `__main__` block).
- Data persists to `data/memory/`, `data/episodes/`, `data/facts/` by default; `capstone/assistant.py` nests all three under `data/assistant/{memory,episodes,facts}/` instead.
- Models: Sonnet (`claude-sonnet-4-5`) for the ReAct loop, Haiku (`claude-haiku-4-5-20251001`) for reflection, fact/episode extraction, and the auto-save decision.
- `MemoryAgent(auto_save_threshold=0.3)` is currently a reserved/unused parameter — the docstring calls it out as "for future deduplication logic."
- `FactStore.search_facts()` sorts results by confidence (`high > medium > low`) then recency within a tier.

## Known gotchas

- `chromadb.PersistentClient` needs an absolute or reliably-resolving path — all three stores (`MemoryStore`, `EpisodeStore`, `FactStore`) now call `Path(persist_directory).resolve()` before opening the client. `MemoryStore` was the one store still passing the raw relative path through until this was patched — worth remembering if you ever add a fourth store here, since it's an easy inconsistency to reintroduce.
- `sentence-transformers` downloads the model on first use — tests must mock `SentenceTransformer` to avoid network calls.
- `search()`/`search_episodes()`/`search_facts()` all return **distance**, not similarity — lower is better; similarity is computed as `1 - distance` for the cosine metric used everywhere (`hnsw:space: "cosine"`).
- Chroma **upserts by ID** — calling `save()` twice with the same `memory_id` silently overwrites the first entry.
- Chroma metadata does not reliably preserve Python bools — `FactStore` stores `superseded` as `0`/`1` integers and filters with `{"$eq": 0}` / `{"$eq": 1}`, never `{"$eq": False}`.
- Haiku JSON prompts (fact/episode extraction) must explicitly say "Return ONLY raw JSON, no code fences, no backticks, start with `{` or `[`" — without it Haiku wraps output in markdown fences.
- Fact extraction returns fewer facts than expected on long input — Haiku tends to summarize instead of extracting everything; the fix is chunking long observations before extraction.
- `EpisodeStore.save_episode()` must serialize the episode to a natural-language string for embedding (`"Goal: X. Outcome: Y. Key facts: Z"`) — raw JSON makes poor embedding input.
- Memory injection budget is capped at ~2000 chars total across facts+episodes+text memory to avoid crowding out the actual conversation.
- `EpisodeStore.search_episodes()` and `FactStore.search_by_entity_attribute()` both have an explicit fallback to a full `get()` scan because Chroma's HNSW index silently returns zero results for very small collections — without this fallback, early sessions (few stored items) would appear to have no memory at all.

## Status

Complete — all three stores, both extractors, `MemoryAgent`, and the `PersonalAssistant` capstone are implemented and wired together. `week6-notes.md` and `WEEK6_SPEC.md` (the latter actually lives in `week5-agents/`, written at the end of Week 5) both describe this same build. Week 7's RAG document store reuses `get_embedding_model()` from this directory via `sys.path` injection, since `week6-memory` and `week7-rag` are hyphenated directory names that can't be imported as Python packages.
