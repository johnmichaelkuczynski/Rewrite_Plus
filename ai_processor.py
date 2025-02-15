import os
import sys
import anthropic
from anthropic import Anthropic

# the newest Anthropic model is "claude-3-5-sonnet-20241022" which was released October 22, 2024.
# do not change this unless explicitly requested by the user
MODEL = "claude-3-5-sonnet-20241022"

# Initialize the client
anthropic_key = os.environ.get('ANTHROPIC_API_KEY')
if not anthropic_key:
    print('Warning: ANTHROPIC_API_KEY environment variable is not set')
    anthropic_key = "dummy-key-for-development"

client = Anthropic(api_key=anthropic_key)

def process_text(text, action, sophistication=None, length=None):
    # Default sophistication if not provided
    if not sophistication:
        sophistication = "a high school graduate"

    # Create the length instruction
    length_instruction = ""
    if length:
        length_instruction = f" The output should be approximately {length} in length."

    prompts = {
        'rewrite': f"Rewrite the following text for {sophistication}, while maintaining its meaning{length_instruction}:\n\n",
        'summarize': f"Summarize the following text for {sophistication}{length_instruction}:\n\n",
        'expand': f"Expand and explain the following text in detail for {sophistication}{length_instruction}:\n\n"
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
        print(f"Error in process_text: {str(e)}")
        return f"Error processing text: {str(e)}"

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
        print(f"Error in chat_with_ai: {str(e)}")
        return f"Error in chat: {str(e)}"