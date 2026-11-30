"""GPTHuman API client: rewrites AI-generated text so it reads as human-written.

API reference: https://docs.gpthuman.ai/api-reference/v1/humanize/post
Each request accepts 250 characters to 2,500 words, so longer texts are split
on paragraph boundaries and humanized piece by piece.
"""
import os
import re

import requests

GPTHUMAN_URL = 'https://api.gpthuman.ai/v1/humanize'
MIN_CHARS = 250
MAX_WORDS_PER_REQUEST = 2000  # stays safely under the API's 2,500-word limit
TIMEOUT_SECONDS = 180


class HumanizerError(Exception):
    pass


def humanizer_configured():
    return bool(os.environ.get('GPTHUMAN_API_KEY'))


def _split_for_api(text):
    """Group paragraphs into pieces of at most MAX_WORDS_PER_REQUEST words."""
    paragraphs = [p for p in re.split(r'\n\s*\n', text) if p.strip()]
    pieces, current, count = [], [], 0
    for para in paragraphs:
        words = len(para.split())
        if words > MAX_WORDS_PER_REQUEST:
            # Very long single paragraph: break it at sentence ends.
            sentences = re.split(r'(?<=[.!?])\s+', para)
            for sentence in sentences:
                n = len(sentence.split())
                if current and count + n > MAX_WORDS_PER_REQUEST:
                    pieces.append('\n\n'.join(current))
                    current, count = [], 0
                current.append(sentence)
                count += n
            continue
        if current and count + words > MAX_WORDS_PER_REQUEST:
            pieces.append('\n\n'.join(current))
            current, count = [], 0
        current.append(para)
        count += words
    if current:
        pieces.append('\n\n'.join(current))

    # The API rejects pieces under 250 characters; fold a short tail into the previous piece.
    if len(pieces) > 1 and len(pieces[-1]) < MIN_CHARS:
        tail = pieces.pop()
        pieces[-1] = pieces[-1] + '\n\n' + tail
    return pieces


def _humanize_piece(piece, api_key):
    try:
        resp = requests.post(
            GPTHUMAN_URL,
            headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
            json={'text': piece},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise HumanizerError(f'Could not reach the humanizer service: {exc}') from exc

    try:
        data = resp.json()
    except ValueError:
        data = {}

    if resp.status_code != 200 or not data.get('output'):
        detail = data.get('description') or data.get('error') or data.get('message') or resp.text[:300]
        raise HumanizerError(f'Humanizer error ({resp.status_code}): {detail}')
    return data


def humanize_text(text):
    """Return (humanized_text, metadata) for the given text."""
    api_key = os.environ.get('GPTHUMAN_API_KEY')
    if not api_key:
        raise HumanizerError('The humanizer API key (GPTHUMAN_API_KEY) is not set.')

    text = (text or '').strip()
    if len(text) < MIN_CHARS:
        raise HumanizerError(f'The output must be at least {MIN_CHARS} characters long to humanize.')

    outputs, scores = [], []
    for piece in _split_for_api(text):
        data = _humanize_piece(piece, api_key)
        outputs.append(data['output'].strip())
        if data.get('humanScore') is not None:
            scores.append(data['humanScore'])

    meta = {'pieces': len(outputs)}
    if scores:
        meta['human_score'] = round(sum(scores) / len(scores), 1)
    return '\n\n'.join(outputs), meta
