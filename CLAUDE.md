# Summer 2026 AI Learning Repo

## What this is
Python learning repo — Anthropic API, Claude Code, Agentic AI, AWS.
13-week plan. Currently: Week 4 complete (Month 1 done).

## Stack + Conventions
See @docs/stack.md and @docs/conventions.md

## Commands
```bash
source venv/bin/activate                              # always first
cd week2-streaming && uvicorn main:app --reload --port 8000
pytest tests/ -v
pip freeze > requirements.txt
```

## Hard rules
- All API calls go through APIClient — never call anthropic SDK directly
- Never hardcode API keys — always os.getenv()
- Always log token usage after every API call
- modules/ contains only importable classes — no __main__ blocks
- Tool functions must return error STRINGS not raise — Claude needs
  to see errors as tool_results

## Project structure
See @docs/architecture.md

## Project structure (Week 5 additions)
modules/agent_utils.py — shared agent utilities:
  extract_tag(), parse_agent_response(), parse_action(),
  detect_stuck(), accumulate_tokens(), format_token_summary()
  Import from here — do not redefine in individual agent files.

week5-agents/          — agent pattern implementations
  react_agent.py       — ReAct loop with XML tags, stuck detection,
                         human-in-the-loop, Reflexion
  plan_execute_agent.py — two-phase: plan then execute
  self_consistency.py  — N runs, majority voting, Haiku judge
  tree_of_thoughts.py  — generate approaches, evaluate, execute best
  pipeline.py          — sequential stages with validation and retry
  agent_pipeline_hybrid.py — agent orchestrates pipelines as tools
  prompts/             — system prompt versions (v1 baseline, v2 production)
  agent_prompt_eval.py — eval framework for agent system prompts
  WEEK6_SPEC.md        — spec for Week 6 memory systems

tests/test_agent_utils.py — 20+ tests for modules/agent_utils.py

## Workflow for adding any new tool
1. Write tool definition + function
2. PreToolUse hook runs automatically (blocks eval/exec/compile)
3. Run tool-reviewer subagent on the file
4. Fix flagged issues, re-run until clean
5. Add to tool_eval_suite.py if it changes tool-selection behavior

## Architecture decisions
- /chat and /documents/{id}/chat both use _sse_generator_tools()
  + stream_with_tools — NOT the old sync _sse_generator() path
- Client is source of truth for history — DB is audit-only, never
  replayed into live Claude calls
- Tool results stay server-side internal — client history remains
  plain {role, content: string} pairs
- Timeout: 60 000 ms (accommodates web_search + multi-round tools)
- MCP servers: SQLite (dbhub, read-only policy), GitHub (fine-grained PAT)
  Both are dev-time tooling — NOT used at application runtime

## Known mistakes

### Anthropic SDK
- total_tokens does not exist on Usage — calculate: input + output
- 529 caught via APIStatusError + status_code check, not a named exception
- Never retry 400, 401, 403, 404, 413 — permanent failures
- Always check Retry-After header before computing backoff
- Add jitter to backoff — prevents thundering herd
- Prompt caching: system must be a list of content blocks with
  cache_control, not a plain string

## Known mistakes (Week 5 additions)
- history = [] must be INSIDE the goal loop, not at module level —
  history shared across goals causes context bleed (Day 1 bug)
- extract_tag() must use re.DOTALL — without it, multiline 
  tag content is not matched
- parse_action() must handle both single and double quotes —
  Claude uses either depending on the argument content
- detect_stuck() checks (tool, arg) pairs — same tool with 
  different args is NOT stuck, don't over-trigger
- accumulate_tokens() must use getattr() for cache token fields —
  they're not always present on the Usage object
- XML tags are more robust than THOUGHT:/ACTION: prefix format —
  always use XML tags for agent output format contracts
- Reflexion calls should use Haiku not Sonnet — reflection 
  runs on every step, cost compounds quickly
- Self-consistency is expensive: N runs = N× cost. Only use 
  for high-stakes discrete answers, not for all agent tasks
  - Directory names with hyphens (week6-memory, week5-agents) 
  cannot be used directly in Python import statements — 
  use sys.path.insert(0, path_to_directory) then import 
  the module directly by filename without the directory prefix

