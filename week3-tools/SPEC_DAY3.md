# Week 3, Day 3 — Structured Output + Tool Evals + Error Handling

## Part 1: Structured extraction via forced tool use
extract_structured(text: str, schema_tool: dict) -> dict
- Given free text and a tool definition, force Claude to call 
  that tool and return its `input` field directly as a dict
- No json.loads() anywhere — the SDK already parsed it

Test extraction on:
- Job postings → {company, role, salary_min, salary_max, remote}
- Customer feedback → {sentiment, topic, urgency, action_needed}
- Meeting notes → {date, attendees: list[str], action_items: list[str]}

## Part 2: Tool-calling eval suite
A NEW eval type (different from Week 2's PromptEvaluator):
- Exact-match evaluation: did Claude call the correct tool 
  with the correct arguments?
- No LLM judge needed — direct dict comparison
- Run against a set of (question, expected_tool, expected_args) cases

## Part 3: Tool failure handling
Three tools that FAIL on purpose, in different ways:
- flaky_api_call(query) — raises an exception 50% of the time
- slow_api_call(query) — takes 3+ seconds (simulates timeout)
- missing_file_read(filepath) — file genuinely doesn't exist

For each, the tool function must catch its own errors and 
return an error STRING (never raise) so Claude sees it as 
a tool_result and can respond sensibly.

## File structure
week3-tools/
├── structured_extraction.py
├── tool_eval_suite.py
├── tool_failures_demo.py
└── SPEC_DAY3.md