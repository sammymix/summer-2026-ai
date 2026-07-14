~"""
Two-session test: facts learned in session 1 should
influence session 2.

Run this script. It simulates two separate sessions.
"""
import sys
import os
os.environ["ANONYMIZED_TELEMETRY"] = "False"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from memory_store import MemoryStore
from memory_agent import MemoryAgent

# Shared memory store — persists to disk
store = MemoryStore(
    collection_name="session_test",
    persist_directory="data/memory_session_test"
)

# Clear for a clean test
store.clear()
print(f"Starting clean. Memory count: {store.count()}")

agent = MemoryAgent(memory_store=store)

print("\n" + "="*60)
print("SESSION 1")
print("="*60)

# Session 1: agent learns some facts
result1 = agent.run(
    "Read sandbox/project_notes.txt and tell me what "
    "timezone is mentioned and what the project status is."
)
print(f"\nSession 1 result: {result1}")
print(f"\nMemory count after session 1: {store.count()}")

print("\n" + "="*60)
print("SESSION 2 — agent should remember from session 1")
print("="*60)

# Session 2: ask something that session 1 should inform
result2 = agent.run(
    "What timezone should I use for scheduling meetings "
    "based on what you know about this project?"
)
print(f"\nSession 2 result: {result2}")
print(f"\nMemory count after session 2: {store.count()}")

# The key check: did session 2 use recall or injected memory?
# Look at the output for:
# [MEMORY SEARCH] in the injected context
# recall() tool call in session 2's steps
# The answer should mention America/Chicago without re-reading the file
