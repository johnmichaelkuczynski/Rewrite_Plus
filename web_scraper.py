import logging
import os
import requests
from datetime import datetime
from ai_processor import chat_with_ai

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def validate_perplexity_key():
    """Validate the Perplexity API key with a simple test request"""
    api_key = os.environ.get("PERPLEXITY_API_KEY")
    if not api_key:
        logger.error("Perplexity API key not found in environment")
        return False

    try:
        response = requests.post(
            "https://api.perplexity.ai/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "llama-3.1-sonar-small-128k-online",
                "messages": [
                    {
                        "role": "system",
                        "content": "Validate API key with minimal response."
                    },
                    {
                        "role": "user",
                        "content": "Test connection"
                    }
                ],
                "max_tokens": 5
            }
        )

        if response.status_code == 200:
            logger.debug("Perplexity API key validated successfully")
            return True
        else:
            logger.error(f"Perplexity API validation failed: {response.status_code}")
            return False
    except Exception as e:
        logger.error(f"Error validating Perplexity API key: {str(e)}")
        return False

def is_copyrighted(author):
    """
    Check if an author's work is likely still under copyright.
    General rule: works published before 1928 are public domain in the US.
    """
    current_year = datetime.now().year

    # List of well-known public domain authors and their death years
    public_domain_authors = {
        "william shakespeare": 1616,
        "jane austen": 1817,
        "charles dickens": 1870,
        "emily dickinson": 1886,
        "oscar wilde": 1900,
        "mark twain": 1910,
        "leo tolstoy": 1910,
        "fyodor dostoevsky": 1881,
        "edgar allan poe": 1849,
        "walt whitman": 1892,
        "emily bronte": 1848,
        "charlotte bronte": 1855,
        "virginia woolf": 1941,
        "franz kafka": 1924,
        "homer": -800,  # Approximate
        "plato": -347,
        "aristotle": -322,
    }

    author_lower = author.lower()

    # Check if author is in our public domain list
    if author_lower in public_domain_authors:
        return False

    # Generate AI response to check if author is contemporary
    prompt = f"""Is {author} a contemporary or modern author whose works are likely still under copyright protection? 
    Please respond with ONLY 'yes' or 'no'. Consider that works published before 1928 are generally public domain in the US."""

    try:
        response = chat_with_ai(prompt, "").lower().strip()
        return response == "yes"
    except Exception as e:
        logger.error(f"Error checking copyright status: {str(e)}")
        # If we can't determine, assume copyrighted to be safe
        return True

def get_public_domain_excerpt(author):
    """Fetch real excerpt for public domain authors"""
    prompt = f"""Please provide a substantial excerpt from {author}'s work that is approximately one page in length (around 250-300 words). 
    The response should:
    1. ONLY include the actual text written by {author} - no commentary
    2. Be a continuous excerpt from a single work
    3. Include the title of the work at the beginning
    4. Be a complete thought or scene
    5. Include only the most powerful and meaningful passages

    Format:
    From [Work Title]

    [The exact quote]"""

    try:
        return chat_with_ai(prompt, "")
    except Exception as e:
        logger.error(f"Error getting public domain excerpt: {str(e)}")
        raise

def get_copyrighted_author_summary(author):
    """Create a summary of key themes and ideas from the author's work using Perplexity API"""
    api_key = os.environ.get("PERPLEXITY_API_KEY")
    if not api_key:
        raise ValueError("Perplexity API key not found")

    try:
        response = requests.post(
            "https://api.perplexity.ai/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "llama-3.1-sonar-small-128k-online",
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a knowledgeable literary expert. Provide accurate, factual information about authors and their works."
                    },
                    {
                        "role": "user",
                        "content": f"""Provide a comprehensive but concise overview of {author}'s work that includes:
                        1. A factual description of their most significant work or concept
                        2. Their main themes and writing style
                        3. Their influence on literature or their field
                        4. A brief analysis of what makes their writing unique

                        Format as a clear, academic summary. Avoid direct quotes longer than a few words."""
                    }
                ]
            }
        )

        if response.status_code != 200:
            raise Exception(f"Perplexity API error: {response.status_code}")

        data = response.json()
        if not data.get('choices') or not data['choices'][0].get('message'):
            raise Exception("Invalid response format from Perplexity API")

        return data['choices'][0]['message']['content']

    except Exception as e:
        logger.error(f"Error creating author summary with Perplexity: {str(e)}")
        # Fallback to Claude/Anthropic if Perplexity fails
        logger.info("Falling back to default AI for author summary")
        return chat_with_ai(f"""Please provide a brief summary about {author}'s work that includes:
        1. A factual overview of one significant work or concept (2-3 sentences)
        2. Key themes or ideas they are known for (2-3 points)
        3. Their influence on their field

        Format the response as a brief academic summary, avoiding any direct quotes or extensive paraphrasing.""", "")

def get_author_content(author):
    """Get content based on copyright status"""
    try:
        # Check copyright status
        copyrighted = is_copyrighted(author)

        if copyrighted:
            # For copyrighted authors, provide a summary instead
            summary = get_copyrighted_author_summary(author)
            return {
                "content": summary,
                "is_copyrighted": True,
                "message": f"Note: Due to copyright restrictions, I cannot provide direct quotes or extensive paraphrases from {author}'s work. Instead, here is a brief academic summary of their key ideas and influence."
            }
        else:
            # For public domain authors, fetch real excerpt
            excerpt = get_public_domain_excerpt(author)
            return {
                "content": excerpt,
                "is_copyrighted": False,
                "message": None
            }
    except Exception as e:
        logger.error(f"Error getting author content: {str(e)}")
        return {
            "content": f"Sorry, I couldn't fetch content from {author} at the moment. Please try again.",
            "is_copyrighted": None,
            "message": str(e)
        }