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