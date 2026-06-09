import anthropic
import os
import time

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

def demo_batches_api():
    """Demonstrate the Batches API with 5 sample requests."""
    
    # Define 5 requests to process in bulk
    requests = [
        {
            "custom_id": "startup-q1",
            "params": {
                "model": "claude-haiku-4-5",
                "max_tokens": 128,
                "messages": [{
                    "role": "user",
                    "content": "Name the single most important metric for a SaaS startup. One sentence."
                }]
            }
        },
        {
            "custom_id": "startup-q2",
            "params": {
                "model": "claude-haiku-4-5",
                "max_tokens": 128,
                "messages": [{
                    "role": "user",
                    "content": "What is churn rate? One sentence definition."
                }]
            }
        },
        {
            "custom_id": "startup-q3",
            "params": {
                "model": "claude-haiku-4-5",
                "max_tokens": 128,
                "messages": [{
                    "role": "user",
                    "content": "What is MRR? One sentence definition."
                }]
            }
        },
        {
            "custom_id": "startup-q4",
            "params": {
                "model": "claude-haiku-4-5",
                "max_tokens": 128,
                "messages": [{
                    "role": "user",
                    "content": "What is CAC? One sentence definition."
                }]
            }
        },
        {
            "custom_id": "startup-q5",
            "params": {
                "model": "claude-haiku-4-5",
                "max_tokens": 128,
                "messages": [{
                    "role": "user",
                    "content": "What is LTV? One sentence definition."
                }]
            }
        },
    ]
    
    print("Submitting batch of 5 requests...")
    batch = client.messages.batches.create(requests=requests)
    
    print(f"Batch ID: {batch.id}")
    print(f"Status: {batch.processing_status}")
    print(f"Request counts: {batch.request_counts}")
    
    # Poll until complete
    print("\nPolling for results...")
    while True:
        batch = client.messages.batches.retrieve(batch.id)
        status = batch.processing_status
        counts = batch.request_counts
        print(f"Status: {status} | "
              f"Processing: {counts.processing} | "
              f"Succeeded: {counts.succeeded} | "
              f"Errored: {counts.errored}")
        
        if status == "ended":
            break
        
        time.sleep(5)
    
    # Retrieve and print results
    print("\n=== Batch Results ===")
    for result in client.messages.batches.results(batch.id):
        custom_id = result.custom_id
        
        if result.result.type == "succeeded":
            text = result.result.message.content[0].text
            tokens = result.result.message.usage
            total = tokens.input_tokens + tokens.output_tokens
            print(f"\n[{custom_id}]")
            print(f"Answer: {text}")
            print(f"Tokens: {total}")
        else:
            print(f"\n[{custom_id}] FAILED: {result.result.error}")

if __name__ == "__main__":
    demo_batches_api()