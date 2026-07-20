## Week 6,Week 6, Day 1 — Memory Systems: Vector Databases and Embeddings

### Installation
chromadb: ___
sentence-transformers: ___
Model downloaded: all-MiniLM-L6-v2 (___MB)

### Embedding shape
Output dimensions: ___
(all-MiniLM-L6-v2 produces 384-dimensional vectors)

### Persistence confirmed?
Second run showed count=___ immediately: yes/no

### Semantic search quality
Query: "backend technology choices"
Top result: ___
Distance: ___
Found the right memory without exact words: yes/no

### What distance values mean
0.0 = identical
0.5 = loosely related  
1.0 = completely unrelated
My results ranged from ___ to ___

### How this connects to the Week 5 capstone
research_assistant.py needs memory for:
1. [what specifically]
2. [what specifically]

### The injection point identified in Week 6 spec
From the audit: _build_system_prompt() in react_agent.py
accepts goal as a string. Week 6 adds memories: str parameter.
What format should injected memories take in the prompt?

### End of Day Checkpoint
✅ chromadb and sentence-transformers installed
✅ MemoryStore built — save, search, delete, clear, count,
   format_for_prompt
✅ memory_demo.py ran successfully
✅ Second run showed count=6 (persistence confirmed)
✅ Semantic search found "FastAPI" memory from 
   "backend technology" query
✅ tests/test_memory_store.py — all passing with mocked embeddings
✅ Full test suite green
✅ week6-notes.md started with actual observations

#### The mental model for today
Text → embedding model → vector (384 numbers)
                              ↓
                         stored in Chroma on disk

Query text → same model → query vector
                              ↓
                    Chroma finds closest stored vectors
                    (cosine similarity)
                              ↓
                    Returns most relevant memories

Key insight: "what am I building?" and "document Q&A SaaS"
are semantically similar even with zero shared words.
That's the power of embeddings over keyword search.

## Week 6, Day 2 — Memory-Augmented ReAct Agent

### Persistence test results
Memory count in new Python process: ___
Did agent answer from memory without tools? yes/no

### Auto-save quality
How many observations were auto-saved in session 1? ___
Were they good saves? (reusable facts vs noise?)
Example of a good save: ___
Example of a skipped observation (correctly skipped): ___

### recall() vs injected context
When did the agent use recall() as a tool mid-reasoning?
When did injected context at the start suffice?
Which approach worked better?

### Similarity threshold tuning
_inject_memory_context filters results with similarity > 0.15
Was this threshold too high (missed relevant memories)?
Too low (injected irrelevant noise)?
What threshold would you use?

### What's still missing
Even with memory, what does the agent still forget or get wrong?

## End of Day Checkpoint
✅ memory_agent.py built with remember() and recall() tools
✅ Memory injection into system prompt at session start
✅ Auto-save using Haiku to filter observations worth keeping
✅ Two-session test: session 2 answered without re-reading file
✅ Process restart test: memory survived Python process end
✅ tests/test_memory_agent.py — all passing
✅ Full test suite green
✅ Notes written with actual session test results

## The mental model for today
Without memory:   agent knows only what's in the current context window
With memory:      agent knows what's in context + what it saved before

The three memory mechanisms:
  Injection:  "here's what I know that might be relevant" (passive)
  recall():   "let me check what I know about X" (active lookup)
  remember(): "I should save this for later" (active writing)

The agent is now a participant in its own memory system —
not just executing steps, but deciding what's worth keeping.

This is the difference between a calculator and an assistant.

## Week 6, Day 3 — Episodic Memory: Learning from Past Runs 
### Run comparison
Run 1 steps: ___  time: ___s
Run 2 steps: ___  time: ___s  (was the file re-read? yes/no)
Run 3 steps: ___  time: ___s  (did it know the timezone? yes/no)

### Episode quality
Key facts extracted from run 1:
  [paste what Haiku extracted]
Were they accurate and reusable? yes/no

### Staleness reasoning
Did the agent ever comment on episode age?
At what point would the agent be wrong to trust an episode?

### The improvement pattern
Without episodic memory: every run starts from scratch
With episodic memory: [describe what actually changed in runs 2-3]

