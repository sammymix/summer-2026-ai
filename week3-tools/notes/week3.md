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
-