"""GPTZero API client for AI-detection scores.

API reference: https://docs.gptzero.me/api-reference (POST /v2/predict/text).
"""
import os

import requests

GPTZERO_URL = 'https://api.gptzero.me/v2/predict/text'
MAX_CHARS = 150000  # GPTZero API-plan limit per request
TIMEOUT_SECONDS = 120


class DetectorError(Exception):
    pass


def detect_ai(text):
    api_key = os.environ.get('GPTZERO_API_KEY')
    if not api_key:
        raise DetectorError('The AI-detection API key (GPTZERO_API_KEY) is not set.')

    text = (text or '').strip()[:MAX_CHARS]
    if not text:
        raise DetectorError('There is no text to scan.')

    try:
        resp = requests.post(
            GPTZERO_URL,
            headers={'x-api-key': api_key, 'Content-Type': 'application/json'},
            json={'document': text},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise DetectorError(f'Could not reach GPTZero: {exc}') from exc

    try:
        data = resp.json()
    except ValueError:
        data = {}
    docs = data.get('documents') or []
    if resp.status_code != 200 or not docs:
        detail = data.get('error') or data.get('message') or resp.text[:300]
        raise DetectorError(f'GPTZero error ({resp.status_code}): {detail}')

    doc = docs[0]
    probs = doc.get('class_probabilities') or {}
    return {
        'ai': round(100 * float(probs.get('ai', 0))),
        'mixed': round(100 * float(probs.get('mixed', 0))),
        'human': round(100 * float(probs.get('human', 0))),
        'predicted_class': doc.get('predicted_class'),
        'message': doc.get('result_message'),
    }
