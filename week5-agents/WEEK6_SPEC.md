# Week 6 — Memory Systems Spec

## The problem
Current agents: stateless across goals.
Every run: full context lost.
Real agents need: memory that persists facts, observations, 
and learned context across sessions.

## The four types of memory (from the master plan)

### 1. In-context memory (already have this)
What: the messages array in the current conversation
Limit: context window — disappears when session ends
Use: working memory within a single agent run

### 2. External memory — vector store (Week 6's focus)
What: embeddings stored in a vector database (Chroma/Qdrant)
Limit: retrieval quality depends on embedding + query
Use: long-term facts, past observations, document chunks

### 3. Episodic memory
What: summaries of past agent runs stored and retrievable
Use: "last time I researched X, I found Y"

### 4. Semantic memory  
What: structured facts extracted from conversations
Use: "the user's name is Samuel", "their timezone is Chicago"

## What Week 6 will build

### Day 1-2: Vector store setup
- Install Chroma (local, no API key needed)
- Build an embedding function using Anthropic's embeddings API
- Create a MemoryStore class with:
  save(text: str, metadata: dict) -> str (memory_id)
  search(query: str, k: int = 5) -> list[dict]
  delete(memory_id: str) -> None
  clear() -> None

### Day 3-4: Memory-augmented ReAct agent
- Add two new tools to react_agent.py:
  remember(fact: str) -> str
    Saves a fact to the vector store.
    Returns confirmation.
  recall(query: str) -> str
    Searches the vector store for relevant memories.
    Returns top k results as formatted text.

- Add memory injection to system prompt:
  Before each goal, search for relevant memories and 
  inject them: "Relevant context from memory: {memories}"

### Day 5-6: Episodic memory + session summaries
- After each completed agent run, save a summary:
  {
    "goal": str,
    "outcome": str,  (FINAL answer)
    "tools_used": list[str],
    "key_facts": list[str],  (extracted by Haiku)
    "timestamp": str
  }
- Retrieve relevant episodes at the start of each new goal

### Day 7: Week 6 capstone
- A personal assistant agent that:
  - Remembers facts you tell it across sessions
  - Recalls relevant context from past conversations
  - Gets noticeably smarter the more you use it
  - Has a "what do you remember about X?" query mode

## Technical decisions to make in Week 6

### Vector DB: Chroma vs Qdrant
Chroma:  local, pip install, zero config, good for dev
Qdrant:  local or cloud, better production characteristics
Decision: start with Chroma Week 6 Day 1, migrate if needed

### Embeddings: Anthropic vs sentence-transformers
Anthropic embeddings: consistent with our existing API usage,
  requires API call per embedding, costs tokens
sentence-transformers: local, free, fast, runs on CPU
Decision: sentence-transformers for development speed,
  document the Anthropic alternative

### Memory retrieval: when to search
Option A: always search before every agent step (expensive)
Option B: search once at the start of each goal (cheaper)
Option C: give the agent a recall() tool, let it decide (flexible)
Decision: start with Option B (goal-start search), add 
  Option C (recall tool) if needed

## What carries forward from Week 5

### From react_agent.py
The main ReAct loop — memory is added as two new tools,
not a replacement of the loop structure.

### From modules/agent_utils.py (new today)
extract_tag, parse_agent_response, parse_action — 
MemoryStore will use these same patterns.

### From prompt_evaluator.py (Week 2)
The Haiku-as-judge pattern — used in Week 6 for 
extracting key facts from completed agent runs.

## Open questions before Day 1 of Week 6
1. How do you handle memory that's wrong? 
   (agent remembered an incorrect fact — how to correct it)
2. How much memory context to inject before hitting 
   context window limits?
3. Should memory be per-user or global in a multi-user system?
   (single-user for now, but design for the question)