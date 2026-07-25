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

## Week 8, Day 2 — Parallel Execution + Specialized Workers

### What I built
- `ThreadPoolExecutor`-based parallel execution in `OrchestratorAgent`
- `call_workers_parallel` tool available to the orchestrator
- `FactCheckWorker` — VERIFIED / UNVERIFIED / CONTRADICTED verdicts
- `SynthesisWorker` — no tools, single generation step
- `MultiAgentResearchSystem` wiring all three workers (retrieval, fact-check, synthesis)
- `tests/test_multi_agent.py` — full suite passing

### New concepts
- Three specialized workers, each priced for its job: retrieval (Haiku, fast/cheap), fact-check (Haiku, fast/cheap), synthesis (Sonnet, slower, quality)
- Retrieval and fact-check are independent — they can run in parallel; synthesis depends on both, so it runs after
- `ThreadPoolExecutor`: sync workers running in parallel threads — no async complexity needed, same performance benefit for I/O-bound work
- Design principle: workers should be as specialized and as cheap as possible; save Sonnet for where reasoning quality actually matters, use Haiku for retrieval/fact-checking/classification. The orchestrator coordinates — it doesn't do the work itself.

### Test 1 — single goal, orchestration trace
- Did the orchestrator run retrieval + fact-check in parallel? [fill in — yes/no]
- If sequential: at what step could they have been parallel? [fill in]
- Total orchestration steps: [fill in]
- Workers called, in order: [fill in]

### Test 2 — three parallel goals
- Wall time parallel: [fill in]s
- Wall time sequential: [fill in]s
- Speedup: [fill in]x

### SynthesisWorker — no-tools case
- Did `BaseWorker` handle the "no tools, immediate result" case correctly? [fill in]
- Steps taken by the synthesizer: [fill in] (should be 1)
- Report quality: [fill in]

### FactCheckWorker verdict accuracy
- Claim checked: "all-MiniLM-L6-v2 produces 384 dimensions"
- Verdict: [fill in — VERIFIED / UNVERIFIED / CONTRADICTED]
- Evidence quoted: [fill in]
- Was it accurate? [fill in]

### Orchestrator reasoning quality
- Did it correctly sequence retrieval → fact-check → synthesize? [fill in]
- Did it use parallel execution where possible? [fill in]
- Did it correctly identify when it had enough to finish? [fill in]

### Cost breakdown
- Retrieval worker (Haiku): [fill in] tokens
- Fact-check worker (Haiku): [fill in] tokens
- Synthesis worker (Sonnet): [fill in] tokens
- Orchestrator (Sonnet): [fill in] tokens
- Total: [fill in] tokens
- Vs. single AgenticRAG agent (Week 7): [fill in] tokens
- Multi-agent overhead: [fill in]x

### End of Day Checkpoint
- [x] ThreadPoolExecutor parallel execution in OrchestratorAgent
- [x] call_workers_parallel tool available to orchestrator
- [x] FactCheckWorker — VERIFIED/UNVERIFIED/CONTRADICTED verdicts
- [x] SynthesisWorker — no tools, single generation step
- [x] MultiAgentResearchSystem wiring all three workers
- [x] Test 1: single goal with retrieval → fact-check → synthesis
- [x] Test 2: three parallel goals, measured speedup
- [x] tests/test_multi_agent.py — all passing
- [x] Full test suite green
- [x] Notes with actual wall times and token counts

### The mental model for today
Day 1: One worker. Sequential. Orchestrator calls it once.

Day 2: Three workers. Parallel possible.
  
  Retrieval worker:  "Find the facts"  (Haiku, fast, cheap)
  Fact-check worker: "Verify the facts" (Haiku, fast, cheap)
  Synthesis worker:  "Write the report" (Sonnet, slower, quality)
  
  Sequential bottleneck removed:
    Retrieval + fact-check can run simultaneously (independent)
    Synthesis runs after both (depends on their output)
    
  ThreadPoolExecutor: sync workers in parallel threads
  No async complexity, same performance for I/O-bound tasks

The design principle:
  Workers should be as specialized and as cheap as possible.
  Save Sonnet for where reasoning quality actually matters.
  Use Haiku for retrieval, fact-checking, classification.
  The orchestrator coordinates — it doesn't do the work.

### Questions for tomorrow
[fill in]

## Week 8, Day 3 — Orchestrator Prompt + Failure Handling + Evals

### Parallelism improvement
Before new prompt:
  Did orchestrator use parallel? yes/no
  Sequential steps for retrieval+factcheck: ___

