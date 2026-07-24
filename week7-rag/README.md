# Week 7 — RAG: Chunking, Hybrid Search, Reranking, Agentic RAG + Customer-Support Capstone

A full retrieval-augmented-generation stack built up in layers: chunking + vector storage, hybrid (vector + BM25) search fused with RRF, an LLM reranker, an iterative "agentic" RAG loop that decomposes and reformulates queries, and a `DocumentResearchAssistant` capstone that layers Week 6's three-tier memory on top for cross-session knowledge accumulation. This is the most architecturally complex week in the plan so far — it composes nearly every pattern from Weeks 5 and 6.

## Quick start

```bash
cd /Users/samueljeanlys/Documents/summer-AI
source venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
export ANONYMIZED_TELEMETRY=False
export CHROMA_TELEMETRY=False

python week7-rag/rag_pipeline.py          # basic vector-search RAG demo (ingests week7-rag/documents/)
python week7-rag/retrieval_pipeline.py    # hybrid + rerank + generate demo
python week7-rag/agentic_rag.py           # iterative multi-step retrieval demo
python week7-rag/capstone/research_assistant.py   # full capstone CLI
```

Example (capstone):

```
Document Research Assistant
  Documents: 0 ingested
  Knowledge: 0 facts in memory
  Type /help for commands, quit to exit

Research> /ingest week7-rag/documents/ai_concepts.txt
✓ Ingested: ai_concepts.txt
Research> What is retrieval augmented generation?
[PLAN] Generated 2 search queries: [...]
...
ANSWER: ...
SOURCES (1 documents):
  • ai_concepts.txt
CONFIDENCE: high
```

Run tests: `pytest tests/ -v` from the repo root — check for existing test files (e.g. `test_research_assistant.py` already covers the Week 5 capstone) before adding new ones; RAG-specific assistant tests go in `test_document_research_assistant.py`.

## Architecture / how it works

