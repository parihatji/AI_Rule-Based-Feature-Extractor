FROM python:3.11-slim

# Tesseract + PDF rendering system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-hin \
    libgl1 \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV OCR_LANGUAGES=eng+hin

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV TIKTOKEN_CACHE_DIR=/app/tokenizers
RUN python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"

COPY src/ ./src/
COPY prompts/ ./prompts/

RUN useradd --create-home appuser && mkdir -p /app/data/uploads && chown -R appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
