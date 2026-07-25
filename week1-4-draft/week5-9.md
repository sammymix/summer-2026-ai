### Week 8, Day 1 — Multi-Agent Systems: Orchestrator/Worker Pattern

Week 7 built one agent that searches iteratively. Week 8 builds systems where multiple agents work together — each specialized, coordinated by an orchestrator that delegates and synthesizes. This is the architecture behind production AI systems at scale.

Morning (9–11am) — Theory: Why single agents hit limits

The single agent ceiling

Your Week 7 AgenticRAG does everything sequentially:

Decomposes the question
Searches for context
Evaluates sufficiency
Reformulates if needed
Generates the answer

One agent, one thread of execution, one context window accumulating everything. This works until:

Problem 1: Context window saturation
  A 10-step research task accumulates:
  - System prompt (~500 tokens)
  - Goal (~50 tokens)
  - 10 × (tool call + observation) (~5,000 tokens)
  - History of all prior reasoning (~3,000 tokens)
  Total: ~8,500 tokens — and growing every step
  
  By step 15, you're spending more tokens on history 
  than on the actual task.

Problem 2: Specialization vs generalization
  One agent asked to: research a topic + fact-check the results 
  + write a report + format it for different audiences
  
  Each subtask benefits from a different persona, different tools,
  different constraints. One agent with one system prompt 
  is bad at all of them simultaneously.

Problem 3: Sequential bottleneck
  Researching 5 companies for comparison:
  Single agent: company1 → company2 → company3 → company4 → company5
  Sequential, takes 5x as long as one company
  
  Multi-agent: 5 worker agents run simultaneously
  Parallel, takes the same time as one company

The orchestrator/worker pattern

ORCHESTRATOR:
  - Receives the high-level goal
  - Decomposes into subtasks
  - Assigns subtasks to specialized workers
  - Collects results
  - Synthesizes final output
  - Does NOT do the work itself

WORKER:
  - Receives a specific, bounded subtask
  - Has tools and knowledge for that specialization
  - Executes independently
  - Returns a structured result
  - Has no knowledge of other workers or the full goal

The orchestrator is a manager. Workers are specialists. The manager doesn't write code or search documents — it coordinates people who do.

Three coordination patterns

Pattern 1: Sequential (pipeline)
  Orchestrator → Worker A → result_A → Worker B(result_A) → result_B → synthesize
  When: each step depends on the previous step's output
  Example: research → fact-check → write → edit

Pattern 2: Parallel (fan-out/fan-in)  
  Orchestrator → Worker A ─┐
               → Worker B ─┤→ synthesize all results
               → Worker C ─┘
  When: subtasks are independent, can run simultaneously
  Example: research 5 companies simultaneously

Pattern 3: Hierarchical
  Orchestrator → Sub-orchestrator A → Worker A1, Worker A2
               → Sub-orchestrator B → Worker B1, Worker B2
  When: task is complex enough that sub-orchestration helps
  Example: research team + writing team, each with their own coordinator

How Claude Code implements multi-agent (the architecture you already use)

Claude Code itself is a multi-agent system:

Main Claude = orchestrator (plans what to do)
Subagents = workers (read files, run bash, write code)

Your .claude/agents/tool-reviewer.md from Week 3 is a worker definition. The general-purpose agent that runs it is the orchestrator. You've been using multi-agent systems — today you build them explicitly.

What's different from Week 5's pipelines

Week 5 pipeline:
  Stage 1 → Stage 2 → Stage 3
  You hard-code the sequence
  Stages are Python functions called by your code
  No Claude reasoning between stages

Week 8 orchestrator:
  Orchestrator decides which workers to call and in what order
  Workers are Claude instances with their own prompts and tools
  Orchestrator reasons about results before deciding next step
  The sequence emerges from reasoning, not your code
Late Morning (11am–1pm) — Theory: Building blocks you need

Before building, understand the three building blocks:

Building block 1: Worker definition

A worker is defined by:

python
@dataclass
class WorkerDefinition:
    name: str              # "retrieval_agent", "fact_checker"
    description: str       # what this worker does (for orchestrator)
    system_prompt: str     # this worker's persona and instructions
    tools: list[dict]      # tools this worker has access to
    model: str             # which model (Haiku for cheap, Sonnet for complex)
    max_steps: int         # how many tool calls before forced stop

Building block 2: Worker execution

A worker is just a ReAct loop with a specific system prompt and tool set. You already built this in Week 5. The difference: workers receive structured task descriptions not user questions:

python
# User question (Week 5):
"What embedding model does this project use?"

# Worker task description (Week 8):
"""TASK: Retrieve relevant document chunks about embedding models.
GOAL: Find information about which embedding model the project uses 
      and its technical specifications.
RETURN FORMAT: JSON with keys: found (bool), chunks (list[str]), 
               sources (list[str])"""

Workers return structured output that the orchestrator can reason about, not prose that a human reads.

Building block 3: Orchestrator reasoning

The orchestrator uses a special system prompt that describes all available workers and instructs it to:

Decompose the goal into subtasks
Assign each subtask to the right worker
Evaluate returned results
Decide if more work is needed
Synthesize a final answer

The orchestrator's "tools" are the workers themselves:

python
# Orchestrator sees this as a tool:
{
    "name": "call_retrieval_agent",
    "description": "Use the retrieval agent to find relevant 
                    document chunks for a specific query.",
    "input_schema": {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "What to retrieve"},
            "query": {"type": "string", "description": "Search query"}
        }
    }
}

When the orchestrator "calls" this tool, your code actually runs the retrieval worker and returns its result.

Afternoon (2–4pm) — Build: Worker + Orchestrator foundation

Create the Week 8 directory:

bash
mkdir -p week8-multiagent

Create week8-multiagent/SPEC_DAY1.md:

markdown
# Week 8 Day 1 — Multi-Agent Foundation

## What we're building
A multi-agent document research system with:
  - OrchestratorAgent: decomposes goals, assigns workers, synthesizes
  - RetrievalWorker: finds relevant document chunks
  - FactCheckWorker: verifies claims against source documents
  - SynthesisWorker: writes structured reports from findings

## Day 1 scope
Foundation only:
  - WorkerDefinition dataclass
  - BaseWorker class (ReAct loop, structured output)
  - OrchestratorAgent class
  - One end-to-end test with retrieval worker

## Structured output format for workers
Workers always return JSON:
{
  "status": "success" | "failure" | "partial",
  "result": <worker-specific data>,
  "confidence": "high" | "medium" | "low",
  "sources": list[str],
  "steps_taken": int,
  "tokens_used": int
}
Read CLAUDE.md and week8-multiagent/SPEC_DAY1.md.

Create week8-multiagent/base_worker.py.

Dataclass: WorkerDefinition
  name: str
  description: str
  system_prompt: str
  tools: list[dict]
  tool_functions: dict[str, callable]
  model: str = "claude-sonnet-4-5"
  max_steps: int = 6

Dataclass: WorkerResult
  status: str            ('success' | 'failure' | 'partial')
  result: dict | str     (worker-specific output)
  confidence: str        ('high' | 'medium' | 'low')
  sources: list[str]
  steps_taken: int
  tokens_used: int
  worker_name: str

Class: BaseWorker

Constructor:
  BaseWorker(definition: WorkerDefinition)
  - Stores the definition
  - Initializes APIClient

method: run(task: str) -> WorkerResult:
  Implements a ReAct loop using XML tags (same as Week 5).
  
  System prompt is definition.system_prompt PLUS this appended:
  "You are working on a specific task. When you have completed 
   the task, output your results in this EXACT format:
   
   <thought>I have completed the task because...</thought>
   <result>
   {
     \"status\": \"success\",
     \"result\": <your findings here>,
     \"confidence\": \"high|medium|low\",
     \"sources\": [\"source1\", \"source2\"]
   }
   </result>
   
   The result field must contain valid JSON.
   Return <result> when you have enough information."
  
  Loop:
    Parse response with extract_tag from modules.agent_utils
    If <result> tag found: parse JSON, return WorkerResult
    If <action> tag found: execute tool, add observation, continue
    If max_steps reached: return WorkerResult with status="partial"
    
  Token tracking across all steps.
  On exception: return WorkerResult(status="failure", ...)

method: _execute_tool(action_text: str) -> str:
  Same parse_action pattern from agent_utils.
  Routes to definition.tool_functions.
  Returns error string on unknown tool (never raises).

Show me the complete file before writing.

Now the orchestrator:

Create week8-multiagent/orchestrator.py.

Class: OrchestratorAgent

Constructor:
  OrchestratorAgent(
      workers: list[WorkerDefinition],
      model: str = "claude-sonnet-4-5",
      max_orchestration_steps: int = 10
  )
  - Creates BaseWorker for each WorkerDefinition
  - Builds orchestrator tool definitions from worker definitions:
    For each worker, create a tool:
    {
      "name": f"call_{worker.name}",
      "description": worker.description,
      "input_schema": {
        "type": "object",
        "properties": {
          "task": {"type": "string",
                   "description": "Specific task for this worker"}
        },
        "required": ["task"]
      }
    }
  - Builds TOOL_FUNCTIONS mapping "call_{name}" → worker.run()

