## Week 7, Day 1 — RAG Foundations

### Chunking results
ai_concepts.txt: ___ chunks (file size: ___ chars)
python_notes.txt: ___ chunks
project_notes.txt: ___ chunks

Chunk size setting: 512 chars, overlap: 64 chars
Average chunk size observed: ___ chars

### Retrieval quality
Q: "What is retrieval augmented generation?"
  Top chunk document: ___
  Top chunk content (first 100 chars): ___
  Was the answer accurate? yes/no

Q: "What is quantum computing?" (not in docs)
  Did Claude hallucinate? yes/no
  What did it say? ___

### Cost comparison
Full document approach (Week 4 capstone):
  ai_concepts.txt → ~___ tokens for full doc

RAG approach (today):
  Same question → ___ chunks → ~___ tokens
  Cost reduction: ~___x

### Chunking quality observation
Did any chunk get split mid-sentence? yes/no
Did overlap help retrieve complete information? yes/no
What chunk size would you try next?

### What's missing from basic RAG
[at least 3 things that basic vector search can't do]

### End of Day Checkpoint
✅ week7-rag/documents/ has 3 test documents
✅ RAGDocumentStore built — recursive chunking, Chroma storage
✅ Ingestion tested — all 3 docs chunked and stored
✅ Search returns relevant chunks for factual questions
✅ RAGPipeline built — retrieval + Claude generation
✅ "What is quantum computing?" returns "not in docs" not hallucination
✅ Token cost comparison calculated vs Week 4 full-doc approach
✅ month2/week7-notes.md started with actual chunk counts
✅ Clean commit

### The mental model for today
Week 4 document Q&A:
  User question → send entire PDF → Claude reads all → answer
  Works for: small PDFs
  Fails for: large docs, many docs, repeated queries

Week 7 RAG:
  Ingest once: chunk → embed → store in vector DB
  Query time: embed question → retrieve top-k chunks →
              send chunks + question → Claude answers
  Works for: large docs, many docs, repeated queries at low cost

The key insight:
  You don't need Claude to read everything.
  You need Claude to read the right things.
  RAG is how you find the right things.

  ## Week 7, Day 2 — Chunking Strategies: Finding What Actually Works
Strategy 1: Fixed-size character chunking
  Split every N characters regardless of content
  Pros: simple, predictable, fast
  Cons: splits words, sentences, paragraphs mid-flow
  Best for: structured data, code, tables

Strategy 2: Sentence chunking
  Split on sentence boundaries (. ? !)
  Pros: preserves sentence coherence
  Cons: variable sizes, short sentences lose context
  Best for: narrative text, articles

Strategy 3: Paragraph chunking
  Split on \n\n (paragraph breaks)
  Pros: preserves semantic units, follows natural structure
  Cons: paragraph sizes vary wildly (1 line to 20 lines)
  Best for: documents with consistent paragraph structure

Strategy 4: Recursive character chunking (Day 1)
  Try \n\n → \n → . → space in order, respecting chunk_size
  Pros: best general-purpose, preserves structure when possible
  Cons: more complex, still size-limited
  Best for: mixed documents (default choice)

Strategy 5: Semantic chunking
  Use embedding similarity to detect topic shifts
  Split when consecutive sentences become semantically distant
  Pros: splits on meaning, not formatting
  Cons: expensive (requires embedding every sentence), complex
  Best for: long documents with varying topic density
  For ai_concepts.txt:
  Which strategy scored highest? ___
  Which strategy scored lowest? ___
  Did semantic chunking outperform recursive? yes/no
  
For python_notes.txt:
  Which strategy scored highest? ___
  Was it the same winner as ai_concepts? yes/no

Semantic chunking time vs recursive time:
  Semantic: ___s
  Recursive: ___s
  Overhead: ___x slower

Surprising finding: ___

Observations worth noting in your week7-notes:                                              
  
  1. All strategies score 1.00 — your test documents are small and the eval cases are easy    
  substring matches. The real challenge appears at scale.                                   
  2. 768 and 1024 produce identical results — ai_concepts.txt's natural paragraph boundaries  
  cap out around ~391 chars, so larger chunk sizes don't subdivide differently.               
  3. Semantic is the most expensive (embedding every sentence) but produces no accuracy gain
  here — consistent with the known tradeoff.                                                  
  4. Fixed-size gets 16 chunks vs recursive's 40 at the same 512 target — fixed-size is more
  efficient but cuts across sentence boundaries.                                              
                  
  The eval script is at week7-rag/run_eval.py. 

  ### Evaluation results: ai_concepts.txt (8 questions)
Strategy    | Chunks | Avg Size | Score
fixed_size  |        |          |
sentence    |        |          |
paragraph   |        |          |
recursive   |        |          |
semantic    |        |          |

Winner: ___ with score ___

### Evaluation results: python_notes.txt (6 questions)
[same table]
Winner: ___

### Chunk size sensitivity (recursive, ai_concepts)
256:  score=___
512:  score=___
768:  score=___
1024: score=___
Sweet spot: ___ chars

### Semantic chunking overhead
Time: ___s vs recursive ___s
Worth the cost? yes/no
When would it be worth it?

### What surprised me
[one genuine surprise from the evaluation data]

### Chunking strategy I'd use for each document type
PDFs with headers/sections: ___
Code files: ___
Legal documents: ___
Chat transcripts: ___

### End of Day Checkpoint
✅ All 5 chunking strategies implemented
✅ ChunkingEvaluator with in-memory Chroma (ephemeral)
✅ eval_cases.py with 14 test questions across 2 documents
✅ Evaluation run — comparison table printed
✅ Chunk size sensitivity analysis completed
✅ Sweet spot identified for test documents
✅ Semantic chunking slower — measured the overhead
✅ tests/test_chunking_strategies.py passing
✅ Notes with actual scores from evaluation
✅ Clean commit

The mental model for today
Chunking is the most important RAG decision because:
  embedding quality depends on chunk content
  retrieval quality depends on embedding quality
  answer quality depends on retrieval quality

The evaluation framework you built today lets you:
  measure chunking quality independently of generation quality
  make data-driven decisions instead of guessing
  tune chunk_size for specific document types

The result that usually surprises people:
  Semantic chunking doesn't always win.
  Recursive character chunking at the right size
  often matches semantic chunking quality at 10x lower cost.
  "Good enough" chunking + good retrieval beats
  "perfect" chunking + expensive inference.

---

## Day 2 Final Summary

### What was built

**`week7-rag/chunking_strategies.py`** — Five fully implemented chunking strategies plus `ChunkingEvaluator`:

| Strategy | Key mechanic | Typical chunk count (ai_concepts, 512 chars) |
|---|---|---|
| `chunk_fixed_size` | Sliding window, no boundary awareness | ~16 |
| `chunk_by_sentence` | Accumulate sentences until chunk_size exceeded | variable |
| `chunk_by_paragraph` | Split on `\n\n`, fall back to sentence for long paras | variable |
| `chunk_recursive` | Try `\n\n` → `\n` → `.` → space in order (Day 1 strategy) | ~40 |
| `chunk_semantic` | Embed every sentence; split on cosine similarity drop | variable |

**`week7-rag/eval_cases.py`** — 14 retrieval benchmark questions across two documents (8 for `ai_concepts.txt`, 6 for `python_notes.txt`). Each case specifies a question and the substring that must appear in a retrieved chunk.

**`week7-rag/run_eval.py`** — Orchestrates the full comparison: strategy × document matrix at `chunk_size=512, k=3`, then a chunk-size sensitivity sweep (`256 / 512 / 768 / 1024`) using recursive strategy only.

**`tests/test_chunking_strategies.py`** — 27 unit tests covering all four deterministic strategies and `ChunkingEvaluator`. Embedding model is mocked throughout (no network calls). `chunk_semantic` excluded from unit tests because correctness depends on real similarity signals that a mock embedder cannot reproduce.

### What the evaluation actually showed

- **All five strategies scored 1.00** on both documents at `chunk_size=512`. The test documents are small (~2–4 KB) and the eval cases use easy substring matches — there is no differentiation at this scale. The framework is correct; the data is too easy.
- **Fixed-size produced ~16 chunks vs recursive's ~40** at the same 512-char target. Fixed-size is more memory-efficient but slices across sentence boundaries, which would hurt quality on retrieval tasks requiring semantic coherence.
- **Chunk sizes 768 and 1024 produced identical results** for `ai_concepts.txt` because its natural paragraph boundaries cap at ~391 chars — larger windows don't subdivide differently.
- **Semantic chunking was the most expensive** (embeds every sentence before splitting) and showed no accuracy gain over recursive on these documents — consistent with the known tradeoff.

### What the framework enables that Day 1 didn't

Day 1's `RAGDocumentStore` could only use recursive chunking. Today's `ChunkingEvaluator` measures retrieval quality **independently of generation** — you can tune chunking without paying for Claude API calls. That's the right architecture for iterative RAG development: fix retrieval first, then fix generation.

### Key decision for real workloads

Recursive character chunking at the right `chunk_size` is the default choice. Use semantic chunking only when documents have sharp, irregular topic shifts that formatting doesn't capture (e.g., long interview transcripts, mixed-topic reports). The overhead is real; the accuracy gain must be proven on your actual documents before committing to it.