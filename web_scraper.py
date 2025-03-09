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

def get_actual_passage(author):
    """Get a real passage from the author's work to paraphrase"""
    prompt = f"""Please select a significant passage (around 250-300 words) from one of {author}'s most well-known works. 
    The response should include:
    1. The title of the work
    2. A brief context for the passage (1-2 sentences)
    3. The actual passage

    Format:
    Title: [Work title]
    Context: [Brief context]
    Passage: [The actual text]"""

    try:
        return chat_with_ai(prompt, "")
    except Exception as e:
        logger.error(f"Error getting actual passage: {str(e)}")
        raise

def create_paraphrase(passage_data):
    """Create a copyright-safe paraphrase of the given passage"""
    try:
        # Extract components from the passage data
        lines = passage_data.split('\n')
        title = ''
        context = ''
        passage = ''

        current_section = None
        for line in lines:
            if line.startswith('Title:'):
                current_section = 'title'
                title = line.replace('Title:', '').strip()
            elif line.startswith('Context:'):
                current_section = 'context'
                context = line.replace('Context:', '').strip()
            elif line.startswith('Passage:'):
                current_section = 'passage'
            elif current_section == 'passage':
                passage += line + '\n'

        passage = passage.strip()

        prompt = f"""Create a careful paraphrase of the following passage that:
        1. Maintains the core ideas and themes
        2. Uses different sentence structures and vocabulary
        3. Avoids direct quotations
        4. Preserves the general tone and style
        5. Is roughly the same length

        Original work: {title}
        Original context: {context}
        Original passage:
        {passage}

        Begin the paraphrase with: "Based on '{title}', here is a paraphrase that captures the essence of this passage:"""

        return chat_with_ai(prompt, passage)
    except Exception as e:
        logger.error(f"Error creating paraphrase: {str(e)}")
        raise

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

def get_author_content(author):
    """Get content based on copyright status - direct quotes for public domain, paraphrased content for copyrighted works"""
    try:
        # Check copyright status
        copyrighted = is_copyrighted(author)

        if copyrighted:
            # For copyrighted authors, get and paraphrase actual content
            original_passage = get_actual_passage(author)
            paraphrased = create_paraphrase(original_passage)
            return {
                "content": paraphrased,
                "is_copyrighted": True,
                "message": f"Note: Due to copyright restrictions, this is a careful paraphrase of {author}'s work, not a direct quote."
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