method: _build_orchestrator_system(goal: str) -> str:
  Returns system prompt for the orchestrator:
  "You are a research orchestrator. You coordinate specialized 
   workers to achieve a research goal.
   
   Goal: {goal}
   
   Available workers:
   {for each worker: "- {name}: {description}"}
   
   How to use workers:
   <thought>I need to find information about X</thought>
   <action>call_{worker_name}(\"specific task description\")</action>
   
   After receiving worker results, evaluate them and either:
   - Call another worker for more information
   - Synthesize a final answer
   
   When you have enough to answer the goal completely:
   <thought>I now have sufficient information to answer</thought>
   <final>
   {
     \"answer\": \"complete answer to the original goal\",
     \"confidence\": \"high|medium|low\",
     \"sources\": [\"list of documents used\"],
     \"workers_used\": [\"list of workers called\"]
   }
   </final>"

method: run(goal: str, verbose: bool = True) -> dict:
  messages = []
  history = []
  workers_called = []
  total_tokens = 0
  step = 0
  
  while step < max_orchestration_steps:
    step += 1
    
    system = _build_orchestrator_system(goal)
    
    response = api_client.complete(
      system=system,
      messages=history + [{"role": "user", "content": goal 
                           if step == 1 else "Continue."}]
    )
    total_tokens += response_tokens
    
    thought = extract_tag(response.text, "thought")
    action = extract_tag(response.text, "action")
    final = extract_tag(response.text, "final")
    
    if verbose and thought:
      print(f"\n[ORCHESTRATOR step {step}]")
      print(f"THOUGHT: {thought}")
    
    if final:
      result = json.loads(final)
      result["total_tokens"] = total_tokens
      result["workers_used"] = workers_called
      result["orchestration_steps"] = step
      return result
    
    if action:
      tool_name, task = parse_action(action)
      if verbose:
        print(f"ACTION: {tool_name}('{task[:60]}')")
      
      if tool_name in TOOL_FUNCTIONS:
        worker_result = TOOL_FUNCTIONS[tool_name](task)
        workers_called.append(tool_name.replace("call_", ""))
        observation = json.dumps({
          "status": worker_result.status,
          "result": worker_result.result,
          "confidence": worker_result.confidence,
          "sources": worker_result.sources
        })
        if verbose:
          print(f"OBSERVATION: status={worker_result.status}, "
                f"confidence={worker_result.confidence}")
      else:
        observation = f"Unknown worker: {tool_name}"
      
      history.append({"role": "assistant", "content": response.text})
      history.append({"role": "user", 
                      "content": f"Worker result:\n{observation}"})
    else:
      break
  
  return {"answer": "Max steps reached", "status": "partial",
          "total_tokens": total_tokens, "workers_used": workers_called}

Show me the complete file before writing.
Late Afternoon (4–5pm) — First end-to-end test

Build a simple retrieval worker and test the full orchestration loop:

Create week8-multiagent/demo_day1.py.

Build ONE worker using Week 7's RAGDocumentStore:

retrieval_worker_def = WorkerDefinition(
  name="retrieval",
  description="Searches ingested documents for relevant information. 
               Use for any question that requires looking up facts 
               from documents.",
  system_prompt="""You are a document retrieval specialist.
  Your job is to find the most relevant information from 
  documents to answer a specific research question.
  
  Search thoroughly — use multiple queries if needed.
  Always cite which document each finding came from.
  If you cannot find relevant information, say so clearly.""",
  tools=[search_tool_definition],
  tool_functions={"search_documents": search_fn},
  model="claude-haiku-4-5",  # workers can be Haiku
  max_steps=4
)

The search_fn wraps RAGDocumentStore.search() and formats 
results as a readable string for the worker.

Create an orchestrator with just this one worker.

Test with:
goal = ("What embedding model does this project use, "
        "what are its specifications, and what vector "
        "database stores its output?")

Print the full orchestration trace with verbose=True.
Print the final result.

Show me the complete file before writing.

Run it:

bash
python week8-multiagent/demo_day1.py

What to watch for:

[ORCHESTRATOR step 1]
THOUGHT: I need to find information about the embedding model...
ACTION: call_retrieval("embedding model project specifications")
OBSERVATION: status=success, confidence=high

[ORCHESTRATOR step 2]
THOUGHT: I found the model name. Now I need vector database info...
ACTION: call_retrieval("vector database Chroma storage")
OBSERVATION: status=success, confidence=high

[ORCHESTRATOR step 3]
THOUGHT: I have all the information needed to answer the goal.
FINAL: {answer: "The project uses all-MiniLM-L6-v2 (384 dims), 
        stored in Chroma...", confidence: "high"}

The orchestrator called the retrieval worker twice because one search wasn't enough. That's the orchestrator reasoning pattern working correctly.

Notes and commit

month2/week8-notes.md:

markdown
## Week 8, Day 1 — Multi-Agent Foundation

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
End of Day Checkpoint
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

Tomorrow (Day 2) you add parallel execution — multiple workers running simultaneously — and build the FactCheckWorker and SynthesisWorker. By end of Day 2 you'll have a full three-worker research system that can parallelize independent subtasks. Say "Week 8, Day 2" when you're ready.

### Week 8, Day 2"

Week 8, Day 2 — Parallel Execution + Specialized Workers

Yesterday you built the orchestration loop with one worker. Today you add parallel execution (multiple workers running simultaneously) and two new specialized workers. By end of day you'll have a full three-worker research system that completes tasks faster than any sequential approach.

Morning (9–11am) — Theory: Parallel execution in Python async

Why parallel matters for multi-agent

Sequential worker calls:

Orchestrator calls retrieval_worker    → 3 seconds
Orchestrator calls fact_check_worker   → 4 seconds
Orchestrator calls synthesis_worker    → 2 seconds
Total: 9 seconds

Parallel worker calls (where tasks are independent):

Orchestrator calls retrieval_worker ──┐
                  fact_check_worker ──┤ all running simultaneously
                  synthesis_worker ──┘
Total: 4 seconds (slowest worker)

For independent subtasks, parallel execution is a 2-5x speedup at zero extra cost.

When parallel is valid vs when it's not

VALID for parallel:
  - Researching 5 companies simultaneously
  - Fact-checking 3 independent claims at once
  - Retrieving from multiple document sections in parallel
  - Running the same task with different queries (diversity)

NOT valid for parallel:
  - Fact-checking depends on retrieval completing first
  - Synthesis depends on all research being done
  - Worker B needs Worker A's output as input

The orchestrator must reason about dependencies before deciding what runs in parallel vs sequentially.

Python's asyncio for parallel agent calls

Your APIClient in week2-streaming/modules/api_client.py uses the synchronous Anthropic client. For parallel execution you have two options:

Option A: asyncio + AsyncAnthropic
  True async, efficient, complex to wire into existing sync code
  
Option B: concurrent.futures.ThreadPoolExecutor
  Run sync workers in parallel threads, simpler integration
  Works well for I/O-bound tasks (API calls are I/O-bound)
  Your existing sync APIClient works without changes

Use Option B — your existing infrastructure works, and for API calls (where you're waiting on network, not CPU) threading gives the same performance as async.

python
from concurrent.futures import ThreadPoolExecutor, as_completed

def run_workers_parallel(workers_and_tasks: list[tuple]) -> list[WorkerResult]:
    results = []
    with ThreadPoolExecutor(max_workers=len(workers_and_tasks)) as executor:
        futures = {
            executor.submit(worker.run, task): worker_name
            for worker_name, worker, task in workers_and_tasks
        }
        for future in as_completed(futures):
            worker_name = futures[future]
            result = future.result()
            results.append((worker_name, result))
    return results

as_completed() yields futures as they finish — you get results as soon as they're ready, not in submission order.

The orchestrator's parallel decision

The orchestrator needs to tell your code when to run workers in parallel vs sequentially. You implement this by giving the orchestrator a special tool:

python
# Sequential tool (existing):
{
    "name": "call_retrieval",
    "description": "Search documents for specific information."
}

# Parallel tool (new):
{
    "name": "call_workers_parallel",
    "description": "Run multiple independent tasks simultaneously. 
                    Use when tasks don't depend on each other's results.
                    Faster than calling workers sequentially.",
    "input_schema": {
        "type": "object",
        "properties": {
            "tasks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "worker": {"type": "string"},
                        "task": {"type": "string"}
                    }
                },
                "description": "List of {worker, task} pairs to run simultaneously"
            }
        }
    }
}

When the orchestrator calls call_workers_parallel, your code executes all listed workers simultaneously and returns all results.

Late Morning (11am–1pm) — Build: Parallel execution + two new workers

Step 1: Add parallel execution to the orchestrator

Read week8-multiagent/orchestrator.py.

Add parallel execution capability:

1. Add to OrchestratorAgent constructor:
   self._executor = ThreadPoolExecutor(max_workers=5)
   
   Add a cleanup method:
   def shutdown(self): self._executor.shutdown(wait=True)

2. Add method: run_parallel(
       tasks: list[dict]  # [{"worker": str, "task": str}, ...]
   ) -> dict[str, WorkerResult]:
   
   - Validates each worker name exists
   - Submits all tasks to self._executor simultaneously
   - Collects results as they complete
   - Returns dict mapping worker_name → WorkerResult
   - Prints progress: "[PARALLEL] Started N tasks"
     then "[PARALLEL] {worker} completed ({status})" as each finishes
   - Total wall time printed at end

3. Add "call_workers_parallel" to orchestrator's tool definitions.
   Implementation calls self.run_parallel().
   Returns a JSON string summarizing all worker results.

4. Update run() to handle the parallel tool:
   When action tag contains "call_workers_parallel":
     Parse the tasks JSON from the action argument
     Call run_parallel()
     Format all results as the observation

Show me the diff before writing.

Step 2: Build FactCheckWorker

Read week8-multiagent/base_worker.py and 
week7-rag/document_store.py.

Create week8-multiagent/fact_check_worker.py.

Function: create_fact_check_worker(
    document_store: RAGDocumentStore
) -> WorkerDefinition:

The FactCheckWorker:
  name: "fact_checker"
  description: "Verifies specific claims against source documents.
                Given a claim, searches for evidence that confirms 
                or contradicts it. Use after retrieval to validate 
                findings before including them in a report."
  
  system_prompt:
  "You are a fact-checking specialist. Your job is to verify 
   whether specific claims are supported by source documents.
   
   For each claim you receive:
   1. Search for evidence supporting or contradicting it
   2. Assess confidence: does the document explicitly state this?
   3. Return a clear verdict: VERIFIED, UNVERIFIED, or CONTRADICTED
   
   Be conservative — only mark VERIFIED if the document explicitly 
   states the fact, not if it merely implies it."
  
  Tools:
  - search_documents(query: str) → searches the RAGDocumentStore
    Same implementation as Day 1's retrieval worker
  
  model: "claude-haiku-4-5"  (fact-checking is simpler, Haiku is fine)
  max_steps: 4
  
  The worker's result format:
  {
    "claim": "the claim being checked",
    "verdict": "VERIFIED | UNVERIFIED | CONTRADICTED",
    "evidence": "the relevant passage from the document",
    "source": "document name",
    "confidence": "high | medium | low"
  }

Show me the complete file before writing.

Step 3: Build SynthesisWorker

Create week8-multiagent/synthesis_worker.py.

Function: create_synthesis_worker() -> WorkerDefinition:

