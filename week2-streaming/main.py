import base64
import os
import sys
from pathlib import Path

# Add repo root so the top-level modules/ namespace package (conversation_store,
# pricing) is importable alongside week2-streaming/modules/.
sys.path.append(str(Path(__file__).parent.parent))

import anthropic
from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from modules.api_client import APIClient, APIError
from modules.conversation_store import ConversationStore
from modules.document_store import DocumentStore
from modules.prompt_registry import PromptRegistry
from modules.streaming_tool_loop import stream_with_tools
from modules.tool_assistant import TOOL_FUNCTIONS, TOOLS

MODEL = "claude-sonnet-4-5"
PROMPT_NAME = "startup_advisor"
DEFAULT_SYSTEM = "You are a helpful assistant. Be direct and concise."

_MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
_MAX_TOKEN_ESTIMATE = 50_000
_DOC_SYSTEM = (
    "You are a helpful assistant. Answer questions about the provided document "
    "accurately and concisely. Base your answers only on the document content."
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

api_client = APIClient(model=MODEL)
async_client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
registry = PromptRegistry()
document_store = DocumentStore()
conv_store = ConversationStore()


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []
    system: str | None = None
    session_id: int | None = None


class DocChatRequest(BaseModel):
    message: str
    history: list[dict] = []
    session_id: int | None = None


# Not wired to any route — /chat and /documents/{id}/chat both use
# _sse_generator_tools() below (see CLAUDE.md architecture decisions). Kept
# intentionally as the simpler "before tool use" reference implementation:
# sync generator, APIClient.stream() directly, no tool loop. If this stops
# being useful as a reference, delete it rather than let it silently rot —
# don't let a route start calling it again without updating that same note.
def _sse_generator(
    system: str,
    messages: list[dict],
    *,
    session_id: int | None = None,
    persist_conv: ConversationStore | None = None,
    user_message_text: str | None = None,
):
    if persist_conv is not None:
        if session_id is None:
            session_id = persist_conv.create_session(system)
            yield f"data: [SESSION] {session_id}\n\n"
        if user_message_text is not None:
            persist_conv.add_message(session_id, "user", user_message_text, 0, 0)

    assistant_chunks: list[str] = []
    usage_event: dict | None = None

    try:
        for event in api_client.stream(system=system, messages=messages):
            if isinstance(event, dict):
                inp = event.get("input_tokens", 0)
                out = event.get("output_tokens", 0)
                usage_event = event
                yield f"data: [USAGE] {inp},{out}\n\n"
            else:
                assistant_chunks.append(event)
                yield f"data: {event}\n\n"
    except APIError as exc:
        yield f"data: [ERROR] {exc.message}\n\n"
        return

    if persist_conv is not None and session_id is not None and usage_event is not None:
        persist_conv.add_message(
            session_id,
            "assistant",
            "".join(assistant_chunks),
            usage_event.get("input_tokens", 0),
            usage_event.get("output_tokens", 0),
        )

    yield "data: [DONE]\n\n"


async def _sse_generator_tools(
    system: str,
    messages: list[dict],
    *,
    session_id: int | None = None,
    persist_conv: ConversationStore | None = None,
    user_message_text: str | None = None,
    document_id: int | None = None,
):
    if persist_conv is not None:
        if session_id is None:
            session_id = persist_conv.create_session(system, document_id)
            yield f"data: [SESSION] {session_id}\n\n"
        if user_message_text is not None:
            persist_conv.add_message(session_id, "user", user_message_text, 0, 0)

    system_block = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]

    assistant_chunks: list[str] = []
    usage_inp = 0
    usage_out = 0

    async for event in stream_with_tools(
        async_client,
        messages,
        system_block,
        tools=TOOLS,
        tool_functions=TOOL_FUNCTIONS,
        model=MODEL,
    ):
        # Strip the "data: " prefix and "\n\n" suffix to inspect the payload
        payload = event[6:-2]

        if payload.startswith("[USAGE] "):
            parts = payload[len("[USAGE] "):]
            try:
                inp_str, out_str = parts.split(",")
                usage_inp = int(inp_str)
                usage_out = int(out_str)
            except ValueError:
                pass
            yield event

        elif payload == "[DONE]":
            if persist_conv is not None and session_id is not None:
                persist_conv.add_message(
                    session_id,
                    "assistant",
                    "".join(assistant_chunks),
                    usage_inp,
                    usage_out,
                )
            yield event

        elif payload.startswith("["):
            # [ERROR], [TOOL_USE], [TOOL_RESULT] — pass through, no persistence
            yield event

        else:
            # Text token — collect for persistence, pass through to client
            assistant_chunks.append(payload)
            yield event


