import logging
from ai_processor import chat_with_ai

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def get_author_content(author):
    """Get substantial authentic quotes or excerpts from the specified author using AI"""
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

    try:
        response = chat_with_ai(prompt, "")
        return response
    except Exception as e:
        logger.error(f"Error getting author content: {str(e)}")
        return f"Sorry, I couldn't fetch a quote from {author} at the moment. Please try again."