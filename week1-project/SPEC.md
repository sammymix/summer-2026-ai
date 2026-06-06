# Week 1 Capstone — CLI Chatbot Spec

## What it does
A terminal chatbot powered by Claude that persists conversations to SQLite,
tracks token usage and cost in real time, and streams responses to the user.

## Stack
- Python 3.11
- anthropic SDK (streaming + prompt caching)
- sqlite3 stdlib (via ConversationStore from modules/)
- No external dependencies beyond requirements.txt

## File structure
week1-project/
├── chatbot.py          ← main entrypoint, run with: python week1-project/chatbot.py
└── SPEC.md             ← this file

modules/
└── conversation_store.py  ← reuse from Day 5, do not modify

## System prompt
"You are a sharp startup technical advisor. Be direct and actionable.
Prefer Python examples. Think like a founder. Be concise — 
max 3 paragraphs unless the user asks for more detail."

## Commands the chatbot must support
/help     → list all commands with one-line descriptions
/save     → save conversation to conversations/conversation_YYYYMMDD_HHMMSS.json
/history  → print all messages so far in this session
/cost     → print token usage and estimated dollar cost for this session
/quit     → print session summary and exit cleanly

## Behavior requirements
- Stream Claude's response to the terminal (text appears word by word)
- Cache the system prompt on every call (prompt caching)
- Print token usage after every turn
- On API error: retry 3 times with exponential backoff, then print error and continue
- On /quit: print total tokens used and total estimated cost for the session
- history.pop() after any failed API call to keep history consistent

## Cost estimation
- Input tokens:       $3.00 per million
- Output tokens:      $15.00 per million  
- Cache write tokens: $3.75 per million
- Cache read tokens:  $0.30 per million

## What success looks like
A real person can sit down, run the chatbot, have a 10-message conversation,
type /cost to see what it cost, type /save to keep it, and /quit to exit cleanly.
No crashes. No confusing errors. No lost conversations.