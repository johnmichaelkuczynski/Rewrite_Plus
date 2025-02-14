import os
from openai import OpenAI

# the newest OpenAI model is "gpt-4o" which was released May 13, 2024.
# do not change this unless explicitly requested by the user
MODEL = "gpt-4o"

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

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
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are a skilled text editor and writer."},
                {"role": "user", "content": f"{prompts[action]}{text}"}
            ],
            temperature=0.7,
            max_tokens=2000
        )
        return response.choices[0].message.content
    except Exception as e:
        raise Exception(f"OpenAI API error: {str(e)}")

def chat_with_ai(message, context):
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are a helpful assistant discussing text content."},
                {"role": "user", "content": f"Context: {context}\n\nQuestion: {message}"}
            ],
            temperature=0.7,
            max_tokens=1000
        )
        return response.choices[0].message.content
    except Exception as e:
        raise Exception(f"OpenAI API error: {str(e)}")