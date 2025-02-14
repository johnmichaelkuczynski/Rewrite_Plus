import os
import time
from openai import OpenAI, RateLimitError

# the newest OpenAI model is "gpt-4o" which was released May 13, 2024.
# do not change this unless explicitly requested by the user
MODEL = "gpt-4o"

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

def handle_openai_error(func):
    def wrapper(*args, **kwargs):
        max_retries = 3
        base_delay = 1

        for attempt in range(max_retries):
            try:
                return func(*args, **kwargs)
            except RateLimitError:
                if attempt == max_retries - 1:
                    raise Exception("Rate limit exceeded. Please try again in a few minutes.")
                delay = base_delay * (2 ** attempt)  # Exponential backoff
                time.sleep(delay)
            except Exception as e:
                raise Exception(f"Error processing request: {str(e)}")
    return wrapper

@handle_openai_error
def process_text(text, action, complexity):
    complexity_levels = {
        'simple': 'a 12-year-old',
        'normal': 'a high school graduate',
        'advanced': 'a PhD student'
    }

    prompts = {
        'rewrite': f"Rewrite the following text for {complexity_levels[complexity]} while maintaining its meaning:\n\n",
        'summarize': f"Summarize the following text for {complexity_levels[complexity]}:\n\n",
        'expand': f"Expand and explain the following text in detail for {complexity_levels[complexity]}:\n\n"
    }

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You are a skilled text editor and writer."},
            {"role": "user", "content": f"{prompts[action]}{text}"}
        ]
    )
    return response.choices[0].message.content

@handle_openai_error
def chat_with_ai(message, context):
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You are a helpful assistant discussing text content."},
            {"role": "user", "content": f"Context: {context}\n\nQuestion: {message}"}
        ]
    )
    return response.choices[0].message.content