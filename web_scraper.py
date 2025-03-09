import requests
from bs4 import BeautifulSoup
import logging
import re

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def clean_text(text):
    """Clean and format extracted text"""
    # Remove multiple newlines and spaces
    text = re.sub(r'\n\s*\n', '\n\n', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def fetch_wikisource_paragraph(author):
    """Search for a paragraph from Wikisource with better error handling"""
    try:
        # First try direct author page
        author_url = f"https://en.wikisource.org/wiki/Author:{author.replace(' ', '_')}"
        response = requests.get(author_url)
        
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            content_div = soup.find('div', class_='mw-parser-output')
            
            if content_div:
                # Get all paragraphs that aren't empty and don't contain specific classes
                paragraphs = [p.get_text() for p in content_div.find_all('p') 
                            if p.get_text().strip() and 
                            not p.find_parent(class_=['searchresults', 'noarticletext'])]
                
                if paragraphs:
                    return clean_text('\n\n'.join(paragraphs[:2]))  # Return first two paragraphs
                
        # If direct author page fails, try searching for works
        search_url = f"https://en.wikisource.org/w/index.php?search={author.replace(' ', '+')}+hastemplate%3A%22Author%22&title=Special%3ASearch"
        response = requests.get(search_url)
        
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            results = soup.find_all('div', class_='mw-search-result-heading')
            
            if results:
                # Try first result
                first_result = results[0].find('a')
                if first_result and 'href' in first_result.attrs:
                    work_url = 'https://en.wikisource.org' + first_result['href']
                    work_response = requests.get(work_url)
                    
                    if work_response.status_code == 200:
                        work_soup = BeautifulSoup(work_response.text, "html.parser")
                        content_div = work_soup.find('div', class_='mw-parser-output')
                        
                        if content_div:
                            paragraphs = [p.get_text() for p in content_div.find_all('p') 
                                        if p.get_text().strip() and 
                                        not p.find_parent(class_=['searchresults', 'noarticletext'])]
                            
                            if paragraphs:
                                return clean_text('\n\n'.join(paragraphs[:2]))
        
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
    # Try Wikisource first
    content = fetch_wikisource_paragraph(author)
    
    # If no content from Wikisource, try Wikipedia
    if not content:
        content = fetch_wikipedia_snippet(author)
    
    # If still no content, return error message
    if not content:
        return f"Sorry, no content found for {author}. Please try another author name."
        
    return content
