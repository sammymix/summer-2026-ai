import anthropic
import os

client =anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

PRICES = {
    "input": 3.00/1_000_000,   # $0.003 per 1K tokens
    "output": 15.00/1_000_000,  # $0.015 per 1K tokens
    "cache_write": 3.75/1_000_000,  # $0.00375 per 1K tokens
    "cache_read": 0.30/1_000_000,    # $0.0003 per 1K tokens
}

def count_tokens_before_call(system: str, messages: list) -> dict:
    """Count tokens without making a full API call, to estimate cost before execution."""
    response = client.messages.count_tokens(
        model="claude-sonnet-4-5",
        system=system,
        messages=messages,
    )
    input_tokens = response.input_tokens
    estimated_output = 500  # your assumption
    
    estimated_cost = (
        input_tokens * PRICES["input"] +
        estimated_output * PRICES["output"]
    )
    
    return {
        "input_tokens": input_tokens,
        "estimated_output_tokens": estimated_output,
        "estimated_cost_usd": round(estimated_cost, 6)
    }
# Test 1: short conversation
system = "You are a startup technical advisor."
messages = [{"role": "user", "content": "What database should I use?"}]

estimate = count_tokens_before_call(system, messages)
print(f"Short message estimate: {estimate}")

# Test 2: long conversation
long_messages = []
for i in range(10):
    long_messages.append({"role": "user", "content": f"Question {i}: Tell me about databases."})
    long_messages.append({"role": "assistant", "content": f"Answer {i}: PostgreSQL is great..."})
long_messages.append({"role": "user", "content": "Summarize everything we discussed."})

estimate2 = count_tokens_before_call(system, long_messages)
print(f"Long conversation estimate: {estimate2}")

# Test 3: token budget guard — reject expensive requests
def guarded_chat(system: str, messages: list, max_input_tokens: int = 5000):
    """Refuse to make the call if it would exceed token budget."""
    
    estimate = count_tokens_before_call(system, messages)
    
    if estimate["input_tokens"] > max_input_tokens:
        raise ValueError(
            f"Request too large: {estimate['input_tokens']} tokens "
            f"exceeds budget of {max_input_tokens}. "
            f"Estimated cost: ${estimate['estimated_cost_usd']}"
        )
    
    print(f"Token check passed: {estimate['input_tokens']} tokens, "
          f"estimated cost ${estimate['estimated_cost_usd']}")
    
    return client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=512,
        system=system,
        messages=messages
    )

# This should pass
try:
    response = guarded_chat(system, messages, max_input_tokens=5000)
    print(f"Call succeeded: {response.content[0].text[:100]}\n")
except ValueError as e:
    print(f"Rejected: {e}\n")

# This should fail (artificially low budget)
try:
    response = guarded_chat(system, messages, max_input_tokens=5)
    print(f"Call succeeded: {response.content[0].text[:100]}\n")
except ValueError as e:
    print(f"Rejected: {e}\n")