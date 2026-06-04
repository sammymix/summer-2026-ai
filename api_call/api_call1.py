import anthropic
import os
from dotenv import load_dotenv

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

message = client.messages.create(
    model ="claude-haiku-4-5",
    max_tokens = 512,
    messages = [
        {"role": "user", "content": "What is the current price of bitcoin in USD?"}
    ]
)
print(message.content[0].text)
total = message.usage.input_tokens + message.usage.output_tokens
print(f"\nTokens used: {message.usage.input_tokens},output: {message.usage.output_tokens}, total: {total}")