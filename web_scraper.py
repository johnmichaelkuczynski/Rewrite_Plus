import logging
from datetime import datetime
from ai_processor import chat_with_ai

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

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

def generate_style_imitation(author):
    """Generate a passage in the style of the given author using AI"""
    prompt = f"""Write a new, original passage (250-300 words) in the exact style of {author}. 
    The passage should:
    1. Capture the author's distinctive voice, vocabulary, and sentence structure
    2. Maintain their typical themes and subject matter
    3. Be completely original, not a modification of their existing work
    4. Be approximately one page in length

    Format the response exactly like this:
    From [A Title in the Style of {author}]

    [The generated passage]"""

    try:
        return chat_with_ai(prompt, "")
    except Exception as e:
        logger.error(f"Error generating style imitation: {str(e)}")
        raise

def get_author_content(author):
    """Get substantial authentic quotes or excerpts from the specified author using AI"""
    try:
        # Check copyright status
        copyrighted = is_copyrighted(author)

        if copyrighted:
            # For copyrighted authors, generate a style imitation
            imitation = generate_style_imitation(author)
            return {
                "content": imitation,
                "is_copyrighted": True,
                "message": f"Note: Due to copyright restrictions, this is an AI-generated passage in the style of {author}, not an actual excerpt."
            }
        else:
            # For public domain authors, fetch real excerpt
            prompt = f"""Please provide a substantial excerpt from {author}'s work that is approximately one page in length (around 250-300 words). 
            The response should:
            1. ONLY include the actual text written by {author} - no commentary, analysis, or context
            2. Be a continuous excerpt from a single work, not multiple quotes stitched together
            3. Include the title of the work at the beginning
            4. Be a complete thought or scene, not cut off mid-sentence
            5. Include only the most powerful and meaningful passages

            Format the response exactly like this, with no additional text:
            From [Work Title]

            [The exact quote]"""

            response = chat_with_ai(prompt, "")
            return {
                "content": response,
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