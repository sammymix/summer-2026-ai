import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from modules.api_client import APIClient, APIError
from modules.prompt_registry import PromptRegistry

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-5"
PROMPT_NAME = "startup_advisor"
FALLBACK_SYSTEM = "You are a helpful startup advisor. Be direct and concise."

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_client = APIClient(model=MODEL)
registry = PromptRegistry()

# Seed a default prompt if none exists for this name yet
try:
    registry.get_active(PROMPT_NAME)
except KeyError:
    version = registry.save_prompt(
        PROMPT_NAME,
        FALLBACK_SYSTEM,
        notes="Auto-seeded default on first startup",
    )
    registry.set_active(PROMPT_NAME, version)
    logger.info("Seeded initial prompt for '%s' as %s", PROMPT_NAME, version)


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
    if req.system:
        system_text = req.system
    else:
        active = registry.get_active(PROMPT_NAME)
        system_text = active["system"]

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


@app.get("/prompt/active")
async def get_active_prompt():
    """Return the currently active prompt version for debugging."""
    active = registry.get_active(PROMPT_NAME)
    return {
        "version": active["version"],
        "name": active["name"],
        "created_at": active["created_at"],
    }


@app.post("/prompt/rollback")
async def rollback_prompt():
    """Roll the active prompt back one version. Emergency rollback button."""
    try:
        previous = registry.rollback(PROMPT_NAME)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "rolled_back_to": previous["version"],
        "name": previous["name"],
        "created_at": previous["created_at"],
    }
