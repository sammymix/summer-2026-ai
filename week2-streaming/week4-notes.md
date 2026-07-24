# Week 4 — MCP + Document Q&A Capstone

(Capstone code lives in `week2-streaming/` rather than its own `week4-*/` directory — it's an extension of the Week 2 server. See `week2-streaming/DOC_QA_SPEC.md`.)

## Week 4, Day 1 — MCP: Connecting Claude Code to Live Data

### What I built
- SQLite MCP server connected to `data/conversations.db` — read-only
- GitHub MCP server connected to this repo — read access only

### New concepts
- Two separate "tool" systems now exist:
  1. API-level tools (Week 3) — `calculate`, `read_file`, `web_search`, `get_current_time`, invoked by Claude *during my application's API calls* (`modules/tool_assistant.py`)
  2. MCP servers (today) — SQLite, GitHub, invoked by *Claude Code* during my development sessions, not during any API call my application makes
- MCP servers vs MCP clients: a server exposes data/actions over the protocol ("here's a SQLite database, query it"); Claude Code is the client that connects to it
- MCP's three primitives: Resources (data Claude can read), Tools (actions Claude can take), Prompts (reusable templates the server exposes) — same names as Week 3's tool-use concepts, entirely separate systems
- Skills vs MCP: if it's static enough to write in a doc, it's a Skill; if it depends on current state, it's MCP

### Read-only boundary test result
Verified — attempting to insert a row into the `sessions` table via the SQLite MCP connection was rejected, confirming read-only scoping.

### Security pattern, restated
Week 3: never let Claude generate a string that reaches `eval()`. Week 4: never connect an MCP server with more access than the specific task needs — read-only by default, write access only when explicitly justified.

### Open question (resolved during Day 2's audit)
Does the document Q&A capstone need MCP at runtime, or is MCP purely dev-time tooling? Answer: purely dev-time — MCP servers are Claude Code (CLI) tooling, separate from `modules/tool_assistant.py`'s runtime tools, and are not used at application runtime.

## Week 4, Day 2 — Capstone Audit: What Exists vs. What's Missing

### What I built
[fill in — detailed PASS/GAP table wasn't captured; see Day 3-4 for what the audit found and what got closed]

### Questions for tomorrow
[fill in]

## Week 4, Day 3-4 — Close the Gaps: Tool-Use Integration + Multi-Document Support

### What I built
- Unified `/documents/{document_id}/chat` onto `stream_with_tools()` (it was previously on the old non-tool streaming path from Week 2 Day 6) — now matches `/chat`'s architecture exactly
- Document content included as a document content block (with `cache_control: ephemeral`) in the first user message, alongside the question
- Tools (`calculate`, etc.) available *during* a document conversation — e.g. "what's 15% of the revenue figure on page 3?" gets a real computed answer
- Multi-document support and a persistent document library in the frontend (uploads no longer lost on refresh)
- `document_id` added to `ConversationStore` sessions; `get_sessions_for_document`

### New concepts
- Prompt caching as the cost lever for multi-turn document conversations: encode the PDF once with `cache_control: ephemeral`, every subsequent turn reads from cache instead of re-ingesting the full file — roughly a 10x cut in input token cost
- Client is the source of truth for conversation history; the DB is audit-only, never replayed into a live Claude call

### Questions for tomorrow
[fill in]

## Week 4, Day 5 — Two-Claude Review + Fix Findings

### What I built
Cold review (two-Claude pattern) of the document Q&A + multi-document feature found 12 issues, all fixed before shipping:
- Path traversal bug in filename handling
- XSS vector via `marked.parse()` without sanitization
- Orphaned DB row on failed file writes
- `clearBtn`/session state mismatch
- Missing-file 500 error not handled cleanly
- (plus 7 additional findings from the same pass)

### Questions for tomorrow
[fill in]

## Week 4, Day 6 — Ship Locally + Real User Test

### What confused them
[fill in]

### What they'd use it for
[fill in]

### What's missing
[fill in]

### Top issues fixed based on feedback
[fill in]

## Capstone architecture snapshot (as shipped)

- **Streaming, two paths, one SSE contract**: `/chat` (general, sync generator) and `/documents/{id}/chat` (async `stream_with_tools`, up to 5 tool-use rounds, `max_rounds` guard) both emit the same sentinels — `[TOOL_USE]`, `[TOOL_RESULT]`, `[USAGE]`, `[DONE]` — so the frontend handles them identically.
- **Storage, two narrow SQLite stores, no joins**: `ConversationStore` (sessions, messages, token counts, cost estimates, `document_id`) and `DocumentStore` (document metadata, file paths, token estimates; files on disk in `data/uploads/`).
- **Frontend**: vanilla JS, `fetch` + `ReadableStream` (not `EventSource` — it doesn't support POST). Tool activity renders as a live "Using {tool_name}..." indicator. Cost estimate updates after each turn from `[USAGE]`.
- **Security pipeline**: PreToolUse hook blocks `eval`/`exec`/`compile` at the file-write level; a read-only subagent reviews tool definitions for description quality, schema alignment, and error handling before merge.
- **Deliberate tradeoffs**: heuristic token estimation (`bytes / 1000 * 1.5`, no PDF parsing library needed); no auth (single-user local, explicitly out of scope); client-side session state; AST-only calculator (no `eval`); 60s streaming timeout (accommodates web search + multi-round tools).
- Roughly 70% of the capstone was infrastructure already built in Weeks 1-3 (`ConversationStore`, token tracking, `APIClient`, streaming backend, tool loop, hooks/subagent review pipeline) — Week 4 was mostly integration and gap-closing, not new building.

## Week 4, Day 7 — Full Month 1 Retrospective

### What I set out to do
13 weeks, 650+ hours, three skills mastered. Month 1 specifically: master Claude and the Anthropic API, ship a working AI SaaS, be ready to build agents in July.

### What actually built this week (file by file)
- `.mcp.json` — GitHub MCP server config (`${GITHUB_PAT}`)
- `modules/pricing.py` — single source of truth for token prices
- Document Q&A unified with the tool-use path, document library, security fixes (see above)

(Weeks 1-3 file lists are in their own `weekN-notes.md` retrospectives.)

### How the plan changed and why
Original Week 4 assumption: Hooks (1 day) + Subagents (1 day) + MCP (1 day) + Capstone (3 days). What actually happened: hooks and subagents got pulled forward into Week 3 Day 4, because tool safety needed them immediately, not because the plan said to. That made Week 4 shorter — mostly integration and polish, not new building. Actual shape: MCP (1 day) + Capstone audit (1 day) + Gap closure (3 days) + Review + ship (2 days).

The capstone audit found ~70% of the capstone was already built across Weeks 2-3. The real gaps were: `/documents/{id}/chat` still on the old non-tool path, no prompt caching on the document block, no `document_id` in `ConversationStore` sessions, no document library in the frontend, and a clear-document/history mismatch. None of these were "build from scratch" work — they were integration and correctness gaps in existing code.

### The Incompatibility 3 correction (Week 3 Day 6, resolved this month)
A system review claimed `ConversationStore` needed urgent changes to handle `tool_use`/`tool_result` blocks, framed as a bug that would cause API errors. Code tracing proved the DB has no replay path into live Claude calls. The finding was retracted. Lesson: don't build fixes for problems you haven't verified with an actual code trace — a convincing-sounding finding backed by inference isn't the same as one backed by a grep.

### The numbers
- Weeks completed: 4 of 13
- Days completed: 28
- Projects shipped: 2 (Week 1 CLI chatbot, Week 4 document Q&A)
- Modules built: 8 importable modules in `modules/`
- Tests written: 90+ across 5 test files
- Real user tests: 3 (Week 2 Day 7, Week 3 Day 7, Week 4 Day 6)
- Review sessions: 6 (two-Claude pattern applied 6 times)
- Bugs caught by hook: [fill in]
- Bugs caught by subagent review: 12 findings in the Day 5 capstone review
- API calls made: [fill in — check console.anthropic.com]
- Approximate cost: [fill in — check console.anthropic.com]

### The most important thing (Month 1, one sentence)
[fill in]

### Final commits
```bash
git add -A
git commit -m "docs: Month 1 complete — full retrospective, bridge to Month 2"
git tag -a month1-complete \
  -m "Month 1 complete: Claude API, tool use, MCP, document Q&A capstone"
git push origin main --tags
```