### What's still not working
[any cases where episodes didn't help or gave wrong context]

### End of Day Checkpoint
✅ episode_store.py — save, search, get_recent, format_for_prompt
✅ episode_extractor.py — Haiku key fact extraction, Episode creation
✅ memory_agent.py updated — episode injection + episode saving
✅ episodic_test.py ran — run 2 took fewer steps than run 1
✅ run 3 knew timezone without re-reading file
✅ tests/test_episode_store.py — passing
✅ tests/test_episode_extractor.py — passing
✅ Full test suite green
✅ Notes written with actual step count comparison

## The mental model for today
Day 1: memories are stored facts (WHAT)
Day 2: agent actively saves and retrieves facts (WHO saves WHAT)
Day 3: agent remembers HOW it solved things (WHAT + HOW + WHEN)

Episodic memory makes agents learn from experience:
  "I solved this type of goal in 3 steps last time.
   I know the answer already. Let me verify quickly."

vs semantic memory alone:
  "I know this fact: America/Chicago is the timezone."
  (but doesn't know it was discovered in a 4-step research run)

Together they give the agent both knowledge AND experience.
That's what makes it an assistant rather than just a smart tool.

## Week 6, Day 4 — Semantic Memory: Structured Fact Extraction
### Fact extraction quality
Facts extracted from project_notes.txt:
  [paste what Haiku extracted]
Were they accurate? yes/no
Any false positives (wrong extractions)?

### Conflict resolution test
Did any fact get superseded during testing?
Which entity.attribute was overwritten?

### lookup_fact vs recall()
When did the agent use lookup_fact?
When did it use recall() instead?
Is the distinction clear in the tool descriptions?

### Knowledge query tool
Most useful command:
Facts stored after two runs: ___
Entities discovered: ___

### The three memory layers together
Layer 1 (text chunks):  best for ___
Layer 2 (episodes):     best for ___
Layer 3 (typed facts):  best for ___

### What's still missing before the Week 6 capstone

### End of Day Checkpoint
✅ fact_store.py — typed fact storage with superseding
✅ fact_extractor.py — Haiku extraction to Fact objects
✅ MemoryAgent updated — lookup_fact tool + fact extraction per step
✅ knowledge_query.py — CLI for inspecting the knowledge base
✅ full_memory_test.py — all three layers working together
✅ Run 2 used lookup_fact instead of re-reading the file
✅ tests/test_fact_store.py + test_fact_extractor.py passing
✅ Full test suite green
✅ Notes with actual extraction quality assessment

### The mental model for today
Three memory layers, three different questions they answer:

Text chunks (Day 1-2):
  "Tell me anything relevant to Python releases"
  → fuzzy, broad, good for context injection

Episodes (Day 3):
  "Have I solved a goal like this before? How?"
  → structured run history, good for planning

Typed facts (today):
  "What is Samuel's timezone?"
  → precise attribute lookup, good for specific queries

Together:
  Start of session: inject episodes + facts for context
  During session: recall() for fuzzy, lookup_fact() for precise
  End of session: extract facts + save episode

The agent now has three distinct memory mechanisms,
each optimized for a different type of question.

## Week 6, Day 5 — System Review + Pre-Capstone Audit

### Step 3: Cold audit

####  1. FILE INVENTORY — week6-memory/ only

  ┌───────────────────────────┬───────────────────────────────────┬─────────────┐
  │           File            │           What it does            │   Memory    │
  │                           │                                   │    layer    │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │ memory_store.py           │ ChromaDB + sentence-transformers: │ Semantic    │
  │                           │  save/search/delete text blobs    │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │ fact_store.py             │ ChromaDB E-A-V triples with       │ Structured  │
  │                           │ superseding semantics             │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │ episode_store.py          │ ChromaDB records of full agent    │ Episodic    │
  │                           │ runs (goal→outcome→key_facts)     │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │                           │ get_embedding_model() singleton — │ Shared      │
  │ embeddings.py             │  loads all-MiniLM-L6-v2 once per  │ infra       │
  │                           │ process                           │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │                           │ Haiku → JSON → Fact objects;      │ Structured  │
  │ fact_extractor.py         │ validates required keys and       │ (write      │
  │                           │ confidence                        │ side)       │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │                           │ Haiku → JSON → list[str] key      │ Episodic    │
  │ episode_extractor.py      │ facts → assembles Episode         │ (write      │
  │                           │ dataclass                         │ side)       │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │                           │ MemoryAgent: ReAct loop +         │             │
  │ memory_agent.py           │ remember/recall/lookup_fact       │ All three   │
  │                           │ tools; orchestrates all three     │             │
  │                           │ stores                            │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │ knowledge_query.py        │ Interactive CLI to inspect/query  │ Read-only   │
  │                           │ all three stores                  │ tooling     │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │                           │ Smoke test:                       │             │
  │ memory_demo.py            │ save/search/dedup/persistence     │ Semantic    │
  │                           │ across MemoryStore instances      │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │                           │ Two-session cross-run test:       │ Semantic +  │
  │ memory_session_test.py    │ learns in session 1, recalls in   │ Episodic    │
  │                           │ session 2                         │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │ episodic_test.py          │ Three-run test: verifies episodic │ Episodic    │
  │                           │  context reduces steps over time  │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │ full_memory_test.py       │ Integration test of all three     │ All three   │
  │                           │ layers together                   │             │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │ week6-notes.md            │ Course notes (Days 1–5)           │ None        │
  ├───────────────────────────┼───────────────────────────────────┼─────────────┤
  │ sandbox/project_notes.txt │ Test data: Phoenix Dashboard      │ None        │
  │                           │ project details                   │             │
  └───────────────────────────┴───────────────────────────────────┴─────────────┘

  ---
  2. DATA FLOW AUDIT — MemoryAgent.run("Read sandbox/project_notes.txt")

  Pre-loop: memory priming (lines 343–358)

  1. _inject_memory_context(goal) → FactStore.search_facts(goal, k=5) +
  MemoryStore.search(goal, k=3). Both hit Chroma. On first run both are empty —
  returns "".
  2. _inject_episode_context(goal) → EpisodeStore.search_episodes(goal, k=2). Hits
  Chroma. Returns "" on first run.
  3. _build_system_prompt(goal, "") called with empty context (line 353) — the
  memory_context param is intentionally passed as "" here. The actual contexts are
  appended on lines 355–357 directly to system. This means _TOOL_DOCS and the memory
   tool docs appear before the injected context in the prompt. Fine, but
  _build_system_prompt() has a memory_context parameter that's never used when
  called from run().
  4. history = [{"role": "user", "content": "Read sandbox/project_notes.txt"}]

  Step 1: THINK

  5. Sonnet called with system + history. Expected output:
  <thought>I should read the file.</thought>
  <action>read_file("sandbox/project_notes.txt")</action>

  Step 1: ACT

  6. fn = self._tool_functions.get("read_file") → _react.read_file
  7. observation = _react.read_file("sandbox/project_notes.txt") — path is
  CWD-relative. If python week6-memory/memory_agent.py is run from repo root,
  sandbox/ doesn't exist at repo root. The path only resolves correctly if CWD is
  week6-memory/. No path normalization in _react.read_file (not checked here, but
  worth noting).

  Step 1: OBSERVE → FactStore write

  8. all_observations.append(observation), all_tools_used.append("read_file")
  9. FactStore write (lines 420–430):
  self._fact_extractor.extract_and_save(observation, self._fact_store,
  source="step_1")
    - Haiku call: sends observation (file content) to fact_extractor.py:109
    - Returns list[Fact] → each saved via FactStore.save_fact() → Chroma upsert
    - Format expected: Fact dataclass with all 8 fields
    - Format received: Haiku JSON parsed into Fact objects — valid path
    - Silent loss point: if Haiku returns invalid JSON, extract_facts() returns [],
  extract_and_save() returns [], no exception, no user output

  Step 1: REFLECT (Haiku call, no memory write)

  10. reflect_on_observation(...) — Haiku call, updates haiku_in/haiku_out

  Step 1: AUTO-SAVE → possible MemoryStore write

  11. tool_name = "read_file" — not in ("remember", "recall"), so
  _auto_save_observation() is called
    - Haiku call (line 239): these tokens are NOT added to haiku_in/haiku_out —
  tracked nowhere
    - If Haiku returns "SAVE...": self.memory_store.save(observation, ...) — saves
  entire file content to MemoryStore
    - Format expected: any string + optional metadata dict
    - Format received: raw file content string — no truncation applied before save
    - Silent loss point: if Haiku call fails, except Exception at line 251 catches
  it silently, returns False
  12. history.append(...) — assistant response + f"OBSERVATION: {observation}"

  Step 2: Assuming Claude outputs FINAL

  13. final_answer = "The file contains..." → break

  Post-loop: EpisodeStore write

  14. EpisodeStore write (lines 472–487):
    - self._episode_extractor.create_episode(...) → Haiku call (key facts
  extraction)
    - Returns Episode dataclass
    - self._episode_store.save_episode(episode) → Chroma upsert
    - Format expected: Episode with all 10 fields; episode_json stored as JSON
  string in metadata
    - Format received: correct — create_episode() builds a fully populated Episode
    - Silent loss point: entire block wrapped in try/except Exception (line 486) →
  if Haiku or Chroma fails, episode is lost with only a logger.warning()

  Write order summary

  Order: 1st
  Store: FactStore
  Written by: fact_extractor.extract_and_save()
  Trigger: Every non-memory tool observation
  ────────────────────────────────────────
  Order: 2nd
  Store: MemoryStore
  Written by: _auto_save_observation()
  Trigger: Every non-memory tool observation, if Haiku says SAVE
  ────────────────────────────────────────
  Order: 3rd
  Store: EpisodeStore
  Written by: episode_extractor.create_episode() + save_episode()
  Trigger: Once, post-loop

  Silent loss points (summary)

  - fact_extractor.py:124 — JSON parse error → [] returned, no user output
  - memory_agent.py:251 — auto-save Haiku failure → False returned, no user output
  - memory_agent.py:486 — episode save failure → warning log, no user output
  - memory_agent.py:182 — similarity filter (1 - dist) > 0.15 silently drops
  memories below threshold even if they exist

  ---
  3. FAILURE MODE AUDIT

  a) Chroma persist directory doesn't exist

  - EpisodeStore (episode_store.py:59–61) and FactStore (fact_store.py:61–62): both
  call Path(abs_dir).mkdir(parents=True, exist_ok=True) — directory auto-created. No
   failure.
  - MemoryStore (memory_store.py:40): calls
  Path(persist_directory).mkdir(parents=True, exist_ok=True) but does not resolve to
   absolute path first. EpisodeStore and FactStore do abs_dir =
  str(Path(...).resolve()) before mkdir. MemoryStore skips this step. If
  persist_directory is a relative string (e.g., "data/memory") and CWD shifts,
  MemoryStore creates/opens a different physical directory than intended.
  EpisodeStore and FactStore are safe; MemoryStore has latent CWD bug.

  b) sentence-transformers fails to load the model

  embeddings.py:36: _cache[model_name] = SentenceTransformer(model_name) — no
  try/except. The exception propagates through get_embedding_model() → into the
  store's __init__ (memory_store.py:43, episode_store.py:63, fact_store.py:65) →
  uncaught. Any store initialization raises, crashing MemoryAgent.__init__ at
  memory_store.py construction time. No graceful degradation — the agent is
  completely unavailable. No fallback to non-semantic storage.

  c) fact_extractor.py returns empty list

  fact_extractor.py:201: facts = self.extract_facts(text, source=source) → if [],
  the for fact in facts: loop on line 202 never executes. extract_and_save() returns
   [].

  At the call site in memory_agent.py:425:
  self._fact_extractor.extract_and_save(
      observation,
      self._fact_store,
      source=f"step_{step}",
  )
  Return value is ignored. No print, no log at WARNING level visible to the user.
  Zero facts are stored, zero indication to the user. After 50 runs of a file-heavy
  workflow, the FactStore may be entirely empty if Haiku consistently returns [].

  d) episode_extractor.py Haiku call fails

  episode_extractor.py:101–104: except (json.JSONDecodeError, APIError, Exception) →
   falls back to return [final_answer[:200]]. This is handled. The episode is still
  created and saved via EpisodeStore.save_episode(). Acceptable graceful degradation
   — key_facts will be lower quality but the episode record survives.

  e) Memory injection exceeds context window

  - format_for_prompt() (memory_store.py:233): caps at max_chars=1000. ✓
  - format_facts_for_prompt() (fact_store.py:291): no character limit. At k=5 facts
  with multi-word values, this is bounded in practice (~500 chars) but has no hard
  cap.
  - format_episodes_for_prompt() (episode_store.py:224): each episode includes
  outcome[:150] (line 255), but no total cap on the formatted string. With k=2 and
  goals + tool lists, typically ~400 chars. Safe now.

  The real risk: _auto_save_observation() saves the raw observation string to
  MemoryStore. If the file is large (say 10KB), it gets saved verbatim. On the next
  run, MemoryStore.search() finds it, and format_for_prompt() truncates at 1000
  chars — so the injected context is capped. This particular path is safe.

  However, there is no token budget check before appending contexts to system (lines
   353–357). No measurement of len(system) or token estimation. If someone increases
   k parameters or the fact store grows, this could silently produce oversized
  prompts that the API rejects with a 400 error (non-retryable per CLAUDE.md).

  f) Two agents run simultaneously, both supersede the same fact

  fact_store.py:92–113: the supersede logic is:
  1. Read: search_by_entity_attribute(entity, attribute) → finds F1
  2. Write: _collection.update(F1, superseded=True)
  3. Write: _collection.upsert(F_new)

  With two concurrent agents (Agent A and B) both updating samuel.timezone:

  - A reads → finds F1
  - B reads → finds F1
  - A marks F1 superseded, saves F2
  - B marks F1 superseded (already superseded — no error from Chroma), saves F3

  Result: F1 superseded, F2 active, F3 active — two non-superseded facts for the
  same entity+attribute. The next search_by_entity_attribute() exact-match query
  returns both. Downstream lookup_fact takes facts[0] (line 77 in memory_agent.py) —
   which one wins depends on Chroma's internal ordering. No application-level
  locking anywhere.

  ---
  4. INCONSISTENCIES ACROSS THE THREE STORES

  Persist directory resolution

  ┌──────────────┬───────────────────────────────────────┬───────────────────────┐
  │    Store     │       Absolute path resolution?       │         Line          │
  ├──────────────┼───────────────────────────────────────┼───────────────────────┤
  │ MemoryStore  │ No — passes persist_directory as-is   │ memory_store.py:40–42 │
  ├──────────────┼───────────────────────────────────────┼───────────────────────┤
  │ FactStore    │ Yes — abs_dir =                       │ fact_store.py:61      │
  │              │ str(Path(...).resolve())              │                       │
  ├──────────────┼───────────────────────────────────────┼───────────────────────┤
  │ EpisodeStore │ Yes — abs_dir =                       │ episode_store.py:59   │
  │              │ str(Path(...).resolve())              │                       │
  └──────────────┴───────────────────────────────────────┴───────────────────────┘

  Shared embedding model

  All three use from embeddings import get_embedding_model and call
  get_embedding_model(embedding_model). All consistent.

  Collection names

  ┌──────────────┬──────────────────────────┬───────────────────────────────────┐
  │    Store     │           Name           │          Parameterized?           │
  ├──────────────┼──────────────────────────┼───────────────────────────────────┤
  │ MemoryStore  │ "agent_memories"         │ Yes — __init__ param              │
  │              │ (default)                │ collection_name                   │
  ├──────────────┼──────────────────────────┼───────────────────────────────────┤
  │ EpisodeStore │ "episodes"               │ No — hardcoded at                 │
  │              │                          │ episode_store.py:64               │
  ├──────────────┼──────────────────────────┼───────────────────────────────────┤
  │ FactStore    │ "semantic_facts"         │ No — hardcoded at                 │
  │              │                          │ fact_store.py:66                  │
  └──────────────┴──────────────────────────┴───────────────────────────────────┘

  Timestamp format (three different styles)

  ┌───────────────────────┬─────────────────────────────────────┬───────────────┐
  │       Location        │               Format                │ Timezone-awar │
  │                       │                                     │      e?       │
  ├───────────────────────┼─────────────────────────────────────┼───────────────┤
  │ memory_store.py:59    │ datetime.utcnow().isoformat()       │ No (naive)    │
  ├───────────────────────┼─────────────────────────────────────┼───────────────┤
  │ episode_extractor.py: │ datetime.utcnow().isoformat() + "Z" │ No (naive +   │
  │ 142                   │                                     │ "Z" suffix)   │
  ├───────────────────────┼─────────────────────────────────────┼───────────────┤
  │ fact_extractor.py:141 │ datetime.now(tz=timezone.utc).isofo │ Yes           │
  │                       │ rmat()                              │               │
  └───────────────────────┴─────────────────────────────────────┴───────────────┘

  episode_store.py handles this inconsistency by patching naive timestamps (lines
  100–101, 172–173, 185–186, 251–252), but fact_store.py:244 does the same — it
  means every timestamp comparison requires a defensive tzinfo check. The root cause
   is three different "now" patterns across the codebase.

  Haiku model ID

  ┌─────────────────────────┬──────────────────────────────────────────┐
  │        Location         │                 Model ID                 │
  ├─────────────────────────┼──────────────────────────────────────────┤
  │ memory_agent.py:50      │ "claude-haiku-4-5-20251001" ✓            │
  ├─────────────────────────┼──────────────────────────────────────────┤
  │ fact_extractor.py:73    │ "claude-haiku-4-5" — missing date suffix │
  ├─────────────────────────┼──────────────────────────────────────────┤
  │ episode_extractor.py:34 │ "claude-haiku-4-5" — missing date suffix │
  └─────────────────────────┴──────────────────────────────────────────┘

  Per docs/stack.md, the correct model ID is claude-haiku-4-5-20251001. Whether the
  short form resolves depends on the API's aliasing — it may work today but is
  fragile.

  ---
  #### 5. WHAT'S MISSING BEFORE THE CAPSTONE

  These are the gaps that will cause problems specifically in a 50+ run personal
  assistant:

  Critical

  ##### 1. _auto_save_observation() calls save() not save_if_new() (memory_agent.py:246)
  After 50 runs on similar goals, the same file content gets saved dozens of times.
  Semantic search returns near-identical duplicates, polluting every injection. Fix:
   use memory_store.save_if_new() with a reasonable threshold (0.92–0.95).

  #### 2. No memory pruning / size limit
  MemoryStore, EpisodeStore, and FactStore grow unboundedly. There's no TTL, no max
  entry count, and no relevance decay. At 50 runs with auto-save on every
  observation, the vector stores will have hundreds of entries, many redundant.
  search() at k=3 will still return 3 results, but quality degrades as noise
  accumulates in the embedding space.

  ##### 3. lookup_fact lambda crashes if Claude omits the dot (memory_agent.py:147–151)
  lambda arg: lookup_fact(*arg.split(".", 1), self._fact_store)
  If Claude calls lookup_fact("samuel") (no dot), arg.split(".", 1) → ["samuel"] →
  lookup_fact(*["samuel"], fact_store) → TypeError: lookup_fact() missing 1 required
   positional argument: 'fact_store'. No try/except around fn(tool_arg) at
  memory_agent.py:412. This crashes the entire run rather than returning an error
  string to the agent.

  ##### 4. Auto-save Haiku token usage is untracked (memory_agent.py:239)
  The _auto_save_observation() Haiku call's tokens are not added to
  haiku_in/haiku_out. Over 50 runs, Episode.total_tokens is systematically
  underreported — every run is missing at least one Haiku call's worth of tokens.
  This also means cost estimates are wrong.

  Important

  ##### 5. No system prompt size guard
  format_facts_for_prompt() and format_episodes_for_prompt() have no character caps.
   If someone raises k or runs enough unique goals, the system prompt grows until
  the API returns a 400 (non-retryable). There's no preemptive token count before
  the complete() call.

  ##### 6. MemoryStore relative path bug (memory_store.py:40–42)
  The persist_directory is not resolved to absolute before mkdir and before passing
  to chromadb.PersistentClient. Over 50 runs from different CWDs (or if a script
  changes CWD), MemoryStore silently creates/opens a separate database file.
  Cross-session persistence breaks invisibly — no error, just empty results.

  ##### 7. No fact quality feedback loop
  When extract_and_save() returns [] (line 9 in memory_agent.py) there is no signal.
   Over 50 runs, if Haiku consistently fails to extract (e.g., for code-heavy or
  numeric observations), the FactStore stays empty and lookup_fact always returns
  "No fact found." The agent never learns to use a different approach. A counter or
  logging that surfaces to the user would help.

  ##### 8. Superseding only checks the first exact match (fact_store.py:101)
  exact_existing[0] — if somehow two non-superseded facts exist for the same E-A
  pair (race condition, or a pre-existing data bug), only exact_existing[0] gets
  marked superseded. The second one stays active. Over 50 concurrent-ish runs, this
  accumulates.

  ##### 9. Episode key_facts are not injected into FactStore
  EpisodeExtractor.create_episode() extracts key facts (strings) into
  Episode.key_facts. These are embedded in the episode's Chroma document for search,
   but they're never saved to FactStore as structured facts. The same Haiku
  inference is done twice (once by fact_extractor per step, once by
  episode_extractor post-run) with no cross-store connection. A personal assistant
  that "gets smarter over time" needs the episodic key facts to also inform the
  structured fact store.

  ### End of Day Checkpoint
