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