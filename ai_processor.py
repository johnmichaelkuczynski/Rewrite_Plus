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

def handle_rate_limit(retry_count=0, max_retries=5):
    """Handle rate limit by implementing exponential backoff"""
    if retry_count >= max_retries:
        raise Exception("Service is currently busy. Please try again in a few moments.")

    wait_time = min(4 ** retry_count, 60)  # Cap at 60 seconds
    logger.debug(f"Service busy. Waiting {wait_time} seconds before retry.")
    time.sleep(wait_time)
    return retry_count + 1

def split_text(text, max_chunk_size=4000):  # Reduced from 8000 to 4000
    """Split text into chunks while preserving paragraph structure"""
    if len(text) <= max_chunk_size:
        return [text]

    # Split text into paragraphs
    paragraphs = text.split('\n\n')
    chunks = []
    current_chunk = []
    current_size = 0

    for paragraph in paragraphs:
        paragraph_size = len(paragraph)
        # If adding this paragraph would exceed max size and we have content, create a new chunk
        if current_size + paragraph_size > max_chunk_size and current_chunk:
            chunks.append('\n\n'.join(current_chunk))
            current_chunk = [paragraph]
            current_size = paragraph_size
        else:
            current_chunk.append(paragraph)
            current_size += paragraph_size

    # Add the last chunk if there's anything left
    if current_chunk:
        chunks.append('\n\n'.join(current_chunk))

    return chunks

@lru_cache(maxsize=100)
def process_chunk(chunk, action, sophistication, length, maintain_length=False, author_style='', retry_count=0):
    """Process a single chunk of text with caching"""
    try:
        # Calculate input length if maintain_length is True
        if maintain_length:
            word_count = len(chunk.split())
            length = f"approximately {word_count} words"

        length_instruction = f" The output should be {length}." if length else ""

        # Add author style handling
        style_instruction = ""
        if author_style:
            style_instruction = f" Write this in the style of {author_style}, mimicking their writing style, tone, and typical expressions."

        prompt = {
            'rewrite': f"Rewrite the following text{' for ' + sophistication if not author_style else ''}{style_instruction}{length_instruction} Preserve the original length as closely as possible:\n\n",
            'summarize': f"Summarize the following text for {sophistication}{length_instruction}:\n\n",
            'expand': f"Expand and explain the following text in detail for {sophistication}{length_instruction}:\n\n"
        }[action]

        logger.debug(f"Processing chunk of size {len(chunk)} with action {action}")

        message = client.messages.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": f"{prompt}{chunk}"}
            ],
            max_tokens=4000
        )
        return message.content[0].text
    except anthropic.RateLimitError as e:
        logger.warning(f"Rate limit error: {str(e)}")
        retry_count = handle_rate_limit(retry_count)
        return process_chunk(chunk, action, sophistication, length, maintain_length, author_style, retry_count)
    except anthropic.APIStatusError as e:
        if e.status_code == 529:  # Overloaded error
            logger.warning(f"Service overloaded: {str(e)}")
            retry_count = handle_rate_limit(retry_count)
            return process_chunk(chunk, action, sophistication, length, maintain_length, author_style, retry_count)
        raise
    except Exception as e:
        logger.error(f"Error processing chunk: {str(e)}")
        if "max retries exceeded" in str(e).lower():
            return "Service is currently busy. Please try again in a few moments."
        return f"Error processing text: {str(e)}"

def process_text(text, action, sophistication=None, length=None, maintain_length=False, author_style=''):
    """Process text with parallel execution and caching"""
    if not sophistication and not author_style:
        sophistication = "a high school graduate"

    try:
        if action == 'summarize':
            # For summarization, process the entire text at once
            return process_chunk(text, action, sophistication, length, maintain_length, author_style)
        else:
            # For rewrite and expand, process in parallel chunks if necessary
            chunks = split_text(text)
            if len(chunks) == 1:
                return process_chunk(chunks[0], action, sophistication, length, maintain_length, author_style)

            # Process chunks in parallel with reduced concurrency
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = [
                    executor.submit(process_chunk, chunk, action, sophistication, length, maintain_length, author_style)
                    for chunk in chunks
                ]
                results = [future.result() for future in futures]

            return '\n\n'.join(results)
    except Exception as e:
        logger.error(f"Error in process_text: {str(e)}")
        if "service is currently busy" in str(e).lower():
            return "The service is experiencing high traffic. Please try again in a few moments."
        return f"Error processing text: {str(e)}"

@lru_cache(maxsize=50)
def chat_with_ai(message, context, retry_count=0):
    """Chat with AI with caching"""
    try:
        # Limit context size to reduce token usage
        max_context_length = 1000  # Reduced from 2000
        if context and len(context) > max_context_length:
            context = context[:max_context_length] + "... (truncated for length)"

        response = client.messages.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": f"Context: {context}\n\nQuestion: {message}"}
            ],
            max_tokens=1000  # Reduced from 2000
        )
        return response.content[0].text
    except anthropic.RateLimitError as e:
        logger.warning(f"Rate limit error in chat: {str(e)}")
        retry_count = handle_rate_limit(retry_count)
        return chat_with_ai(message, context, retry_count)
    except anthropic.APIStatusError as e:
        if e.status_code == 529:  # Overloaded error
            logger.warning(f"Service overloaded in chat: {str(e)}")
            retry_count = handle_rate_limit(retry_count)
            return chat_with_ai(message, context, retry_count)
        raise
    except Exception as e:
        logger.error(f"Error in chat_with_ai: {str(e)}")
        if "service is currently busy" in str(e).lower():
            return "The service is experiencing high traffic. Please try again in a few moments."
        return f"Error in chat: {str(e)}"