# KYC Document Intelligence

A workspace for reviewing Indian onboarding documents. Upload a sample PDF or image, inspect the text and check each suggested field against the source. Maintained by [Anand Kumar](https://github.com/parihatji).

**Development preview. Use only synthetic or public samples.** The server saves files and extracted text. It has no staff authentication, customer isolation or maker-checker workflow. It cannot verify identity, approve KYC or make onboarding decisions.

## Try a document

1. Upload a fictional PAN card, passport or address proof. The app reads native PDF text or runs Tesseract on images and scans. Local rules focus on invoices and receipts.
2. Open **AI workspace** and select the document type. Use the document tabs to switch files.
3. Compare estimated tokens and rupees per scan under **Extract** or **Tokens**. The local comparison needs no API key. Adjust the exchange rate or switch from sample output to the full output allowance.
4. For an optional provider request, review the destination and authorise sending the numbered text. Both **Count input** and **Extract fields** transmit the prompt. Generation may incur charges.
5. Inspect **Results** and jump to each cited line. Compare the source with the original document. The workspace flags incomplete or inconsistent values and keeps suggestions separate from saved records.

The [workspace guide](docs/ai-workspace.md) covers profiles, custom endpoints, the estimation method, source checks and a worked PAN example.

## Run locally

Start with Python 3.11 or 3.12. The example configuration uses SQLite. Install Tesseract for images and scanned PDFs. To use Hindi OCR, install English and Hindi language packs and set `OCR_LANGUAGES=eng+hin` in your local `.env`.

These PowerShell commands assume a fresh checkout. Keep your existing `.env` if you have one.

```powershell
git clone https://github.com/parihatji/kyc-document-intelligence.git
Set-Location kyc-document-intelligence
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

Open [the workspace](http://127.0.0.1:8000/) or [the interactive API reference](http://127.0.0.1:8000/docs). For Docker and PostgreSQL, see [setup](docs/setup.md). Keep development services off public networks.

## How it works

| Component | Responsibility |
| --- | --- |
| [OCR](src/ocr/extractor.py) | Reads each PDF page or image and records the extraction method. |
| [Local rules](src/extraction/rule_based.py) | Extracts business document fields without a model. |
| [AI profiles](src/ai/precision.py) | Builds a profile-specific prompt, checks model output and links values to OCR evidence. |
| [Estimates](src/ai/estimates.py) and [prices](src/static/estimates.js) | Calculate approximate token counts and INR costs using offline pricing. |
| [Sidebar](src/static/workspace.js) | Keeps document tabs, usage history and results in memory for the current page. |
| [Storage](src/models.py) | Stores document metadata, raw text and saved extractions. Original files are stored separately. |

The [API guide](docs/api.md) and [architecture notes](docs/architecture.md) also describe the earlier Claude workflow. That workflow can persist AI output. The sidebar uses separate read-only preview endpoints.

## Tests

Run `python -m pytest tests -q` in the project environment. Integration tests use a temporary SQLite database and mocked providers. Read the [security notes](docs/security.md) before working with any data.

## Ownership and licensing

This private edition is maintained by Anand Kumar. The original software by Sohag Gain remains available under its [MIT license](LICENSE). The original copyright and permission notice are preserved. No additional license is granted here for the private edition’s new contributions.
