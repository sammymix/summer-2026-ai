
import anthropic
import os
import time
import json
from datetime import datetime
from pathlib import Path

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


SYSTEM = "You are a sharp startup technical advisor. Be direct and actionable. prefer Python code examples when relevant.Think like a founder."


def call_with_retry(client, **kwargs):
    for attempt in range(3):
        try:
            return client.messages.create(**kwargs)
        except anthropic.RateLimitError:
            if attempt == 2:
                raise
            wait = 2 ** attempt
            print(f"[Rate limited. Retrying in {wait}s...]")
            time.sleep(wait)
        except anthropic.APIStatusError as e:
            if e.status_code == 529:
                if attempt == 2:
                    raise
                wait = 2 ** attempt
                print(f"[API overloaded. Retrying in {wait}s...]")
                time.sleep(wait)
            else:
                raise
        except anthropic.APIConnectionError:
            if attempt == 2:
                raise
            wait = 2 ** attempt
            print(f"[Network error. Retrying in {wait}s...]")
            time.sleep(wait)


def run_chat():
    history = []
    total_input= 0
    total_output = 0

    print("Chat started. Type 'quit' to exit.\n")
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() == "quit":
            print(f"\nSession total - Input: {total_input} tokens, Output: {total_output} tokens, Total: {total_input + total_output} tokens")
            break

        if user_input == "/save":
            if not history:
                print("[Nothing to save.]\n")
                continue
            folder = Path("conversations")
            folder.mkdir(exist_ok=True)
            filename = folder / f"conversation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, "w") as f:
                json.dump({"system": SYSTEM, "messages": history}, f, indent=2)
            print(f"[Saved to {filename}]\n")
            continue

        history.append({"role": "user", "content": user_input})
        try:
            response = call_with_retry(
                client,
                model="claude-sonnet-4-5",
                system=SYSTEM,
                max_tokens=1024,
                messages=history,
            )
        except (anthropic.RateLimitError, anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            print(f"[Error after 3 attempts: {e}]")
            history.pop()
            continue

        reply = response.content[0].text
        history.append({"role": "assistant", "content": reply})

        total_input += response.usage.input_tokens
        total_output += response.usage.output_tokens
        print(f"\nClaude: {reply}")
        print(f"[Tokens this turn - in: {response.usage.input_tokens}, Out: {response.usage.output_tokens}]\n")

if __name__ == "__main__":
    run_chat()