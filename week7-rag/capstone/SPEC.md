# Week 7 Capstone — Document Research Assistant

## What it does
A research assistant that:
1. Ingests any collection of documents (PDF, TXT, MD)
2. Answers questions using agentic RAG (iterative retrieval)
3. Integrates with Week 6 memory to remember research findings
4. Supports a knowledge query mode ("what do I know about X?")
5. Shows its sources for every answer

## Architecture

### Components used
- RAGDocumentStore: document chunking and vector storage
- HybridSearcher: vector + BM25 combined retrieval
- Reranker: Haiku re-ranking of retrieved chunks
- AgenticRAG: iterative retrieval with sufficiency evaluation
- MemoryStore (Week 6): saves research findings across sessions
- FactStore (Week 6): saves typed facts discovered in documents

### New component: DocumentResearchAssistant
Single entry point in week7-rag/capstone/research_assistant.py

## User interface (CLI)
Commands:
  /ingest <filepath>     — ingest a document (PDF or TXT)
  /documents             — list all ingested documents
  /search <query>        — direct hybrid search (no generation)
  /memory                — show what the assistant remembers
  /sources               — show sources used in last answer
  quit                   — exit session

Regular input: research question → agentic RAG → answer + sources

## Research workflow
1. User ingests 1+ documents via /ingest
2. User asks research questions in natural language
3. Assistant uses AgenticRAG to find answers
4. After answering: save key facts to FactStore
5. On next question: relevant facts injected as context
6. Session end: save research episode to EpisodeStore

## Answer format
Every answer must include:
  ANSWER: {the answer}
  
  SOURCES:
  • {document_name}, chunk {chunk_index}: "{excerpt}"
  • {document_name}, chunk {chunk_index}: "{excerpt}"
  
  CONFIDENCE: high/medium/low
  (high = directly stated, medium = inferred, low = not found)

## Integration with Week 6 memory
After each successful answer:
  - Extract key facts via FactExtractor
  - Save to FactStore
  
At start of each question:
  - Search FactStore for relevant existing knowledge
  - Inject as context alongside retrieved chunks
  - This lets the assistant say "I already know that X, 
    let me verify with the documents"

## Test scenario
Documents to ingest: ai_concepts.txt, python_notes.txt, 
                     project_tech_stack.txt

Session 1:
  /ingest week7-rag/documents/ai_concepts.txt
  /ingest week7-rag/documents/project_tech_stack.txt
  "What embedding model does the project use and what are its specs?"
  "What is the difference between RAG and fine-tuning?"
  /memory
  quit

Session 2 (new process):
  /ingest week7-rag/documents/python_notes.txt
  "What do I already know about this project's AI stack?"
  ← should answer from Week 6 memory, not re-reading documents
  "How do I run the tests in this project?"
  quit

## Success criteria
- /ingest works for both PDF and TXT files
- Multi-hop question answered correctly with 2+ retrieval steps
- Sources cited for every answer
- Session 2 shows memory from session 1
- Confidence rating accurate (high when directly stated)
- /memory shows growing knowledge base