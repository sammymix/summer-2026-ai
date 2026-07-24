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