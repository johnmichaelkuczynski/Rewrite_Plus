import os
import sys
from anthropic import Anthropic

# the newest Anthropic model is "claude-3-5-sonnet-20241022" which was released October 22, 2024.
# do not change this unless explicitly requested by the user
MODEL = "claude-3-5-sonnet-20241022"

# Initialize the client
anthropic_key: str = os.environ.get('ANTHROPIC_API_KEY')
if not anthropic_key:
    sys.exit('ANTHROPIC_API_KEY environment variable must be set')

client = Anthropic(api_key=anthropic_key)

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

    try:
        message = client.messages.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": f"{prompts[action]}{text}"}
            ],
            max_tokens=2000
        )
        return message.content[0].text
    except Exception as e:
        raise Exception(f"Anthropic API error: {str(e)}")

def chat_with_ai(message, context):
    try:
        response = client.messages.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": f"Context: {context}\n\nQuestion: {message}"}
            ],
            max_tokens=1000
        )
        return response.content[0].text
    except Exception as e:
        raise Exception(f"Anthropic API error: {str(e)}")