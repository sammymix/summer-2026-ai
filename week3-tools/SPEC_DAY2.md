# Week 3, Day 2 — Real Tools Spec

## Part 1: Anthropic's built-in web_search tool
Use Anthropic's server-side web_search tool (type: "web_search_20250305").
This tool runs on Anthropic's infrastructure — Claude searches the web
directly, no external API key needed, no custom function to implement.

Demonstrates: how server-side tools differ from client-side tools
(no execution step on your end — Anthropic handles search AND 
incorporates results automatically).

## Part 2: Custom file reading tool (client-side)
read_file(filepath: str) -> str
- Reads a text file from a SCOPED directory only: week3-tools/sandbox/
- Reject any path that tries to escape the sandbox (../, absolute paths)
- Return file contents, or a clear error if not found/not allowed
- Max file size: 10KB (reject larger files with clear message)

## Part 3: Parallel tool calls
A scenario that naturally requires TWO tool calls at once:
"Read week3-tools/sandbox/project_notes.txt and tell me what 
time it is in the timezone mentioned in that file."

This requires: read_file() AND get_current_time() — and Claude
may call both in one response.

## File structure
week3-tools/
├── sandbox/
│   └── project_notes.txt   ← sample file for testing
├── web_search_demo.py
├── file_tools_demo.py
└── SPEC_DAY2.md