import requests
from bs4 import BeautifulSoup
import logging
import re
import random

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def clean_text(text):
    """Clean and format extracted text"""
    # Remove multiple newlines and spaces
    text = re.sub(r'\n\s*\n', '\n\n', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def get_random_work_url(author):
    """Get a random work URL for the given author from Wikisource"""
    try:
        # Try to find author's works page
        works_url = f"https://en.wikisource.org/wiki/Author:{author.replace(' ', '_')}/works"
        response = requests.get(works_url)

        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            work_links = soup.select('div.mw-parser-output ul li a[href^="/wiki/"]')

            if work_links:
                # Filter out non-work links (like "Author:", "Category:", etc.)
                valid_works = [link for link in work_links 
                             if not any(x in link['href'] for x in ['Author:', 'Category:', 'Help:', 'Special:'])]

                if valid_works:
                    random_work = random.choice(valid_works)
                    return 'https://en.wikisource.org' + random_work['href']

        # If no works page, try main author page
        author_url = f"https://en.wikisource.org/wiki/Author:{author.replace(' ', '_')}"
        response = requests.get(author_url)

        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            work_links = soup.select('div.mw-parser-output ul li a[href^="/wiki/"]')

            if work_links:
                valid_works = [link for link in work_links 
                             if not any(x in link['href'] for x in ['Author:', 'Category:', 'Help:', 'Special:'])]

                if valid_works:
                    random_work = random.choice(valid_works)
                    return 'https://en.wikisource.org' + random_work['href']

        return None

    except Exception as e:
        logger.error(f"Error finding author's works: {str(e)}")
        return None

def fetch_wikisource_excerpt(author):
    """Fetch an excerpt from one of the author's works on Wikisource"""
    try:
        work_url = get_random_work_url(author)
        if not work_url:
            return None

        response = requests.get(work_url)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            content_div = soup.find('div', class_='prp-pages-output') or soup.find('div', class_='mw-parser-output')

            if content_div:
                # Get all paragraphs that aren't empty and don't contain specific classes
                paragraphs = [p.get_text() for p in content_div.find_all('p') 
                            if p.get_text().strip() and 
                            not p.find_parent(class_=['searchresults', 'noarticletext'])]

                if paragraphs:
                    # Get a random selection of 2-3 consecutive paragraphs
                    start_idx = random.randint(0, max(0, len(paragraphs) - 3))
                    excerpt = '\n\n'.join(paragraphs[start_idx:start_idx + random.randint(2, 3)])
                    return clean_text(excerpt)

        return None

    except Exception as e:
        logger.error(f"Error fetching from Wikisource: {str(e)}")
        return None

def fetch_wikipedia_snippet(author):
    """Fetch a snippet about the author from Wikipedia as fallback"""
    try:
        url = f"https://en.wikipedia.org/wiki/{author.replace(' ', '_')}"
        response = requests.get(url)

        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            content_div = soup.find('div', class_='mw-parser-output')

            if content_div:
                # Get first few paragraphs that aren't empty or coordinates
                paragraphs = []
                for p in content_div.find_all('p'):
                    if p.get_text().strip() and not p.find(class_='coordinates'):
                        paragraphs.append(p.get_text())
                        if len(paragraphs) >= 2:  # Get first two non-empty paragraphs
                            break

                if paragraphs:
                    return clean_text('\n\n'.join(paragraphs))

        return None

    except Exception as e:
        logger.error(f"Error fetching from Wikipedia: {str(e)}")
        return None

def get_author_content(author):
    """Main function to get author content with fallback mechanism"""
    # Try to get an actual excerpt from author's works
    content = fetch_wikisource_excerpt(author)

    # If no content from works, try Wikipedia bio as fallback
    if not content:
        content = fetch_wikipedia_snippet(author)
        if content:
            content = f"(No works found. Here's some information about {author}:)\n\n{content}"

    # If still no content, return error message
    if not content:
        return f"Sorry, no content found for {author}. Please try another author name."

    return content