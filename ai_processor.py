import os
import sys
import time
import anthropic
from anthropic import Anthropic
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import logging

# Initialize logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# Initialize API clients
primary_key = os.environ.get('ANTHROPIC_API_KEY')
backup_key = os.environ.get('BACKUP_ANTHROPIC_API_KEY')

if not primary_key and not backup_key:
    print('Warning: No Anthropic API keys available')
    primary_key = backup_key = "dummy-key-for-development"

primary_client = Anthropic(api_key=primary_key)
backup_client = Anthropic(api_key=backup_key) if backup_key else None

MODEL = "claude-3-5-sonnet-20241022"  # Latest Claude model as of March 2025

@lru_cache(maxsize=100)
def process_chunk(chunk, action, sophistication, length, maintain_length=False, author_style='', retry_count=0, current_client=None):
    """Process a single chunk of text with caching and client failover"""
    try:
        if current_client is None:
            current_client = primary_client

        if maintain_length:
            word_count = len(chunk.split())
            length = f"approximately {word_count} words"

        length_instruction = f" The output should be {length}." if length else ""

        # Enhanced author style instruction with meticulous style matching
        style_instruction = ""
        if author_style:
            style_instruction = f"""
IMPORTANT: You must rewrite this text to be INDISTINGUISHABLE from {author_style}'s authentic writing. 
Study and replicate with absolute precision:

1. {author_style}'s exact vocabulary and unique word choices
2. Their specific sentence structures and patterns
3. Their distinctive philosophical viewpoint and way of thinking
4. Their characteristic rhetorical devices and argumentative style
5. Their precise tone, voice and mannerisms
6. The way they construct and sequence their arguments
7. Their trademark stylistic flourishes and habits

The rewritten text must read as if it was a newly discovered piece of {author_style}'s original writing.
Analyze their style meticulously before rewriting.

Using these exact patterns, rewrite the following text to be unmistakably in {author_style}'s authentic voice:"""

        # Construct prompt with enhanced style emphasis
        prompt = {
            'rewrite': f"{'Transform the following text.' + style_instruction if author_style else 'Rewrite the following text for ' + sophistication}{length_instruction}\n\n",
            'summarize': f"Summarize the following text for {sophistication}{length_instruction}:\n\n",
            'expand': f"Expand and explain the following text in detail for {sophistication}{length_instruction}:\n\n"
        }[action]

        logger.debug(f"Processing chunk of size {len(chunk)} with action {action}")

        # Add system message for author style
        messages = []
        if author_style:
            messages.append({
                "role": "system",
                "content": f"You are an expert in {author_style}'s writing with deep knowledge of their complete works, philosophical perspectives, and characteristic patterns. You must maintain absolute fidelity to their authentic style."
            })

        messages.append({
            "role": "user",
            "content": f"{prompt}{chunk}"
        })

        message = current_client.messages.create(
            model=MODEL,
            messages=messages,
            max_tokens=4000,
            temperature=0.2  # Lower temperature for more precise style matching
        )
        return message.content[0].text

    except (anthropic.RateLimitError, anthropic.APIStatusError) as e:
        if isinstance(e, anthropic.APIStatusError) and e.status_code != 529:
            raise

        logger.warning(f"API error with current client: {str(e)}")
        next_client = get_available_client(current_client)

        if next_client != current_client:
            # Try with backup client immediately
            return process_chunk(chunk, action, sophistication, length, maintain_length, author_style, retry_count, next_client)

        # If no backup available or already using backup, implement backoff
        retry_count = handle_rate_limit(retry_count)
        return process_chunk(chunk, action, sophistication, length, maintain_length, author_style, retry_count, current_client)

    except Exception as e:
        logger.error(f"Error processing chunk: {str(e)}")
        if "service is currently busy" in str(e).lower():
            return "The service is experiencing high traffic. Please try again in a few moments."
        return f"Error processing text: {str(e)}"

