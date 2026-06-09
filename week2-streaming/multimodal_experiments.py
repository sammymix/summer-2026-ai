# Experiment 1 - Image via URL (downloaded locally, sent as base64)
# Note: Anthropic's API cannot fetch arbitrary URLs directly — we download
# the image with urllib and send it as base64 instead.

import anthropic
import os
import base64
import urllib.request

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

def ask_about_image_url(image_url: str, question: str) -> str:
    """Given an image URL and a question, download the image and ask the model
    to analyze it and answer the question based on its content.
    """
    # Detect media type from URL extension
    ext = image_url.lower().split('?')[0].split('.')[-1]
    media_types = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
                   'gif': 'image/gif', 'webp': 'image/webp'}
    media_type = media_types.get(ext, 'image/jpeg')

    req = urllib.request.Request(image_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req) as resp:
        image_data = base64.standard_b64encode(resp.read()).decode('utf-8')

    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=512,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": media_type,
                        "data": image_data
                    }
                },
                {
                    "type": "text",
                    "text": question
                }
            ]
        }]
    )
    usage = response.usage
    total = usage.input_tokens + usage.output_tokens
    print(f"\nTokens used: {usage.input_tokens} input, {usage.output_tokens} output, total: {total}")
    return response.content[0].text

# Experiment 2 - Image via Base64 (for private/local images)

def ask_about_local_image(image_path: str, question: str) -> str:
    """Given a local image file path and a question, encode the image in Base64, send it to the model, and ask it to analyze the image and answer the question based on its content.
    """
    # detect media type from file extension (basic approach)
    ext = image_path.lower().split('.')[-1]
    media_types = {
        'png': 'image/png', 'jpg': 'image/jpeg', 
        'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
        'gif': 'image/gif', 'bmp': 'image/bmp',
        'webp': 'image/webp'
    }
    media_type = media_types.get(ext, 'image/jpeg')  # default to jpeg if unknown
     
    # Read the image file and encode it in Base64 
    with open(image_path, "rb") as f:
        image_data = base64.standard_b64encode(f.read()).decode('utf-8')

    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=512,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": media_type,
                        "data": image_data
                    }
                },
                {
                    "type": "text",
                    "text": question
                }
            ]
        }]
    )
    usage = response.usage
    total = usage.input_tokens + usage.output_tokens
    print(f"\nTokens used: {usage.input_tokens} input, {usage.output_tokens} output, total: {total}")
    return response.content[0].text
# Take a screenshot of anything on your screen and save it as test_image.png
# Then run:
# result = ask_about_local_image("test_image.png", "What do you see?")
# print(f"Response: {result}\n")

# Note: For more complex multimodal interactions (e.g., multiple images, image + long text, etc.) you can build a more complex message structure and system prompt to guide the model on how to interpret the inputs and what kind of response you want.    

# experiment 3 - PDF processing
def ask_about_pdf(pdf_path: str, question: str) -> str:
    """Given a local PDF file path and a question, encode the PDF in Base64, send it to the model, and ask it to analyze the PDF and answer the question based on its content.
    """
    with open(pdf_path, "rb") as f:
        pdf_data = base64.standard_b64encode(f.read()).decode('utf-8')

    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=512,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "file",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": pdf_data
                    }
                },
                {
                    "type": "text",
                    "text": question
                }
            ]
        }]
    )
    usage = response.usage
    total = usage.input_tokens + usage.output_tokens
    print(f"\nTokens used: {usage.input_tokens} input, {usage.output_tokens} output, total: {total}")
    return response.content[0].text

# Find any PDF on your machine and test:
# result = ask_about_pdf("/path/to/your.pdf", "Summarize this document in 3 bullet points.")
# print(f"Response: {result}\n")
# Note: For large PDFs, you may want to first extract the text yourself and send it as text input instead of Base64 to stay within token limits and reduce costs.
# You can also experiment with more complex system prompts to guide the model on how to analyze the PDF (e.g., "You are a helpful assistant that extracts key insights from technical documents. Focus on summarizing the main points and any actionable information.").
# For very large documents, consider chunking the text and sending it in multiple messages while maintaining context in the conversation history.

# Experiment 4 - Combining modalities (e.g., image + text + PDF in the same conversation)
# You can build a more complex message structure that includes multiple inputs of different types and ask the

def analyze_with_context(image_url: str, context: str, question: str) -> str:
    """Download image locally, encode as base64, send to Claude."""
    
    # Download the image yourself
    headers = {'User-Agent': 'Mozilla/5.0'}  # some sites block no user-agent
    req = urllib.request.Request(image_url, headers=headers)
    with urllib.request.urlopen(req) as response:
        image_bytes = response.read()
    
    # Encode to base64
    image_data = base64.standard_b64encode(image_bytes).decode('utf-8')
    
    # Detect media type from URL
    ext = image_url.lower().split('.')[-1].split('?')[0]
    media_types = {
        'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
        'png': 'image/png', 'gif': 'image/gif',
        'webp': 'image/webp'
    }
    media_type = media_types.get(ext, 'image/jpeg')
    
    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=512,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": f"Context: {context}"
                },
                {
                    "type": "image",
                    "source": {
                        "type": "base64",        # ← base64 not url
                        "media_type": media_type,
                        "data": image_data,
                    }
                },
                {
                    "type": "text",
                    "text": question
                }
            ]
        }]
    )
    
    usage = response.usage
    total = usage.input_tokens + usage.output_tokens
    print(f"Tokens — in: {usage.input_tokens}, out: {usage.output_tokens}, total: {total}")
    return response.content[0].text

# run all experiments and compare results, costs, and response quality to understand the strengths and limitations of multimodal inputs with the model. 
if __name__ == "__main__":
    print("=== Experiment 1: Image via URL ===")
    r1 = ask_about_image_url(
        "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
        "Describe what you see in this image in one sentence."
    )
    print(f"Response: {r1}\n")
    #print("=== Experiment 2: Image via Base64 ===")
    # result = ask_about_local_image("test_image.png", "What do you see?")
    # print(f"Response: {result}\n")
    #print("=== Experiment 3: PDF processing ===")
    # result = ask_about_pdf("/path/to/your.pdf", "Summarize this document in 3 bullet points.")
    # print(f"Response: {result}\n")
    print("=== Experiment 4: Combining modalities ===")
    r4 = analyze_with_context(
        "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
         "This is a sample context text that provides additional information about the image.",
         "Based on the image and the context, what insights can you provide?"
    )
    print(f"Response: {r4}\n")

