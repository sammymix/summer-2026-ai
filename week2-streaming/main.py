import os
import asyncio

import anthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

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

if not os.getenv("ANTHROPIC_API_KEY"):
    raise RuntimeError("ANTHROPIC_API_KEY is not set.")

client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []
    system: str | None = None


def build_system_block(system_text: str) -> list[dict]:
    return [
        {
            "type": "text",
            "text": system_text,
            "cache_control": {"type": "ephemeral"},
        }
    ]


async def call_with_retry(messages: list[dict], system_block: list[dict], max_retries: int = 3):
    """
    Async generator that streams SSE events with retry on transient errors.
    Mirrors the Week 1 call_with_retry pattern adapted for async streaming.
    Retries cover the entire stream setup — if streaming starts and then
    fails mid-response, the error is surfaced via [ERROR] (partial retry
    is not meaningful once tokens have been sent).
    """
    last_exc = None
    for attempt in range(max_retries):
        try:
            async with client.messages.stream(
                model=MODEL,
                max_tokens=1024,
                system=system_block,
                messages=messages,
            ) as stream:
                async for token in stream.text_stream:
                    yield f"data: {token}\n\n"
                final = await stream.get_final_message()
                usage = final.usage
                inp = usage.input_tokens
                out = usage.output_tokens
                yield f"data: [USAGE] {inp},{out}\n\n"
                yield "data: [DONE]\n\n"
            return
        except anthropic.RateLimitError as e:
            last_exc = e
            if attempt < max_retries - 1:
                wait = 2 ** attempt
                await asyncio.sleep(wait)
        except anthropic.APIStatusError as e:
            if e.status_code == 529:
                last_exc = e
                if attempt < max_retries - 1:
                    wait = 2 ** attempt
                    await asyncio.sleep(wait)
            else:
                yield f"data: [ERROR] {str(e)}\n\n"
                return
        except (anthropic.APIConnectionError, anthropic.APITimeoutError) as e:
            last_exc = e
            if attempt < max_retries - 1:
                wait = 2 ** attempt
                await asyncio.sleep(wait)
        except Exception as e:
            yield f"data: [ERROR] {str(e)}\n\n"
            return

    yield f"data: [ERROR] API call failed after {max_retries} retries: {last_exc}\n\n"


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
    system_block = build_system_block(system_text)
    messages = list(req.history) + [{"role": "user", "content": req.message}]

    return StreamingResponse(
        call_with_retry(messages, system_block),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
