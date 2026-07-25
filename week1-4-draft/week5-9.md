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