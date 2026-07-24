# Week 1 — API Fundamentals + CLI Chatbot

## Week 1, Day 1 — Environment + First API Call

### What I built
- Environment set up: Python venv, Anthropic SDK, API key via env var
- First raw API call script

### New concepts
- claude.ai (chat) vs the API (programmatic) vs Claude Code (agentic CLI) vs Cowork (desktop) — four distinct surfaces
- Tokens: ~¾ word each, billed per token on the API
- Statelessness: Claude has zero memory between API calls by default — every call starts fresh

### Bugs found
- `.total_tokens` doesn't exist on the `Usage` object — must calculate `input_tokens + output_tokens` manually

### Questions for tomorrow
[fill in]

## Week 1, Day 2 — Messages Array, System Prompts, Multi-Turn

### What I built
- Multi-turn conversation experiments (3-system-prompt comparison, temperature comparison)

### New concepts
- The `messages` array is built manually — you are Claude's memory, it has none
- System prompt shapes everything — ran the same question through 3 different personas and got 3 different answers
- `temperature=0` → deterministic/repeatable; `temperature=1` → more varied/creative

### Observed
- Input tokens accumulate every turn — watched it go from 42 → 620 tokens across 2 turns

### Questions for tomorrow
[fill in]

## Week 1, Day 3 — Claude Code + First CLAUDE.md

### What I built
- Claude Code installed and connected to the repo
- First `CLAUDE.md`

### New concepts
- `CLAUDE.md` is a correction log, not documentation — trimmed the first draft down to keep only what Claude would actually get wrong without it

### Questions for tomorrow
[fill in]

## Week 1, Day 4 — CLAUDE.md Mastery + Two-Claude Review

### What I built
- `CLAUDE.md` refined with `@file` references and subdirectory-specific files

### New concepts
- Two-Claude review pattern: one session builds, a second session reviews cold (no context from the build session) — catches things you're blind to in your own work

### Questions for tomorrow
[fill in]

## Week 1, Day 5 — Scaffold From Spec + ConversationStore

### What I built
- `modules/conversation_store.py` — SQLite-backed conversation store, 5 methods
- `tests/test_conversation_store.py` — 22 tests across 5 classes
- `scripts/demo_conversation_store.py` — runnable demo

### New concepts
- Test loop pattern: write a failing test, let Claude Code make it pass
- Conventional commit messages

### Bugs found
- `history.pop()` needed after a failed API call, otherwise the messages list stops alternating user/assistant correctly
- `git init` was missing at the start of the project — fixed and pushed to GitHub

### Questions for tomorrow
[fill in]

## Week 1, Day 6 — Token Economics + Prompt Caching

### What I built
- Cost estimation script
- Haiku vs Sonnet cost/quality comparison

### New concepts
- Output tokens cost roughly 5x input tokens — the most expensive line in any chatbot
- `max_tokens` is a hard ceiling — watched a response get cut off mid-sentence when it was set too low
- Prompt caching — `cache_read` tokens start appearing from the second turn onward

### Questions for tomorrow
[fill in]

## Week 1, Day 7 — Capstone: Full CLI Chatbot

### What I built
- `week1-project/chatbot.py` — capstone CLI chatbot: streaming, prompt caching, error handling, SQLite persistence, `/save` `/help` `/history` `/cost` `/quit` commands
- `requirements.txt` — anthropic, python-dotenv, pytest, fastapi, uvicorn
- `.gitignore` — `venv/`, `.env`, `__pycache__`, `*.db`

### Questions for tomorrow
[fill in]

## Week 1 Retrospective

### What I built (complete list)
- `api_call/api_call.py` — multi-turn CLI chatbot, token tracking
- `api_call/api_call1.py` — single-call Haiku demo
- `api_call/api_call2.py` — 4-experiment batch script
- `api_call/test_save.py` — 7 pytest tests for `/save`
- `modules/conversation_store.py` — SQLite conversation store
- `tests/test_conversation_store.py` — 22 tests across 5 classes
- `scripts/demo_conversation_store.py` — runnable demo
- `week1-project/chatbot.py` — final capstone chatbot
- `requirements.txt`, `CLAUDE.md`, `.gitignore`

### Concepts I now understand from direct experience
- The `messages` array is manual — you build memory yourself
- System prompt shapes everything — same question, 3 different personas, 3 different answers
- Input tokens accumulate every turn — saw it go 42 → 620 in 2 turns
- Output tokens cost ~5x input — most expensive line in the code
- `max_tokens` is a hard ceiling — saw a response truncate mid-sentence
- `.total_tokens` doesn't exist on `Usage` — calculate manually
- Prompt caching — `cache_read` tokens appear from turn 2 onward
- `CLAUDE.md` is a correction log, not documentation
- Two-Claude review pattern — Session A builds, Session B reviews cold
- Test loop — write a failing test, Claude Code fixes the implementation

### The most important concept from this week
[fill in]

### What Claude Code got wrong most often
- `api_call1.py` imports `load_dotenv` without calling it
- `pytest` wasn't pre-installed — needed `pip install pytest` first
- Tests in `api_call/` need `import api_call`, not `from api_call import api_call`
- `input()` mocking needs `iter([...])` with `lambda _: next(inputs)`

### Real user feedback
[fill in — Week 1 Day 7 real-user test: what confused them, what they'd use it for, what's missing]

### What I want to go deeper on in Week 2
[fill in]

### Week 1 Milestone Checklist
- [x] API calls work confidently (streaming, tool use, error handling)
- [x] CLAUDE.md under 100 lines with real corrections
- [x] ConversationStore module with 22 passing tests
- [x] Full CLI chatbot running end to end
- [x] Git repo with clean commit history
- [ ] One real person tested the chatbot — [confirm]
