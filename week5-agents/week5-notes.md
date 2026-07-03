# Week 5 — Agent Foundations + ReAct

## Day 1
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

## Day 2
[fill in after today]