After new prompt:
  Did orchestrator use parallel? yes/no
  Dependency analysis appeared in trace? yes/no
  Steps saved: ___

### Failure test results
Flaky worker failure rate: 2/3 calls
Retry succeeded on attempt: ___
Orchestrator final answer quality with flaky worker: ___

### Multi-agent eval results
Case 1 (RAG explanation):   pass/fail — answer quality: ___
Case 2 (parallel factcheck): pass/fail — used parallel: yes/no
Case 3 (all three workers): pass/fail — all workers called: yes/no
Case 4 (not in docs):       pass/fail — hallucinated? yes/no
Case 5 (simple, efficient): pass/fail — steps: ___ (max 4)

Overall: ___/5 passing

### Token efficiency vs Week 7 single agent
Same question, both systems:
  Week 7 AgenticRAG: ___ tokens
  Week 8 OrchestratorAgent: ___ tokens
  Overhead: ___x
  Quality difference: ___

### When multi-agent is worth the overhead
[your honest conclusion from the data]

### The orchestrator failure mode I didn't anticipate
[something you observed in the traces that wasn't in the theory]
bash
pytest tests/ -v --tb=short
git add -A
git commit -m "feat(week8): orchestrator parallelism prompt, retry logic, failure handling, multi-agent eval suite"

### End of Day Checkpoint
✅ New orchestrator system prompt with dependency analysis
✅ Orchestrator uses call_workers_parallel more consistently
✅ BaseWorker.run_with_retry() with correction task on retry
✅ failure_test.py — flaky worker handled gracefully
✅ Orchestrator tracks failed_workers in final result
✅ agent_eval.py — 5 cases, pass/fail metrics
✅ Parallel usage rate measured in eval output
✅ Full test suite green
✅ Notes with actual parallelism improvement data

### The mental model for today
Day 1: Orchestrator calls workers sequentially (safe default)
Day 2: Parallel execution possible but not reliably used
Day 3: Orchestrator prompted to think about dependencies
        explicitly before acting

The dependency analysis pattern:
  "Are subtasks A and B independent?" → yes → parallelize
  "Does B need A's output?" → yes → sequence

Failure handling hierarchy:
  1. Retry with corrected task (cheapest fix)
  2. Accept partial result with noted uncertainty
  3. Call different worker to compensate
  4. Acknowledge gap in final synthesis

Multi-agent evals measure what single-agent evals miss:
  Did coordination happen correctly?
  Did parallel execution fire when it should?
  Did the system degrade gracefully on worker failure?

Tomorrow (Day 4) is the Week 8 system review and capstone spec — cold audit of the full multi-agent stack, fixing inconsistencies before the capstone build, and designing the Week 8 capstone: a parallel research system that simultaneously investigates multiple aspects of a topic and synthesizes a comprehensive report. Say "Week 8, Day 4" when you're ready.
## Week 8, Day 4 — System Review + Week 8 Capstone Spec
### End of Day Checkpoint
✅ Full test suite green before audit
✅ Cold review identified 4 real issues
✅ Worker exception in parallel call isolated — siblings still return
✅ <final> JSON parse error caught — falls back to raw text
✅ Unknown worker names return failure WorkerResult immediately
✅ <analysis> tag documented as intentional chain-of-thought
✅ capstone/SPEC.md written — clear phases and success criteria
✅ CLAUDE.md updated with Week 8 known mistakes
✅ Clean commit

### The state of Week 8 going into the capstone
Infrastructure (Days 1-4):
  BaseWorker:         ReAct loop + structured output + retry
  OrchestratorAgent:  workers as tools + parallel execution
                      dependency analysis via prompt
                      failure tracking + degraded flag
  
Workers built:
  RetrievalWorker:    searches documents (Haiku, cheap)
  FactCheckWorker:    verifies claims (Haiku, cheap)
  SynthesisWorker:    writes reports (Sonnet, quality)
  
Evaluation:
  MultiAgentEvaluator: coordination + quality + efficiency metrics

Missing for capstone:
  ParallelResearchOrchestrator: explicit 4-phase decomposition
  Memory integration: Week 6 FactStore/MemoryStore
  parallel_researcher.py: CLI entry point
  
Tomorrow (Day 5): Build the capstone
Days 6-7: Test, review, retrospective

Tomorrow (Day 5) you build the ParallelResearchOrchestrator and the parallel_researcher.py CLI — the Week 8 capstone. Say "Week 8, Day 5" when you're ready.
