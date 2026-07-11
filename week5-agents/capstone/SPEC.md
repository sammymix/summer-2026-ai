# Week 5 Capstone — Multi-Pattern Research Assistant

## What it does
A research assistant that takes a user's research goal,
plans an approach, executes it with tool use and self-reflection,
handles uncertainty gracefully, and delivers a structured report.

## Architecture (layered)

### Layer 1: ResearchPlanner
Input:  goal (str)
Output: list[ResearchStep]

Each ResearchStep has:
  description: str     (what to do)
  tool_hint: str       (which tool is most likely needed)
  expected_output: str (what a good result looks like)

Uses Plan+Execute pattern.
Makes ONE API call to generate the full plan.
Validates plan has 2-5 steps (not too shallow, not too deep).

### Layer 2: StepExecutor
Input:  ResearchStep, previous_observations: list[str]
Output: StepResult

StepResult has:
  step: ResearchStep
  observation: str     (what the tool returned)
  reflection: str      (Haiku's assessment of sufficiency)
  sufficient: bool     (did this step accomplish its goal?)
  tokens_used: int

Uses ReAct + Reflexion pattern.
max_attempts: 2 (retry the step once if reflection says insufficient)
If still insufficient after 2 attempts: marks sufficient=False,
continues with what it has.

### Layer 3: OutputPipeline  
Input:  goal, list[StepResult]
Output: ResearchReport

ResearchReport has:
  title: str
  summary: str          (2-3 sentence overview)
  findings: list[str]   (one finding per step, bullet-point ready)
  confidence: str       ('high' | 'medium' | 'low')
  limitations: str      (what couldn't be answered)
  total_tokens: int
  cost_usd: float

Stage 1: extract_findings(observations) → list[str]
Stage 2: assess_confidence(findings, steps) → str
Stage 3: write_report(goal, findings, confidence) → ResearchReport

### Orchestrator: ResearchAssistant
Wires the three layers together.
Handles ask_human when StepExecutor gets truly stuck.
Tracks cumulative tokens across all layers.

## Tools available
get_current_time, calculate, read_file, word_count
(no web_search for this capstone — keeps it runnable offline)

## Test goals
1. Simple (2 steps):
   "Count the words in sandbox/project_notes.txt and 
    calculate how many words a 10-page document with the 
    same density would have (250 words per page)."

2. Medium (3-4 steps):
   "Read sandbox/project_notes.txt, find the timezone, 
    get the current time there, calculate hours until 
    midnight, and determine what percentage of the day 
    has already passed."

3. Complex (4-5 steps, triggers reflection):
   "Read sandbox/project_notes.txt, count the words and 
    characters, calculate the average word length in 
    characters, determine if the document is above or 
    below the 5-character average word length for English, 
    and calculate how many words would be needed to make 
    it exactly 100 words longer."

4. Ambiguous (triggers ask_human):
   "Analyze the main document."
   (no filename given — should trigger ask_human)

## Success criteria
- All 4 test goals produce a ResearchReport
- Goal 2 answers ALL 4 parts (goal drift was the Day 1 failure)
- Goal 4 asks for clarification before proceeding
- All tests pass (unit + integration)
- Total tokens for goal 3 < 5000