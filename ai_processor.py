import os
import time
import json
from datetime import datetime, timedelta
from openai import OpenAI, RateLimitError

# the newest OpenAI model is "gpt-4o" which was released May 13, 2024.
# do not change this unless explicitly requested by the user
MODEL = "gpt-4o"

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

# Simple in-memory cache
_cache = {}
_last_request_time = None
MIN_REQUEST_INTERVAL = 1  # Minimum seconds between requests

def handle_openai_error(func):
    def wrapper(*args, **kwargs):
        global _last_request_time

        # Check cache first
        cache_key = json.dumps({'func': func.__name__, 'args': args, 'kwargs': kwargs})
        if cache_key in _cache:
            cache_entry = _cache[cache_key]
            if datetime.now() - cache_entry['timestamp'] < timedelta(hours=1):
                return cache_entry['result']

        max_retries = 3
        base_delay = 2  # Increased from 1

        # Ensure minimum time between requests
        if _last_request_time is not None:
            time_since_last = (datetime.now() - _last_request_time).total_seconds()
            if time_since_last < MIN_REQUEST_INTERVAL:
                time.sleep(MIN_REQUEST_INTERVAL - time_since_last)

        for attempt in range(max_retries):
            try:
                _last_request_time = datetime.now()
                result = func(*args, **kwargs)

                # Cache successful result
                _cache[cache_key] = {
                    'result': result,
                    'timestamp': datetime.now()
                }
                return result

            except RateLimitError:
                if attempt == max_retries - 1:
                    raise Exception(
                        "OpenAI API rate limit reached. Please wait a few minutes before trying again. "
                        "This helps ensure fair usage of the API for all users."
                    )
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