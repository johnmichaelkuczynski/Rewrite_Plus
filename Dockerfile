FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=5000

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Python-only app: no Node/npm or frontend build is required.
# Hashed, locked dependencies are installed exactly once from public PyPI.
COPY requirements.txt ./
RUN pip install --no-cache-dir --require-hashes --index-url https://pypi.org/simple -r requirements.txt

COPY app.py ai_processor.py ai_detector.py humanizer.py billing.py google_auth.py main.py models.py web_scraper.py gunicorn.conf.py ./
COPY templates/ templates/
COPY static/ static/
COPY generated-icon.png ./
COPY attached_assets/zhi_logoc_1787652283138.png attached_assets/
RUN python -m compileall -q . \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p uploads && chown appuser:appuser uploads
USER appuser
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','5000')+'/healthz', timeout=4)"
CMD ["gunicorn", "--config", "gunicorn.conf.py", "main:app"]