- `document_store.py` — `RAGDocumentStore`: `_chunk_text()` recursively splits on paragraph (`\n\n`) → sentence (`". "`) → word boundaries until each piece is under `chunk_size` (default 512 chars), then applies `chunk_overlap` (default 64 chars) between consecutive chunks. `chunk_id` is deterministic (`f"{document_id}_chunk_{index}"`), which matters for re-ingest deduplication. `ingest_file()` dispatches to `ingest_pdf()` for `.pdf` extensions (via `pypdf`, joining page text with `\n\n`); everything else is read as UTF-8 text. Reuses `get_embedding_model()` from `week6-memory/embeddings.py` via a `sys.path` injection, since `week6-memory` can't be imported as a package.
- `hybrid_search.py` — `BM25Index` (wraps `rank_bm25.BM25Okapi`, full rebuild on every `add_chunks()` call since BM25Okapi isn't incrementally updatable) + `HybridSearcher`, which runs vector search (Chroma) and BM25 search in parallel and fuses them with Reciprocal Rank Fusion (`score += 1 / (rrf_k + rank + 1)` per list, summed for chunks appearing in both). `_rebuild_bm25_index()` pulls **all** chunks straight from the Chroma collection rather than trusting whatever was added through `HybridSearcher` directly, so the two indexes never drift out of sync.
- `reranker.py` — `Reranker`: sends up to 10 candidate chunk excerpts to Haiku, asks for a JSON array of indices ranked by relevance, and reorders accordingly; falls back to the original order on any parse failure. `rerank_with_scores()` is a scored variant with a harmonic-rank (`1/rank`) fallback instead of a plain pass-through.
- `rag_pipeline.py` — `RAGPipeline`: the simplest chain — `search()` → `format_context()` → one `APIClient.complete()` call with a system prompt that forbids using outside knowledge and requires source citation.
- `retrieval_pipeline.py` — `AdvancedRAGPipeline`: composes `HybridSearcher` → `Reranker` → `RAGPipeline`'s generation step, with three modes toggled by constructor flags (`use_hybrid`, `use_reranking`) — vector-only, hybrid, or hybrid+rerank.
- `agentic_rag.py` — `AgenticRAG.query()`: Sonnet decomposes the question into 1–3 initial search queries (JSON array) → executes each → a Haiku call evaluates whether accumulated context is sufficient and proposes a reformulated query if not → loop up to `max_retrieval_steps` (default 4), checking the **entire `all_queries` list** (not just the last query) before accepting a reformulation, to catch queries revisited from several steps back → Sonnet generates the final cited answer from deduplicated chunks (`deduplicate()` keeps first occurrence by `chunk_id`).
- `chunking_strategies.py` / `eval_cases.py` / `run_eval.py` — five chunking strategies plus a `ChunkingEvaluator` and a retrieval eval harness (not read in full for this README, but present alongside the pipeline files).
- `capstone/research_assistant.py` — `DocumentResearchAssistant`: wires `RAGDocumentStore` + `HybridSearcher` + `Reranker` + `AgenticRAG` to Week 6's `MemoryStore`/`FactStore`/`EpisodeStore`. Before each question, `_augment_with_memory()` searches facts + semantic memory and prepends a "Prior knowledge" block to the question sent into `AgenticRAG.query()`. After each answer, `_save_research_findings()` stores a `Q:/A:` summary as a memory and runs `FactExtractor` over the answer text. Slash commands: `/ingest`, `/documents`, `/search`, `/memory`, `/sources`, `/help`.

## Configuration & usage

- Env vars: `ANTHROPIC_API_KEY`; `ANONYMIZED_TELEMETRY`/`CHROMA_TELEMETRY` must be set before `chromadb` is imported anywhere in the process — `capstone/research_assistant.py` sets them with `os.environ.setdefault(...)` at the very top of the file, before its own imports.
- Models: Sonnet (`claude-sonnet-4-5`) for planning/generation, Haiku (`claude-haiku-4-5-20251001`) for reranking and sufficiency evaluation.
- Default chunking: `chunk_size=512`, `chunk_overlap=64` (constructor args on `RAGDocumentStore`).
- `HybridSearcher(rrf_k=60)` — higher values flatten the influence of rank position.
- `Reranker.rerank(top_k=5)` — no-ops (returns input as-is) if `len(chunks) <= top_k`.
- `AgenticRAG(use_hybrid=True, max_retrieval_steps=4)`.
- `DocumentResearchAssistant(data_dir="data/research_assistant")` creates `rag/`, `memory/`, `facts/`, `episodes/` subdirectories underneath.
- Sample knowledge bases live in `knowledge_base/{billing,shipping,returns,account}/` (customer-support domain content, used for retrieval evals) and `documents/` (`ai_concepts.txt`, `python_notes.txt`, `project_tech_stack.txt`, used by the pipeline demos).

## Known gotchas

- `BM25Index` must be rebuilt whenever new documents are ingested — `HybridSearcher.add_document()` re-fetches the just-ingested chunks from Chroma and calls `bm25_index.add_chunks()` explicitly; it does not just rely on Chroma being updated.
- `chunk_id` must be deterministic (`f"{document_id}_chunk_{index}"`) — random `uuid4()` chunk IDs would break deduplication on re-ingest.
- `HybridSearcher._rebuild_bm25_index()` retrieves ALL chunks from Chroma directly (not just ones added via `HybridSearcher`), so BM25 and vector search never see different document sets.
- `ingest_file()` must detect the `.pdf` extension and route to `ingest_pdf()` — reading a PDF as plain text produces binary garbage.
- `pypdf` extracts text per page; pages are joined with `\n\n` (not `\n` or `""`) to give the chunker natural paragraph boundaries to split on.
- `AgenticRAG`'s sufficiency evaluation (and the reranker) both use Haiku and require explicit "Return ONLY raw JSON, no code fences" instructions — this is enforced in the prompt text of both `_evaluate_sufficiency()` and `Reranker.rerank()`.
- The agentic RAG stopping condition checks membership against the full `all_queries` list, not just the most recent query — reformulation can otherwise revisit a query tried several steps earlier and loop.
- `list_documents()` requires deduplication by `document_id` — Chroma returns one row per chunk, so a naive listing would show N duplicate rows per ingested document (`RAGDocumentStore.list_documents()` groups explicitly).
- `format_context()` truncates on a line boundary (`rsplit("\n", 1)`) rather than a hard character cut, to avoid splitting mid-sentence and confusing the model about where a citation ends.
- Test files: `tests/test_research_assistant.py` already exists for the Week 5 capstone — Week 7's RAG-flavored assistant tests must go in a differently named file (`test_document_research_assistant.py`) to avoid collisions.

## Status

Complete through the capstone. `chunking_strategies.py`, `eval_cases.py`, and `run_eval.py` exist for retrieval quality evaluation but were only skimmed, not read in full, for this README — see those files directly for chunking-strategy comparison details. The customer-support `knowledge_base/` tree (billing/shipping/returns/account, 32 files) appears to be the evaluation corpus for this week's retrieval tests rather than a separate product.