### Streaming / SSE
- SSE format: f"data: {token}\n\n" — double newline required
- Mid-stream retry is not meaningful — only retry before stream opens;
  errors after streaming begins surface as [ERROR] events
- APIClient uses sync Anthropic client — Starlette runs sync generators
  in a thread pool; do not write an async wrapper around it
- stream_with_tools requires AsyncAnthropic, not Anthropic

### Tool use
- Multiple tool_use blocks → ALL results in ONE tool_result message
- File path security: Path.resolve() + is_relative_to(), never string matching
- Server-side tools (web_search) bypass your execution loop entirely
- _process_tool_use_blocks() must handle: single, multiple, unknown tool,
  text-only, empty content — all five tested explicitly
- Timezone tests: assert "CST" or "CDT" together, never hardcode one

### Async streaming tool loop
- opened flag: set True as first line inside async with stream block —
  exceptions before = safe to retry; exceptions after = surface as [ERROR]
- [USAGE] accumulates across ALL rounds, emitted ONCE at the end
- max_rounds is not optional — Claude can loop indefinitely without it
- Patch asyncio.sleep not streaming_tool_loop.asyncio.sleep for retry tests
- In test helpers: .rstrip("\n") not .strip() — strip() eats leading spaces
  from tokens like " world"

### Hooks + subagents
- PreToolUse hooks load at Claude Code startup only — changes to
  settings.json require a full restart before taking effect
- Hook regex uses word boundaries — "evaluate" must not match "eval"
- Custom .claude/agents/ definitions cannot be invoked by name via
  the Agent tool — pass instructions directly to a general-purpose agent

### MCP
- Env vars for MCP servers must be in ~/.zshrc, not just exported in
  the current terminal — exports die when the session exits
- Always verify read-only scoping with a rejected write attempt before
  trusting the connection

### SQLite
- Schema changes require ALTER TABLE migration or db deletion (dev)
- sqlite3 :memory: opens a fresh blank DB on every connect() — store
  a single persistent connection as an instance variable

### pytest
- Tests in api_call/ use import api_call, not from api_call import api_call
- Mocking input(): inputs = iter([...]); monkeypatch.setattr("builtins.input",
  lambda _: next(inputs))
- Test methods in a class must have self — omitting it causes TypeError

### Week-specific gotchas
- api_call1.py intentionally imports load_dotenv without calling it
- PromptRegistry data_path is CWD-relative — always run server from
  week2-streaming/ directory
- pricing.py exists in both modules/ and week2-streaming/modules/ —
  keep both in sync
- DocumentStore has no _migrate() yet — any schema change requires
  db deletion until this is added