The SynthesisWorker:
  name: "synthesizer"
  description: "Writes structured reports from research findings.
                Given retrieved facts and verified claims, produces 
                a well-organized, readable report. Use as the final 
                step after retrieval and fact-checking are complete."
  
  system_prompt:
  "You are a research synthesis specialist. You receive research 
   findings and produce clear, structured reports.
   
   Your output must be:
   - Factually grounded (only state what the research supports)
   - Well-organized (clear sections, logical flow)
   - Properly cited (note which document supports each claim)
   - Appropriately confident (hedge uncertain claims)
   
   Do NOT add information beyond what you receive.
   Do NOT use your general knowledge to fill gaps."
  
  Tools: NONE — the synthesizer has no tools.
         It only processes the information given to it in the task.
  
  model: "claude-sonnet-4-5"  (synthesis needs Sonnet's writing quality)
  max_steps: 1  (no tools, just one generation)
  
  The worker's task input format:
  "Synthesize a report from these findings:
   
   RESEARCH FINDINGS:
   {retrieved_content}
   
   VERIFIED FACTS:
   {fact_check_results}
   
   REPORT FORMAT:
   - Executive Summary (2-3 sentences)
   - Key Findings (bullet points)
   - Sources"
  
  The worker's result:
  {
    "report": "the complete formatted report",
    "section_count": int,
    "word_count": int
  }

Note: A worker with no tools runs its ReAct loop once —
the <result> tag appears in the first response since there's 
no action to take. Make sure BaseWorker handles this correctly
(it should — the loop checks for <result> before <action>).

Show me the complete file before writing.
Afternoon (2–4pm) — Build: Full three-worker research system
Create week8-multiagent/research_system.py — a complete 
multi-agent research system using all three workers.

Class: MultiAgentResearchSystem

Constructor:
  MultiAgentResearchSystem(
      document_store: RAGDocumentStore
  )
  
  Creates all three workers:
    retrieval_def = create_retrieval_worker(document_store)
    fact_check_def = create_fact_check_worker(document_store)
    synthesis_def = create_synthesis_worker()
  
  Creates orchestrator:
    self.orchestrator = OrchestratorAgent(
        workers=[retrieval_def, fact_check_def, synthesis_def],
        max_orchestration_steps=12
    )

method: research(goal: str, verbose: bool = True) -> dict:
  result = orchestrator.run(goal, verbose=verbose)
  return result

method: research_parallel(goals: list[str]) -> list[dict]:
  Run multiple independent research goals simultaneously
  using ThreadPoolExecutor at the system level.
  Returns list of results in the same order as goals.

if __name__ == "__main__":
  Set up RAGDocumentStore with test documents.
  
  system = MultiAgentResearchSystem(store)
  
  Test 1 — Single goal (shows sequential orchestration):
    result = system.research(
        "What embedding model does this project use, "
        "verify that it produces 384 dimensions, and "
        "write a brief technical summary."
    )
    Print the full report from result["answer"]
  
  Test 2 — Parallel goals (shows system-level parallelism):
    goals = [
        "What is retrieval augmented generation?",
        "What Python testing framework is recommended?",
        "What vector database does this project use?"
    ]
    results = system.research_parallel(goals)
    for goal, result in zip(goals, results):
        print(f"Q: {goal}")
        print(f"A: {result['answer'][:200]}\n")

Show me the complete file before writing.

Run it:

bash
python week8-multiagent/research_system.py

For Test 1, watch the orchestration trace:

The orchestrator should:

Call retrieval worker to find embedding model info
Call fact_checker worker to verify "384 dimensions" claim
Call synthesizer worker with both results to write the summary

Ideally steps 1 and 2 could be parallel (retrieval and fact-checking on the same topic). Watch whether the orchestrator reasons about this or calls them sequentially. Note the behavior — this is what Day 3's prompt engineering work will address.

For Test 2, watch wall time:

python
import time
start = time.time()
results = system.research_parallel(goals)
elapsed = time.time() - start
print(f"3 goals completed in {elapsed:.1f}s")

# Compare to sequential:
start = time.time()
for goal in goals:
    system.research(goal, verbose=False)
elapsed_seq = time.time() - start
print(f"Sequential would have taken: ~{elapsed_seq:.1f}s")

Parallel should be significantly faster (2-3x) for three independent goals.

Late Afternoon (4–5pm) — Tests + notes
Create tests/test_multi_agent.py.

Mock all API calls. Mock ThreadPoolExecutor where needed.

Must test:
- WorkerDefinition dataclass initializes correctly
- WorkerResult dataclass initializes correctly
- BaseWorker.run() parses <result> tag and returns WorkerResult
- BaseWorker.run() continues loop when <action> tag found
- BaseWorker.run() returns status="partial" at max_steps
- BaseWorker.run() returns status="failure" on exception
- BaseWorker._execute_tool() returns error string for unknown tool
- OrchestratorAgent builds correct tool list from worker definitions
- OrchestratorAgent.run() calls workers when <action> found
- OrchestratorAgent.run() returns result when <final> found
- OrchestratorAgent.run() returns partial when max_steps reached
- run_parallel() executes workers concurrently
- run_parallel() returns results from all workers
- SynthesisWorker (no tools) exits loop on first <result>

Show me the tests before writing.
bash
pytest tests/test_multi_agent.py -v
pytest tests/ -v --tb=short

month2/week8-notes.md:

markdown
## Week 8, Day 2 — Parallel Execution + Specialized Workers

### Parallel execution results
Test 2 (3 parallel goals):
  Wall time parallel:    ___s
  Wall time sequential:  ___s  
  Speedup:               ___x

### Test 1 orchestration trace
Did orchestrator run retrieval + fact-check in parallel? yes/no
If sequential: at what step could they have been parallel?
Total orchestration steps: ___
Workers called in order: ___

### SynthesisWorker — no tools
Did BaseWorker handle the "no tools, immediate result" case correctly?
Steps taken by synthesizer: ___ (should be 1)
Report quality: ___

### FactCheckWorker verdict accuracy
Claim checked: "all-MiniLM-L6-v2 produces 384 dimensions"
Verdict: VERIFIED / UNVERIFIED / CONTRADICTED
Evidence quoted: ___
Was it accurate? yes/no

### The orchestrator's reasoning quality
Did it correctly sequence: retrieval → fact-check → synthesize?
Did it use parallel where possible?
Did it correctly identify when it had enough to finish?

### Cost breakdown
Retrieval worker (Haiku): ___ tokens
Fact-check worker (Haiku): ___ tokens
Synthesis worker (Sonnet): ___ tokens
Orchestrator (Sonnet): ___ tokens
Total: ___ tokens

Vs. single AgenticRAG agent (Week 7): ___ tokens
Multi-agent overhead: ___x
bash
git add -A
git commit -m "feat(week8): parallel execution, FactCheckWorker, SynthesisWorker, MultiAgentResearchSystem"
End of Day Checkpoint
✅ ThreadPoolExecutor parallel execution in OrchestratorAgent
✅ call_workers_parallel tool available to orchestrator
✅ FactCheckWorker — VERIFIED/UNVERIFIED/CONTRADICTED verdicts
✅ SynthesisWorker — no tools, single generation step
✅ MultiAgentResearchSystem wiring all three workers
✅ Test 1: single goal with retrieval → fact-check → synthesis
✅ Test 2: three parallel goals, measured speedup
✅ tests/test_multi_agent.py — all passing
✅ Full test suite green
✅ Notes with actual wall times and token counts
The mental model for today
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

### Week 8, Day 3 — Orchestrator Prompt Engineering + Failure Handling + Multi-Agent Evals

Days 1-2 built the architecture. Today you make it reliable. Three threads: getting the orchestrator to reason correctly about parallelism, handling worker failures without crashing the whole system, and building evaluation metrics specific to multi-agent systems.

Morning (9–11am) — Theory: What makes orchestrator prompts different

The orchestrator's unique challenges

A chatbot system prompt shapes tone. An agent system prompt shapes a reasoning loop. An orchestrator system prompt must shape coordination decisions — when to parallelize, when to sequence, how to evaluate worker output quality, when to retry, when to synthesize.

Chatbot prompt:      "Be helpful and concise."
Agent prompt:        "Think step by step. Use tools when needed."
Orchestrator prompt: "Decompose the goal. Run independent subtasks 
                      in parallel. Evaluate worker results critically.
                      Synthesize only when you have sufficient coverage."

The orchestrator prompt is the hardest to write because it must communicate:

1. When to parallelize vs sequence
2. How to evaluate worker result quality
3. When enough information is "enough"
4. How to handle partial or failed results
5. How to structure the final synthesis task

The parallelism reasoning problem

From Day 2's observation: the orchestrator often called workers sequentially even when they could have been parallel. Why?

The orchestrator sees:
  "I need to find the embedding model AND verify its dimensions."

Sequential reasoning (common):
  "Step 1: find the model name.
   Step 2: now that I know the model, verify its dimensions."
   
Parallel reasoning (what you want):
  "Finding the model name and verifying dimensions are independent
   searches. I can run both simultaneously."

The problem: sequential reasoning is the natural default. The orchestrator needs explicit instruction to think about independence.

The fix: dependency analysis instruction

Add a mandatory planning step to the orchestrator's system prompt:

Before calling any workers, perform dependency analysis:
1. List all subtasks needed to achieve the goal
2. For each subtask, identify: does it depend on another subtask's output?
3. Group independent subtasks together → run these in parallel
4. Sequence dependent subtasks → run these after their dependencies

Always prefer parallel execution for independent subtasks.

This forces the orchestrator to think about dependencies explicitly before acting.

Failure handling — the four failure modes

Mode 1: Worker returns status="failure"
  The worker crashed or hit an unrecoverable error.
  Response: retry with a different task description, or
            skip and note the gap in final synthesis

Mode 2: Worker returns status="partial"  
  Max steps reached, result is incomplete.
  Response: accept partial result and note uncertainty, or
            retry with a more specific task description

Mode 3: Worker returns status="success" but low confidence
  The worker found something but isn't sure it's right.
  Response: call fact_checker to verify, or
            include in synthesis with appropriate hedging

Mode 4: Worker returns contradictory results
  Two workers found conflicting information.
  Response: call fact_checker to adjudicate, or
            include both with note that sources conflict

The orchestrator needs explicit instructions for each mode — otherwise it defaults to accepting any result and synthesizing confidently regardless of quality.

Multi-agent evaluation — what's different from single-agent evals

Week 5 Day 3 built agent evals that measured:

Did it call the right tool?
Did it answer the goal?

Multi-agent evals need additional dimensions:

1. COORDINATION QUALITY
   Did the orchestrator use parallel execution when it should?
   Did it correctly sequence dependent tasks?

2. WORKER UTILIZATION
   Were the right workers called for each subtask?
   Were any workers called unnecessarily?

3. RESULT INTEGRATION
   Did the synthesizer correctly combine all worker outputs?
   Were gaps from failed workers noted in the final answer?

4. EFFICIENCY
   How many total tokens did the system use?
   How many orchestration steps were needed?
   Could the same result be achieved with fewer calls?

5. GRACEFUL DEGRADATION
   When a worker failed, did the system recover?
   Was the failure communicated in the final output?
Late Morning (11am–1pm) — Build: Production orchestrator prompt
Read week8-multiagent/orchestrator.py's 
_build_orchestrator_system() method.

The current system prompt causes sequential execution 
even for independent subtasks.

Rewrite _build_orchestrator_system() with a production-grade 
prompt that enforces:

1. MANDATORY DEPENDENCY ANALYSIS (before any action):
   "Before calling any workers, output a dependency analysis:
   <analysis>
   Subtasks needed:
   1. [subtask]: depends on [none | subtask N]
   2. [subtask]: depends on [none | subtask N]
   
   Parallel group 1 (no dependencies): subtasks X, Y
   Sequential after group 1: subtask Z
   </analysis>
   
   Then execute according to your dependency analysis."

2. PARALLEL EXECUTION PREFERENCE:
   "Use call_workers_parallel whenever two or more subtasks 
    have no dependency on each other. Sequential calls are 
    only appropriate when subtask B genuinely requires 
    subtask A's output to proceed."

3. WORKER RESULT EVALUATION:
   "After each worker result, evaluate:
   - status: success/partial/failure?
   - confidence: high/medium/low?
   - If partial or low confidence: decide whether to retry
     or proceed with uncertainty noted
   - If failure: decide whether to retry or skip"

4. SUFFICIENCY CHECK:
   "Before synthesizing, verify:
   - Have I gathered information for ALL parts of the goal?
   - Are there any critical gaps or low-confidence findings?
   - If yes: call additional workers before synthesizing
   - Only call synthesizer when you have high confidence 
     coverage of the full goal"

5. FAILURE COMMUNICATION:
   "If any subtask failed or returned low confidence:
   - Note this explicitly in the synthesis task
   - The synthesizer must acknowledge gaps in the final report"

The system prompt must still be under 800 tokens.
Use XML tags throughout for structure.

Show me the complete rewritten method before applying.

Test the new prompt against yesterday's Test 1:

bash
python week8-multiagent/research_system.py

Watch the orchestration trace. Specifically look for:

Does a <analysis> block appear before the first action?
Does the orchestrator use call_workers_parallel for retrieval + fact-check?
How many fewer sequential steps does it take?
Afternoon (2–4pm) — Build: Failure handling + recovery

Step 1: Add retry logic to BaseWorker

Read week8-multiagent/base_worker.py.

Add retry capability:

Update BaseWorker constructor to accept:
  max_retries: int = 2

Add method: run_with_retry(task: str) -> WorkerResult:
  For attempt in range(max_retries + 1):
    result = run(task)
    
    if result.status == "success":
      return result
    
    if attempt < max_retries:
      # Build a correction task that explains what went wrong
      retry_task = (
        f"Previous attempt failed with status: {result.status}\n"
        f"Original task: {task}\n"
        f"Please try again with a more focused approach. "
        f"If the information is not available, explicitly "
        f"return status='failure' with a clear explanation."
      )
      print(f"  [RETRY] {definition.name} attempt {attempt+2}/{max_retries+1}")
      task = retry_task
  
  return result  # return last result after all retries exhausted

Show me the diff before writing.

Step 2: Add failure injection for testing

Create week8-multiagent/failure_test.py.

Build a deliberately flaky worker:

flaky_call_count = 0

def flaky_search(query: str) -> str:
    global flaky_call_count
    flaky_call_count += 1
    if flaky_call_count % 3 != 0:  # fails 2 out of 3 times
        raise RuntimeError(f"Simulated API failure (call {flaky_call_count})")
    return f"Search results for: {query} — found relevant information."

flaky_worker_def = WorkerDefinition(
    name="flaky_retrieval",
    description="A retrieval worker that sometimes fails (for testing)",
    system_prompt="You are a retrieval worker.",
    tools=[{"name": "search", "description": "Search docs",
            "input_schema": {"type": "object",
                             "properties": {"query": {"type": "string"}},
                             "required": ["query"]}}],
    tool_functions={"search": flaky_search},
    model="claude-haiku-4-5",
    max_steps=3
)

Test 1: run_with_retry on the flaky worker
  worker = BaseWorker(flaky_worker_def)
  result = worker.run_with_retry("Find information about RAG")
  Print: status, attempts needed, final result

Test 2: orchestrator with flaky worker in the mix
  Create orchestrator with [flaky_worker_def, synthesis_def]
  Run a research goal
  Confirm: orchestrator handles the failure gracefully
  Confirm: final answer acknowledges the partial information

Print: "Flaky worker succeeded after N attempts"
       OR "Flaky worker failed after N retries, orchestrator recovered"

Show me the complete file before writing.

Run it:

bash
python week8-multiagent/failure_test.py

This directly tests the failure recovery you care about for production use.

Step 3: Add orchestrator-level failure handling

Read week8-multiagent/orchestrator.py's run() method.

Add failure handling for worker results:

When a worker result has status != "success":
  1. Log the failure clearly:
     print(f"  [WARNING] {worker_name} returned status={result.status}")
  
  2. Add failure context to the observation:
     observation = json.dumps({
       "status": result.status,
       "result": result.result,
       "confidence": result.confidence,
       "failure_note": "This worker did not fully complete its task. 
                        Consider retrying or noting this gap."
     })
  
  3. Track failed workers:
     self._failed_workers.append(worker_name)

In the final result dict, add:
  "failed_workers": self._failed_workers,
  "degraded": len(self._failed_workers) > 0

Show me the diff before writing.
Late Afternoon (4–5pm) — Build: Multi-agent eval suite
Read week8-multiagent/orchestrator.py and 
week8-multiagent/research_system.py.

Create week8-multiagent/agent_eval.py — evaluation 
framework for multi-agent systems.

Dataclass: MultiAgentEvalCase
  goal: str
  expected_workers_called: list[str]    (subset — must be called)
  expected_parallel: bool               (should parallel be used?)
  expected_answer_contains: list[str]   (keywords in final answer)
  max_acceptable_steps: int = 10
  max_acceptable_tokens: int = 5000

Dataclass: MultiAgentEvalResult
  goal: str
  passed: bool
  workers_called: list[str]
  used_parallel: bool
  answer_quality: float      (0.0-1.0 based on keyword coverage)
  steps_taken: int
  total_tokens: int
  failed_workers: list[str]
  degraded: bool
  failure_reasons: list[str]

Class: MultiAgentEvaluator

Constructor:
  MultiAgentEvaluator(research_system: MultiAgentResearchSystem)

method: evaluate(
    eval_cases: list[MultiAgentEvalCase]
) -> dict:

  For each case:
    result = research_system.research(case.goal, verbose=False)
    
    Score:
    - workers_called_score: did all expected workers get called?
      (1.0 if all present, partial credit for subset)
    - parallel_score: if expected_parallel, did system use parallel?
      (1.0 or 0.0)
    - answer_quality: fraction of expected keywords in answer
      (case-insensitive substring match)
    - efficiency_score: 1.0 if under max_steps and max_tokens,
      scaled down proportionally if over
    
    overall_pass = (
      workers_called_score >= 0.8 AND
      answer_quality >= 0.7 AND
      not (case.expected_parallel and not result.get("used_parallel"))
    )
    
  Return:
  {
    "total": int,
    "passed": int,
    "pass_rate": float,
    "results": list[MultiAgentEvalResult],
    "avg_tokens": float,
    "avg_steps": float,
    "parallel_usage_rate": float,
    "degraded_rate": float
  }

Build 5 eval cases using your test documents:

Case 1 — requires retrieval + synthesis:
  goal: "What is RAG and what are its main components?"
  expected_workers: ["retrieval", "synthesizer"]
  expected_parallel: False  (synthesis depends on retrieval)
  expected_answer_contains: ["retrieval", "augmented", "generation", "chunks"]

Case 2 — requires retrieval + fact-check (parallel possible):
  goal: "Does this project use all-MiniLM-L6-v2 and does it produce 384 dimensions?"
  expected_workers: ["retrieval", "fact_checker"]
  expected_parallel: True  (both searches are independent)
  expected_answer_contains: ["all-MiniLM-L6-v2", "384"]

Case 3 — requires all three workers:
  goal: "What vector database does this project use, verify it's Chroma, and summarize its configuration."
  expected_workers: ["retrieval", "fact_checker", "synthesizer"]
  expected_parallel: True  (retrieval + fact-check can be parallel)
  expected_answer_contains: ["chroma", "vector"]

Case 4 — tests "not in documents" handling:
  goal: "What is the project's monthly revenue?"
  expected_workers: ["retrieval"]
  expected_parallel: False
  expected_answer_contains: ["not", "available"]  # some form of "not found"

Case 5 — efficiency test (simple question):
  goal: "What Python testing framework is used?"
  expected_workers: ["retrieval"]
  expected_parallel: False
  expected_answer_contains: ["pytest"]
  max_acceptable_steps: 4  # should be fast and simple

Run the evaluation and print results table.
Show me the complete file before writing.

Run it:

bash
python week8-multiagent/agent_eval.py

Target: 4/5 passing. Case 4 ("not in documents") is the hardest — the orchestrator may hallucinate an answer rather than report unavailability.

Notes and commit

month2/week8-notes.md:

markdown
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
End of Day Checkpoint
✅ New orchestrator system prompt with dependency analysis
✅ Orchestrator uses call_workers_parallel more consistently
✅ BaseWorker.run_with_retry() with correction task on retry
✅ failure_test.py — flaky worker handled gracefully
✅ Orchestrator tracks failed_workers in final result
✅ agent_eval.py — 5 cases, pass/fail metrics
✅ Parallel usage rate measured in eval output
✅ Full test suite green
✅ Notes with actual parallelism improvement data
The mental model for today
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

### Week 8, Day 4 — System Review + Week 8 Capstone Spec

Same discipline as every prior Day 4/5/6. Audit what you've built, fix what's inconsistent, write the capstone spec so Days 5-7 are fast execution.

Morning (9–11am) — Full test suite + cold audit

Step 1: Tests first

bash
pytest tests/ -v --tb=short 2>&1 | tail -30

All green before the audit starts.

Step 2: Cold audit

Fresh Claude Code session:

Read every file in week8-multiagent/ and relevant 
modules/, tests/ files.

Give me:

1. FILE INVENTORY — week8-multiagent/ only
   One line per file: what it does, which pattern it implements

2. DATA FLOW AUDIT
   Trace the exact execution path when OrchestratorAgent.run() 
   calls call_workers_parallel with two workers:
   - What happens in ThreadPoolExecutor?
   - What format do worker results come back in?
   - How does the orchestrator see the combined result?
   - Where could a worker exception kill the whole parallel call?

3. INCONSISTENCY AUDIT — check these specifically:
   a) Does BaseWorker handle the case where <result> tag 
      contains invalid JSON? (vs valid JSON with wrong schema)
   b) Does OrchestratorAgent handle the case where 
      call_workers_parallel is called with a worker name 
      that doesn't exist?
   c) Does run_with_retry() actually change the task 
      description on retry, or does it always send 
      the same original task?
   d) Does the dependency analysis <analysis> tag in the 
      orchestrator prompt get parsed/used by your code, 
      or is it just output Claude generates but you ignore?
   e) Does MultiAgentEvaluator correctly distinguish between 
      "parallel was used" and "parallel was available but 
      skipped"?

