import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from modules.api_client import APIClient, APIError

MODEL = "claude-sonnet-4-5"
DEFAULT_SYSTEM = (
    "You are a helpful assistant. Be direct and concise."
)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_client = APIClient(model=MODEL)


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []
    system: str | None = None


@app.get("/")
async def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/health")
async def health():
    return {"status": "ok", "model": MODEL}


app.mount("/static", StaticFiles(directory="static", html=True), name="static")


@app.post("/chat")
async def chat(req: ChatRequest):
    system_text = req.system or DEFAULT_SYSTEM
    messages = list(req.history) + [{"role": "user", "content": req.message}]

    def sse_stream():
        try:
            for item in api_client.stream(system_text, messages):
                if isinstance(item, dict):
                    yield f"data: [USAGE] {item['input_tokens']},{item['output_tokens']}\n\n"
                    yield "data: [DONE]\n\n"
                else:
                    yield f"data: {item}\n\n"
        except APIError as e:
            yield f"data: [ERROR] {e.message}\n\n"

    return StreamingResponse(
        sse_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
