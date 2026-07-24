# Week 5 — Agent Patterns + Planner/Researcher/Editor Capstone

Four classic agent-loop patterns implemented from scratch (ReAct, Plan-and-Execute, Self-Consistency, Tree of Thoughts), a sequential validation pipeline, and a layered Research Assistant capstone that composes planning, ReAct execution with Reflexion, and structured report output. This is where the manual tool loop from Week 3 gets formalized into reusable patterns that Week 6 (memory) and Week 7 (agentic RAG) build directly on top of.

## Quick start

```bash
cd /Users/samueljeanlys/Documents/summer-AI
source venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...

python week5-agents/react_agent.py            # Think -> Act -> Observe loop
python week5-agents/plan_execute_agent.py      # plan once, then execute steps
python week5-agents/self_consistency.py        # N runs + majority vote
python week5-agents/tree_of_thoughts.py        # generate approaches -> pick -> execute
python week5-agents/pipeline.py                # 3-stage document analysis pipeline
python week5-agents/capstone/research_assistant.py   # full capstone CLI
```

Example (ReAct):

```
Goal: What time is it in Tokyo, and what's the word count of project_notes.txt?
--- Step 1 ---
THOUGHT: I need the current time in Tokyo first.
ACTION: get_current_time("Asia/Tokyo")
OBSERVATION: 2026-07-23 ... JST
[REFLECT] Observation confirmed sufficient.
--- Step 2 ---
...
FINAL: It's ... in Tokyo, and the file contains N words.
```

Run tests: `pytest tests/test_agent_utils.py -v` from the repo root.

## Architecture / how it works

- `modules/agent_utils.py` (repo root) is the shared toolkit every agent file here imports rather than redefining: `extract_tag()`, `parse_agent_response()` (pulls `<thought>`/`<action>`/`<final>` tags), `parse_action()` (parses `tool_name("arg")` call syntax, handles single or double quotes), `detect_stuck()`/`check_stuck()` (repeated `(tool, arg)` pair detection), `accumulate_tokens()`, `reflect_on_observation()` (Haiku-based Reflexion check), `format_token_summary()`.
- `react_agent.py` — one Sonnet call per step outputs `<thought>` + either `<action>` or `<final>` (parsed manually, not via the SDK's native `tool_use` blocks); after each observation, a separate Haiku call (`reflect_on_observation`) judges sufficiency and can inject a hint into the next turn. Stuck-loop detection breaks the loop if the same `(tool, arg)` pair repeats.
- `plan_execute_agent.py` — two phases: `plan_goal()` makes one no-tools call that returns a numbered plan (regex-parsed), then `execute_step()` makes one call per step. State lives in an `observations: list[str]` accumulator, not a growing message history — the key structural difference from ReAct.
- `self_consistency.py` — wraps a slimmed-down copy of the ReAct loop (`run_single()`, max_steps=6, no reflection) run N times at temperature > 0 via a direct SDK call (since `APIClient.complete()` doesn't expose `temperature`), then majority-votes on `normalize_answer()`-normalized outputs.
- `tree_of_thoughts.py` — three phases: generate 3 distinct approaches with likelihood estimates, evaluate/select the best one given available tools, then execute it via the same ReAct machinery imported from `react_agent.py`.
- `pipeline.py` — `DocumentPipeline`: three sequential LLM stages (`extract_information` → `assess_project` → `write_report`) each with JSON-schema validation and up to 2 correction retries; `route_based_on_assessment()` branches Stage 3's prompt (`detailed_analysis` / `action_focused` / `standard`) based on Stage 2's output. Uses a local `_TemperatureAPIClient(APIClient)` subclass to add `complete_at(temperature=...)` since the base class doesn't expose it.
- `capstone/` — four layers wired together by `research_assistant.py`'s `ResearchAssistant` orchestrator:
  - `planner.py` — `ResearchPlanner.plan(goal)`: one Sonnet call → parses `STEP N: / DO: / TOOL: / EXPECT:` blocks into `list[ResearchStep]`, validates 1–5 steps.
  - `executor.py` — `StepExecutor.execute(step, previous_observations)`: ReAct-style single tool call per attempt + Haiku Reflexion, `MAX_ATTEMPTS = 2` hard cap, falls through with `sufficient=False` rather than looping forever.
  - `output_pipeline.py` — `OutputPipeline`: extract findings → assess confidence → write report, producing a `ResearchReport` (title, summary, findings, confidence, limitations, cost).
  - `research_assistant.py` — `ResearchAssistant.research(goal)`: plans, and if the planner returns a single `ask_human` step (ambiguous goal), prompts the user via stdin and re-plans before executing.

## Configuration & usage

- Env var: `ANTHROPIC_API_KEY`.
- Models: Sonnet (`claude-sonnet-4-5`) for generation/execution, Haiku (`claude-haiku-4-5-20251001`) for reflection/judging — every agent that reflects or scores uses a separate `APIClient(model=_HAIKU_MODEL)` instance.
- Capstone tool set is deliberately narrow: `get_current_time`, `calculate`, `read_file`, `word_count`, plus `ask_human` — no `web_search`, so the capstone runs fully offline against `week3-tools/sandbox/`.
- `StepExecutor.MAX_ATTEMPTS = 2`; `react_agent.py`'s `max_steps` defaults to 8.

## Known gotchas

- `history = []` must be created **inside** the per-goal loop, not at module level — sharing history across goals causes context bleed (this was the actual Day 1 bug that motivated the "no shared state across `run()` calls" comments throughout `plan_execute_agent.py` and `capstone/research_assistant.py`).
- `extract_tag()` must use `re.DOTALL` — without it, multiline tag content (a `<thought>` spanning several lines) isn't matched.
- `parse_action()` must handle both single and double quotes — Claude alternates depending on the argument content.
- `detect_stuck()` compares `(tool, arg)` pairs — the same tool called with *different* arguments is not stuck; over-triggering here would kill legitimate multi-call sequences.
- Reflexion calls (`reflect_on_observation`) must use Haiku, not Sonnet — reflection runs on every single step, so cost compounds fast if it's on Sonnet.
- Self-consistency is expensive by construction (`N` full runs = `N`× cost) — only justified for high-stakes discrete answers, not general agent tasks.
- Directory names with hyphens (`week5-agents`, `week2-streaming`) can't be imported as Python packages. Most files here use `sys.path.insert()` + a bare `from modules.api_client import APIClient`, but the capstone (`planner.py`, `executor.py`, `research_assistant.py`) instead uses `importlib.util.spec_from_file_location()` to load `api_client.py` directly and registers it in `sys.modules` under a synthetic `week2_streaming.modules.api_client` name — a heavier workaround than the plain `sys.path.insert` pattern used everywhere else in the repo.
- `accumulate_tokens()` must read cache-token fields with `getattr(usage, ..., 0)` — they aren't always present on the `Usage` object.

## Status

Complete, including the four standalone pattern demos and the full capstone. `output_pipeline.py` was read only by reference here (imported by `research_assistant.py`) — see its docstring for `OutputPipeline`'s three internal stages. `capstone/SPEC.md` also names a `WEEK6_SPEC.md` at the `week5-agents/` root, which is the spec Week 6's memory system was built from — i.e. the memory capstone (Week 6) is the direct sequel to this one, and Week 7's agentic RAG reuses the same ReAct/Reflexion pattern again on top of retrieval instead of the sandbox tools.
