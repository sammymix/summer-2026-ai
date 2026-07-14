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