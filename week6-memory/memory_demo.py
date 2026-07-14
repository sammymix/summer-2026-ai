"""
Demonstrates MemoryStore: save, search, delete, persistence.
Run twice to see memories persist across sessions.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))
from memory_store import MemoryStore


def main():
    store = MemoryStore(
        collection_name="demo",
        persist_directory="data/memory_demo"
    )
    
    print(f"Starting memory count: {store.count()}")

    # Save a batch of memories — save_if_new() skips duplicates across runs
    memories = [
        ("Samuel is building a document Q&A SaaS product",
         {"type": "user_fact", "topic": "product"}),
        ("The document Q&A capstone was built in Week 4 of Month 1",
         {"type": "project_fact", "topic": "history"}),
        ("Python 3.14.6 was released on June 10, 2026",
         {"type": "fact", "topic": "python"}),
        ("Samuel's timezone is America/Chicago",
         {"type": "user_fact", "topic": "preferences"}),
        ("The project uses FastAPI, SQLite, and the Anthropic API",
         {"type": "project_fact", "topic": "tech_stack"}),
        ("Week 3 covered tool use including calculate and read_file",
         {"type": "project_fact", "topic": "history"}),
    ]

    print("\n--- Saving memories ---")
    for text, metadata in memories:
        store.save_if_new(text, metadata)
    
    print(f"\nTotal memories stored: {store.count()}")
    
    # Search tests
    print("\n--- Search: 'what am I building?' ---")
    results = store.search("what am I building?", k=3)
    print(store.format_for_prompt(results))
    
    print("\n--- Search: 'Python release date' ---")
    results = store.search("Python release date", k=2)
    print(store.format_for_prompt(results))
    
    print("\n--- Search with metadata filter: user facts only ---")
    results = store.search(
        "tell me about the user",
        k=5,
        where={"type": "user_fact"}
    )
    print(store.format_for_prompt(results))
    
    print("\n--- Semantic search: finds related without exact words ---")
    results = store.search("backend technology choices", k=2)
    print(store.format_for_prompt(results))
    # Should find "FastAPI, SQLite" memory even without those exact words

if __name__ == "__main__":
    main()