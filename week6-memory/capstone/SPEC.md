# Week 6 Capstone — Personal Assistant with Memory

## What it does
A CLI personal assistant that:
1. Maintains conversational context within a session
2. Remembers facts, episodes, and typed attributes across sessions
3. Shows its memory state on request
4. Allows the user to correct wrong memories
5. Demonstrably improves with use — session 5 answers faster 
   and more accurately than session 1

## Architecture
Single entry point: week6-memory/capstone/assistant.py

Uses all three memory layers:
  MemoryStore   → semantic memory (text chunks)
  EpisodeStore  → episodic memory (past run summaries)
  FactStore     → structured facts (entity.attribute = value)

## User-facing commands
/memory              — show everything in memory (facts + recent episodes)
/remember <text>     — manually save a fact to memory
/forget <entity> <attr> — delete a specific fact
/clear               — clear ALL memory (with confirmation)
/stats               — show memory statistics
/help                — list commands
quit / exit          — end session, save episode summary

## Conversation mode (non-command input)
Regular messages are treated as research goals.
The agent runs the full MemoryAgent.run() loop.
Injects relevant memory context before each goal.

## Demonstration sequence (for testing)
Session 1:
  "My name is Samuel and I'm building a document Q&A product in Python"
  "What timezone is mentioned in sandbox/project_notes.txt?"
  /memory  ← should show saved facts
  quit

Session 2 (new Python process):
  "What am I building?"  ← should answer from memory, no tools
  "What timezone does my project use?"  ← from memory
  /memory  ← should show facts from session 1
  quit

Session 3:
  "Read sandbox/project_notes.txt and count the action items"
  /memory  ← should show accumulating knowledge
  quit

The assistant should be observably better in session 2 and 3 —
answering questions without tool calls that required them in session 1.

## Success criteria
- /memory shows at least 5 facts after session 1
- Session 2 answers "what am I building?" without calling any tool
- Session 2 answers timezone question from memory (no read_file)
- /stats shows growing knowledge base across sessions
- Episode count increases by 1 after each quit