✅ All telemetry warnings suppressed
✅ Fact extraction returning expected number of facts (4+ per doc)
✅ Shared embedding model — model loads once not three times
✅ stack_verification.py — all checks passing
✅ Context window injection budget enforced
✅ Cold review findings triaged and fixed
✅ CLAUDE.md updated with Week 6 known mistakes
✅ data/ directories in .gitignore
✅ Full test suite green
✅ Clean commit

The state of the memory stack going into the capstone
Layer 1 — Text chunks:   save(), search(), format_for_prompt()
           Used for: broad semantic context injection

Layer 2 — Episodes:      save_episode(), search_episodes(), 
                          format_episodes_for_prompt()
           Used for: "have I solved this before? how?"

Layer 3 — Facts:         save_fact() with superseding,
                          search_by_entity_attribute(),
                          lookup_fact() tool
           Used for: precise attribute queries

Tools available to agent:
  remember(fact)    → saves to Layer 1
  recall(query)     → searches Layer 1
  lookup_fact(e, a) → searches Layer 3

Auto-processes:
  _auto_save_observation() → saves to Layer 1 if worth keeping
  fact_extractor         → saves to Layer 3 after each step
  episode_extractor      → saves to Layer 2 after each run

Injection at session start:
  Layer 3 facts + Layer 2 episodes + Layer 1 memories
  Combined, capped at ~2000 tokens

  ## Week 6 Retrospective

