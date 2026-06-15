# Week 3, Day 1 — First Tool Use Demo

## What it does
A script that demonstrates the complete tool loop using one tool:
get_current_time(timezone). Claude cannot know the current time —
it has no clock. This makes the tool's necessity obvious.

## File structure
week3-tools/
├── tool_loop_demo.py   ← standalone script, run directly
└── SPEC.md             ← this file

## The tool
get_current_time(timezone: str) -> str
  - timezone: IANA timezone name, e.g. "America/Chicago", "Asia/Tokyo"
  - returns: current date and time as a formatted string

## Behavior requirements
- Print every step of the loop explicitly with labels:
  [USER MESSAGE], [CLAUDE RESPONSE - TOOL USE], [TOOL EXECUTION], 
  [TOOL RESULT SENT], [CLAUDE FINAL RESPONSE]
- Handle the case where Claude does NOT call a tool (e.g. "What is 2+2?")
- Use APIClient from modules/api_client.py — not a raw Anthropic client
- Print token usage after the full exchange completes

## Test questions
1. "What time is it in Tokyo right now?"        → should trigger tool
2. "What time is it in Chicago right now?"      → should trigger tool
3. "What is 15% of 200?"                        → should NOT trigger tool
4. "What time is it in Tokyo, and what's 2+2?"  → tool call + reasoning