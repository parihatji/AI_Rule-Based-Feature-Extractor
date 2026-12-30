# Precision extraction and token usage

Use fictional or public documents only. This is a development preview. Uploading stores the original file and OCR text. The application has no staff authentication, customer isolation or approval workflow yet.

## Try the workspace

1. Start the existing FastAPI app and upload a test PDF or image. Uploading through the browser runs local rules and uses zero language-model tokens.
2. Open **AI workspace**. Select another file to open another document tab. Close the side panel with Escape and reopen it to resume. Closing a document tab or refreshing the page clears its preview history.
3. In **Extract** or **Tokens**, select a document type to see **Estimated per scan** without a key. For a live request, choose a provider and model in **Extract**. Enter a provider key for hosted models. Check the endpoint and confirm permission to transmit the selected text. The key goes through the application server. It stays in the password field until cleared, the provider changes or you reload. The workspace removes the older UI's saved key preferences.
4. Choose **Count input** for a preview, or **Extract fields** to generate a response. Both actions send the numbered OCR text and instructions to the displayed server. Images stay with the application. Counting alone does not generate an answer. Generation can incur charges.
5. In **Results**, choose **Show line** to inspect the quoted text. A missing value, invalid response or failed source check pauses the preview. Verify even a matching value against the original. A copied string can belong to someone else. Legal material requires legal review.
6. In **Tokens**, compare each model's reported input, output and total. Counts are grouped by the reported model when supplied. Run totals exclude previews. A dash means unavailable. If a request times out, check the provider before retrying. This view cannot reconcile a lost response or replace provider billing records.

## Local estimates

The sidebar calls `GET /documents/{id}/ai-estimate?profile=...` on the app server with only a document ID and profile. The server counts the same instructions and numbered source lines as extraction. It returns counts without document text. There is no key, provider request, or usage entry. **Count input** is a separate provider request.

**Sample JSON** assumes one short example value and line reference per profile field, limited by the output cap. **Full limit** uses the entire output allowance with the same estimated input. Neither scenario guarantees a final bill. Provider formatting, reasoning, null fields, language and longer values can affect actual usage.

- GPT-4o mini uses the cached o200k_base vocabulary. Docker prepares it during the build. To prepare an optional local cache before starting a native installation, run `python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"` once with internet access in the same environment as the app. Without that cache the estimate uses the generic approximation.
- [Claude Sonnet 4.6](https://platform.claude.com/docs/en/about-claude/glossary) uses about 3.5 English characters per token. [Gemini](https://ai.google.dev/gemini-api/docs/tokens) and the generic fallback use about four. The app uses UTF-8 byte lengths as a rough proxy for mixed scripts. Accuracy can vary substantially for Hindi, identifiers and JSON.
- The sidebar multiplies input and output tokens by their respective USD prices per million, adds the two amounts, divides by one million and multiplies by INR per USD. Standard paid text rates in `src/static/estimates.js` were checked on 30 Dec 2026 against [OpenAI](https://developers.openai.com/api/docs/models/gpt-4o-mini), [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) and [Google](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite). The editable starting rate is ₹92.84 per USD from 24 Dec 2026 in the [Federal Reserve H.10 release](https://www.federalreserve.gov/releases/H10/current/default.htm). These values do not update automatically.
- Custom and unlisted models need both prices under **Set rates**. Enter zero for both only if token charges are zero. Changes stay in the current page. The calculation excludes taxes, fees, discounts, caching and free allowances.

## Models

| Provider | Default model | Before extraction | After extraction |
| --- | --- | --- | --- |
| OpenAI | gpt-4o-mini | [Responses input count](https://developers.openai.com/api/reference/resources/responses/subresources/input_tokens/methods/count) | Input, output and total from the Responses API |
| Anthropic | claude-sonnet-4-6 | [Messages token estimate](https://platform.claude.com/docs/en/build-with-claude/token-counting) | Input including reported cache creation and reads, plus output |
| Google | gemini-3.5-flash-lite | [Gemini token count](https://ai.google.dev/api/tokens) | Prompt, candidates plus thoughts, and reported total |
| Custom | llama-3.1-8b-instant placeholder | No standard count endpoint | Chat Completions usage if provided |

Set the exact model ID your account or local server supports. The custom destination reads AI_CUSTOM_BASE_URL on the server and defaults to http://127.0.0.1:11434/v1. Use a base URL without credentials or query parameters. Inside Docker, loopback refers to the container. Supply the model actually installed on the custom server. No scanner falls back to another provider.

The output limit defaults to 1,024 tokens and accepts 128 through 8,192. Provider limits may differ. A truncated response is blocked. A short response may use far fewer tokens. The provider determines its tokenizer and request formatting.

## Reproducible example

The PAN card profile in tests/unit/test_precision.py uses these three fictional lines.

```text
Name: Asha Example
PAN: ABCDE1234F
Date of birth: 14/05/1993
```

Using the local GPT-4o mini tokenizer (o200k_base), the instructions alone used 148 tokens and the numbered OCR lines used 31. The combined text count was **179** before provider formatting and generated output. Other models can tokenize the same characters differently. The mocked counts in the tests are examples of response formats, not observed model usage.

## API and deployment

- GET /ai/scan-options returns the supported profiles, defaults and endpoints.
- POST /documents/{id}/ai-scan/count and POST /documents/{id}/ai-scan/extract accept provider, model, profile, api_key, max_output_tokens and consent. The service reads stored OCR by document ID. It returns temporary suggestions without changing the document. No database migration is needed for previews.
- The older /documents/{id}/ai-classify endpoint persists changes and the use_ai=true upload still uses its existing Claude workflow. Their behaviour differs from this panel.
- The OCR engine checks PDF pages individually. A page with substantial native text may still contain additional image-only content. Review the original. Re-uploading identical bytes can return earlier stored OCR.
- Docker requests English and Hindi Tesseract data. Native installations default to English. Install both language packs and set OCR_LANGUAGES=eng+hin for bilingual scans. Restart after changing settings.
- The preview rejects text over 80,000 characters and common unmasked 12-digit sequences. That heuristic can also catch unrelated numbers. It is not a redaction service. It cannot prevent sensitive text from being stored during upload.
- The model must return one value per field, quoted from one numbered line. Ambiguous, multi-line and repeated entries need manual review. The panel provides no KYC or legal approval and never edits the saved extraction.
