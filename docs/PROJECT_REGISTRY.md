# Project registry

Every project built during the 13-week plan, in one place. Update this whenever a new week's project or capstone ships — add a row/section, don't rewrite history.

Status key: ✅ shipped · 🚧 in progress · ⬜ not started

## Index

| Week | Project | Status | Path | One-liner |
|------|---------|--------|------|-----------|
| 1 | CLI chatbot | ✅ | `week1-project/` | Multi-turn terminal chatbot on the raw Anthropic SDK, with token usage printed per turn |
| 2 | Streaming FastAPI backend | ✅ | `week2-streaming/` | SSE-streamed chat backend; foundation every later week reuses (`APIClient`, `pricing.py`) |
| 4 (capstone) | Document Q&A SaaS | ✅ | `week2-streaming/` (same app, `DOC_QA_SPEC.md`) | Upload a PDF, ask questions, streamed answers grounded in the doc |
| 3 | Research assistant (tool use) | ✅ | `week3-tools/` | Web search + file reader + SQLite tools, wired into one assistant |
| 5 | Agent patterns + capstone | ✅ | `week5-agents/` | ReAct, plan-execute, self-consistency, tree-of-thoughts, plus a Planner→Researcher→Editor pipeline capstone |
| 6 | Memory systems + capstone | ✅ | `week6-memory/` | Three-layer memory (semantic/episodic/fact) on Chroma; `PersonalAssistant` capstone |
| 7 | RAG + capstone | ✅ | `week7-rag/` | Chunking strategies, hybrid search (BM25+vector+RRF), Haiku reranker, agentic RAG; customer-support capstone |
| 8 | Multi-agent orchestration | 🚧 | `week8-orchestration/` | Worker/orchestrator pattern (WorkerDefinition, BaseWorker, OrchestratorAgent) — Day 1 done, LangGraph/CrewAI graph still ahead |
| 9 | Advanced agents + July capstone | ⬜ | — | Agentic SaaS: autonomous web research → report with citations |
| 10 | Eval + observability + GTM | ⬜ | — | Instrument Week 9 capstone, cost dashboard, 10 customer conversations |
| 11 | AWS EC2 + S3 + IAM | ⬜ | — | Deploy Month 1 capstone to a public URL |
| 12 | ECS Fargate + CI/CD | ⬜ | — | Dockerize, GitHub Actions → ECR → Fargate |
| 13 | Portfolio polish + launch | ⬜ | — | Final capstone: 3 polished, live, public products |

## Shared infrastructure (used across weeks, not tied to one)

- `modules/` — repo-root shared code: `conversation_store.py`, `pricing.py`, `streaming_tool_loop.py`, `tool_assistant.py`
- `modules/agent_utils.py` — shared agent utilities from Week 5 (`extract_tag`, `parse_action`, `detect_stuck`, token accumulation) — every agent file from Week 5 on should import from here, not redefine
- `week6-memory/embeddings.py` — shared embedding model loader, imported by Week 7's RAG store via `sys.path` injection (directory names with hyphens can't be imported as packages — see CLAUDE.md)
- `docs/stack.md`, `docs/conventions.md` — living stack + style reference
- `.claude/agents/tool-reviewer.md` — subagent used in the "write tool → review → fix" loop
- `.claude/hooks/check_dangerous_patterns.py` — PreToolUse hook blocking `eval`/`exec`/`compile`

## Known gaps (worth closing)

- Week 4's capstone (Document Q&A) lives inside `week2-streaming/` rather than its own `week4-*/` directory — intentional (it's an extension of the Week 2 server), noted in that project's README so it's not mistaken for a missing week.

### Closed

- ~~`docs/architecture.md` referenced but missing~~ — created, describes the shared-code layering and per-system data flow.
- ~~No per-project READMEs~~ — written for weeks 1, 2 (+ Week 4 capstone), 3, 5, 6, 7, grounded in the actual code.
- ~~`month2/week5-agents/` stray duplicate~~ — deleted (confirmed nothing referenced it).
- ~~`week1-project/chatbot.py` never migrated to `APIClient`~~ — migrated; also dropped the now-redundant manual retry loop since `APIClient.stream()` retries internally.
- ~~`week6-memory/memory_store.py` still exposed to the Chroma CWD-relative path bug~~ — patched to resolve to an absolute path, matching `EpisodeStore`/`FactStore`.
- `week2-streaming/main.py`'s unused `_sse_generator()` — confirmed intentional (documented in `CLAUDE.md`'s architecture decisions), left in place with a comment clarifying it's a kept reference implementation, not neglected dead code.
