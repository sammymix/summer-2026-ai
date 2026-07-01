## Week 3, Day 1

### The tool loop in my own words
[write it without looking back — test your understanding]

### Why descriptions matter more than names
[one example from today where description specificity changed behavior]

### tool_choice modes
- "auto"  → 
- "tool"  → 
- "none"  → (you didn't test this — what would it do?)

### Security lesson
Why is eval() dangerous with LLM-generated input specifically?
(Hint: think about what happens if a user's message influences 
 the expression Claude generates)

### How this connects to my capstones
- July capstone (research assistant): needs tools for 
  [web search, file read, ...]
- Week 4 capstone (document Q&A): does it need tools? 
  Why or why not?

## Week 3, Day 2

### Server-side vs client-side tools
- Server-side (web_search): Anthropic executes it. My code never 
  sees a tool_use/tool_result cycle for this tool.
- Client-side (read_file, calculate): I execute it. Full loop applies.
- When would I want each for my capstones?

### The sandbox pattern
Why resolve() + is_relative_to() and not string checking on "../"?
[explain the bypass that string checking misses]

### Parallel vs sequential tool calls
- When did Claude call tools in parallel vs sequentially today?
- What determined which pattern happened?

### Tool results inflating context
- After 4 turns in research_assistant.py, how many tokens 
  were in the conversation? 
- How does this compound the Week 2 context-accumulation problem?

### Connects to capstones
- July research assistant: needs web_search (server-side) + 
  file writing (client-side) for the report
- What new tool would I need to build vs use Anthropic's built-in?

## Day 3

### Structured output via forced tool use
- Old way (Week 2): generate text → hope it's JSON → `json.loads()` → sometimes crashes on malformed output or extra explanation text
- New way: define a tool schema → `tool_choice={"type": "tool", "name": ...}` → `response.content[0].input` is already a Python dict, SDK-parsed, guaranteed to match the schema
- When would I still want free text instead of forced tool use? When the output is narrative or doesn't have a predictable schema — e.g. "summarise this document" or "explain this error". Forced tool use is only worth it when you need a machine-readable dict with known keys.

### Exact-match evals vs LLM-judge evals
- Week 2 prompt evals: fuzzy scoring (0–1), need Haiku as a judge, expensive to run, results vary slightly each time
- Today's tool evals: exact/partial dict match, no judge needed, deterministic pass/fail, free to run (one small API call per case)
- Why is tool-calling eval cheaper AND more reliable? Because the question is binary — did Claude call tool X with arg Y? — not a judgment call. You're testing your tool descriptions, not Claude's prose quality. The answer is in `response.content[0].type` and `.input`, not in a subjective score.

### The three failure modes
1. **Wrong tool called** (`WRONG_TOOL`) → fix: sharpen descriptions so each tool has a unique, non-overlapping use case. Add "do NOT use for..." clauses.
2. **Right tool, wrong args** (`WRONG_ARGS`) → fix: add concrete examples to `input_schema` descriptions. Be explicit about format (IANA timezone name, not "New York"; Python operator `**` not `^`).
3. **Tool itself fails** → fix: tool functions must NEVER raise — always return error strings. The error becomes a `tool_result` that Claude can read and reason about.

### Observing recovery
In scenario 4 (`tool_failures_demo`), Claude called `read_file_safe` twice in a single conversation:
- **API call #1**: requested `read_file_safe("sandbox/does_not_exist.txt")` → received error string
- **API call #2**: on its own, requested `read_file_safe("sandbox/project_notes.txt")` → also failed (path issue — see below)
- **API call #3**: explained both failures to the user

The recovery pattern worked — two distinct tool calls, Claude adjusted its plan based on the first failure. The second call also failed, but for a different reason: Claude passed `"sandbox/project_notes.txt"` literally from the user's message, which the tool resolved as `SANDBOX_DIR/sandbox/project_notes.txt` (double-nested path). This is real signal: the tool description was ambiguous about what format filepath should take. Needed to say "pass only the filename, e.g. `project_notes.txt`, not a path that includes the sandbox prefix."

### Ambiguous eval cases — what Claude actually did
- `"What's 10 past 3 in 24-hour format?"` → answered from knowledge (no tool). Correct and sensible.
- `"Is the stock market open right now in New York?"` → called `get_current_time(timezone="America/New_York")`. Reasonable — it checked the current EST hour, then reasoned about market hours from general knowledge. Neither a bug nor a requirement; just an interesting choice.

### Connects to capstones
- **Week 4 document Q&A**: anywhere I'm currently `json.loads()`-ing Claude's response to extract entities, metadata, or structured fields from documents, I can replace that with a forced tool call. Zero parse errors, schema guaranteed.
- **July agentic capstone**: every tool needs the "never raise, always return error string" treatment. The system prompt instruction "do not retry the same tool more than once" is the minimum viable guard against infinite loops — every multi-tool agent needs this or something stricter (like the `max_rounds` pattern from Day 6).

## Week 3, Day 6 — Streaming + Tools Architecture

### The gap problem
[explain in your own words: what happens to the user's screen 
during tool execution, and how [TOOL_USE]/[TOOL_RESULT] events 
solve it]

### Multi-round streaming
How many "rounds" (separate async with client.messages.stream() 
blocks) did conversation 2 actually take? What determined this 
— was it predictable from the question alone?

### Cumulative usage tracking
Why can't you just use the LAST round's usage numbers for 
the [USAGE] event? What would be wrong with that?

### max_rounds as a safety valve
What's a realistic scenario where Claude might loop on tool 
calls without converging? (Think about what could happen 
if a tool's error message itself confuses Claude into 
retrying with slightly different arguments, repeatedly)

### Frontend implications (preview for Day 7)
Based on [TOOL_USE]/[TOOL_RESULT] events you saw today, 
sketch (in words, not code) what the chat UI should show 
while a tool is running. What's the minimum viable indicator?

### System review findings from this morning
[paste the key findings about sync/async mismatch and what 
needs to change in main.py tomorrow]

## Week 3 Retrospective

### What I built (complete list)
- Day 1: tool_loop_demo.py, multi_tool_demo.py — basic tool loop, 
  tool_choice control, safe calculate() via AST (never eval)
- Day 2: web_search_demo.py (server-side), file_tools_demo.py 
  (sandboxed, client-side), research_assistant.py (4 tools combined)
- Day 3: structured_extraction.py (forced tool_choice for JSON), 
  tool_eval_suite.py (exact-match evals), tool_failures_demo.py 
  (graceful degradation)
- Day 4: .claude/hooks/check_dangerous_patterns.py, 
  .claude/agents/tool-reviewer.md — automated safety review
- Day 5: modules/tool_assistant.py consolidated, 35+ tests, 
  adversarial calculate() regression suite
- Day 6: modules/streaming_tool_loop.py, system review caught 
  and corrected a path bug and a misdiagnosed persistence issue
- Day 7: tool support live in /chat, [TOOL_USE]/[TOOL_RESULT] 
  UI, real user test

### Concepts I now understand from direct experience
- The tool loop: tool_use → execute → tool_result → continue
- Server-side vs client-side tools (web_search vs read_file)
- Why eval() must never touch LLM-generated strings — and the 
  AST-walking pattern that replaces it safely
- Structured output via forced tool_choice (no more json.loads gambling)
- Exact-match tool evals vs fuzzy LLM-judge evals
- Hooks (certain, fast, no judgment) vs subagents (judgment, 
  slower) as complementary review layers
- The streaming+tools architecture gap and how SSE event types 
  bridge it
- The cost of getting a "finding" wrong, and the discipline of 
  verifying with actual code traces before accepting a claim 
  (Incompatibility 3)

### The most important thing I learned this week
[one honest sentence]

### What Claude Code or I got wrong this week, and the fix
- SANDBOX_DIR was CWD-relative, broke when imported from a 
  different working directory — fixed to __file__-relative
- A system review claimed a persistence bug that didn't actually 
  exist (DB has no replay path) — traced and corrected before 
  building an unnecessary fix
- [anything else from the week]

### Real user feedback
- Did they notice the tool indicator?
- Any sign they expected tool results to be "remembered"?
- What's missing for them?

### Architecture decisions made and why
- Tool results stay server-side internal, never persisted as 
  structured data, never sent to client as structured data — 
  because current tools are stateless and re-callable
- Revisit this if: a tool is added whose result needs to persist 
  across conversation turns without re-calling it

### What I want to understand better before Month 2 (Agentic AI)

## Week 4, Day 1 — MCP Notes

### Two separate "tool" systems I now have
1. API-level tools (Week 3) — invoked by Claude during MY 
   application's API calls
2. MCP servers (today) — invoked by Claude Code during MY 
   development sessions

### Read-only boundary test result
[what happened when you tested the write rejection]

### Open question for Day 2
Does the document Q&A capstone need MCP at runtime, or is 
MCP purely dev-time tooling for me? (Likely answer: purely 
dev-time — confirm during Day 2's audit)

12:36 PMClaude responded: Product DescriptionProduct Description
Document Q&A Assistant — June 2026 Capstone
A streaming FastAPI application that lets users upload PDFs and ask questions about them in real time, with Claude as the reasoning engine and a full tool-use layer available during document conversations.

What it does
Users upload a PDF through a browser UI. The assistant reads the document and answers questions about it — streaming responses token by token so the interface feels live rather than frozen. Tools like calculate are available during document conversations, so questions like "what is 15% of the revenue figure on page 3?" get a real computed answer, not an approximation. A persistent document library lets users switch between previously uploaded files without re-uploading.

How it's built
Streaming architecture — two deliberate paths:
The backend uses two separate SSE generators depending on the request type:
/chat (general)           → synchronous generator
                            simpler, thread-pooled by Starlette

/documents/{id}/chat      → async generator (stream_with_tools)
                            supports up to 5 tool-use rounds per turn
                            guarded against infinite loops via max_rounds
Both emit the same SSE sentinel format so the frontend handles them identically: [TOOL_USE], [TOOL_RESULT], [USAGE], [DONE].
Prompt caching — the cost lever:
On the first message to a document, the server base64-encodes the PDF and attaches it as an Anthropic document block with cache_control: ephemeral. On every subsequent turn in the same conversation, Claude reads from the prompt cache instead of re-ingesting the full file — cutting input token costs roughly 10x for multi-turn document conversations.
Storage — two narrow SQLite stores:
ConversationStore   → sessions, messages, token counts, cost estimates
                      includes document_id column for associating 
                      conversations with specific documents

DocumentStore       → document metadata, file paths, token estimates
                      files stored on disk in data/uploads/
Schemas are kept narrow with no joins between the two stores. The client is the source of truth for conversation history (resent on every request); the DB is audit-only and never replayed into a live API call.
Frontend — zero framework overhead:
Vanilla JavaScript with fetch + ReadableStream (not EventSource, which doesn't support POST). The SSE parser handles plain text tokens and named sentinels in a single loop. Tool activity renders as a live 🔧 Using {tool_name}... indicator that appears and disappears within the stream. A live cost estimate updates after each turn from the [USAGE] event.
Security review pipeline:
A PreToolUse Claude Code hook blocks eval(), exec(), and compile() from being written into tool-related Python files — enforced at the file-write level, not by convention. A read-only subagent reviews all tool definitions for description quality, schema alignment, and error handling before any tool is merged.

Deliberate tradeoffs
DecisionWhat was chosenWhyToken estimationHeuristic: bytes / 1000 * 1.5No PDF parsing library needed; accurate enough for upload-time rejectionAuthenticationNoneSingle-user local environment — explicitly out of scopeSession stateClient-side (history resent each turn)Simpler, stateless server; DB is audit log not replay sourceCalculator toolAST-only, no eval()Clean security boundary; enforced by pre-commit hookDocument historyClient resends plain text pairs onlyTool results are stateless and re-callable; structured history deferred until neededStreaming timeout60 secondsAccommodates web search and multi-round tool calls

What was built across Month 1 to get here
This capstone reused roughly 70% of infrastructure built across Weeks 1-3 rather than being built from scratch:
Week 1  → ConversationStore, token tracking, error handling patterns
Week 2  → FastAPI streaming backend, DocumentStore, prompt versioning
Week 3  → Tool loop (stream_with_tools), structured extraction, 
          automated review pipeline (hooks + subagents)
Week 4  → MCP integration (dev tooling), unified doc Q&A with 
          tool support, document library, security fixes from 
          two-Claude review
The two-Claude cold review in Week 4 Day 5 caught 12 findings including a path traversal bug in filename handling, an XSS vector via marked.parse() without sanitization, and an orphaned DB row on failed file writes — all fixed before shipping.

Real user feedback (Day 6)
(fill in after the user test)

What confused them:
What they'd use it for:
What's missing:
Top issues fixed based on feedback:
-


# Month 1 Complete — Full Retrospective
June 2026

---

## What I set out to do

The original plan: 13 weeks, 650+ hours, three skills mastered.
Month 1 specifically: master Claude and the Anthropic API,
ship a working AI SaaS, be ready to build agents in July.

---

## What I actually built (file by file)

### Week 1 — CLI Chatbot + Foundations
- api_call/api_call.py          — multi-turn CLI chatbot, token tracking
- api_call/api_call1.py         — single-call Haiku demo
- api_call/api_call2.py         — 4-batch experiment script
- api_call/test_save.py         — 7 pytest tests for /save command
- week1-project/chatbot.py      — Week 1 capstone CLI chatbot with
                                  streaming, error handling, SQLite,
                                  /save /help /history /cost /quit commands
- modules/conversation_store.py — SQLite session/message logger
                                  with cost estimation

### Week 2 — Streaming FastAPI Backend
- week2-streaming/main.py           — FastAPI: SSE streaming, document Q&A,
                                      prompt registry, conversation persistence
- week2-streaming/modules/
  api_client.py                     — production Anthropic wrapper:
                                      complete(), stream(), complete_with_tools(),
                                      retry + jitter + backoff
  prompt_registry.py                — versioned prompt store, rollback
  prompt_evaluator.py               — Haiku-as-judge eval loop
  document_store.py                 — SQLite PDF metadata + file storage
- week2-streaming/static/index.html — streaming chat UI, document upload,
                                      tool indicators, cost tracker
- scripts/run_evals.py              — prompt comparison eval runner

### Week 3 — Tool Use System
- week3-tools/                  — 8 demo/exploration scripts
- modules/tool_assistant.py     — 5 tools, TOOLS schemas, TOOL_FUNCTIONS,
                                  run_conversation(), extract_structured(),
                                  _process_tool_use_blocks() (pure logic,
                                  separable for testing)
- modules/streaming_tool_loop.py — async multi-round SSE generator,
                                   [TOOL_USE]/[TOOL_RESULT] events,
                                   max_rounds guard, cumulative usage
- tests/test_tool_assistant.py  — 54 tests including adversarial
                                  calculate() regression suite
- .claude/hooks/
  check_dangerous_patterns.py   — PreToolUse hook blocking eval/exec/
                                  compile in guarded paths
- .claude/agents/tool-reviewer.md — read-only subagent for tool
                                    definition review

### Week 4 — MCP + Capstone
- .mcp.json                     — GitHub MCP server config (${GITHUB_PAT})
- modules/pricing.py            — single source of truth for token prices
- [June capstone complete]      — document Q&A unified with tool-use path,
                                  document library, security fixes

---

## How the plan changed and why

### What the original Week 4 assumed
Hooks (1 day) + Subagents (1 day) + MCP (1 day) + Capstone (3 days)

### What actually happened
Hooks and subagents were built in Week 3 Day 4 — not because 
the plan said to, but because tool safety needed them immediately. 
A PreToolUse hook blocking eval() was the right tool for that 
moment. The two-Claude subagent review caught real bugs in tool 
definitions. Pulling them forward made the capstone Week 4 
shorter — it was mostly integration and polish, not new building.

Week 4 compressed to: MCP (1 day) + Capstone audit (1 day) + 
Gap closure (3 days) + Review + ship (2 days).

### What the capstone audit found
~70% of the capstone was already built across Weeks 2-3.
The real gaps were:
- /documents/{id}/chat on the old non-tool path
- No prompt caching on the document block
- No document_id in ConversationStore sessions
- No document library in the frontend (uploads lost on refresh)
- Clear-document/history mismatch

None of these were part of the original "build from scratch" 
capstone plan — they were integration and correctness gaps in 
existing code. This is what real product work looks like: 
more often integration than invention.

### The Incompatibility 3 correction (Week 3 Day 6)
A system review claimed ConversationStore needed urgent changes 
to handle tool_use/tool_result blocks — framed as a bug that 
would cause API errors. Code tracing proved the DB has no replay 
path into live Claude calls. The finding was retracted.

Lesson: don't build fixes for problems you haven't verified 
with actual code traces. A convincing-sounding finding backed 
by inference is not the same as a finding backed by a grep.

---

## The concepts I now understand from direct experience

### API layer
- messages array is manual — you build memory, Claude has none
- system prompt shapes everything — same question, three personas,
  three completely different answers
- input tokens accumulate every turn — saw it go 42 → 620 in 2 turns
- output tokens cost 5x input — most expensive line in any chatbot
- max_tokens is a hard ceiling — saw response truncate mid-sentence
- prompt caching — saw cache_read tokens appear from turn 2 onward
- total_tokens doesn't exist on Usage — calculate manually

### Production patterns
- CLAUDE.md is a correction log, not documentation
- every line earns its place: "would Claude get this wrong without it?"
- @file references keep CLAUDE.md lean and accurate
- Known mistakes section compounds value all summer

### Tool use
- tool loop: tool_use → execute → tool_result → continue
- server-side vs client-side tools (web_search vs read_file)
- eval() must never touch LLM-generated strings — AST-walking replaces it
- structured output via forced tool_choice = no more json.loads gambling
- exact-match tool evals vs fuzzy LLM-judge evals — different questions
- hooks (certain, fast) vs subagents (judgment, slower) — complementary
- streaming + tools: [TOOL_USE]/[TOOL_RESULT] bridge the silent gap
- tool results must be error strings, never exceptions

### Process
- verify before trusting — Incompatibility 3 was wrong
- two-Claude review catches what you're blind to every time
- systems beat prompts: CLAUDE.md + hook + subagent + human = 
  four layers, each catching different things
- the DB is audit-only: confirmed via code trace, not assumption

---

## The numbers
Weeks completed:     4 of 13

Days completed:      28

Projects shipped:    2 (Week 1 CLI chatbot, Week 4 document Q&A)

Modules built:       8 importable modules in modules/

Tests written:       90+ across 5 test files

Real user tests:     3 (Week 2 Day 7, Week 3 Day 7, Week 4 Day 6)

Review sessions:     6 (two-Claude pattern applied 6 times)

Bugs caught by hook: [fill in — how many times did the hook fire?]

Bugs caught by

subagent review:   12 findings in the Day 5 capstone review

API calls made:      [rough estimate from your Anthropic console]

Approximate cost:    [check console.anthropic.com]


The July capstone (AI research assistant that searches the web, 
reads sources, builds a knowledge base, generates a report) is 
a direct extension of Week 3's research_assistant.py — which 
already has web search, file reading, and a multi-round tool 
loop. Month 2 adds memory, RAG, multi-agent orchestration, 
and deployment on top of that foundation.

You are not starting from zero in July. You are extending 
something that already works.

---

## Final commits

```bash
git add -A
git commit -m "docs: Month 1 complete — full retrospective, bridge to Month 2"
git tag -a month1-complete \
  -m "Month 1 complete: Claude API, tool use, MCP, document Q&A capstone"
git push origin main --tags
```

---

## One sentence

[The most important thing you learned in Month 1, in one sentence.
Don't use any of these: "I learned", "I realized", "it's important".
Just the thing itself.]