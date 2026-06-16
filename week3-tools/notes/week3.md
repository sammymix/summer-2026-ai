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