4. FAILURE MODE AUDIT
   a) If one worker in a parallel call raises an unhandled 
      exception, does the other worker's result still return?
   b) If the orchestrator generates a <final> tag with 
      invalid JSON, what happens?
   c) If max_orchestration_steps is reached mid-parallel-call 
      (parallel call is still running), what happens?
   d) What happens if SynthesisWorker receives an empty task 
      (no findings to synthesize)?

5. INTEGRATION GAPS
   a) MultiAgentResearchSystem doesn't use Week 6 memory at all.
      The Week 7 capstone integrated memory. Does the Week 8 
      capstone need this integration?
   b) DocumentResearchAssistant (Week 7) and 
      MultiAgentResearchSystem (Week 8) both wrap RAGDocumentStore.
      Can they share the same document index, or do they create 
      separate ones?
   c) What would it take to make the Week 8 system use Week 7's 
      HybridSearcher instead of basic document_store.search()?

Be specific. File names and line numbers for every finding.
Late Morning (11am–1pm) — Triage and fix

The four most likely critical findings:

Critical 1 — Worker exception in parallel call kills sibling

ThreadPoolExecutor captures exceptions in futures. If you do future.result() it re-raises. But if one future raises and you're iterating with as_completed(), an unhandled exception in one future might not stop others — but the code that calls future.result() needs explicit exception handling.

Read week8-multiagent/orchestrator.py's run_parallel() method.

The current implementation uses as_completed(futures) and 
calls future.result() for each. If a worker raises an 
unhandled exception, future.result() re-raises it.

Fix: wrap each future.result() call in try/except:
  try:
      result = future.result()
  except Exception as e:
      result = WorkerResult(
          status="failure",
          result=str(e),
          confidence="low",
          sources=[],
          steps_taken=0,
          tokens_used=0,
          worker_name=futures[future]
      )
  results.append((futures[future], result))

This ensures one worker's exception doesn't prevent 
other workers' results from being collected.

Show me the diff before writing.

Critical 2 — <final> tag with invalid JSON crashes run()

Read week8-multiagent/orchestrator.py's run() method.

When <final> tag is found:
  result = json.loads(final)
  
If Claude generates a <final> tag with invalid JSON 
(common when responses are cut off or malformed):
  json.loads() raises JSONDecodeError
  run() crashes with an unhandled exception

Fix: wrap in try/except JSONDecodeError:
  try:
      result = json.loads(final)
  except json.JSONDecodeError:
      result = {
          "answer": final,  # use raw text as answer
          "confidence": "medium",
          "sources": [],
          "workers_used": workers_called,
          "parse_error": True
      }

Show me the diff before writing.

Critical 3 — Parallel call with unknown worker name fails silently

Read week8-multiagent/orchestrator.py's run_parallel().

If the orchestrator generates a task with worker="unknown_worker",
what happens? Does it fail loudly or silently?

If it silently returns an empty result or skips the worker,
the orchestrator gets back incomplete data with no explanation.

Fix: validate worker names before submitting to executor:
  for task in tasks:
      worker_name = task.get("worker")
      if f"call_{worker_name}" not in TOOL_FUNCTIONS:
          results.append((worker_name, WorkerResult(
              status="failure",
              result=f"Unknown worker: {worker_name}",
              confidence="low", sources=[],
              steps_taken=0, tokens_used=0,
              worker_name=worker_name
          )))
          continue
      # submit valid workers to executor

Show me the diff before writing.

Critical 4 — <analysis> tag is ignored by your code

The dependency analysis you added to the orchestrator prompt produces output like:

xml
<analysis>
Subtasks: retrieval (no deps), fact-check (no deps), synthesis (depends on both)
Parallel group: retrieval + fact-check
Sequential: synthesis
</analysis>

But your run() method only looks for <thought>, <action>, and <final> tags. The <analysis> block is generated by Claude but never parsed — it's pure theater.

This is actually fine for now (the analysis improves Claude's subsequent reasoning even if you don't parse it) BUT you should document it clearly so future you doesn't think it's being used:

Read week8-multiagent/orchestrator.py.

Add a comment in run() near the tag extraction:
  # Note: <analysis> tag is intentionally not parsed.
  # Claude generates it to improve its own dependency reasoning
  # before deciding on actions. It's chain-of-thought output,
  # not structured data for our code to consume.

Also add to CLAUDE.md Known mistakes section.

Show me the diff.

Apply the three real fixes, document the fourth:

bash
pytest tests/ -v --tb=short  # after each fix
Afternoon (2–4pm) — Write the Week 8 Capstone Spec

Create week8-multiagent/capstone/SPEC.md:

markdown
# Week 8 Capstone — Parallel Research System

## What it does
A multi-agent research system that:
1. Takes a broad research topic
2. Decomposes it into multiple independent research angles
3. Investigates each angle simultaneously using parallel workers
4. Fact-checks key claims found during research
5. Synthesizes all findings into a comprehensive report
6. Integrates with Week 6 memory to learn across sessions

## The motivating example
Topic: "Retrieval Augmented Generation — how it works, 
        key components, and tradeoffs vs fine-tuning"

The system should:
  - Research "RAG overview and pipeline" simultaneously with
    "fine-tuning vs RAG comparison" and "vector databases for RAG"
  - Fact-check key claims: "chunk size 256-1024 tokens", 
    "reduces hallucination", "Chroma for local development"
  - Synthesize all findings into a structured report
  - Save key facts to Week 6 FactStore for future sessions

## Architecture

### New component: ParallelResearchOrchestrator
Extends OrchestratorAgent with explicit parallel decomposition:

Phase 1 — Decompose:
  Single API call to Sonnet
  Input: research topic
  Output: 3-5 independent research angles as a JSON list
  Each angle: {angle: str, query: str, priority: high|medium|low}

Phase 2 — Parallel Research:
  Run RetrievalWorker for ALL angles simultaneously
  ThreadPoolExecutor with one thread per angle
  Collect all results before proceeding

Phase 3 — Fact-Check:
  Extract key factual claims from Phase 2 results
  Run FactCheckWorker on top 3-5 claims (parallel)
  Collect verdicts

Phase 4 — Synthesis:
  Single SynthesisWorker call with ALL Phase 2+3 results
  Produces final structured report

Phase 5 — Memory Integration:
  Extract facts from the report via FactExtractor
  Save to FactStore + MemoryStore (Week 6)
  Save research episode to EpisodeStore

