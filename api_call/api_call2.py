import anthropic
import os

client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

def chat(system, messages, model="claude-sonnet-4-5", temperature =1.0):
    response = client.messages.create(
        model=model,
        system=system,
        max_tokens=512,
        messages=messages,
        temperature=temperature
    )
    text = response.content[0].text
    tokens = response.usage
    total = tokens.input_tokens + tokens.output_tokens
    print(f"\n[{model}] in: {tokens.input_tokens} tokens, out: {tokens.output_tokens} tokens, total: {total}")
    print(f"Response:\n{text}")
    return text

# Experiment 1: same question, 3 different system prompts
question = [{"role": "user", "content": "Should I use SQLite or PostgreSQL for my SaaS application?"}]

chat("You are a pragmatic solo founder. Be blunt and opinionated.", question)
chat("You are a cautious enterprise architect. Consider all tradeoffs.", question)
chat("You are a sarcastic senior dev who has seen too many startups.", question)

# Experiment 2: same system prompt, 3 different temperatures
system = "You are a pragmatic solo founder. Be blunt and opinionated."
chat(system, question, temperature=0.0)
chat(system, question, temperature=0.7)
chat(system, question, temperature=1.0)

# Experiment 3: multi-turn conversation with context
history = []
turns = [
    "Im building a document Q&A app.",
    "What database should I use for conversation history and why?",
    "How would I structure the messages table?",
    "What about vector search for retrieved context chunks?",
    "How would you implement vector search in a cost-effective way?"
]
for turn in turns:
    history.append({"role": "user", "content": turn})
    reply = chat("You are a startup technical advisor.", history)
    history.append({"role": "assistant", "content": reply})

# Experiment 4: same question, different models(Haiku vs Sonnet) compare quality and token costs
q = [{"role": "user", "content": "Explain context window in 2 sentences."}]
chat("Be concise and clear.", q, model="claude-sonnet-4-5")
chat("Be concise and clear.", q, model="claude-haiku-4-5")