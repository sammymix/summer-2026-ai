"""
Evaluation cases for chunking strategy comparison.
Each case has a question and what should appear in retrieved chunks.
"""

AI_CONCEPTS_EVAL = [
    {
        "question": "What is retrieval augmented generation?",
        "expected_chunk_contains": "retrieval augmented generation"
    },
    {
        "question": "What chunk size is recommended for RAG?",
        "expected_chunk_contains": "256 to 1024"
    },
    {
        "question": "What dimensions does all-MiniLM-L6-v2 produce?",
        "expected_chunk_contains": "384"
    },
    {
        "question": "What is the ReAct pattern?",
        "expected_chunk_contains": "reasoning"
    },
    {
        "question": "How does vector search differ from keyword search?",
        "expected_chunk_contains": "semantic"
    },
    {
        "question": "What does RAG do about hallucination?",
        "expected_chunk_contains": "hallucination"
    },
    {
        "question": "What is the transformer architecture used for?",
        "expected_chunk_contains": "transformer"
    },
    {
        "question": "What are XML tags used for in agent prompts?",
        "expected_chunk_contains": "xml"
    },
]

PYTHON_NOTES_EVAL = [
    {
        "question": "How do I activate a virtual environment on Mac?",
        "expected_chunk_contains": "source venv/bin/activate"
    },
    {
        "question": "How do I run only specific tests with pytest?",
        "expected_chunk_contains": "test_module"
    },
    {
        "question": "What is the problem with mutable default arguments?",
        "expected_chunk_contains": "mutable"
    },
    {
        "question": "How do I save installed packages to a file?",
        "expected_chunk_contains": "pip freeze"
    },
    {
        "question": "What is the async equivalent of time.sleep?",
        "expected_chunk_contains": "asyncio.sleep"
    },
    {
        "question": "How do I check test coverage?",
        "expected_chunk_contains": "coverage"
    },
]
