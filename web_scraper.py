import logging
from ai_processor import chat_with_ai

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def get_author_content(author):
    """Get authentic quotes or excerpts from the specified author using AI"""
    prompt = f"""Please provide a famous authentic quote or excerpt from {author}'s work. 
    The response should:
    1. Only include actual text written by {author}
    2. Include the title of the work it's from
    3. Be between 2-4 sentences long
    4. Be directly quoted, not paraphrased

    Format the response as:
    From [Work Title]:
    "[The exact quote]"
    """

    try:
        response = chat_with_ai(prompt, "")
        return response
    except Exception as e:
        logger.error(f"Error getting author content: {str(e)}")
        return f"Sorry, I couldn't fetch a quote from {author} at the moment. Please try again."