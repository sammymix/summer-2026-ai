## Week 2, Day 1

### What I built
- week2-streaming/main.py — FastAPI streaming backend

### New concepts
- Server-Sent Events: browser-compatible streaming over HTTP
- StreamingResponse: FastAPI's way to keep connection open
- Generator functions with yield: how streaming works in Python
- CORS: why browsers block cross-origin requests by default
- Pydantic BaseModel: automatic JSON validation

### How streaming feels different from .create()
[write your own observation after running the curl test]
My observation is that .create wait after it finish to process all the tokens that it receives to start send tokens back, streaming start sending tokens back while it processing the tokens that it received, it doesn't give any sign as a crash system

### Questions for tomorrow
[anything that confused you today]

## Week 2, Day 3

### Multimodal — how it applies to my capstone
- PDF upload: user uploads PDF → base64 encode → send as document block
- The content array replaces the plain string in messages
- Image tokens are expensive — need to warn users about large files

### Token counting — how it applies to my capstone
- Count tokens BEFORE processing a PDF upload
- If PDF is too large → reject with clear error message
- Show estimated cost to user before they submit

### Batches API — when I'd use it
- Bulk processing: user uploads 50 PDFs → process overnight at 50% cost
- Running evals: testing 100 prompt variations without paying full price
- NOT for real-time user interactions — those need streaming

### Decision: real-time vs batch
Real-time (streaming): user is waiting, needs response now
Batch: background job, user doesn't need answer immediately
→ My capstone uses real-time for Q&A, batch would be for bulk ingestion