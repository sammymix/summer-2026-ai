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