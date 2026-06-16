"""
week3-tools/web_search_demo.py — Anthropic server-side web_search tool demo.

WHY we use the SDK directly instead of APIClient:
    APIClient.complete() has no `tools` parameter — its internal _call()
    always calls messages.create() without tools. Adding tools would require
    either monkey-patching or a new method. For this educational demo, using
    the SDK directly is cleaner and more instructive: it shows exactly what
    the server-side tool contract looks like at the wire level.

HOW server-side tools differ from client-side tools:
    Client-side: Claude returns stop_reason="tool_use" → you execute the
    function → you send results back → Claude continues. Your code runs
    the tool.

    Server-side (web_search_20250305): Anthropic's infrastructure executes
    the search itself. The API call returns stop_reason="end_turn" with the
    full answer already in the content. You may see tool_use and tool_result
    blocks in the content array showing what was searched and retrieved, but
    you never write an execution loop — Anthropic handles it entirely.
"""

import json
import os

import anthropic

QUESTION = "What is the latest stable version of Python as of today?"

WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
}


def main() -> None:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY environment variable is not set.")

    client = anthropic.Anthropic(api_key=api_key)

    print(f"Question: {QUESTION}\n")
    print("=" * 60)

    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=1024,
        tools=[WEB_SEARCH_TOOL],
        messages=[{"role": "user", "content": QUESTION}],
    )

    # ── Full content array ────────────────────────────────────────────────
    print("\n--- Full response.content array ---")
    for i, block in enumerate(response.content):
        block_type = getattr(block, "type", "unknown")
        print(f"\n[{i}] type={block_type!r}")
        if block_type == "text":
            print(f"    text: {block.text}")
        elif block_type == "tool_use":
            print(f"    id:    {block.id}")
            print(f"    name:  {block.name}")
            print(f"    input: {json.dumps(block.input, indent=6)}")
        elif block_type == "tool_result":
            # Server-side tool results arrive as nested content blocks
            content = getattr(block, "content", None)
            print(f"    content: {json.dumps(content, indent=6) if content else '(empty)'}")
        else:
            # Catch any future block types the API may add
            print(f"    raw: {block}")

    # ── Citations / source URLs ──────────────────────────────────────────
    print("\n--- Citations / source URLs ---")
    citations_found = False
    for block in response.content:
        if getattr(block, "type", "") == "text":
            citations = getattr(block, "citations", None)
            if citations:
                citations_found = True
                for cite in citations:
                    url = getattr(cite, "url", None)
                    title = getattr(cite, "title", None)
                    print(f"  source: {title!r}  →  {url}")
    if not citations_found:
        print("  (no citations block on text content — URLs may appear in tool_result)")

    # ── Stop reason ──────────────────────────────────────────────────────
    print(f"\nstop_reason: {response.stop_reason!r}")

    # ── Token usage ──────────────────────────────────────────────────────
    u = response.usage
    input_tok = getattr(u, "input_tokens", 0) or 0
    output_tok = getattr(u, "output_tokens", 0) or 0
    total = input_tok + output_tok
    cost = (input_tok / 1_000_000) * 3.00 + (output_tok / 1_000_000) * 15.00
    print("\n--- Token usage ---")
    print(f"  input:  {input_tok:,}")
    print(f"  output: {output_tok:,}")
    print(f"  total:  {total:,}")
    print(f"  cost:   ${cost:.6f}")


if __name__ == "__main__":
    main()
