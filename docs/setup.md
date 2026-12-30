# Setup Guide

## Option A — Docker (recommended)

1. Copy the environment template. A provider key is optional.
   ```bash
   cp .env.example .env
   ```
2. Start the stack:
   ```bash
   docker compose -f docker/docker-compose.yml up --build
   ```
3. The API is available at `http://localhost:8000`, docs at `http://localhost:8000/docs`.

This option requires no local Tesseract or PostgreSQL install — both run inside containers.

## Option B — Local Python environment

### Prerequisites

- Python 3.11+
- SQLite is included with Python for the local demo. PostgreSQL 15+ is optional.
- Tesseract OCR installed on your system:
  - Ubuntu/Debian: `sudo apt install tesseract-ocr`
  - macOS: `brew install tesseract`
  - Windows: install from the [UB-Mannheim Tesseract build](https://github.com/UB-Mannheim/tesseract/wiki) and set `TESSERACT_CMD` in `.env` to the installed `tesseract.exe` path.
- Poppler (required by `pdf2image`/PyMuPDF's rendering path):
  - Ubuntu/Debian: `sudo apt install poppler-utils`
  - macOS: `brew install poppler`

### Steps

```bash
git clone https://github.com/parihatji/kyc-document-intelligence.git
cd kyc-document-intelligence

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# The template uses SQLite. For PostgreSQL set DATABASE_URL to your database.
python -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

The API will be live at `http://localhost:8000`.

## Verifying the Setup

```bash
curl http://localhost:8000/health
# → {"status": "ok"}
```

Then try an upload:

```bash
curl -X POST http://localhost:8000/documents/upload \
  -F "file=@/path/to/sample-invoice.pdf"
```

See [`docs/api.md`](api.md) for the full API reference and [`examples/sample_request.md`](../examples/sample_request.md) for a worked example.