### What I built
Day 1: MemoryStore — Chroma + sentence-transformers, persistence
Day 2: MemoryAgent — remember/recall tools, auto-save, cross-session
Day 3: EpisodeStore — run history, format_episodes_for_prompt
Day 4: FactStore + FactExtractor — typed facts, superseding, lookup_fact
Day 5: System review — fixed 4 real bugs found by cold audit
Day 6: PersonalAssistant capstone — full three-layer memory, commands

### Demonstration results

Session 1:
  Facts stored after session: ___
  Timezone question — used read_file? yes/no
  
Session 2:
  "What am I building?" — used tools? yes/no
  Answer: ___
  "What timezone?" — used read_file? yes/no
  
Session 3:
  /stats showed: ___ facts, ___ memories, ___ episodes

### The measurable improvement
Session 1 tool calls for timezone question: ___
Session 2 tool calls for timezone question: ___
Improvement: ___

### What the three memory layers each contributed
MemoryStore (text chunks): best for ___
EpisodeStore (run history): best for ___
FactStore (typed facts):   best for ___

### Bugs that required the most debugging
1. [the hardest one to find]
2. [the second hardest]

### What I'd do differently
[honest reflection on the week's architecture decisions]

### What Week 7 (RAG) changes
Week 6: remember specific facts from conversations
Week 7: retrieve relevant chunks from large document sets
The difference: ___

### End of Day Checkpoint
✅ assistant.py built with all commands working
✅ Session 1 stored 5+ facts
✅ Session 2 answered "what am I building?" without tools
✅ Session 2 answered timezone question without read_file
✅ Session 3 /stats showed growing knowledge base
✅ /forget removes facts correctly
✅ tests/test_personal_assistant.py — all passing
✅ Full test suite green
✅ Week 6 retrospective written with actual session data
✅ week6-capstone tag pushed

### What Week 6 built
Started: stateless agent that forgets everything between runs

Ended: PersonalAssistant with:
  - Text memory: semantic search over saved observations
  - Episodic memory: "I solved this before in N steps"
  - Typed facts: precise entity.attribute lookups
  - Cross-session persistence: Chroma survives process restart
  - User-controlled: /remember, /forget, /clear commands
  - Observable: /memory shows exactly what it knows
  - Demonstrably improving: session 2 uses fewer tool calls

The agent is now an assistant — it builds knowledge 
over time and uses that knowledge to serve you better.
That's the core of every production AI assistant, 
from Claude to Siri to whatever comes next.