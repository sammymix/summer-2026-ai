# Week 2 — Streaming FastAPI Backend Spec

## What it does
A FastAPI backend that streams Claude responses to any HTTP client.
Foundation for the Week 2 project (streaming chat web app).

## Stack
- Python 3.11
- FastAPI + uvicorn
- anthropic SDK (streaming)
- Pydantic for request validation
- No database yet — stateless for now

## Endpoints

### POST /chat
Request body:
{
  "message": "user's message",
  "history": [{"role": "user", "content": "..."}, ...],
  "system": "optional system prompt override"
}

Response: text/event-stream
- Each chunk: "data: <token>\n\n"
- On completion: "data: [DONE]\n\n"
- On error: "data: [ERROR] message\n\n"

### GET /health
Returns: {"status": "ok", "model": "claude-sonnet-4-5"}

## Behavior
- Stream every token as it arrives from Anthropic
- Include token usage in a final event before [DONE]
- Handle API errors gracefully — stream error message, don't crash
- CORS enabled for localhost development
- System prompt cached on every call

## File structure
week2-streaming/
├── main.py        ← FastAPI app
├── SPEC.md        ← this file
└── static/        ← HTML frontend (added Day 2)