### New component: ResearchReport (dataclass)
  topic: str
  angles_investigated: list[str]
  key_findings: list[str]
  verified_claims: list[dict]    (claim + verdict)
  unverified_claims: list[str]
  report_text: str
  sources: list[str]
  total_tokens: int
  facts_saved: int
  research_time_seconds: float

## CLI Interface
Entry: week8-multiagent/capstone/parallel_researcher.py

Commands:
  /research <topic>  — run full parallel research pipeline
  /memory            — show what's been learned across sessions
  /sources           — show sources from last research
  /angles            — show angles investigated in last research
  quit               — exit

Regular input: treated as /research <input>

## Test scenario
Session 1:
  /research RAG and how it compares to fine-tuning
  /angles    ← shows 3-5 angles researched in parallel
  /memory    ← shows facts extracted from research
  
Session 2 (new process):
  /research vector databases for AI applications
  /memory    ← shows facts from session 1 + session 2
  (The assistant should know about Chroma from session 1
   without re-searching for it)

## Success criteria
- Phase 2 runs 3+ angles genuinely in parallel (wall time < sequential)
- Phase 3 correctly identifies and verifies factual claims
- Final report covers all researched angles
- Session 2 memory shows Session 1's findings
- Total research time for 3-angle topic: < 30 seconds
- report_text is coherent and well-organized

## What makes this different from Week 7 AgenticRAG
Week 7: one query, iterative refinement, single thread
Week 8: explicit decomposition, parallel threads, fact-checking layer
         memory integration, structured report format

The Week 8 system is broader (multiple angles) but each angle 
is shallower (one retrieval call per angle vs multiple refinements).
Complementary, not competing — different tasks benefit from each.

## Integration with previous weeks
- Week 6 memory: FactStore, MemoryStore, EpisodeStore
- Week 7 RAG: RAGDocumentStore, HybridSearcher (via existing workers)
- Week 5 agents: BaseWorker pattern, XML tag parsing from agent_utils
- Week 3 tools: TOOLS and TOOL_FUNCTIONS from tool_assistant.py 
                available to workers that need them
Late Afternoon (4–5pm) — CLAUDE.md update + commit
markdown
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

Update .gitignore for any new data directories:

bash
echo "data/research_assistant_parallel/" >> .gitignore
echo "data/parallel_researcher/" >> .gitignore
bash
pytest tests/ -v --tb=short  # must be green
git add -A
git commit -m "fix(week8): parallel exception isolation, JSON parse guard, unknown worker validation, capstone spec"
End of Day Checkpoint
✅ Full test suite green before audit
✅ Cold review identified 4 real issues
✅ Worker exception in parallel call isolated — siblings still return
✅ <final> JSON parse error caught — falls back to raw text
✅ Unknown worker names return failure WorkerResult immediately
✅ <analysis> tag documented as intentional chain-of-thought
✅ capstone/SPEC.md written — clear phases and success criteria
✅ CLAUDE.md updated with Week 8 known mistakes
✅ Clean commit
The state of Week 8 going into the capstone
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

### Week 8, Day 5

Week 8, Day 5 — Build the Week 8 Capstone: Parallel Research System
The spec is written, the bugs are fixed, the components work. Today is execution.

Morning (9–11am) — Pre-build check
bash
pytest tests/ -v --tb=short 2>&1 | tail -20
All green. Then verify your document store has content for testing:

bash
python -c "
import os, sys
os.environ['ANONYMIZED_TELEMETRY'] = 'False'
sys.path.insert(0, 'week7-rag')
sys.path.insert(0, 'week6-memory')
sys.path.insert(0, '.')
from document_store import RAGDocumentStore
store = RAGDocumentStore()
docs = store.list_documents()
print(f'Documents available: {len(docs)}')
for d in docs:
    print(f'  • {d[\"document_name\"]} ({d[\"chunk_count\"]} chunks)')
"
If no documents are ingested — re-ingest the test documents before building:

bash
python -c "
import os, sys
os.environ['ANONYMIZED_TELEMETRY'] = 'False'
sys.path.insert(0, 'week7-rag')
sys.path.insert(0, 'week6-memory')
sys.path.insert(0, '.')
from document_store import RAGDocumentStore
store = RAGDocumentStore()
for f in ['week7-rag/documents/ai_concepts.txt',
          'week7-rag/documents/python_notes.txt',
          'week7-rag/documents/project_tech_stack.txt']:
    store.ingest_file(f)
    print(f'Ingested: {f}')
"
Late Morning (11am–1pm) — Build Phase 1: ParallelResearchOrchestrator
Read CLAUDE.md, week8-multiagent/capstone/SPEC.md,
week8-multiagent/orchestrator.py,
week8-multiagent/base_worker.py,
week6-memory/fact_store.py,
week6-memory/memory_store.py,
week6-memory/episode_store.py,
week6-memory/fact_extractor.py.

Create week8-multiagent/capstone/parallel_orchestrator.py.

This implements the four-phase parallel research pipeline
from the spec.

Dataclass: ResearchAngle
  angle: str          (the research question/angle)
  query: str          (the search query to use)
  priority: str       ('high' | 'medium' | 'low')

Dataclass: ResearchReport
  topic: str
  angles_investigated: list[str]
  key_findings: list[str]
  verified_claims: list[dict]    ({"claim": str, "verdict": str})
  unverified_claims: list[str]
  report_text: str
  sources: list[str]
  total_tokens: int
  facts_saved: int
  research_time_seconds: float

Class: ParallelResearchOrchestrator

Constructor:
  ParallelResearchOrchestrator(
      document_store: RAGDocumentStore,
      memory_store: MemoryStore | None = None,
      fact_store: FactStore | None = None,
      episode_store: EpisodeStore | None = None,
      model: str = "claude-sonnet-4-5"
  )
  - Creates HybridSearcher from document_store
  - Creates workers via factory functions
  - Creates FactExtractor if fact_store provided
  - Stores all memory components (optional)
  - self._last_report: ResearchReport | None = None

