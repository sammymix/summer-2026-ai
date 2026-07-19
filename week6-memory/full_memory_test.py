"""
Tests all three memory layers working together.
"""
import os, sys
os.environ["ANONYMIZED_TELEMETRY"] = "False"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from memory_store import MemoryStore
from episode_store import EpisodeStore
from fact_store import FactStore
from memory_agent import MemoryAgent

# Fresh stores
mem = MemoryStore("full_test", "data/full_test_mem")
eps = EpisodeStore("data/full_test_ep")
fct = FactStore("data/full_test_fct")
mem.clear()

agent = MemoryAgent(
    memory_store=mem,
    episode_store=eps,
    fact_store=fct
)

print("Run 1: Read and analyze project_notes.txt")
r1 = agent.run(
    "Read sandbox/project_notes.txt. What is the project "
    "name, the team timezone, and how many action items?"
)
print(f"Answer: {r1}")
print(f"Facts stored: {len(fct.get_all_facts())}")
print(f"Memories stored: {mem.count()}")

print("\n--- Knowledge base after run 1 ---")
for fact in fct.get_all_facts():
    print(f"  {fact.entity}.{fact.attribute} = {fact.value} [{fact.confidence}]")

print("\nRun 2: Query that should use all three memory layers")
r2 = agent.run(
    "What timezone is this project in, what framework "
    "does it use, and what time is it there right now?"
)
print(f"Answer: {r2}")
print("\nDid run 2 call read_file? (check above for tool calls)")
print("Did run 2 use lookup_fact for timezone? (check above)")