def handle_rate_limit(retry_count=0, max_retries=5):
    """Handle rate limit by implementing exponential backoff"""
    if retry_count >= max_retries:
        raise Exception("Service is currently busy. Please try again in a few moments.")

    wait_time = min(4 ** retry_count, 60)  # Cap at 60 seconds
    logger.debug(f"Service busy. Waiting {wait_time} seconds before retry.")
    time.sleep(wait_time)
    return retry_count + 1

def get_available_client(current_client):
    """Switch between primary and backup clients"""
    if current_client == primary_client and backup_client:
        logger.debug("Switching to backup API key")
        return backup_client
    elif current_client == backup_client:
        logger.debug("Switching back to primary API key")
        return primary_client
    return current_client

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
def chat_with_ai(message, context, retry_count=0, current_client=None):
    """Chat with AI with caching and client failover"""
    try:
        if current_client is None:
            current_client = primary_client

        # Limit context size to reduce token usage
        max_context_length = 1000
        if context and len(context) > max_context_length:
            context = context[:max_context_length] + "... (truncated for length)"

        response = current_client.messages.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": f"Context: {context}\n\nQuestion: {message}"}
            ],
            max_tokens=1000
        )
        return response.content[0].text

    except (anthropic.RateLimitError, anthropic.APIStatusError) as e:
        if isinstance(e, anthropic.APIStatusError) and e.status_code != 529:
            raise

        logger.warning(f"API error in chat with current client: {str(e)}")
        next_client = get_available_client(current_client)

        if next_client != current_client:
            # Try with backup client immediately
            return chat_with_ai(message, context, retry_count, next_client)

        # If no backup available or already using backup, implement backoff
        retry_count = handle_rate_limit(retry_count)
        return chat_with_ai(message, context, retry_count, current_client)

    except Exception as e:
        logger.error(f"Error in chat_with_ai: {str(e)}")
        if "service is currently busy" in str(e).lower():
            return "The service is experiencing high traffic. Please try again in a few moments."
        return f"Error in chat: {str(e)}"

def split_text(text, max_chunk_size=4000):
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

from web_scraper import get_author_content
def get_perplexity_style_rewrite(text, author_style):
    """Use Perplexity API for advanced style analysis and rewriting"""
    try:
        if not perplexity_key:
            raise ValueError("Perplexity API key not found")

        # First get authentic author content for style analysis
        author_content = get_author_content(author_style)
        style_content = author_content["content"]
        style_message = author_content["message"]

        # Construct a detailed prompt for Perplexity
        messages = [
            {
                "role": "system",
                "content": f"You are an expert in {author_style}'s writing style, with deep knowledge of their work, philosophical perspectives, and characteristic writing patterns."
            },
            {
                "role": "user",
                "content": f"""First, analyze this authentic sample of {author_style}'s writing:

{style_content}

Now, rewrite the following text to perfectly match {author_style}'s unique style. The rewrite must be UNMISTAKABLY in their voice, matching:
1. Their exact sentence structures and patterns
2. Their specific vocabulary and word choices
3. Their signature rhetorical devices
4. Their philosophical worldview and perspective
5. Their characteristic tone and argumentative approach

Text to rewrite:
{text}

Make it read as if it was a newly discovered piece of {author_style}'s writing."""
            }
        ]

        response = requests.post(
            "https://api.perplexity.ai/chat/completions",
            headers={
                "Authorization": f"Bearer {perplexity_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "llama-3.1-sonar-small-128k-online",
                "messages": messages,
                "temperature": 0.3  # Lower temperature for more focused style matching
            }
        )

        if response.status_code != 200:
            raise Exception(f"Perplexity API error: {response.status_code}")

        data = response.json()
        if not data.get('choices') or not data['choices'][0].get('message'):
            raise Exception("Invalid response format from Perplexity API")

        result = data['choices'][0]['message']['content']

        if style_message:
            result = f"{style_message}\n\n{result}"

        return result

    except Exception as e:
        logger.error(f"Error in Perplexity style rewrite: {str(e)}")
        # Fall back to Anthropic if Perplexity fails
        return None

import requests
perplexity_key = os.environ.get('PERPLEXITY_API_KEY')