@app.get("/")
async def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/health")
async def health():
    return {"status": "ok", "model": MODEL}


@app.get("/prompt/active")
async def get_active_prompt():
    prompt = registry.get_active(PROMPT_NAME)
    return {
        "name": prompt["name"],
        "version": prompt["version"],
        "notes": prompt.get("notes", ""),
        "created_at": prompt["created_at"],
    }


@app.post("/prompt/rollback")
async def rollback_prompt():
    try:
        previous = registry.rollback(PROMPT_NAME)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "rolled_back_to": previous["version"],
        "name": previous["name"],
        "created_at": previous["created_at"],
    }


@app.post("/documents/upload", status_code=201)
async def upload_document(file: UploadFile = File(...)):
    file_bytes = await file.read()

    if len(file_bytes) > _MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {_MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )

    token_estimate = int((len(file_bytes) / 1000) * 1.5)
    if token_estimate > _MAX_TOKEN_ESTIMATE:
        raise HTTPException(
            status_code=422,
            detail=f"Document too long (~{token_estimate} tokens). Maximum is {_MAX_TOKEN_ESTIMATE} tokens (~50 pages).",
        )

    try:
        doc_id = document_store.save_document(file.filename or "upload.pdf", file_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    doc = document_store.get_document(doc_id)
    return {
        "document_id": doc["id"],
        "filename": doc["filename"],
        "pages_estimated": doc["pages_estimated"],
        "token_estimate": doc["token_estimate"],
    }


@app.get("/documents")
async def list_documents():
    return {"documents": document_store.list_documents()}


@app.delete("/documents/{document_id}", status_code=204)
async def delete_document(document_id: int):
    try:
        document_store.delete_document(document_id)
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Document {document_id} not found.")
    return Response(status_code=204)


@app.post("/documents/{document_id}/chat")
async def document_chat(document_id: int, req: DocChatRequest):
    try:
        doc = document_store.get_document(document_id)
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Document {document_id} not found.")

    try:
        with open(doc["file_path"], "rb") as f:
            pdf_bytes = f.read()
    except (FileNotFoundError, OSError):
        raise HTTPException(status_code=404, detail="Document file is missing from disk. Please re-upload.")
    b64_data = base64.standard_b64encode(pdf_bytes).decode("utf-8")

    user_content = [
        {
            "type": "document",
            "source": {
                "type": "base64",
                "media_type": "application/pdf",
                "data": b64_data,
            },
            "cache_control": {"type": "ephemeral"},
        },
        {"type": "text", "text": req.message},
    ]
    messages = list(req.history) + [{"role": "user", "content": user_content}]

    return StreamingResponse(
        _sse_generator_tools(
            _DOC_SYSTEM, messages,
            session_id=req.session_id,
            persist_conv=conv_store,
            user_message_text=req.message,
            document_id=document_id,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static"), html=True), name="static")


@app.post("/chat")
async def chat(req: ChatRequest):
    if req.system is not None:
        system_text = req.system
    else:
        prompt = registry.get_active(PROMPT_NAME)
        system_text = prompt["system"]

    messages = list(req.history) + [{"role": "user", "content": req.message}]

    return StreamingResponse(
        _sse_generator_tools(
            system_text, messages,
            session_id=req.session_id,
            persist_conv=conv_store,
            user_message_text=req.message,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
