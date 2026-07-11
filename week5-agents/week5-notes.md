# Week 5 — Agent Foundations + ReAct

## Week 5, Day 1 — Agent Foundations: ReAct by Name
The ReAct loop in run_conversation() (line 398)                                             
  1. Where does Claude "think"?               
  1. THINK — client.complete_with_tools(messages=history, ...) (line ~408)                    
  Claude reads the entire conversation history and decides what to do. It either writes a     
  final answer or picks a tool and specifies what to pass into it. All reasoning happens      
  inside this one API call.                                                                   
  2. Where does Claude "act"?
                                                                               
  2. ACT — result_str = fn(**block.input) (line ~438)                                         
  We (Python) actually run the tool Claude chose. Claude never executes code itself — it just
  asked for a tool; we call it and get the real output.                                       
   3. Where does Claude  "observe"?                                                                
  3. OBSERVE — the tool_results.append(...) block (line ~445)                                 
  We wrap the tool's output in a tool_result message and add it to history. This is how Claude
   "sees" what happened — it has no other way to know what the tool returned.                 
  4. Where does the loop continue?                                                                           
  4. LOOP CONTINUES — end of the while True: block (line ~455)                                
  We go back to the top. Claude gets a new API call with the updated history, reads the tool
  result, and THINKs again. This cycle repeats until Claude stops calling tools and returns a 
  plain text answer.

### The four ReAct line numbers in research_assistant.py
- THINK: line ___
- ACT: line ___
- OBSERVE: line ___
- LOOP: line ___

### What the explicit THOUGHT adds
[Did making reasoning visible change the quality of decisions?
Compare step counts between research_assistant.py and 
react_agent.py on the same goal.]

### Failure modes I observed today
[which of the four did you actually see?]

### Goal 2 (stuck detection)
Did it trigger? At which step?

### Goal 3 (goal drift)
Did Claude remember all three parts of the goal by Step 3?

### Token cost per multi-step goal
Goal 1: ___ tokens
Goal 3: ___ tokens
At 100 users × 5 goals/day, that's ~___ tokens/day → ~$___/day

### One thing that surprised me
[fill in after today]

## Bugs found in Day 1 output

### History bleed (critical)
Messages list was shared across goals — Claude answered 
previous goals' missing parts in new goals.
Fix: reset history = [] at start of each goal.

### Empty goal hallucination
Empty input caused Claude to invent a task from context.
Fix: validate goal is non-empty before running.

### Goal drift (Goal 3)
Claude answered 1 of 3 parts and stopped.
Fix: system prompt now explicitly requires all parts answered.

### word_count tool ambiguity
Claude passed raw text instead of filepath — 
ambiguous tool description was the root cause.
Fix: updated description to say "filepath, not raw text."

#### End of Day Checkpoint
✅ Read research_assistant.py through agent theory lens — 
   found the 4 ReAct components by line number
✅ week5-agents/react_agent.py built with explicit THOUGHT 
   structure, stuck detection, goal reference, graceful degradation
✅ All 4 test goals run and analyzed
✅ Token cost per multi-step task calculated
✅ month2/week5-notes.md written with observations
✅ Clean commit

#### The mental model locked in today
- You didn't build a new thing today.
- You recognized what you already built — and made it explicit.

- research_assistant.py (Week 3) = ReAct agent, implicit
 - react_agent.py (Week 5)        = ReAct agent, explicit

- The difference: visible THOUGHT steps.
- Why it matters: Claude reasons better when it writes out its thinking before acting — the same way you think better when you write before deciding.

- This is chain-of-thought prompting applied to a loop. That's all agents are, at their core.

## Week 5, Day 2 — Planning Agents, Reflexion, and Human-in-the-Loop
[fill in after today]
## Pattern Comparison — Day 2

| Metric              | ReAct (Day 1) | Plan+Execute | ReAct+Reflexion |
|---------------------|---------------|--------------|-----------------|
| Steps taken         |               |              |                 |
| Parts of goal answered | 1/3        |              |                 |
| Total tokens        |               |              |                 |
| Haiku tokens (reflect)|    N/A      |    N/A       |                 |
| Goal drift occurred |    YES        |              |                 |
| Time to answer      |               |              |                 |

### When to use each pattern
ReAct:           
Plan+Execute:    
ReAct+Reflexion: 
Human-in-loop:

#### End of Day Checkpoint
✅ plan_execute_agent.py built and tested
✅ Three-part goal (Day 1's failure) now answered completely
✅ Reflexion added to react_agent.py using Haiku for reflection
✅ ask_human tool implemented and tested with ambiguous goal
✅ Pattern comparison table filled in
✅ Clean commit

#### The mental model for today
- ReAct alone:         reactive, one step at a time, drifts on complex goals
- Plan + Execute:      anchor first, then execute — can't forget the plan
- Reflexion:           evaluate before continuing — catches bad observations
- Human-in-the-loop:   know when to stop and ask — not everything is autonomous

These aren't competing patterns.
Production agents combine all four:
  Plan first → Execute with ReAct → Reflect on each step → 
  Ask human when genuinely stuck
  
You now have all four pieces. Week 6 adds the fifth:
memory that persists what matters across sessions.
## Week 5, Day 3 — Prompt Engineering for Agents

✅ research_agent_v1.py and v2.py written — clear contrast
✅ prompt_comparison.py ran — real data on V1 vs V2 differences
✅ XML tag format adopted in react_agent.py — parser is now robust
✅ agent_prompt_eval.py built — 5 cases, scores V1 vs V2
✅ V2 scores measurably higher than V1
✅ month2/week5-notes.md updated with actual comparison data
✅ Clean commit

The mental model for today
Chatbot prompt:  shapes tone for ONE response
Agent prompt:    contracts behavior across MANY decisions

The five jobs of an agent system prompt:
  1. Define role precisely (not vague helpfulness)
  2. Explain the loop (Claude knows it's in a multi-step process)
  3. Set output format as a contract (XML tags > plain text prefixes)
  4. Define stopping conditions (ALL parts answered before FINAL)
  5. Define failure behavior (acknowledge limits honestly)

XML tags > plain text prefixes because:
  - Robust to Claude's formatting variations
  - re.search with DOTALL handles multiline content
  - Graceful degradation when tags missing
  - Same pattern Claude uses in its own tool-use protocol

## Week 5, Day 4 — Self-Consistency, Majority Voting, and Tree of Thoughts

### Self-Consistency
Use when: 
Avoid when:
Cost observed today: ___ tokens per run × 3 runs = ___ total
Confidence threshold I'd use in production: ___

### Tree of Thoughts  
Use when:
Avoid when:
Phase token breakdown:
  Generate approaches: ___ tokens
  Evaluate + prune: ___ tokens
  Execute: ___ tokens
Is this worth the overhead vs just running ReAct with a good prompt?
My honest answer: ___

### The pattern I'd actually use most often
[one honest sentence — probably "ReAct with a good V2 prompt from 
Day 3" is the real answer for most tasks]

### One real product use case where self-consistency earns its cost
[specific example from something you'd actually build]

| Technique          | Tokens | API Calls | Got it Right | Time |
|--------------------|--------|-----------|--------------|------|
| ReAct (1 run)      |        | 1         |              |      |
| Self-consistency 3x|        | 3         |              |      |
| Tree of Thoughts   |        | 3+        |              |      |

### End of Day Checkpoint
✅ self_consistency.py — 3 runs, normalize_answer(), voting + judge modes
✅ High-confidence goal (numeric) tested — confidence ≥ 0.67
✅ Divergent goal tested — confidence < 0.67, agreed=False fires
✅ tree_of_thoughts.py — generate approaches, evaluate, execute
✅ Token breakdown by phase captured for ToT
✅ Honest comparison table: ReAct vs self-consistency vs ToT
✅ decision framework written from actual observed data
✅ Clean commit

### Non-determinism is a feature for creativity, 
a problem for reliability.

Three responses to the problem:

Self-consistency:   run N times, pick the winner
                    cost: N× tokens
                    use when: discrete answers, high stakes

Tree of Thoughts:   explore before committing
                    cost: N× API calls for planning + execution
                    use when: early decisions constrain later ones

Good prompts:       prevent the problem in the first place
                    cost: time to write the prompt
                    use when: always — this comes first

The real hierarchy:
  1. Write a good agent prompt (Day 3) — free, reduces failures
  2. Add Reflexion (Day 2) — cheap, catches bad observations
  3. Self-consistency (today) — expensive, for high-stakes decisions
  4. Tree of Thoughts (today) — expensive, for planning-heavy tasks

Most production agents need 1 and 2.
A few need 3.
Almost none need 4 — but understanding it makes you better at 1.