method: _phase1_decompose(topic: str) -> list[ResearchAngle]:
  Single Sonnet API call.
  
  Prompt:
  "Decompose this research topic into 3-5 independent 
   research angles. Each angle should be a distinct 
   aspect of the topic that can be researched independently.
   
   Topic: {topic}
   
   Return ONLY raw JSON array. No code fences. Start with [.
   [
     {{
       \"angle\": \"Overview and core concepts\",
       \"query\": \"what is X and how does it work\",
       \"priority\": \"high\"
     }},
     ...
   ]
   
   Rules:
   - 3-5 angles maximum
   - Each angle must be researchable independently
   - Queries should be specific enough to retrieve good chunks
   - Cover different aspects: overview, components, tradeoffs, 
     use cases, limitations"
  
  Parse JSON → list[ResearchAngle].
  On parse failure: return [ResearchAngle(angle=topic, query=topic, priority="high")]
  
  Print: [PHASE 1] Decomposed into {N} research angles:
         for each angle: "  • {angle}"

method: _phase2_parallel_research(
    angles: list[ResearchAngle]
) -> dict[str, WorkerResult]:
  
  Runs RetrievalWorker for ALL angles simultaneously.
  Uses ThreadPoolExecutor(max_workers=len(angles)).
  
  Task for each worker:
  "Research this specific angle. Find the most relevant 
   information from the available documents.
   
   Angle: {angle.angle}
   Search query: {angle.query}
   Priority: {angle.priority}
   
   Return everything relevant you find, including specific 
   facts, numbers, and direct quotes from sources."
  
  Print: [PHASE 2] Researching {N} angles in parallel...
  
  Submit all to executor.
  As results arrive: print "[PHASE 2] ✓ '{angle}' complete 
                            (status={status})"
  
  Return dict mapping angle.angle → WorkerResult.
  
  Measure and print total wall time:
  "[PHASE 2] All angles complete in {elapsed:.1f}s 
   (sequential would take ~{sequential_estimate:.1f}s)"

method: _phase3_fact_check(
    research_results: dict[str, WorkerResult]
) -> list[dict]:
  
  Extract top factual claims from all research results.
  
  Use Haiku to identify claims worth checking:
  "From these research findings, extract 3-5 specific 
   factual claims that should be verified.
   
   Findings: {combined_findings[:2000]}
   
   Return ONLY raw JSON array. No code fences. Start with [.
   [\"specific claim 1\", \"specific claim 2\", ...]
   
   Only include specific, verifiable facts (numbers, names, 
   technical specifications). Not general statements."
  
  Run FactCheckWorker on each claim in parallel.
  Return list of {"claim": str, "verdict": str, "evidence": str}

method: _phase4_synthesize(
    topic: str,
    research_results: dict[str, WorkerResult],
    fact_check_results: list[dict]
) -> str:
  
  Build synthesis task:
  f"Synthesize a comprehensive research report on: {topic}
   
   RESEARCH FINDINGS BY ANGLE:
   {for each angle: angle_name + findings[:500]}
   
   VERIFIED FACTS:
   {verified claims with evidence}
   
   UNVERIFIED/CONTRADICTED:
   {unverified claims}
   
   REPORT FORMAT:
   # {topic}
   
   ## Executive Summary
   (2-3 sentences)
   
   ## Key Findings
   (one bullet per research angle)
   
   ## Verified Facts
   (facts with VERIFIED verdict)
   
   ## Limitations and Gaps
   (what couldn't be found or was unverified)
   
   ## Sources
   (list all document sources used)"
  
  Run SynthesisWorker with this task.
  Return the report text.

method: _phase5_save_to_memory(
    topic: str,
    report: ResearchReport
) -> int:
  If memory components are None: return 0
  
  facts_saved = 0
  
  Save report summary to MemoryStore:
    memory_store.save(
      f"Research on '{topic}': {report.report_text[:500]}",
      metadata={"type": "research_report", "topic": topic}
    )
  
  Extract and save facts from report:
    facts = fact_extractor.extract_and_save(
      report.report_text,
      fact_store,
      source=f"research_{topic[:30]}"
    )
    facts_saved = len(facts)
  
  Save episode to EpisodeStore if available.
  
  Print: [MEMORY] Saved {facts_saved} facts from research
  Return facts_saved

method: research(topic: str, verbose: bool = True) -> ResearchReport:
  start = time.time()
  total_tokens = 0
  
  Phase 1: angles = _phase1_decompose(topic)
  Phase 2: research_results = _phase2_parallel_research(angles)
  Phase 3: fact_results = _phase3_fact_check(research_results)
  Phase 4: report_text = _phase4_synthesize(topic, research_results, fact_results)
  
  verified = [f for f in fact_results if f["verdict"] == "VERIFIED"]
  unverified = [f["claim"] for f in fact_results 
                if f["verdict"] != "VERIFIED"]
  
  sources = list(set(
    s for r in research_results.values()
    for s in (r.sources or [])
  ))
  
  report = ResearchReport(
    topic=topic,
    angles_investigated=[a.angle for a in angles],
    key_findings=[r.result.get("result", "") 
                  for r in research_results.values() 
                  if r.status == "success"],
    verified_claims=verified,
    unverified_claims=unverified,
    report_text=report_text,
    sources=sources,
    total_tokens=total_tokens,
    facts_saved=0,
    research_time_seconds=time.time() - start
  )
  
  Phase 5: report.facts_saved = _phase5_save_to_memory(topic, report)
  
  self._last_report = report
  
  if verbose:
    print(f"\n[COMPLETE] Research finished in "
          f"{report.research_time_seconds:.1f}s")
    print(f"  Angles:  {len(angles)}")
    print(f"  Sources: {len(sources)}")
    print(f"  Facts:   {report.facts_saved} saved to memory")
  
  return report

Show me the complete file before writing.
Afternoon (2–4pm) — Build Phase 2: CLI entry point
Create week8-multiagent/capstone/parallel_researcher.py.

Class: ParallelResearcher

Constructor:
  ParallelResearcher(data_dir: str = "data/parallel_researcher")
  
  Creates all data subdirectories.
  Initializes:
    doc_store = RAGDocumentStore(f"{data_dir}/rag")
    searcher = HybridSearcher(doc_store)
    memory = MemoryStore(f"{data_dir}/memory")
    fact_store = FactStore(f"{data_dir}/facts")
    episode_store = EpisodeStore(f"{data_dir}/episodes")
    
    orchestrator = ParallelResearchOrchestrator(
        document_store=doc_store,
        memory_store=memory,
        fact_store=fact_store,
        episode_store=episode_store
    )
    
    self._last_report: ResearchReport | None = None

method: _handle_command(cmd: str) -> bool:
  Returns True if handled.
  
  /research <topic>:
    topic = cmd[9:].strip()
    if not topic: print("Usage: /research <topic>"); return True
    report = orchestrator.research(topic)
    _print_report(report)
    return True
  
  /ingest <filepath>:
    filepath = cmd[8:].strip()
    try:
      doc_id = searcher.add_document_file(filepath)
      print(f"✓ Ingested: {os.path.basename(filepath)}")
    except (FileNotFoundError, ValueError) as e:
      print(f"✗ {e}")
    return True
  
  /memory:
    facts = fact_store.get_all_facts()
    mem_count = memory.count()
    eps = episode_store.get_recent(5)
    print(f"\n{'='*50}")
    print(f"  RESEARCH KNOWLEDGE BASE")
    print(f"{'='*50}")
    print(f"Facts: {len(facts)}")
    if facts:
      print(fact_store.format_facts_for_prompt(facts, group_by_entity=True))
    print(f"\nMemories: {mem_count} chunks")
    print(f"Sessions: {len(eps)} research runs")
    if eps:
      print("\nRecent research topics:")
      for ep in eps[:3]:
        print(f"  • {ep.goal[:60]}")
    return True
  
  /sources:
    if not self._last_report:
      print("No research completed yet.")
    else:
      print(f"\nSources from last research on '{self._last_report.topic}':")
      for s in self._last_report.sources:
        print(f"  • {s}")
    return True
  
  /angles:
    if not self._last_report:
      print("No research completed yet.")
    else:
      print(f"\nAngles investigated for '{self._last_report.topic}':")
      for a in self._last_report.angles_investigated:
        print(f"  • {a}")
    return True
  
  /documents:
    docs = doc_store.list_documents()
    if not docs:
      print("No documents ingested.")
    else:
      print(f"Documents ({len(docs)}):")
      for d in docs:
        print(f"  • {d['document_name']} ({d['chunk_count']} chunks)")
    return True
  
  /help:
    print("""
Commands:
  /research <topic>  — run parallel research on a topic
  /ingest <filepath> — add a document to the knowledge base
  /documents         — list ingested documents
  /memory            — show accumulated knowledge
  /sources           — show sources from last research
  /angles            — show angles investigated last research
  /help              — show this message
  quit / exit        — end session
    """)
    return True
  
  return False

method: _print_report(report: ResearchReport) -> None:
  print(f"\n{'='*60}")
  print(f"  RESEARCH REPORT: {report.topic}")
  print(f"{'='*60}")
  print(report.report_text)
  print(f"\n{'─'*60}")
  print(f"⏱  {report.research_time_seconds:.1f}s | "
        f"📄 {len(report.angles_investigated)} angles | "
        f"✓ {len(report.verified_claims)} verified | "
        f"💾 {report.facts_saved} facts saved")

method: run() -> None:
  Print startup:
    facts = fact_store.get_all_facts()
    docs = doc_store.list_documents()
    eps = episode_store.get_recent(1000)
    print(f"\n{'='*60}")
    print(f"  Parallel Research Assistant")
    print(f"{'='*60}")
    print(f"  Documents: {len(docs)}")
    print(f"  Knowledge: {len(facts)} facts, "
          f"{len(eps)} prior research sessions")
    print(f"  Type /help for commands\n")
  
  Main loop:
    while True:
      try:
        user_input = input("Research> ").strip()
      except (EOFError, KeyboardInterrupt):
        print("\nGoodbye.")
        break
      
      if not user_input:
        continue
      
      if user_input.lower() in ('quit', 'exit'):
        print("Goodbye.")
        break
      
      if _handle_command(user_input):
        continue
      
      # Treat plain input as research topic
      report = orchestrator.research(user_input)
      _print_report(report)

if __name__ == "__main__":
  import os
  os.environ["ANONYMIZED_TELEMETRY"] = "False"
  os.environ["CHROMA_TELEMETRY"] = "False"
  
  # Auto-ingest test documents if store is empty
  researcher = ParallelResearcher()
  if not researcher.doc_store.list_documents():
    print("No documents found. Ingesting test documents...")
    for f in ["week7-rag/documents/ai_concepts.txt",
              "week7-rag/documents/project_tech_stack.txt",
              "week7-rag/documents/python_notes.txt"]:
      if os.path.exists(f):
        researcher.searcher.add_document_file(f)
    print("Documents ingested. Ready.\n")
  
  researcher.run()

Show me the complete file before writing.
Run the demonstration sequence
Session 1:

bash
python week8-multiagent/capstone/parallel_researcher.py
Research> /research retrieval augmented generation and how it compares to fine-tuning
Watch the four-phase output:

[PHASE 1] Decomposed into 4 research angles:
  • Overview and core concepts of RAG
  • RAG pipeline components and implementation
  • Fine-tuning vs RAG: key differences
  • Use cases and limitations

[PHASE 2] Researching 4 angles in parallel...
[PHASE 2] ✓ 'Overview and core concepts of RAG' complete (status=success)
[PHASE 2] ✓ 'Fine-tuning vs RAG: key differences' complete (status=success)
[PHASE 2] ✓ 'RAG pipeline components' complete (status=success)
[PHASE 2] ✓ 'Use cases and limitations' complete (status=success)
[PHASE 2] All angles complete in 8.3s (sequential would take ~32s)

[PHASE 3] Fact-checking 4 claims in parallel...
[PHASE 4] Synthesizing final report...
[MEMORY] Saved 6 facts from research

[COMPLETE] Research finished in 24.1s
Then:

Research> /angles
Research> /memory
Research> /sources
Research> quit
Record for your notes:

Phase 2 parallel time: ___s
Phase 2 estimated sequential: ___s
Speedup factor: ___x
Facts saved to memory: ___
Verified claims: ___
Session 2 (new terminal):

bash
python week8-multiagent/capstone/parallel_researcher.py
Research> /memory
Should show facts from Session 1 immediately — before any new research.

Research> /research vector databases for AI
The Phase 1 decomposition should happen quickly. Watch whether any Phase 2 angles benefit from Session 1's prior knowledge being injected.

Research> /memory
Research> quit
Late Afternoon (4–5pm) — Tests + Week 8 notes
Create tests/test_parallel_orchestrator.py.

Mock all API calls, all workers, all memory stores.

Must test:
- _phase1_decompose() returns list[ResearchAngle]
- _phase1_decompose() falls back to single angle on JSON failure
- _phase2_parallel_research() submits all angles to executor
- _phase2_parallel_research() returns results for all angles
- _phase2_parallel_research() handles worker exception per-angle
- _phase3_fact_check() calls FactCheckWorker for each claim
- _phase4_synthesize() calls SynthesisWorker with combined context
- _phase5_save_to_memory() skips when memory_store is None
- _phase5_save_to_memory() saves to both memory and fact stores
- research() returns ResearchReport with all fields populated
- research() measures research_time_seconds correctly
- research() sets facts_saved from _phase5 return value

Show me the tests before writing.
bash
pytest tests/test_parallel_orchestrator.py -v
pytest tests/ -v --tb=short
month2/week8-notes.md:

markdown
## Week 8, Day 5 — Capstone Build

### Phase 2 parallelism results
Topic: "retrieval augmented generation vs fine-tuning"
Angles decomposed: ___
Parallel time: ___s
Estimated sequential: ___s
Speedup: ___x

Was the speedup worth the complexity? yes/no

### Phase 3 fact-checking
Claims identified: ___
VERIFIED: ___
UNVERIFIED: ___
Most interesting verified fact: ___

### Report quality
Was the synthesized report coherent? yes/no
Did it cover all angles? yes/no
Were sources cited? yes/no

### Memory integration (Session 2)
Facts from Session 1 appeared in /memory: yes/no
Did Session 2 research benefit from Session 1 knowledge? yes/no
How? ___

### Comparison: Week 7 vs Week 8 for same topic
Week 7 AgenticRAG:
  Time: ___s
  Depth: single thread, iterative refinement
  Good for: ___

Week 8 ParallelResearch:
  Time: ___s
  Breadth: multiple angles, parallel
  Good for: ___

### The unexpected behavior
[something the system did that you didn't anticipate]

### What would make this genuinely useful
[one specific improvement that would make a real person pay for this]
Final commit:

bash
pytest tests/ -v
git add -A
git commit -m "feat(week8): ParallelResearchOrchestrator capstone — 4-phase pipeline, parallel research, memory integration"
git tag -a week8-capstone -m "Week 8 capstone: parallel research system with multi-agent orchestration"
git push origin main --tags
End of Day Checkpoint
✅ parallel_orchestrator.py — 4-phase pipeline built
✅ Phase 2 genuinely parallel — wall time < sequential
✅ Phase 3 fact-checking runs in parallel
✅ Phase 4 synthesis produces coherent structured report
✅ Phase 5 memory integration saves to Week 6 stores
✅ parallel_researcher.py CLI — all commands working
✅ Session 1 built knowledge base
✅ Session 2 showed Session 1's facts in /memory
✅ tests/test_parallel_orchestrator.py — all passing
✅ Full test suite green
✅ week8-capstone tag pushed
What Week 8 built
Started: single-threaded AgenticRAG (Week 7)
  One query → iterate → answer

Ended: ParallelResearchOrchestrator
  Phase 1: Sonnet decomposes topic into 3-5 angles
  Phase 2: ThreadPoolExecutor researches all angles simultaneously
           4 angles × 8s each = 32s sequential → 8s parallel
  Phase 3: Parallel fact-checking of key claims
  Phase 4: SynthesisWorker produces structured report
  Phase 5: Week 6 FactStore + MemoryStore save findings

The product:
  A system that researches a topic more thoroughly than a 
  single agent by investigating multiple angles simultaneously,
  verifying key facts, and remembering what it learned for 
  future sessions.

What's still missing (Month 3 AWS deployment):
  A web interface so others can use it
  Persistent document storage (S3)
  Authentication (who can research what)
  Usage tracking and cost management per user
Days 6-7 of Week 8 are two-Claude review, real-user test, and the full Month 2 retrospective — the bridge into Month 3 (AWS deployment). Say "Week 8, Day 6" when you're ready.

### Week 8, Day 6 — Two-Claude Review + Real User Test

Same pattern as every prior capstone Day 6. Fresh session cold review, fix what it finds, real person uses the product, fix the top issues they find.

Morning (9–11am) — Pre-review checkpoint

Step 1: Full test suite

bash
pytest tests/ -v --tb=short 2>&1 | tail -30

All green before the review starts.

Step 2: Commit a clean checkpoint

bash
git add -A && git commit -m "checkpoint: before Week 8 Day 6 review"

Step 3: Open a fresh Claude Code session

You are a staff engineer doing a cold code review of the 
Week 8 multi-agent research system. You have no context 
about how or when it was built. Read everything yourself.

Read:
- week8-multiagent/capstone/parallel_orchestrator.py
- week8-multiagent/capstone/parallel_researcher.py
- week8-multiagent/base_worker.py
- week8-multiagent/orchestrator.py
- week8-multiagent/fact_check_worker.py
- week8-multiagent/synthesis_worker.py
- week8-multiagent/research_system.py

Review for ALL of these categories:

1. PARALLEL EXECUTION SAFETY
   - Can a ThreadPoolExecutor thread exception propagate 
     to the main thread in a way that terminates the program?
   - Is there a race condition in how results are collected 
     from parallel workers?
   - Is the ThreadPoolExecutor properly shut down in all 
     exit paths (normal exit, exception, KeyboardInterrupt)?

2. STATE MANAGEMENT
   - Can self._last_report in ParallelResearcher get into 
     an inconsistent state if research() raises mid-execution?
   - Is there any shared mutable state between workers that 
     could cause issues in parallel execution?
   - Does _phase2_parallel_research accumulate results 
     correctly when some workers fail?

3. PROMPT ENGINEERING QUALITY
   - Does _phase1_decompose() handle the case where Claude 
     returns overlapping or redundant angles?
   - Does _phase4_synthesize() handle the case where all 
     workers returned partial or failure results?
   - Is the fact-checking prompt in _phase3_fact_check() 
     specific enough to extract verifiable claims vs opinions?

4. MEMORY INTEGRATION
   - Does _phase5_save_to_memory() handle FactExtractor 
     returning an empty list gracefully?
   - Does memory injection from Week 6 actually happen 
     before Phase 2 retrieval, or is memory only saved 
     after research completes?
   - If FactStore is None (memory disabled), does the full 
     pipeline still work correctly?

5. ERROR HANDLING + USER EXPERIENCE
   - If Phase 1 (decompose) fails, does the system recover 
     gracefully with a fallback?
   - If Phase 4 (synthesis) fails, does the user get 
     something useful or just an error?
   - Are user-facing error messages clear and actionable?
   - What happens if /research is called with an empty topic?

6. PERFORMANCE
   - Is the "estimated sequential time" calculation in 
     Phase 2 accurate? (it influences user perception)
   - Are there any blocking operations inside the parallel 
     worker execution that would serialize what should be parallel?
   - Is there unnecessary re-embedding happening across phases?

Be specific. File name and line number for every finding.
Severity: critical / high / medium / low / cosmetic.
Late Morning (11am–1pm) — Triage and fix

Apply the same filter:

Fix before Day 7 (blocks clean ship):
  Critical: crashes, data corruption, security issues
  High: broken user experience with no recovery path

Fix if time allows:
  Medium: degraded behavior, user confusion

Document and skip:
  Low: edge cases, minor inconsistencies
  Cosmetic: visual-only issues

The three issues most likely to surface:

Likely High 1 — ThreadPoolExecutor not shut down on KeyboardInterrupt

Read week8-multiagent/capstone/parallel_orchestrator.py's 
_phase2_parallel_research() method.

If the user presses Ctrl+C during Phase 2 while workers 
are running, the ThreadPoolExecutor may not shut down 
cleanly — worker threads continue running in background 
after the main program appears to exit.

Fix: use the executor as a context manager:
  with ThreadPoolExecutor(max_workers=len(angles)) as executor:
      futures = {executor.submit(...): angle for ...}
      for future in as_completed(futures):
          ...
  # executor.shutdown(wait=True) called automatically on exit

Also fix in orchestrator.py's run_parallel() method 
for the same reason.

Show me both diffs before writing.

Likely High 2 — Memory not injected before Phase 2 retrieval

Per the spec: "At start of each question: search FactStore for relevant existing knowledge." But the current implementation saves to memory in Phase 5 (after everything) and never searches memory before Phase 2. This means Session 2 never benefits from Session 1's knowledge during retrieval.

Read week8-multiagent/capstone/parallel_orchestrator.py's 
research() method.

Memory is saved in Phase 5 but never searched before Phase 2.
This means workers never benefit from prior knowledge.

Fix: add Phase 0 — memory context injection:

method: _phase0_get_memory_context(topic: str) -> str:
  If memory_store is None and fact_store is None:
    return ""
  
  context_parts = []
  
  if fact_store:
    facts = fact_store.search_facts(topic, k=5)
    if facts:
      context_parts.append(
        "Known facts from previous research:\n" +
        fact_store.format_facts_for_prompt(facts)
      )
  
  if memory_store:
    memories = memory_store.search(topic, k=3)
    if memories:
      context_parts.append(
        "Prior research findings:\n" +
        memory_store.format_for_prompt(memories)
      )
  
  return "\n\n".join(context_parts) if context_parts else ""

In research():
  Phase 0: memory_context = _phase0_get_memory_context(topic)
  
In _phase2_parallel_research():
  Add memory_context parameter.
  If memory_context is non-empty: prepend to each worker's task:
  f"Prior knowledge (use if relevant):\n{memory_context}\n\n{task}"

Show me the diff before writing.

Likely Medium 1 — /research with empty topic

Read week8-multiagent/capstone/parallel_researcher.py's 
_handle_command() method.

The /research command handler:
  topic = cmd[9:].strip()
  
If user types just "/research" with nothing after it:
  topic = ""
  orchestrator.research("") is called
  _phase1_decompose("") asks Claude to decompose an empty topic
  Claude generates random or nonsensical angles
  System wastes tokens researching nothing

Fix: add guard before calling orchestrator:
  if not topic:
    print("Usage: /research <topic>")
    print("Example: /research retrieval augmented generation")
    return True

Also: regular input (no / prefix) routes to research().
Add the same guard there:
  if not user_input or len(user_input) < 3:
    print("Please enter a research topic.")
    continue

Show me the diff before writing.

Fix all critical and high issues, run tests:

bash
pytest tests/ -v --tb=short
Afternoon (2–4pm) — Real user test

Find someone. Same setup as every prior capstone — hand them the laptop, say as little as possible, watch.

Setup:

bash
python week8-multiagent/capstone/parallel_researcher.py

Tell them: "This is an AI research assistant I built. Give it a topic to research."

Then stop talking.

What to watch for specifically (multi-agent specific):

- Do they notice the parallel execution happening 
  (multiple angles completing in rapid succession)?
- Do they understand what "angles" means without explanation?
- Do they use /memory to check what was learned?
- Do they try to research a topic with no relevant documents?
  → What happens? Is the error message helpful?
- Do they ask a follow-up on the same topic?
  → Does the second research benefit from the first?
- What topics do they naturally try?
  → Are these in your document set?

After 10-15 minutes, ask:

1. "What felt fast or slow?"
2. "What would make you actually use this?"
3. "What confused you?"
4. "Did the research reports feel useful or just impressive?"

That last question is the honest one. Impressive demos and useful products are different things. The answer tells you what Month 3 needs to prioritize.

Fix the top 2-3 user-found issues:

Apply the same discipline: fix what broke the experience, defer the feature requests.

bash
pytest tests/ -v --tb=short
git add -A
git commit -m "fix(week8): Day 6 review findings + real user feedback fixes"
Late Afternoon (4–5pm) — Month 2 retrospective setup

This is preparation work for Day 7's full retrospective. Write the skeleton now while the week is fresh:

month2/month2-retrospective.md:

markdown
# Month 2 Complete — Full Retrospective
July 2026

---

## What I built (5 weeks)

### Week 5 — Agent Foundations
- react_agent.py: explicit ReAct loop, XML parsing, stuck detection
- plan_execute_agent.py: two-phase planning
- self_consistency.py: majority voting
- tree_of_thoughts.py: explore before commit
- pipeline.py: sequential stages with validation
- agent_pipeline_hybrid.py: agents orchestrate pipelines
- Week 5 capstone: layered ResearchAssistant (planner+executor+pipeline)
- modules/agent_utils.py: consolidated shared utilities

### Week 6 — Memory Systems
- MemoryStore: Chroma + sentence-transformers, semantic search
- EpisodeStore: run history with episode summaries
- FactStore: typed facts with superseding
- FactExtractor + EpisodeExtractor: Haiku-powered extraction
- MemoryAgent: remember/recall/lookup_fact tools
- Week 6 capstone: PersonalAssistant with cross-session memory

### Week 7 — RAG
- RAGDocumentStore: chunking, embedding, Chroma
- 5 chunking strategies + ChunkingEvaluator
- BM25Index + HybridSearcher + RRF fusion
- Reranker: Haiku re-ranking
- AgenticRAG: iterative retrieval with sufficiency evaluation
- Week 7 capstone: DocumentResearchAssistant

### Week 8 — Multi-Agent
- BaseWorker + WorkerDefinition + WorkerResult
- OrchestratorAgent: workers as tools, parallel execution
- RetrievalWorker, FactCheckWorker, SynthesisWorker
- ParallelResearchOrchestrator: 4-phase pipeline
- Week 8 capstone: ParallelResearcher with memory integration

---

## How Month 2 connected to Month 1

Month 1 built:       API client, streaming, tools, document Q&A
Month 2 used these:  every week built on Month 1's infrastructure

Specific connections:
- Week 5 agents reused tool_assistant.py (Week 3)
- Week 6 memory used the same Chroma pattern as Week 7 RAG
- Week 7 RAG extended Week 4's document Q&A from one PDF to many
- Week 8 orchestrator called Week 7's RAG as a worker

---

## The concepts I now understand from direct experience

### Agent patterns
[fill in — at least 5 specific things you understand now 
 that you didn't at the start of Month 2]

### Memory systems
[at least 3 specific insights from building all three layers]

### RAG
[at least 3 specific insights from chunking evaluation, 
 hybrid search, agentic retrieval]

### Multi-agent
[at least 3 specific insights from orchestration, 
 parallelism, and failure handling]

---

## What surprised me most

### Week 5
[one genuine surprise]

### Week 6
[one genuine surprise]

### Week 7
[one genuine surprise]

### Week 8
[one genuine surprise]

---

## The bugs that taught me the most

1. [most instructive bug] — what it revealed: ___
2. [second most instructive] — what it revealed: ___
3. [third] — what it revealed: ___

---

## Real user feedback (consolidated)

Week 5 capstone:  [what they said]
Week 6 capstone:  [what they said]
Week 7 capstone:  [what they said]
Week 8 capstone:  [what they said today]

Pattern across all four:
[what every person got confused by]
[what no one used]
[what genuinely impressed them]

---

## What I'd do differently in Month 2

[3 honest things — not "I'd be more careful" but specific 
 architectural or process decisions you'd change]

---

## The bridge into Month 3 (AWS + deployment)

Month 2 built:    powerful local AI systems
Month 3 adds:     deployment so others can use them

Specific things Month 3 needs to solve:
1. The parallel_researcher.py runs on localhost with 3 test documents.
   To be real: S3 for document storage, deployed FastAPI, auth.

2. The memory stores persist to data/ on your machine.
   To be real: persistent cloud storage, per-user namespacing.

3. Token costs currently go to your personal Anthropic account.
   To be real: usage tracking, cost attribution, rate limiting.

4. The system has no auth — anyone who runs it is "you".
   To be real: user accounts, API keys, access control.

Month 3 isn't teaching new AI concepts — it's making 
Month 2's AI concepts accessible to real users.

---

## One sentence

[The most important thing Month 2 taught you. 
 Not "I learned that agents are complex."
 The specific insight that changed how you think.]

_______________________________________________________________
End of Day Checkpoint
✅ Cold review completed — all critical/high findings fixed
✅ ThreadPoolExecutor properly shut down in all exit paths
✅ Memory injection happens BEFORE Phase 2 (Phase 0 added)
✅ Empty topic guard added to /research command
✅ Real user test completed — feedback documented
✅ Top 2-3 user issues fixed
✅ Full test suite green
✅ month2-retrospective.md skeleton written
✅ Clean commit

Tomorrow (Day 7) is the final day of Month 2 — complete the retrospective, final commits, Month 2 tag, and the bridge document into Month 3 (AWS). You'll also do the one thing that makes everything from Month 2 real: deploy the simplest possible version of something to a URL someone else can actually hit. Say "Week 8, Day 7" when you're ready.

### Week 8, Day 7

Week 8, Day 7 — Month 2 Complete: Retrospective + First Deployment

No new concepts. Today you close Month 2 properly and do the one thing that makes everything you built real: deploy something to a URL another person can access. Not a full production deployment — that's Month 3. A first deployment that proves the infrastructure works end-to-end outside localhost.

Morning (9–11am) — Complete the Month 2 retrospective

Open month2/month2-retrospective.md and fill in every section honestly. This isn't documentation — it's the artifact that makes learning stick and that Month 3 will build from.

The sections that matter most:

"What surprised me most" — write the real answer. Not "agents are complex" but the specific thing that happened in code that changed how you think. Examples of the level of specificity you're after:

Week 6 surprise: "The BM25 index was silently empty because 
_rebuild_bm25_index() fetched only IDs, not content. 
BM25 appeared to work but scores were random. This taught me 
that silent degradation is worse than crashing — at least 
a crash tells you something is wrong."

Week 8 surprise: "The orchestrator called workers sequentially 
by default even when the system prompt said to parallelize. 
The dependency analysis tag fixed this — making Claude write 
out its reasoning about dependencies explicitly before acting 
changed its subsequent behavior, even though my code never 
parsed the analysis tag. Chain-of-thought isn't just for 
improving answers — it improves coordination decisions too."

"The bugs that taught me the most" — three specific bugs, what they revealed about the system, and what you now do differently as a result.

"One sentence" — the hardest section. Write it last. It should complete this sentence:

"The thing Month 2 taught me that I can't unlearn is..."

Take 30 minutes on the retrospective. Don't rush it. This document is the bridge between what you built and what you're about to build.

Late Morning (11am–1pm) — First deployment

What you're deploying and why

Month 3 covers full AWS deployment (EC2, ECS, CI/CD, S3). You're not doing that today. You're doing the simplest possible deployment that proves:

Your FastAPI server runs outside your laptop
Another person can hit it at a URL
The Anthropic API key works in a deployed environment

The target: deploy week2-streaming/main.py to Railway — the simplest deploy path for a FastAPI app. Railway deploys from GitHub, handles environment variables, gives you a public URL, and costs $0 for low traffic.

Why week2-streaming not the Week 8 capstone?

week2-streaming/main.py is clean FastAPI — deployable as-is.
Week 8 capstone requires: sentence-transformers (large), 
  Chroma (file-based), multiple data directories — needs 
  proper cloud storage before it's deployable.
  
Week 2 streaming chat app:
  Pure Python, no local file dependencies
  Dependencies: anthropic, fastapi, uvicorn, python-dotenv
  Single environment variable: ANTHROPIC_API_KEY
  Deployable in 10 minutes

This is intentional — deploy the thing that can be deployed cleanly, prove the infrastructure works, then Month 3 handles the harder deployment problems.

Step 1: Prepare requirements.txt for deployment

bash
# Make sure it has everything needed
cat week2-streaming/requirements.txt 2>/dev/null || pip freeze > week2-streaming/requirements.txt

# The minimum needed for week2-streaming:
cat > week2-streaming/requirements.txt << 'EOF'
anthropic>=0.55.0
fastapi>=0.136.0
uvicorn>=0.34.0
python-dotenv>=1.0.0
pydantic>=2.0.0
EOF

Step 2: Verify the server starts cleanly

bash
cd week2-streaming
uvicorn main:app --port 8000

Hit http://localhost:8000/health — confirm {"status": "ok"}. Then Ctrl+C.

Step 3: Create a Procfile for Railway

bash
cat > week2-streaming/Procfile << 'EOF'
web: uvicorn main:app --host 0.0.0.0 --port $PORT
EOF

$PORT is set automatically by Railway. --host 0.0.0.0 makes it accessible externally (not just localhost).

Step 4: Deploy to Railway

Go to railway.app → New Project → Deploy from GitHub repo.

Select your summer-2026-ai repo. Railway will detect the Python project automatically.

Set the environment variable:

ANTHROPIC_API_KEY → your actual key from console.anthropic.com

Set the root directory to week2-streaming (since your Procfile and requirements.txt are there).

Click Deploy. Watch the build logs.

Step 5: Test the deployed URL

Railway gives you a URL like https://summer-2026-ai-production.up.railway.app

bash
# Health check
curl https://your-railway-url.up.railway.app/health

# Test streaming chat
curl -X POST https://your-railway-url.up.railway.app/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Say hello in 5 words.", "history": []}' \
  --no-buffer

If you see streaming tokens come back from a public URL — you've deployed your first AI product.

Step 6: Share it

Send the URL to one person. Not with instructions — just "I built this, try it." Watch what they do with it.

If Railway doesn't work — fallback options

Option A: ngrok (fastest, not permanent)

bash
pip install ngrok
# Start your server locally:
uvicorn week2-streaming/main:app --port 8000

# In another terminal:
ngrok http 8000

ngrok gives you a public URL that tunnels to your local server. Not permanent but proves the concept in 2 minutes.

Option B: Render

Same as Railway but slightly different UI. render.com → New Web Service → Connect GitHub → set environment variable → deploy.

Option C: Fly.io

bash
curl -L https://fly.io/install.sh | sh
cd week2-streaming
fly launch  # interactive setup
fly secrets set ANTHROPIC_API_KEY=sk-ant-...
fly deploy

More control, slightly more setup. Good if Railway/Render fail.

Afternoon (2–4pm) — Document the deployment + final commits

Create deployment documentation:

bash
cat > week2-streaming/DEPLOY.md << 'EOF'
# Deployment Guide

## Live URL
https://[your-railway-url].up.railway.app

## Architecture
FastAPI streaming chat app.
Deployed on Railway from GitHub.
Environment variables managed in Railway dashboard.

## Required environment variables
ANTHROPIC_API_KEY — from console.anthropic.com

## Local development
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

## Deploy from GitHub
Railway auto-deploys on push to main branch.
Build command: (auto-detected)
Start command: uvicorn main:app --host 0.0.0.0 --port $PORT

## Endpoints
GET  /health         — health check
POST /chat           — streaming chat
POST /documents/upload — document upload
GET  /documents      — list documents
POST /documents/{id}/chat — document Q&A
GET  /prompt/active  — active prompt version
POST /prompt/rollback — rollback prompt

## Known limitations
- Document uploads use in-memory storage — files reset on restart
- ConversationStore uses SQLite — data doesn't persist across restarts
- No authentication — public URL, rate limiting via Anthropic only
These are Month 3 problems.
EOF

Add the deployment URL to your portfolio:

bash
cat > PORTFOLIO.md << 'EOF'
# Summer 2026 AI Learning Portfolio

## Live Deployments

### Streaming Chat App (Week 2 capstone)
URL: https://[your-railway-url].up.railway.app
Tech: FastAPI, Claude API, Server-Sent Events
Features: Streaming chat, document Q&A, prompt versioning

## What I Built

### Month 1 — Claude API + Claude Code (Weeks 1-4)
- Week 1: CLI chatbot with streaming, SQLite persistence
- Week 2: FastAPI streaming backend + document Q&A
- Week 3: Tool use system — calculate, file reading, web search
- Week 4: MCP integration, document Q&A capstone with multi-doc support

### Month 2 — Agentic AI (Weeks 5-8)
- Week 5: Agent patterns — ReAct, Plan+Execute, Reflexion, pipelines
- Week 6: Memory systems — vector store, episodic memory, typed facts
- Week 7: RAG — hybrid search, re-ranking, agentic retrieval
- Week 8: Multi-agent — orchestrator/worker, parallel execution

## Tech Stack
Python 3.11, FastAPI, Anthropic API, SQLite, Chroma, 
sentence-transformers, rank-bm25, pypdf
EOF

Final Month 2 commits:

bash
# Complete the retrospective
git add month2/month2-retrospective.md
git commit -m "docs: Month 2 complete retrospective"

# Deployment files
git add week2-streaming/Procfile week2-streaming/DEPLOY.md PORTFOLIO.md
git commit -m "feat: first deployment — Railway, Week 2 streaming chat app live"

# Tag Month 2
git tag -a month2-complete \
  -m "Month 2 complete: agentic AI, memory, RAG, multi-agent. First deployment live."

git push origin main --tags
Late Afternoon (4–5pm) — The bridge document into Month 3

Create month3/PLAN.md now — while the Month 2 lessons are fresh:

markdown
# Month 3 — AWS + Deployment Plan

## The gap Month 3 closes

Everything built in Month 2 runs locally with:
  - Files stored on your laptop (Chroma DBs, SQLite, uploads)
  - Environment variables in ~/.zshrc
  - One user (you)
  - No authentication
  - No persistence across restarts (for most things)

Month 3 makes it real:
  - Files in S3 (documents, databases, model caches)
  - Environment variables in AWS Secrets Manager
  - Multiple users with accounts
  - Authentication and rate limiting
  - Persistent storage that survives server restarts
  - CI/CD so changes deploy automatically

## Revised Month 3 scope (from PLAN_UPDATES.md)
Week 10: AI Eval + GTM — LangSmith, The Mom Test, 10 customer conversations
Week 11: EC2 + S3 + IAM — practical deployment, no VPC deep dive
Week 12: ECS Fargate + GitHub Actions — containerize + automate
Week 13: Portfolio + Launch — polish 3 capstones, build in public

## What to deploy and in what order

### Priority 1 (Week 11): Week 2 streaming chat
Already partially deployed on Railway.
Proper deployment: EC2 + nginx + SSL + S3 for document uploads.
Why first: cleanest codebase, already works on Railway.

### Priority 2 (Week 12): Week 7 DocumentResearchAssistant
Needs: Chroma on EFS or migrate to Qdrant cloud.
Needs: S3 for document storage (replace data/uploads/).
Needs: persistent SQLite → migrate to RDS.
Why second: most useful product, most interesting for portfolio.

### Priority 3 (Week 13): Week 8 ParallelResearcher
Needs: everything Week 7 needs PLUS larger compute for parallel workers.
Consider: Lambda for workers (serverless, auto-scales with parallel demand).
Why third: most impressive demo but most complex to deploy.

## The five deployment problems to solve

1. DOCUMENT STORAGE
   Current: data/uploads/ on local disk
   Target: S3 bucket, signed URLs for access
   Week: 11

2. VECTOR DATABASE PERSISTENCE
   Current: Chroma on local disk (resets if server restarts)
   Target: Qdrant cloud OR Chroma on EFS (persistent volume)
   Week: 11-12

3. CONVERSATION PERSISTENCE
   Current: SQLite file (resets on new EC2 instance)
   Target: RDS PostgreSQL OR SQLite on EFS
   Week: 11

4. AUTHENTICATION
   Current: none — public URL
   Target: API key auth (simple) OR Cognito (proper)
   Week: 12

5. CI/CD
   Current: manual git push → manual Railway redeploy
   Target: GitHub Actions → Docker → ECS rolling deploy
   Week: 12

## Before Week 10 starts
- Complete The Mom Test (book, 2-3 hours)
- Have 3 customer conversations about the document research product
- Write one LinkedIn post about what you built in Month 2
- Set up LangSmith account (langsmith.com — free tier)

## The question that should guide Month 3
"Which of the three capstone products is worth deploying 
 for real people to use, and what does it need to get there?"

Answer this honestly before Week 11 starts.
Your deployment effort should focus on ONE product, not three.
Evening — What you shipped in Month 2

Read through this before closing your laptop:

8 weeks. 56 days. 5 major systems. First deployment live.

Week 5: You built ReAct from scratch — the pattern that 
        underlies every agent framework you'll ever use.
        You know what's inside the black box.

Week 6: You built memory that persists across sessions.
        An AI that gets smarter the more you use it.
        Not a demo. An actual system with three distinct
        memory layers that survive process restarts.

Week 7: You built RAG from the chunking algorithm up.
        You measured five chunking strategies against each 
        other. You built hybrid search. You made retrieval 
        agentic. You know why basic RAG fails and how to 
        fix it.

Week 8: You built a multi-agent system where Claude 
        instances coordinate with each other. One orchestrates.
        Others specialize. They run in parallel. They fail 
        gracefully. They remember what they learned.

And today: someone other than you sent a message to 
           an AI product you built, and it responded,
           from a public URL, in the cloud.

That's not a tutorial. That's a product.
End of Day Checkpoint
✅ Month 2 retrospective complete — all sections filled honestly
✅ Week 2 streaming app deployed to public URL
✅ Health check passes from public URL
✅ Streaming chat works from public URL  
✅ One person tested it via public URL
✅ DEPLOY.md documents the deployment
✅ PORTFOLIO.md lists all built products
✅ month2-complete tag pushed to GitHub
✅ month3/PLAN.md written — deployment problems scoped
✅ The Mom Test and customer conversation plan written
What Month 3 looks like
Week 10: Eval + GTM — LangSmith tracing, The Mom Test,
          10 customer conversations, first public post
          
Week 11: EC2 + S3 + IAM — deploy Week 2 streaming app properly,
          S3 for documents, IAM roles, nginx + SSL

Week 12: ECS Fargate + GitHub Actions — containerize Week 7 
          DocumentResearchAssistant, CI/CD pipeline,
          Chroma on persistent volume or migrate to Qdrant

Week 13: Portfolio + Launch — polish, README, demo videos,
          30-day plan for after the 13 weeks

Month 3 is not about learning new AI concepts.
It's about making Month 2's AI concepts accessible 
to people who aren't you.

Say "Week 9, Day 1" — but only after taking a real break. Month 2 was dense. Give yourself at least 2-3 days before starting Month 3. The retrospective will still be there. The deployment will still be live. Rest first.