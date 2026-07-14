"""
Tests that episodic memory improves agent behavior across runs.
Run this script — it executes 3 sequential sessions.
"""
import sys
import os
import time

os.environ["ANONYMIZED_TELEMETRY"] = "False"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from memory_store import MemoryStore
from episode_store import EpisodeStore
from memory_agent import MemoryAgent

# Fresh stores for clean test
mem_store = MemoryStore("episodic_test", "data/episodic_test_mem")
ep_store  = EpisodeStore("data/episodic_test_ep")
mem_store.clear()

# Wipe episode store so each test run starts clean.
for ep in ep_store.get_recent(100):
    ep_store._collection.delete(ids=[ep.episode_id])

agent = MemoryAgent(
    memory_store=mem_store,
    episode_store=ep_store,
)

print("=" * 60)
print("RUN 1 — No prior episodes")
print("=" * 60)
start = time.time()
# Note: read_file resolves paths inside week3-tools/sandbox/ —
# use "project_notes.txt" not "sandbox/project_notes.txt".
r1 = agent.run(
    "Read project_notes.txt and tell me the "
    "project name, timezone, and how many action items there are."
)
t1 = time.time() - start
print(f"\nAnswer: {r1}")
print(f"Time: {t1:.1f}s")
print(f"Episodes saved: {len(ep_store.get_recent(10))}")

print("\n" + "=" * 60)
print("RUN 2 — Same goal, should find prior episode")
print("=" * 60)
start = time.time()
r2 = agent.run(
    "What is the project name and timezone from project_notes.txt?"
)
t2 = time.time() - start
print(f"\nAnswer: {r2}")
print(f"Time: {t2:.1f}s")
print(f"\nDid run 2 re-read the file? (check output above for read_file calls)")
print(f"Time comparison: run1={t1:.1f}s, run2={t2:.1f}s")

print("\n" + "=" * 60)
print("RUN 3 — Different but related goal")
print("=" * 60)
start = time.time()
r3 = agent.run(
    "What time is it right now in the project's timezone?"
)
t3 = time.time() - start
print(f"\nAnswer: {r3}")
print(f"Time: {t3:.1f}s")
print(f"\nDid run 3 know the timezone without re-reading the file?")

print("\n" + "=" * 60)
print("SUMMARY")
print("=" * 60)
print(f"Total episodes stored: {len(ep_store.get_recent(10))}")
recent = ep_store.get_recent(3)
for ep in recent:
    print(f"  {ep.episode_id[:8]}: '{ep.goal[:50]}' → {ep.steps_taken} steps")
