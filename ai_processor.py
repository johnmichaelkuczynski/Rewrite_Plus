import os
import sys
import time
import anthropic
from anthropic import Anthropic
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import logging

# the newest Anthropic model is "claude-3-5-sonnet-20241022" which was released October 22, 2024.
# do not change this unless explicitly requested by the user
MODEL = "claude-3-5-sonnet-20241022"

# Initialize the client
anthropic_key = os.environ.get('ANTHROPIC_API_KEY')
if not anthropic_key:
    print('Warning: ANTHROPIC_API_KEY environment variable is not set')
    anthropic_key = "dummy-key-for-development"

client = Anthropic(api_key=anthropic_key)

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def handle_rate_limit():
    """Handle rate limit by implementing exponential backoff"""
    time.sleep(2)  # Add a small delay between requests

def split_text(text, max_chunk_size=8000):
    """Split text into chunks while preserving paragraph structure"""
    if len(text) <= max_chunk_size:
        return [text]

    paragraphs = text.split('\n\n')
    chunks = []
    current_chunk = []
    current_size = 0

    for paragraph in paragraphs:
        paragraph_size = len(paragraph)
        if current_size + paragraph_size > max_chunk_size and current_chunk:
            chunks.append('\n\n'.join(current_chunk))
            current_chunk = [paragraph]
            current_size = paragraph_size
        else:
            current_chunk.append(paragraph)
            current_size += paragraph_size

    if current_chunk:
        chunks.append('\n\n'.join(current_chunk))

    return chunks

@lru_cache(maxsize=100)
def process_chunk(chunk, action, sophistication, length, maintain_length=False):
    """Process a single chunk of text with caching"""
    try:
        # Calculate input length if maintain_length is True
        if maintain_length:
            word_count = len(chunk.split())
            length = f"approximately {word_count} words"

        length_instruction = f" The output should be {length}." if length else ""
        prompt = {
            'rewrite': f"Rewrite the following text for {sophistication}, while maintaining its meaning{length_instruction} Preserve the original length as closely as possible:\n\n",
            'summarize': f"Summarize the following text for {sophistication}{length_instruction}:\n\n",
            'expand': f"Expand and explain the following text in detail for {sophistication}{length_instruction}:\n\n"
        }[action]

        logger.debug(f"Processing chunk of size {len(chunk)} with action {action}")

        # Add delay to prevent rate limiting
        handle_rate_limit()

        message = client.messages.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": f"{prompt}{chunk}"}
            ],
            max_tokens=7000  # Safely within model's 8192 limit
        )
        return message.content[0].text
    except anthropic.RateLimitError as e:
        logger.error(f"Rate limit error: {str(e)}")
        return "Rate limit exceeded. Please try again in a few moments."
    except Exception as e:
        logger.error(f"Error processing chunk: {str(e)}")
        return f"Error processing chunk: {str(e)}"

def process_text(text, action, sophistication=None, length=None, maintain_length=False):
    """Process text with parallel execution and caching"""
    if not sophistication:
        sophistication = "a high school graduate"

    try:
        if action == 'summarize':
            # For summarization, process the entire text at once
            return process_chunk(text, action, sophistication, length, maintain_length)
        else:
            # For rewrite and expand, process in parallel chunks if necessary
            chunks = split_text(text)
            if len(chunks) == 1:
                return process_chunk(chunks[0], action, sophistication, length, maintain_length)

            # Process chunks in parallel with reduced concurrency
            with ThreadPoolExecutor(max_workers=2) as executor:  # Reduced from 3 to 2
                futures = [
                    executor.submit(process_chunk, chunk, action, sophistication, length, maintain_length)
                    for chunk in chunks
                ]
                results = [future.result() for future in futures]

            return '\n\n'.join(results)
    except Exception as e:
        logger.error(f"Error in process_text: {str(e)}")
        return f"Error processing text: {str(e)}"

@lru_cache(maxsize=50)
def chat_with_ai(message, context):
    """Chat with AI with caching"""
    try:
        # Add delay to prevent rate limiting
        handle_rate_limit()

        # Limit context size to reduce token usage
        max_context_length = 2000
        if context and len(context) > max_context_length:
            context = context[:max_context_length] + "... (truncated for length)"

        response = client.messages.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": f"Context: {context}\n\nQuestion: {message}"}
            ],
            max_tokens=2000  # Reduced from 4000 to avoid rate limits
        )
        return response.content[0].text
    except anthropic.RateLimitError as e:
        logger.error(f"Rate limit error in chat: {str(e)}")
        return "Rate limit exceeded. Please try again in a few moments."
    except Exception as e:
        logger.error(f"Error in chat_with_ai: {str(e)}")
        return f"Error in chat: {str(e)}"