# Stack

## Language & Runtime
| Tool | Version | Role |
|------|---------|------|
| Python | 3.11.9 | Primary language |
| pyenv | — | Python version manager (see `.python-version`) |
| venv | stdlib | Virtual environment |

## Anthropic / AI
| Tool | Version | Role |
|------|---------|------|
| anthropic SDK | 0.105.2 | Anthropic API client — all Claude calls go through `APIClient`, never the SDK directly |
| claude-sonnet-4-5 | — | Primary generation model (week2 server, evals) |
| claude-haiku-4-5-20251001 | — | Eval scoring judge only — never use Sonnet for scoring |

## Web Framework (week2)
| Tool | Version | Role |
|------|---------|------|
| FastAPI | 0.136.3 | HTTP API framework |
| Uvicorn | 0.49.0 | ASGI server |
| Starlette | 1.3.0 | Underlying ASGI toolkit (StreamingResponse, StaticFiles) |
| Pydantic | 2.13.4 | Request/response validation |

## Streaming
| Protocol | Implementation | Role |
|----------|---------------|------|
| SSE (Server-Sent Events) | `StreamingResponse` + sync generator | Streams tokens from Claude to the browser |
| `text/event-stream` | FastAPI media type | Wire format: `data: {token}\n\n` |

## Storage
| Tool | Version | Role |
|------|---------|------|
| SQLite | stdlib (sqlite3) | Conversation and message persistence (`ConversationStore`) |
| JSON file | stdlib | Prompt versioning storage (`PromptRegistry` → `data/prompts.json`) |
| fcntl | stdlib (Unix-only) | Cross-process file locking for PromptRegistry |

## HTTP / Networking
| Tool | Version | Role |
|------|---------|------|
| httpx | 0.28.1 | HTTP client used internally by the Anthropic SDK |
| httpcore | 1.0.9 | Low-level HTTP transport |
| certifi | 2026.5.20 | TLS certificate bundle |

## Testing
| Tool | Version | Role |
|------|---------|------|
| pytest | 9.0.3 | Test runner |
| monkeypatch | pytest built-in | Patching SDK clients, builtins, datetime |

## Frontend (week2)
| Tool | Version | Role |
|------|---------|------|
| Vanilla HTML/CSS/JS | — | Chat UI (`static/index.html`) — no framework |
| EventSource API | browser built-in | Consumes SSE stream from `/chat` endpoint |

## Dev Environment
| Tool | Role |
|------|------|
| python-dotenv | Loads `ANTHROPIC_API_KEY` from `.env` in week1 scripts |
| pip freeze | Dependency pinning (`requirements.txt`) |
| ANTHROPIC_API_KEY | Environment variable — never hardcoded |

## Pricing reference (Claude Sonnet 4.5 / week2)
| Token type | Rate |
|-----------|------|
| Input | $3.00 / 1M tokens |
| Output | $15.00 / 1M tokens |
| Cache write | $3.75 / 1M tokens |
| Cache read | $0.30 / 1M tokens |

Source of truth: `modules/pricing.py` and `week2-streaming/modules/pricing.py` (keep in sync).