```

## Project structure (Week 6 additions)
week6-memory/memory_store.py — MemoryStore class:
  save(), search(), delete(), clear(), count(), 
  format_for_prompt(). Uses Chroma (local) + 
  sentence-transformers (all-MiniLM-L6-v2, local, free).
  Persists to data/memory/ by default.

## Known mistakes (Week 6)
- Chroma PersistentClient requires an absolute path or a 
  path that resolves correctly from wherever Python runs —
  use Path(__file__).parent.parent / "data/memory" not 
  a relative string
- sentence-transformers downloads the model on first use —
  mock SentenceTransformer in tests to avoid network calls
- search() returns distance not similarity — lower is better.
  Similarity = 1 - distance for cosine metric.
- Chroma upserts by ID — calling save() twice with the same
  ID overwrites the first entry silently
- Chroma metadata does not reliably preserve Python bools —
  store boolean flags as integers (0/1) and filter with
  {"$eq": 0} / {"$eq": 1}, never {"$eq": False} / {"$eq": True}

## Project structure (Week 6 additions)
week6-memory/
  embeddings.py          — shared SentenceTransformer model 
                           (get_embedding_model() — loads once)
  memory_store.py        — text chunk storage (Chroma + embeddings)
  episode_store.py       — run history storage (Episode dataclass)
  fact_store.py          — typed fact storage with superseding
  fact_extractor.py      — Haiku → structured Fact objects
  episode_extractor.py   — Haiku → key facts + Episode creation
  memory_agent.py        — MemoryAgent: remember/recall/lookup_fact 
                           tools, auto-save, cross-session injection
  knowledge_query.py     — CLI for inspecting the knowledge base
  stack_verification.py  — end-to-end stack verification script

tests/
  test_memory_store.py
  test_episode_store.py
  test_episode_extractor.py
  test_fact_store.py
  test_fact_extractor.py
  test_memory_agent.py

Data directories (gitignored):
  data/memory/    — MemoryStore Chroma DB
  data/episodes/  — EpisodeStore Chroma DB
  data/facts/     — FactStore Chroma DB

## Known mistakes (Week 6)
- All Haiku JSON prompts must say "Return ONLY raw JSON, 
  no code fences, no backticks, start with { or [" —
  Haiku consistently wraps JSON in markdown fences without this
- Fact extraction returns fewer facts than expected when the 
  input text is long — Haiku summarizes instead of extracting 
  all facts. Fix: chunk long observations before extracting,
  or increase the example count in the prompt
- SentenceTransformer loads per-instance without embeddings.py —
  always use get_embedding_model() from embeddings.py
- Chroma search() returns distance not similarity — 
  lower distance = more similar (0.0 = identical)
- EpisodeStore must serialize Episode to text for embedding:
  "Goal: X. Outcome: Y. Key facts: Z" — not raw JSON
  (JSON makes poor embedding input)
- Memory injection budget: cap combined injection at ~2000 tokens
  to avoid crowding out the actual conversation
- ANONYMIZED_TELEMETRY and CHROMA_TELEMETRY env vars must be
  set before importing chromadb — set at top of every script
  or in ~/.zshrc

  ## Project structure (Week 7 additions)
week7-rag/
  document_store.py   — RAGDocumentStore: chunking, embedding, 
                        Chroma storage, semantic search
  rag_pipeline.py     — RAGPipeline: retrieval + generation,
                        query() and query_with_sources()
  documents/          — test documents for RAG development

## Known mistakes (Week 7)
- RAGDocumentStore uses get_embedding_model() from 
  week6-memory/embeddings.py — add week6-memory to sys.path
  before importing
- Chunk overlap must be < chunk_size — validate in constructor
- format_context() must cite source document names — answers 
  without citations can't be verified
- RAG system prompt must say "only use provided context" — 
  without this Claude fills gaps with general knowledge silently
- list_documents() requires deduplication — Chroma returns 
  one row per chunk, need to group by document_id

  ## Project structure (Week 7 additions)
week7-rag/
  document_store.py     — RAGDocumentStore: chunking, embedding, 
                          Chroma storage, PDF/TXT ingestion
  hybrid_search.py      — BM25Index + HybridSearcher (vector+BM25+RRF)
  reranker.py           — Haiku re-ranking of retrieved chunks
  rag_pipeline.py       — Basic RAGPipeline (vector → generate)
  retrieval_pipeline.py — AdvancedRAGPipeline (hybrid+rerank→generate)
  agentic_rag.py        — AgenticRAG: iterative retrieval with 
                          query decomposition and sufficiency eval
  chunking_strategies.py — 5 chunking strategies + ChunkingEvaluator
  eval_cases.py         — retrieval evaluation test cases
  documents/            — test documents
  capstone/SPEC.md      — Week 7 capstone specification

## Known mistakes (Week 7)
- BM25Index must be rebuilt when new documents are ingested —
  add_document() must call bm25_index.add_chunks() with new chunks
  not just update Chroma
- chunk_id must be deterministic: f"{document_id}_chunk_{index}" —
  uuid4() chunk IDs break deduplication on re-ingest
- HybridSearcher._rebuild_bm25_index() must retrieve ALL chunks 
  from Chroma, not just chunks ingested via HybridSearcher directly
- ingest_file() must detect .pdf extension and call ingest_pdf() —
  reading a PDF as text returns binary garbage
- pypdf extracts text per page — join pages with \n\n to create 
  natural paragraph boundaries for chunking
- AgenticRAG sufficiency evaluation uses Haiku — JSON fence 
  instructions required (same pattern as all other Haiku calls)
- Agentic RAG stopping condition for repeated query must check 
  all_queries list not just last query — reformulation can 
  revisit queries from multiple steps ago
## Known mistakes
- tests/ already has test_research_assistant.py (Week 5 capstone)
  New RAG assistant tests go in test_document_research_assistant.py
  Always check for existing test files before creating new ones

## Project structure (Week 8 additions)
week8-multiagent/
  base_worker.py        — WorkerDefinition, WorkerResult, BaseWorker
                          (ReAct loop, tool dispatch, structured JSON output)
  orchestrator.py       — OrchestratorAgent: ReAct loop, delegates to
                          workers, call_workers_parallel via ThreadPoolExecutor
  retrieval_worker.py   — Factory → WorkerDefinition for document search
  fact_check_worker.py  — Factory → WorkerDefinition for claim verification
  synthesis_worker.py   — Factory → WorkerDefinition for report generation
  research_system.py    — MultiAgentResearchSystem: wires all three workers;
                          goal-level parallelism via a second ThreadPoolExecutor
  agent_eval.py         — MultiAgentEvaluator + 5 eval cases

## Known mistakes (Week 8)
- <analysis> tag is intentionally not parsed by orchestrator.py run().
  Claude generates it as chain-of-thought scaffolding to reason about
  subtask dependencies before choosing actions. Python never reads it —
  it influences Claude's next output but is invisible to the code.
  Do not add extract_tag("analysis") expecting structured data.
- run_parallel() raises ValueError on unknown worker names — this is
  caught in run() and returned as an observation string so Claude can
  recover. Do not remove the ValueError; the catch in run() is load-bearing.
- future.result() inside run_parallel() must be wrapped in try/except —
  BaseWorker.run() has its own except block so this should never fire,
  but the wrapper ensures one worker exception cannot drop sibling results.
- <result> and <final> tag JSON parsing uses a double-try pattern:
  parse the full tag, then fall back to regex-extracted {...}, then
  return status="failure" explicitly — never silently return {} or
  treat a missing "status" key as success.

## Project structure (Week 8 additions)
week8-multiagent/
  base_worker.py          — WorkerDefinition, WorkerResult, BaseWorker
                            ReAct loop with structured <result> output
                            run_with_retry() for automatic retry
  orchestrator.py         — OrchestratorAgent: workers as tools,
                            parallel execution via ThreadPoolExecutor,
                            dependency analysis via prompt engineering
  fact_check_worker.py    — FactCheckWorker: VERIFIED/UNVERIFIED/CONTRADICTED
  synthesis_worker.py     — SynthesisWorker: no tools, single generation
  research_system.py      — MultiAgentResearchSystem: three workers wired
  agent_eval.py           — MultiAgentEvaluator: coordination + quality metrics
  failure_test.py         — flaky worker recovery test
  capstone/SPEC.md        — Week 8 capstone specification

## Known mistakes (Week 8)
- Worker exceptions in parallel calls must be caught per-future —
  future.result() re-raises; wrap each in try/except to prevent 
  one worker's failure from killing sibling results
- <final> tag JSON parse failure must be caught — Claude sometimes 
  generates malformed JSON in the final tag; fall back to raw text
- Validate worker names before submitting to ThreadPoolExecutor —
  unknown worker names should return failure WorkerResult immediately
- <analysis> tag is intentionally not parsed by orchestrator code —
  it's chain-of-thought output that improves Claude's subsequent 
  reasoning, not structured data for code to consume
- SynthesisWorker has max_steps=1 — BaseWorker must handle the case 
  where <result> appears in the first response (no <action> needed)
- run_with_retry() must modify the task description on retry — 
  sending the identical task gets identical (failed) results
- ThreadPoolExecutor in OrchestratorAgent needs shutdown() called 
  on cleanup — add __del__ or use as context manager to prevent 
  thread pool leaks