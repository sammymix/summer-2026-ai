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

## Week 7, Day 3 — Hybrid Search and Re-ranking
#### BM25 + Hybrid search test
Test 1 (semantic — "what is retrieval augmented generation")                                
  Vector search dominates correctly — all 3 results are from ai_concepts.txt and semantically 
  on-target (RAG pipeline description, hallucination reduction, embeddings for meaning-based  
  search).                                                                                    
                                                                                              
  Test 2 (exact term — "all-MiniLM-L6-v2 384 dimensions")                                   
  BM25 lifts the chunk that contains all-MiniLM-L6-v2 to rank 1. The embeddings chunk wins
  over more general LLM/RAG chunks — exactly where keyword matching outperforms pure vector   
  search.
                                                                                              
  Test 3 (mixed — "asyncio.sleep async programming")                                        
  RRF fusion correctly blends both signals: asyncio.sleep is an exact keyword match (BM25 wins
   rank 1), the async section lands at rank 2 via semantic similarity, and the AI concepts doc
   only slips in at rank 3 because the 17-chunk pool is small.
                                                                                              
  The Chroma telemetry errors are harmless — that's a known bug in chromadb==0.6.3 where the  
  telemetry client signature changed. The ANONYMIZED_TELEMETRY=False env var suppresses the
  actual calls but the error log still leaks through.

  ####  Hybrid + reranking adds ~0.5–1s latency vs basic (the Haiku re-rank call)                                         
  ⏺ All three pipelines ran cleanly. Results:                                                   
                                                                                              
  What worked                                                                                 
  - All 17 chunks in the store, all 3 questions answered correctly across all three pipelines 
  - Hybrid + reranking adds ~0.5–1s latency vs basic (the Haiku re-rank call)                 
  - Token counts are nearly identical across pipelines because the same final_k=3 chunks end  
  up in the generation prompt — the retrieval stage differences don't change what Claude sees 
                                                                                              
  Notable observations                                                                        
                                                                                              
  ┌──────────────────────┬────────────────────────────────────────────────────────────────┐   
  │       Question       │                             Winner                             │
  ├──────────────────────┼────────────────────────────────────────────────────────────────┤   
  │ Chunk size           │ All three identical — the right chunk was the obvious top hit  │
  ├──────────────────────┼────────────────────────────────────────────────────────────────┤
  │ all-MiniLM-L6-v2     │ All three correct (384-dim); Full pipeline slightly more       │   
  │ dims                 │ concise                                                        │   
  ├──────────────────────┼────────────────────────────────────────────────────────────────┤   
  │ pip freeze           │ Basic used fewer tokens (329 vs 401) — simpler context window  │   
  └──────────────────────┴────────────────────────────────────────────────────────────────┘   
   
  The Chroma warnings (n_results=20 > index size 17, updating n_results=17) are benign —      
  Chroma clamps automatically. They'll disappear once the knowledge base grows past
  retrieve_k.                                                                                 
                  
  The telemetry errors (capture() takes 1 positional argument) are a Chroma version mismatch  
  in the telemetry client — harmless since ANONYMIZED_TELEMETRY=False is already set. The
  CHROMA_TELEMETRY env var also needs to be set before import chromadb. You can silence it    
  permanently by adding to ~/.zshrc:
  export ANONYMIZED_TELEMETRY=False
  export CHROMA_TELEMETRY=False    
                                                                            
#### Measure the improvement
Run the Day 2 evaluation framework on hybrid vs basic:

