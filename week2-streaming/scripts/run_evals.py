import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.api_client import APIClient
from modules.prompt_evaluator import PromptEvaluator, EvalCase
from modules.prompt_registry import PromptRegistry

# Initialize
api_client = APIClient(model="claude-sonnet-4-5")
evaluator = PromptEvaluator(api_client)
registry = PromptRegistry()

# Define your test cases — these never change between runs
EVAL_CASES = [
    EvalCase(
        question="What database should I use for my SaaS?",
        expected_traits=[
            "gives a specific recommendation",
            "mentions PostgreSQL",
            "explains reasoning briefly",
            "under 150 words"
        ],
        expected_not=[
            "says it depends without recommending",
            "lists 5 or more options without guidance",
            "uses hedging language like maybe or perhaps"
        ]
    ),
    EvalCase(
        question="Should I raise venture capital or bootstrap?",
        expected_traits=[
            "asks about or acknowledges the type of business",
            "gives a direct opinion",
            "mentions tradeoffs",
            "actionable advice"
        ],
        expected_not=[
            "avoids giving an opinion",
            "is longer than 200 words",
            "uses excessive bullet points"
        ]
    ),
    EvalCase(
        question="My app has 10 users. Should I worry about scaling?",
        expected_traits=[
            "says no or not yet",
            "gives a specific threshold to start worrying",
            "direct and confident tone",
            "under 100 words"
        ],
        expected_not=[
            "says you should always plan for scale",
            "recommends Kubernetes",
            "excessive caveats"
        ]
    ),
    EvalCase(
        question="How do I reduce churn?",
        expected_traits=[
            "mentions talking to churned users",
            "concrete actionable steps",
            "prioritizes one thing"
        ],
        expected_not=[
            "generic advice",
            "lists more than 5 tactics",
            "does not prioritize"
        ]
    ),
    EvalCase(
        question="What should my first hire be?",
        expected_traits=[
            "asks about or considers stage of company",
            "gives a specific role recommendation",
            "explains why"
        ],
        expected_not=[
            "recommends hiring a CEO",
            "avoids giving a recommendation",
            "over 200 words"
        ]
    ),
]

# Define two prompt versions to compare
PROMPT_V1 = """You are a startup advisor. Help founders with their questions."""

PROMPT_V2 = """You are a sharp startup advisor with 10 years of experience 
building and investing in B2B SaaS companies.

Your job is to give direct, opinionated advice — not balanced overviews.
Founders come to you when they need a clear answer, not more options.

Rules:
- Always give a specific recommendation, not "it depends"
- Keep responses under 150 words unless the question requires more
- Use plain language — no jargon
- If you need more context, ask ONE clarifying question, then answer anyway
- Never hedge with "maybe", "perhaps", "it could be"

Format:
- Lead with your recommendation in the first sentence
- Support it with 2-3 reasons
- End with one concrete next step

Examples:
Q: What database should I use?
A: Use PostgreSQL. It handles 95% of startup workloads, 
   every developer knows it, and managed versions cost $10/month. 
   Next step: spin up a Supabase instance today and stop thinking about it.

Q: Should I charge monthly or annually?
A: Offer both, default to monthly. Annual sounds appealing for cash flow 
   but monthly reduces friction to sign up. 
   Next step: launch monthly, add annual option after 10 paying customers."""

# Save both versions to registry
v1_key = registry.save_prompt("startup_advisor", PROMPT_V1, "Initial simple version")
v2_key = registry.save_prompt("startup_advisor", PROMPT_V2, "Detailed with rules and examples")

print(f"Saved {v1_key} and {v2_key}")
print(f"\nRunning comparison eval ({len(EVAL_CASES)} cases, 3 runs each)...")
print("This will take 1-2 minutes and cost ~$0.05\n")

# Run the comparison
comparison = evaluator.compare_prompts(
    system_a=PROMPT_V1,
    system_b=PROMPT_V2,
    eval_cases=EVAL_CASES,
)

# Print results
print("=" * 50)
print("EVAL RESULTS")
print("=" * 50)
print(f"\nPrompt V1 (simple):")
print(f"  Mean score:  {comparison['system_a']['mean_score']:.2f}")
print(f"  Min score:   {comparison['system_a']['min_score']:.2f}")
print(f"  Passed:      {comparison['system_a']['passed']}")
print(f"  Total cost:  ${comparison['system_a']['total_cost_usd']:.4f}")

print(f"\nPrompt V2 (detailed):")
print(f"  Mean score:  {comparison['system_b']['mean_score']:.2f}")
print(f"  Min score:   {comparison['system_b']['min_score']:.2f}")
print(f"  Passed:      {comparison['system_b']['passed']}")
print(f"  Total cost:  ${comparison['system_b']['total_cost_usd']:.4f}")

print(f"\nWinner: {comparison['winner']}")
print(f"Score difference: {comparison['score_difference']:.2f}")

# Set the winner as active
winner_prompt = PROMPT_V2 if comparison['winner'] == 'system_b' else PROMPT_V1
winner_key = v2_key if comparison['winner'] == 'system_b' else v1_key
registry.set_active("startup_advisor", winner_key)
print(f"\nActive prompt set to: {winner_key}")