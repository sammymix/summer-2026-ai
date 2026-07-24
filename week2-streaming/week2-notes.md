# Week 2 — Streaming FastAPI Backend

## Week 2, Day 1 — Streaming Responses + FastAPI Backend

### What I built
- `week2-streaming/main.py` — FastAPI streaming backend (SSE, prompt caching)
- HTML streaming chat frontend with SSE and history

### New concepts
- Server-Sent Events: browser-compatible streaming over HTTP
- `StreamingResponse`: FastAPI's way to keep a connection open
- Generator functions with `yield`: how streaming works in Python
- CORS: why browsers block cross-origin requests by default
- Pydantic `BaseModel`: automatic JSON validation

### How streaming feels different from `.create()`
`.create()` waits until it's processed all the tokens it received before sending anything back. Streaming starts sending tokens back while it's still processing — it doesn't give any sign of a crashed/hung system the way a silent wait does.

### Questions for tomorrow
[fill in]

## Week 2, Day 2 — HTML Frontend + EventSource

### What I built
[fill in — no notes captured for this day beyond the Day 1 frontend work]

### New concepts
[fill in]

### Questions for tomorrow
[fill in]

## Week 2, Day 3 — Vision, PDFs, Batches API + Token Counting

### Multimodal — how it applies to my capstone
- PDF upload: user uploads PDF → base64 encode → send as document block
- The content array replaces the plain string in messages
- Image tokens are expensive — need to warn users about large files

### Token counting — how it applies to my capstone
- Count tokens BEFORE processing a PDF upload
- If PDF is too large → reject with a clear error message
- Show estimated cost to the user before they submit

### Batches API — when I'd use it
- Bulk processing: user uploads 50 PDFs → process overnight at 50% cost
- Running evals: testing 100 prompt variations without paying full price
- NOT for real-time user interactions — those need streaming

### Decision: real-time vs batch
Real-time (streaming): user is waiting, needs a response now.
Batch: background job, user doesn't need the answer immediately.
→ My capstone uses real-time for Q&A; batch would be for bulk ingestion.

### Questions for tomorrow
[fill in]

## Week 2, Day 4 — Production-Grade API Client + Rate Limits + Error Handling

### What I built
- Production `APIClient` with retry, backoff, and custom errors
- `requirements.txt` fix (missing `uvicorn`)

### New concepts
- Week 1 error handling: try/except → retry 3 times → crash
- Week 2 error handling: classify error → retry only if retryable
- Exponential backoff with jitter — prevents thundering herd

### Questions for tomorrow
[fill in]

## Week 2, Day 5 — Prompt Engineering for Production

### What I built
- Prompt registry, versioning, eval loop, rollback endpoint

### New concepts
- Few-shot examples change output format reliably; zero-shot leaves Claude guessing
- Prompts belong in a versioned store, not buried in code
- Prompt evals need fixed test cases that don't change between runs, so comparisons are apples-to-apples

### Questions for tomorrow
[fill in]

## Week 2, Day 6 — Document Q&A Feature

### What I built
- Document upload endpoint, Q&A endpoints
- `modules/document_store.py` — SQLite PDF metadata + file storage

### New concepts
- Document block + `cache_control: ephemeral` — re-ingesting a full PDF every turn is what prompt caching exists to avoid
- Storing the original file and encoding to base64 on demand, rather than storing base64 in the database

### Questions for tomorrow
[fill in]

## Week 2, Day 7 — Wrap-Up + Real User Test

### What I built
[fill in — final polish, real-user test session]

### Real user feedback
- What confused them: [fill in]
- What they'd use it for: [fill in]
- What's missing: [fill in]

### What I fixed based on feedback
[fill in]

## Week 2 Retrospective

### What I built (complete list)
- `modules/api_client.py` — production Anthropic wrapper: `complete()`, `stream()`, `complete_with_tools()`, retry + jitter + backoff
- `modules/prompt_registry.py` — versioned prompt store, rollback
- `modules/prompt_evaluator.py` — Haiku-as-judge eval loop
- `modules/document_store.py` — SQLite PDF metadata + file storage
- `week2-streaming/main.py` — FastAPI: SSE streaming, document Q&A, prompt registry, conversation persistence
- `week2-streaming/static/index.html` — streaming chat UI, document upload, tool indicators, cost tracker
- `scripts/run_evals.py` — prompt comparison eval runner
- Full test coverage across all of the above modules

### Concepts I now understand from direct experience
- Streaming with SSE — why it matters for UX
- `ReadableStream` in JavaScript — how the browser parses chunks
- FastAPI `StreamingResponse` — how the server keeps a connection open
- Multimodal inputs — content blocks vs plain strings
- Token counting before API calls — cost control pattern
- Batches API — when async beats real-time
- Production error handling — retryable vs permanent failures
- Exponential backoff with jitter — thundering herd prevention
- Prompt versioning — treating prompts like code
- Eval loops — measuring prompt quality with data, not vibes
- Document Q&A architecture — two-layer storage pattern
- Conversation persistence — wiring streaming to SQLite

### The most important thing I learned this week
[fill in]

### What Claude Code got wrong most often this week
[fill in]

### Real user feedback
- What confused them: [fill in]
- What they'd use it for: [fill in]
- What's missing: [fill in]

### What I fixed based on feedback
[fill in]

### Week 2 Milestone Checklist (final status)
- [x] All endpoints working
- [x] Frontend streams correctly
- [x] Document Q&A working end to end
- [x] Conversation persistence wired in
- [x] All tests passing
- [ ] Real person tested it — [confirm]
- [x] Git history clean

### What I want to understand better before Week 3
[fill in]