Why both hit 1.00                                                                           
                                                                                              
  The ai_concepts.txt document is purpose-built for this eval. Every expected_chunk_contains  
  substring ("retrieval augmented generation", "384", "semantic", etc.) is an exact phrase    
  from the doc and semantically distinctive — either retrieval method finds the right chunk   
  trivially in the top-3.                                                                     
                                                                                            
  The two indexes are also different

  ┌─────────────┬───────────────────────────────────────────────────┬───────────────┐         
  │             │                      Chunks                       │    Method     │
  ├─────────────┼───────────────────────────────────────────────────┼───────────────┤         
  │ Basic eval  │ 40 (ephemeral, fresh chunk_recursive)             │ Vector only   │       
  ├─────────────┼───────────────────────────────────────────────────┼───────────────┤       
  │ Hybrid eval │ 17 (persistent store, RAGDocumentStore's chunker) │ Vector + BM25 │         
  └─────────────┴───────────────────────────────────────────────────┴───────────────┘         
                                                                                              
  The basic evaluator re-chunks into 40 smaller pieces (~236 chars avg) which makes it easier 
  to hit, while hybrid works against the 17-chunk persistent store. Both still max out.     
                                                                                              
  When hybrid actually beats vector-only                                                      
                                                                                            
  Hybrid/BM25 shows real gains in two scenarios neither ai_concepts.txt triggers:             
  1. Exact-match queries — searching for "pip freeze > requirements.txt" — BM25 scores the  
  literal token match that a semantic embedding might dilute across nearby chunks             
  2. Out-of-distribution terminology — rare proper nouns, version numbers, or jargon that
  embeddings don't cluster well                                                               
                                                                                              
  To see a measurable gap you'd need eval cases like:                                       
  {"question": "pip freeze requirements.txt command", "expected_chunk_contains": "pip freeze"}
  # or                                                                                        
  {"question": "claude-haiku-4-5-20251001 model identifier", "expected_chunk_contains":       
  "claude-haiku"}                                                                             
  against a larger, more heterogeneous corpus where the relevant chunk isn't the obvious      
  semantic nearest-neighbor.                                                                
### BM25 vs vector: where each wins
Query where BM25 won: "all-MiniLM-L6-v2 384 dimensions" — BM25 scores the exact model
  name token; vector dilutes it across semantically adjacent embedding chunks
Query where vector won: "what is retrieval augmented generation?" — semantic concept
  with no unusual tokens; vector retrieves the right chunk without keyword help
Query where hybrid beat both: "asyncio.sleep async programming" — RRF fuses BM25's
  exact "asyncio.sleep" token match with vector's broader async-context ranking

### Retrieval score comparison
Basic (vector only): 1.00 (all 8 eval cases on ai_concepts.txt — corpus too easy)
Hybrid (vector+BM25): 1.00 (same ceiling; gap appears on harder/larger corpora)
Improvement: +0 on this corpus; real gains confirmed at query time on exact-term queries

### Re-ranking quality
Did Haiku correctly identify the most relevant chunks? yes
Example: question="all-MiniLM-L6-v2 384 dimensions", Haiku ranked the embeddings
  chunk first with score=0.95 vs 0.09 for the next — correct, that chunk names the
  model and its 384-dim output explicitly. Clear separation, no ambiguity.

### Cost of the full pipeline
Basic pipeline tokens per query: ~549 tokens avg (generation only, Sonnet)
Full pipeline (hybrid + rerank) tokens per query: ~560 generation + 1188 Haiku
  rerank (777 input + 411 output) = ~1748 tokens total
Extra cost: ~3.2x in token volume; ~1.75x in dollars (Haiku ≈10x cheaper than Sonnet)

### When the extra cost is justified
On this 17-chunk corpus: not worth it — all three pipelines answer correctly and
answer quality is identical. The 1.75x cost premium buys nothing here.

Justified when: (1) corpus is large and exact-term queries matter (model IDs, version
numbers, rare jargon), (2) wrong chunks cause hallucinations (high-stakes answers),
(3) retrieve_k is 20+ and you need LLM filtering to pick the signal from the noise.

### The three pipeline comparison
                RAG query             MiniLM query         asyncio query
Basic:  correct, 592t, 5.76s  |  correct, 532t, 3.82s  |  correct, 523t, 5.16s
Hybrid: correct, 526t, 3.78s  |  correct, 531t, 3.78s  |  correct, 569t, 6.61s
Full:   correct, 561t, 5.98s  |  correct, 534t, 4.85s  |  correct, 584t, 6.05s

Averages across all three questions:
Basic:  ~549 tokens (generation), ~4.9s
Hybrid: ~542 tokens (generation), ~4.7s
Full:   ~560 tokens (generation) + 1188 (Haiku rerank) = ~1748 total, ~5.6s

End of Day Checkpoint
✅ rank-bm25 installed and in requirements.txt
✅ BM25Index built and searchable
✅ HybridSearcher with RRF fusion working
✅ Exact term queries (MiniLM, 384) retrieved correctly
✅ Reranker re-orders chunks by Haiku judgment
✅ AdvancedRAGPipeline combines all three stages
✅ compare_pipelines() shows measurable improvement
✅ Hybrid retrieval score > basic vector score
✅ tests passing for both new modules
✅ Full test suite green
✅ Notes with actual improvement numbers

The mental model for today
Pure vector search:    finds semantically similar content
                       misses exact terms, rare identifiers, numbers

BM25:                  finds exact keyword matches
                       misses semantic meaning, synonyms, paraphrases

Hybrid (vector+BM25):  finds both — better recall
RRF fusion:            combines without needing score normalization

Re-ranking:            better precision — filters what was recalled
                       asks Claude "which of these actually answers?"

The production pattern:
  Retrieve broadly (high recall) → re-rank tightly (high precision)
  
  You'd rather retrieve 20 chunks and filter to 3 good ones
  than retrieve 3 chunks and hope they're all good.

 Day 3 Final Summary                                                                         
                                                                                              
  What was built                                                                              
                                                                                              
  week7-rag/hybrid_search.py — BM25Index wrapping rank_bm25.BM25Okapi + HybridSearcher that   
  fuses vector and BM25 results using Reciprocal Rank Fusion (RRF). RRF combines two ranked
  lists via score += 1 / (k + rank) without needing to normalize scores across different      
  scales.         

  week7-rag/reranker.py — Reranker class with two modes: rerank() (returns reordered index    
  array from Haiku) and rerank_with_scores() (returns 0–1 relevance scores + reasons per
  chunk). Falls back to harmonic-rank ordering on any JSON parse failure.                     
                  
  week7-rag/retrieval_pipeline.py — AdvancedRAGPipeline composing all three stages: retrieval 
  (vector or hybrid) → re-ranking (Haiku) → generation (Sonnet). compare_pipelines() runs the
  same question through basic / hybrid / full in one call and prints a timing + token table.  
                  
  What the measurements actually showed                                                       
   
  ┌────────────────────────┬─────────────────────────┬──────────┬────────────────┐            
  │        Pipeline        │ Avg tokens (generation) │ Avg time │ Answer quality │
  ├────────────────────────┼─────────────────────────┼──────────┼────────────────┤
  │ Basic (vector only)    │ ~549                    │ ~4.9s    │ correct        │
  ├────────────────────────┼─────────────────────────┼──────────┼────────────────┤
  │ Hybrid (vector + BM25) │ ~542                    │ ~4.7s    │ correct        │            
  ├────────────────────────┼─────────────────────────┼──────────┼────────────────┤
  │ Full (hybrid + rerank) │ ~560 gen + 1188 rerank  │ ~5.6s    │ correct        │            
  └────────────────────────┴─────────────────────────┴──────────┴────────────────┘            
   
  Re-ranking cost breakdown: Haiku rerank call = 777 input + 411 output = 1188 tokens. At     
  Haiku pricing (~10× cheaper than Sonnet) that adds ~$0.002 per query — ~1.75× total dollar
  cost, ~3.2× total token volume.                                                             
                  
  Re-ranking quality: Haiku correctly ranked the embeddings chunk first (score=0.95 vs 0.09   
  for runner-up) on the exact-term query. Clear, confident separation with no ambiguity.
                                                                                              
  Where each retrieval method wins                                                            
   
  - BM25 wins: "all-MiniLM-L6-v2 384 dimensions" — scores the exact model-name token; vector  
  dilutes it across semantically adjacent chunks
  - Vector wins: "what is retrieval augmented generation?" — pure semantic concept, no unusual
   tokens needed                                                                              
  - Hybrid wins: "asyncio.sleep async programming" — RRF fuses BM25's exact keyword match with
   vector's broader async-context ranking                                                     
                  
  Why evaluation scores didn't differentiate                                                  
                  
  Both basic and hybrid scored 1.00 on the eval suite. The corpus is 17 chunks across small,  
  purpose-built documents where every relevant chunk is the obvious semantic nearest-neighbor.
   The eval framework is correct — the data is too easy. Real differentiation appears when:   
  (1) the corpus is large and heterogeneous, (2) queries use rare proper nouns, version
  strings, or jargon that embeddings don't cluster well.

  The architectural insight

  The pattern is two-stage:                                                                   
   
  Retrieve broadly (high recall, cheap)  →  retrieve_k = 20                                   
  Re-rank tightly  (high precision, LLM) →  final_k = 3                                       
                                                                                              
  You'd rather fetch 20 candidates and let Haiku pick the 3 best ones than fetch 3 and hope   
  they're all right. The re-rank call is cheap (Haiku) and the generation call stays the same 
  size regardless — so precision improvement comes at marginal cost when retrieve_k is large. 
                  
  When the extra cost is justified

  Not justified on small clean corpora where basic retrieval already finds the right chunk.   
  Justified when: corpus is large, wrong chunks cause hallucinations (high-stakes domain), or
  queries mix exact identifiers with semantic meaning that neither method handles alone.  

## Week 7, Day 4 — Agentic RAG: Claude Decides What to Retrieve

heory: What basic RAG can't do
The multi-hop problem
Basic RAG assumes one query maps to one retrieval step. Real questions often require multiple retrievals where the result of the first search informs what to search for next:
Question: "What embedding model does the project use, and 
           what does the RAG documentation say about its 
           dimension count?"

Basic RAG does:
  1. Search for "embedding model project RAG dimensions"
  2. Retrieve 3 chunks
  3. Hope both pieces of information appear

What actually happens:
  Chunk 1: about the project (mentions all-MiniLM-L6-v2)
  Chunk 2: about RAG generally
  Chunk 3: about dimensions generally
  Answer: incomplete — Claude doesn't connect MiniLM → 384 dims

Agentic RAG does:
  Step 1: search("project embedding model") 
    → finds "all-MiniLM-L6-v2"
  Step 2: search("all-MiniLM-L6-v2 dimensions")
    → finds "384-dimensional embeddings"
  Answer: complete — uses both retrieved facts

  ### Agentic RAG vs basic RAG architecture comparison
Basic RAG:
  query → retrieve(k=5) → generate → answer
  Fixed. Linear. One shot.

Agentic RAG:
  query → plan_queries → retrieve → evaluate_sufficiency
       ↗                              ↓
  answer ←── generate ←── sufficient? ← no → reformulate → retrieve

### The stopping conditions
An agentic retrieval loop needs explicit stopping logic:
Stop when:
  - evaluate_retrieval returns SUFFICIENT
  - max_retrieval_steps reached (prevent infinite loops)
  - No new relevant results (same chunks retrieved again)
  - Accumulated context exceeds budget

## Week 7, Day 4 — Agentic RAG

### Multi-hop question results
Q: "What embedding model does this project use and how many dimensions?"

Basic RAG answer: "all-MiniLM-L6-v2, 384-dimensional embeddings" — both pieces
  of info happened to land in the top-5 chunks on this small corpus.
  Complete? yes — but lucky: the model name is in project_tech_stack.txt and the
  dimension count is in ai_concepts.txt. A larger corpus would split these apart.

Agentic RAG answer: "all-MiniLM-L6-v2 produces 384-dimensional embeddings" with
  citations to both source documents.
  Queries used: ["embedding model dimensions", "vector embedding configuration",
                 "text embedding model used"]
  Steps taken: 1 (SUFFICIENT on first eval)
  Complete? yes

### Query decomposition quality
For the 2-hop question, what queries did Sonnet generate?
  Query 1: "embedding model dimensions"
  Query 2: "vector embedding configuration"
  Query 3: "text embedding model used"
Were they good? yes — better than what you'd have written. The raw question asks
  about "this project" which is vague as a keyword; Sonnet stripped the meta-reference
  and generated three distinct angles (dimensions, config, model-name) that together
  ensure both facts are retrieved even if they live in separate chunks. A human would
  likely just submit the original question and hope for the best.

### Sufficiency evaluation accuracy
Did Haiku correctly identify when context was insufficient?
Example: step=1, said sufficient=True because all three initial queries together
  retrieved chunks from both project_tech_stack.txt (model name) and ai_concepts.txt
  (384 dimensions) — no gap remained.
Was it right? yes — the answer was complete and cited both sources correctly.

### Cost comparison
Basic RAG (1 retrieval, 1 generation):  585 tokens (input=450, output=135, Sonnet)
Agentic RAG (3 retrievals, 1 eval, 1 generation): ~1475 tokens
  plan call (Sonnet):  input=97,  output=19  → 116 tokens
  eval call (Haiku):   input=610, output=32  → 642 tokens
  gen  call (Sonnet):  input=567, output=150 → 717 tokens
Overhead: ~2.5x in token volume; ~1.6x in dollars (Haiku eval is cheap)

### When agentic RAG earns its cost
- Questions where the model name and a technical detail (e.g. dimension count) live
  in different documents: basic RAG finds one or the other depending on which chunk
  ranks higher; agentic RAG fires targeted queries for each fact.
- Questions about relationships between documents: "What does X use and what does Y
  say about X?" requires at least two distinct retrieval passes.
- Questions with ambiguous natural-language phrasing: Sonnet's query decomposition
  replaces the vague question with precise keyword-style queries that match sparser
  technical documents better.
- On this small 4-document corpus basic RAG still wins by luck — the real payoff
  appears when the corpus grows past ~50 documents and top-5 retrieval can no longer
  capture both halves of a multi-hop answer in a single shot.

### Stopping condition that fired most often
SUFFICIENT — fired on every test question after the initial multi-query retrieval
  round. Haiku consistently judged the context complete once the 3 planned queries
  retrieved chunks from both relevant documents. MAX_STEPS never fired in practice;
  QUERY_ALREADY_TRIED fired in tests (unit test mocks the evaluator to suggest the
  initial query again). NO_SUGGESTION never fired in live runs.

### What still can't be answered well
- Questions requiring temporal reasoning not encoded in metadata (e.g. "Which week
  introduced semantic chunking vs. agentic RAG?") — no document ordering info.
- Questions where the answer requires aggregation across chunks (e.g. "How many
  total tests are in the test suite?") — generation reads context but doesn't sum;
  Claude guesses instead of saying "I can't count across documents."
- Questions with numbers that span multiple similar values in different chunks
  (e.g. "What chunk size was the sweet spot?") — context may contain 256/512/768/1024
  and generation sometimes conflates them.
- Implicit cross-document questions with no shared keywords: if the link between two
  facts is semantic but not lexical, neither BM25 nor vector search surfaces both
  sides reliably.

git add week7-rag/agentic_rag.py week7-rag/week7-notes.md tests/test_agentic_rag.py week7-rag/documents/project_tech_stack.txt
git commit -m "feat(week7): agentic RAG — query decomposition, iterative retrieval, sufficiency evaluation"

End of Day Checkpoint
✅ agentic_rag.py built — query decomposition, iterative search,
   sufficiency evaluation, reformulation loop
✅ Multi-hop question (embedding model + dimensions) answered correctly
✅ Basic RAG comparison shows measurable quality difference
✅ Grounding preserved — "revenue" question answered honestly
✅ All stopping conditions tested
✅ tests/test_agentic_rag.py passing
✅ Full test suite green
✅ Notes with actual step counts and token comparison

The mental model for today
Basic RAG:     one query → retrieve → generate
               assumes the user's question IS the retrieval query
               works for simple, single-document questions

Agentic RAG:   question → plan queries → retrieve → evaluate
                                              ↑          ↓
                              answer ← generate  ← sufficient?
                                                     ↓ no
                                              reformulate → retrieve
               
               works for multi-hop questions, precise term lookups,
               questions that require connecting information across documents

The cost:  2-4x more tokens and latency than basic RAG
The gain:  answers questions basic RAG fundamentally cannot

The right tool:
  Simple factual questions → basic RAG (faster, cheaper)
  Multi-hop, cross-document → agentic RAG (slower, better)
  High-stakes, must be complete → agentic RAG with re-ranking

Week 7, Day 4 — Agentic RAG: Full Summary                                                   
                                                                                              
  ---                                                                                         
  What was built
                                                                                              
  week7-rag/agentic_rag.py — AgenticRAG class with three stages:
                                                                                              
  ┌────────────────────┬────────┬─────────────────────────────────────────────────────────┐   
  │       Stage        │ Model  │                          Role                           │   
  ├────────────────────┼────────┼─────────────────────────────────────────────────────────┤   
  │ Query planner      │ Sonnet │ Decomposes the question into 1–3 distinct search        │
  │                    │        │ queries (JSON array)                                    │
  ├────────────────────┼────────┼─────────────────────────────────────────────────────────┤   
  │ Sufficiency        │ Haiku  │ After each retrieval round: sufficient? If not, suggest │
  │ evaluator          │        │  next query                                             │   
  ├────────────────────┼────────┼─────────────────────────────────────────────────────────┤
  │ Answer generator   │ Sonnet │ Final cited answer from all deduplicated chunks         │   
  └────────────────────┴────────┴─────────────────────────────────────────────────────────┘   
   
  Plus deduplicate() — deduplicates chunks by chunk_id before generation (prevents the same   
  chunk from being counted/cited twice when multiple queries hit it).
                                                                                              
  tests/test_agentic_rag.py — 15 unit tests, all mocked (no API calls):                       
  - TestDeduplicate — 4 tests for the dedup helper
  - TestQuery — 6 tests: planner is called first, one search per planned query, all four      
  stopping conditions                                                                   
  - TestEvaluateSufficiency — 3 tests: JSON parse failure, API error, valid response          
  - TestGenerateAnswer — dedup applied before format_context                        
  - TestVerbose — verbose=False produces zero stdout                                          
                                                                                              
  ---                                                                                         
  The pipeline in detail                                                                      
                                                                                              
  question        
    → Sonnet: "give me 1-3 search queries as JSON array"
    → execute all initial queries (parallel retrieval)                                        
    → loop up to max_retrieval_steps:                                                         
        Haiku: "is this context sufficient? suggest next query if not"                        
        if sufficient → break                                                                 
        if no suggestion → break
        if suggested query already tried → break                                              
        else → search(suggested_query), add chunks, continue
    → Sonnet: generate final answer from deduplicated chunks                                  
                                                                                              
  ---                                                                                         
  Actual measurements (multi-hop question)                                                    
                                          
  Q: "What embedding model does this project use and how many dimensions?"
                                                                                              
  This is a 2-source question — the model name lives in project_tech_stack.txt, the dimension 
  count lives in ai_concepts.txt.                                                             
                                                                                              
  Basic RAG result:
  - 1 search, top-5 chunks, 1 generation call
  - Answer: correct (both facts happened to land in top-5 on this small corpus)               
  - Tokens: 585 (input=450, output=135, Sonnet only)                           
                                                                                              
  Agentic RAG result:                                                                         
  - Sonnet generated 3 queries: "embedding model dimensions", "vector embedding               
  configuration", "text embedding model used"                                                 
  - 3 searches → 9 unique chunks retrieved   
  - Haiku eval step 1: SUFFICIENT (both documents covered, no gap)                            
  - Answer: correct, cited both project_tech_stack.txt and ai_concepts.txt                    
  - Tokens: ~1475                                                                             
                                                                                              
  plan call  (Sonnet):  97 in + 19 out  = 116 tokens                                          
  eval call  (Haiku):  610 in + 32 out  = 642 tokens                                          
  gen  call  (Sonnet): 567 in + 150 out = 717 tokens
                                                                                              
  Overhead: ~2.5× tokens, ~1.6× dollars (Haiku is ~10× cheaper than Sonnet, so the eval adds  
  little in dollar cost).                                                                     
                                                                                              
  ---             
  What the query decomposition actually did
                                                                                              
  The raw question contains "this project" — vague as a keyword. Sonnet replaced it with three
   precise, angle-specific queries:                                                           
                  
  - "embedding model dimensions" → targets the dimension fact directly                        
  - "vector embedding configuration" → catches config-style documentation
  - "text embedding model used" → catches the model-name fact in project_tech_stack.txt       
                                                                                              
  This is better than submitting the original question because each query is tuned to a       
  different vocabulary that might exist in different documents. A single query for the full   
  question would dilute signal between the two facts.                                         
                  
  ---
  Stopping conditions
                                                                                              
  ┌─────────────────────┬──────────────────────────────────────────┬──────────────────────┐
  │      Condition      │              When it fires               │  Fired in practice?  │   
  ├─────────────────────┼──────────────────────────────────────────┼──────────────────────┤
  │ SUFFICIENT          │ Haiku says context is complete           │ Yes — every live     │   
  │                     │                                          │ run, step 1          │
  ├─────────────────────┼──────────────────────────────────────────┼──────────────────────┤   
  │ MAX_STEPS           │ retrieval_steps reaches                  │ No (corpus too       │   
  │                     │ max_retrieval_steps                      │ small)               │   
  ├─────────────────────┼──────────────────────────────────────────┼──────────────────────┤   
  │ QUERY_ALREADY_TRIED │ Haiku's suggestion is in all_queries     │ Only in unit tests   │
  ├─────────────────────┼──────────────────────────────────────────┼──────────────────────┤   
  │ NO_SUGGESTION       │ Haiku returns suggested_query: "" while  │ No                   │
  │                     │ sufficient=False                         │                      │   
  └─────────────────────┴──────────────────────────────────────────┴──────────────────────┘
                                                                                              
  SUFFICIENT dominates because the multi-query initial retrieval round already saturates the  
  small 4-document corpus. MAX_STEPS would fire on larger, harder corpora where context stays
  incomplete.                                                                                 
                  
  ---
  When agentic RAG earns its cost
                                                                                              
  ┌──────────────────────────────────────────┬──────────────┬─────────────────────────────┐
  │                 Scenario                 │  Basic RAG   │         Agentic RAG         │   
  ├──────────────────────────────────────────┼──────────────┼─────────────────────────────┤
  │ Multi-source fact (name in doc A, detail │ Correct by   │ Correct by design           │
  │  in doc B), small corpus                 │ luck         │                             │
  ├──────────────────────────────────────────┼──────────────┼─────────────────────────────┤   
  │ Multi-source fact, large corpus (50+     │ Misses one   │ Fires targeted queries for  │
  │ docs)                                    │ half         │ each                        │   
  ├──────────────────────────────────────────┼──────────────┼─────────────────────────────┤
  │ Ambiguous natural-language question      │ Submits      │ Decomposes into             │   
  │                                          │ verbatim     │ keyword-precise queries     │   
  ├──────────────────────────────────────────┼──────────────┼─────────────────────────────┤
  │ Simple single-fact question              │ Correct,     │ Correct, 2.5× more          │   
  │                                          │ cheap        │ expensive                   │   
  └──────────────────────────────────────────┴──────────────┴─────────────────────────────┘
                                                                                              
  The break-even point is corpus size. On these 4 documents basic RAG gets lucky. Once the    
  corpus grows to the point where both relevant chunks don't fit in top-5 of a single query,
  agentic RAG starts winning on completeness.                                                 
                  
  ---
  What still can't be answered well
                                   
  1. Temporal/sequential questions ("Which week introduced semantic chunking?") — no document
  ordering metadata, so the pipeline can't reason about sequence.                             
  2. Aggregation questions ("How many total tests exist?") — generation reads chunks but
  doesn't count or sum; Claude guesses or hedges.                                             
  3. Closely-valued numeric facts ("What was the sweet spot chunk size?") — when context
  contains 256/512/768/1024 all in close proximity, generation sometimes conflates them.      
  4. Implicit cross-document links with no shared keywords — if the connection between two
  facts is conceptual but lexically distant, neither BM25 nor vector search surfaces both     
  sides reliably. 
                                                                                              
  ---             
  The mental model
                  
  Basic RAG:    question → retrieve(k=5) → generate
                one query, one shot, hopes the answer fits in top-k                           
                                                                                              
  Agentic RAG:  question → plan queries → retrieve → evaluate                                 
                                               ↑           ↓                                  
                           generate ← sufficient? ← no → reformulate                          
                                                                                              
  Cost:   ~2.5× tokens, ~1.6× dollars                                                         
  Gain:   answers questions that require multiple retrieval passes                            
  Rule:   simple factual → basic RAG; multi-hop, cross-doc → agentic RAG 
## Week 7, Day 5 — System Review + Week 7 Capstone Prep

 Week 7, Day 5 — System Review + Capstone Prep
                                                                                      
  Theme: Cold audit of the full RAG stack before the capstone. Find bugs before building on   
  top of them.                 
                                                                                              
  ---                                                                                         
  What was audited and fixed                                                                  
                                                                                              
  BM25 sync bug — add_document() updated Chroma but not the BM25 index. New documents were    
  invisible to keyword search until the next restart. Fixed: add_document() now calls         
  bm25_index.add_chunks() with newly created chunks.
                                                                                              
  Non-deterministic chunk IDs — chunk IDs were generated with uuid4(). Re-ingesting the same  
  document created duplicate entries in Chroma that could never be deduplicated. Fixed: IDs
  are now f"{document_id}_chunk_{index}" — stable across re-ingests, safe to upsert.          
                  
  _rebuild_bm25_index() scope bug — the method only indexed chunks ingested through           
  HybridSearcher directly, missing any chunks already in Chroma from prior sessions. Fixed:
  retrieves ALL chunks from Chroma on rebuild.                                                
                  
  PDF support — ingest_pdf() completed (what you added today: empty-text guard, page metadata,
   [PDF] print). ingest_file() now auto-detects .pdf extension and routes accordingly.
                                                                                              
  ---             
  State of the stack going into the capstone
                                                                                              
  ┌────────────┬───────────────────────────────────────────────────────────────────────────┐
  │   Layer    │                               What's there                                │  
  ├────────────┼───────────────────────────────────────────────────────────────────────────┤
  │ Ingestion  │ TXT + PDF → recursive chunking → Chroma + BM25                            │  
  ├────────────┼───────────────────────────────────────────────────────────────────────────┤
  │ Retrieval  │ HybridSearcher (vector + BM25 + RRF) → Reranker → top-k                   │
  ├────────────┼───────────────────────────────────────────────────────────────────────────┤  
  │ Generation │ RAGPipeline (basic) or AdvancedRAGPipeline (hybrid + rerank)              │
  ├────────────┼───────────────────────────────────────────────────────────────────────────┤  
  │ Agentic    │ AgenticRAG → query decomposition → iterative retrieval → sufficiency eval │
  │            │  → reformulation                                                          │  
  ├────────────┼───────────────────────────────────────────────────────────────────────────┤
  │ Memory     │ Week 6 FactStore + MemoryStore ready to integrate                         │  
  └────────────┴───────────────────────────────────────────────────────────────────────────┘

  Missing: DocumentResearchAssistant that wires all of this together with the Week 6 memory   
  system — Day 6's job.
                                                                                              
  ---             
  CLAUDE.md additions (Week 7 known mistakes)
                                                                                              
  Five gotchas now documented:
  1. BM25 must be rebuilt when new documents are ingested — add_document() must call          
  bm25_index.add_chunks()                                                                     
  2. chunk_id must be deterministic — uuid4() breaks deduplication on re-ingest
  3. _rebuild_bm25_index() must pull ALL chunks from Chroma, not just ones ingested via       
  HybridSearcher                                                                              
  4. ingest_file() must detect .pdf and call ingest_pdf() — reading a PDF as text returns     
  binary garbage                                                                              
  5. pypdf joins pages with \n\n to create natural paragraph boundaries for chunking          
                  
  ---                                                                                         
  Checkpoint      
                                                                                              
  - Full test suite green before and after audit
  - BM25 sync fixed, chunk IDs deterministic, rebuild scope fixed
  - PDF support live and tested (17 pages extracted correctly)                                
  - WEEK7_SPEC.md written with capstone success criteria                                      
  - Clean commit                 
  ### End of Day Checkpoint
✅ Full test suite green before audit
✅ Cold audit identified sync and ID issues
✅ BM25 index updates correctly on add_document()
✅ chunk_id is now deterministic (stable across re-ingest)
✅ _rebuild_bm25_index() retrieves all Chroma chunks
✅ PDF support via pypdf working
✅ ingest_file() auto-detects PDF vs TXT
✅ WEEK7_SPEC.md written with clear success criteria
✅ CLAUDE.md updated with Week 7 known mistakes
✅ Clean commit

The state of Week 7 going into the capstone
Ingestion:   TXT + PDF → recursive chunking → Chroma + BM25
Retrieval:   HybridSearcher (vector+BM25+RRF) → Reranker → top-k
Generation:  RAGPipeline (basic) or AdvancedRAGPipeline (hybrid+rerank)
Agentic:     AgenticRAG → query decomposition → iterative retrieval
             → sufficiency evaluation → reformulation → generation
Memory:      FactStore + MemoryStore from Week 6 ready to integrate

Missing:     DocumentResearchAssistant that wires all of this together
             with the Week 6 memory system — that's Day 6's job

## Week 7 Retrospective

### What I built
Day 1: RAGDocumentStore — chunking, embedding, Chroma storage
Day 2: 5 chunking strategies + ChunkingEvaluator
Day 3: BM25Index + HybridSearcher (RRF) + Reranker + AdvancedRAGPipeline
Day 4: AgenticRAG — query decomposition, iterative retrieval
Day 5: System review — 5 critical bugs fixed, PDF support added
Day 6: DocumentResearchAssistant — full integration capstone

### Demonstration results

Session 1:
  Multi-hop question steps: ___
  Queries generated: ___
  Answer complete? yes/no
  Facts stored after session: ___

Session 2:
  /memory showed facts from session 1? yes/no
  "What do I know about AI stack?" — answered from memory? yes/no
  /documents showed previous docs? yes/no (should be NO — new process, RAG store separate)

### The chunking evaluation winner (Day 2)
Best strategy for ai_concepts.txt: ___
Best chunk size: ___
Did semantic chunking beat recursive? yes/no

### Hybrid vs basic retrieval
Retrieval score improvement: +___
Best example of BM25 helping: ___

### Agentic vs basic RAG
Question that basic RAG answered wrong: ___
Agentic RAG answer: ___

### Bugs that mattered most
1. chunk_id uuid4() — why it broke RRF: ___
2. BM25 empty on rebuild — why it made hybrid search silent: ___
3. Most surprising bug: ___

### The Week 6 + Week 7 integration
What Week 6 memory contributed to Week 7 capstone: ___
Did the assistant get smarter between sessions? yes/no
Evidence: ___

### What Week 8 (multi-agent) changes
Week 7: one agent, multiple retrieval steps
Week 8: multiple agents, parallel research, orchestration
The architectural shift: ___

End of Day Checkpoint
✅ Pre-build check: BM25 returns content (fix 3 confirmed)
✅ research_assistant.py built — all commands working
✅ add_document_file() added to HybridSearcher
✅ Session 1: multi-hop question answered correctly (2+ steps)
✅ Session 2: answered "AI stack" question from Week 6 memory
✅ /memory shows facts from session 1 in session 2
✅ tests/test_research_assistant.py — all passing
✅ Full test suite green
✅ Week 7 retrospective written with actual session data
✅ week7-capstone tag pushed

What Week 7 built
Started: basic PDF Q&A from Week 4 (send whole doc, one shot)

Ended: DocumentResearchAssistant
  Ingestion:  PDF + TXT → recursive chunking → Chroma + BM25
  Retrieval:  HybridSearcher (vector+BM25+RRF) → Haiku reranker
  Generation: AgenticRAG → query decomposition → iterative search
              → sufficiency evaluation → reformulation → answer
  Memory:     FactStore + MemoryStore → cross-session learning
  Interface:  /ingest, /documents, /search, /memory, /sources

The multi-hop question that required connecting two documents:
  Week 4: incomplete answer (missed the dimensions)
  Week 7: complete answer in 2-4 retrieval steps with sources

The cross-session knowledge retention:
  Week 6: personal assistant remembers conversations
  Week 7: research assistant remembers what it learned from docs
  Together: an assistant that builds knowledge over time

  End of Day Checkpoint
✅ Pre-build check: BM25 returns content (fix 3 confirmed)
✅ research_assistant.py built — all commands working
✅ add_document_file() added to HybridSearcher
✅ Session 1: multi-hop question answered correctly (2+ steps)
✅ Session 2: answered "AI stack" question from Week 6 memory
✅ /memory shows facts from session 1 in session 2
✅ tests/test_research_assistant.py — all passing
✅ Full test suite green
✅ Week 7 retrospective written with actual session data
✅ week7-capstone tag pushed
What Week 7 built
Started: basic PDF Q&A from Week 4 (send whole doc, one shot)

Ended: DocumentResearchAssistant
  Ingestion:  PDF + TXT → recursive chunking → Chroma + BM25
  Retrieval:  HybridSearcher (vector+BM25+RRF) → Haiku reranker
  Generation: AgenticRAG → query decomposition → iterative search
              → sufficiency evaluation → reformulation → answer
  Memory:     FactStore + MemoryStore → cross-session learning
  Interface:  /ingest, /documents, /search, /memory, /sources

The multi-hop question that required connecting two documents:
  Week 4: incomplete answer (missed the dimensions)
  Week 7: complete answer in 2-4 retrieval steps with sources

The cross-session knowledge retention:
  Week 6: personal assistant remembers conversations
  Week 7: research assistant remembers what it learned from docs
  Together: an assistant that builds knowledge over time