# Week 8 — Multi-Agent Orchestration

## Week 8, Day 1 — Workers, Orchestrators, and the Worker-as-Tool Pattern

### The three-way comparison: single agent vs pipeline vs orchestrator
Single agent (Week 5):
  Does everything itself. Context grows unbounded.
  
Pipeline (Week 5 Day 5):
  Pre-determined stages. You decide the sequence.
  
Orchestrator (today):
  Claude decides what workers to call and in what order.
  Workers return structured results, not prose.

### Demo results
Goal: "What embedding model, specs, and vector DB?"
Orchestrator steps: ___
Workers called: ___
Final answer correct? yes/no

### What the orchestrator did that the single agent couldn't
[specific observation from the trace]

### Cost breakdown
Orchestrator (Sonnet): ___ tokens
Retrieval worker (Haiku): ___ tokens
Total: ___ tokens vs single agent Week 7: ___ tokens

### When to use each pattern
Single agent:     ___
Pipeline:         ___
Orchestrator:     ___
bash
git add -A
git commit -m "feat(week8): multi-agent foundation — BaseWorker, OrchestratorAgent, retrieval worker demo"

### End of Day Checkpoint
✅ WorkerDefinition and WorkerResult dataclasses
✅ BaseWorker with XML-tag ReAct loop and structured output
✅ OrchestratorAgent with worker-as-tool pattern
✅ demo_day1.py ran — orchestrator called retrieval worker
✅ Orchestrator made multiple worker calls before synthesizing
✅ Final result is structured JSON not prose
✅ month2/week8-notes.md started
✅ Clean commit
The mental model for today
Week 5 agent:   Claude IS the agent — it reasons and acts
Week 8 worker:  Claude IS a worker — it does one job and returns structured output
Week 8 orchestrator: Claude IS the manager — it delegates and synthesizes

The key shift:
  Workers don't know the full goal.
  Workers don't know other workers exist.
  Workers return structured data, not conversational responses.
  
  The orchestrator knows the full goal.
  The orchestrator sees all worker results.
  The orchestrator decides what to do next.
  
This separation of concerns is what makes multi-agent systems scale.
A worker that knows too much becomes a single agent again.

### What I built
- `WorkerDefinition` and `WorkerResult` dataclasses
- `BaseWorker` — XML-tag ReAct loop, structured output
- `OrchestratorAgent` — worker-as-tool pattern
- `demo_day1.py` — orchestrator called a retrieval worker, made multiple worker calls before synthesizing, and returned a structured JSON result (not prose)

### New concepts
- **Week 5 agent**: Claude *is* the agent — it reasons and acts directly.
- **Week 8 worker**: Claude *is* a worker — it does one job and returns structured output.
- **Week 8 orchestrator**: Claude *is* the manager — it delegates to workers and synthesizes their results.
- Separation of concerns is what makes multi-agent systems scale:
  - Workers don't know the full goal.
  - Workers don't know other workers exist.
  - Workers return structured data, not conversational responses.
  - The orchestrator knows the full goal, sees all worker results, and decides what happens next.
  - A worker that knows too much becomes a single agent again — the boundary is the point.

### End of Day Checkpoint
- [x] `WorkerDefinition` and `WorkerResult` dataclasses
- [x] `BaseWorker` with XML-tag ReAct loop and structured output
- [x] `OrchestratorAgent` with worker-as-tool pattern
- [x] `demo_day1.py` ran — orchestrator called retrieval worker
- [x] Orchestrator made multiple worker calls before synthesizing
- [x] Final result is structured JSON, not prose
- [x] `week8-notes.md` started
- [x] Clean commit

### Questions for tomorrow
[fill in]
