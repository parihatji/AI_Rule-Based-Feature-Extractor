"""Multi-provider AI extraction client supporting user-supplied API keys.

Uses plain `httpx` REST calls so users can pick any major AI provider in the
sidebar without installing extra provider SDKs:
- anthropic (Claude Messages API)
- openai (Chat Completions API)
- gemini (Google Gemini generateContent API)
- custom (any OpenAI-compatible endpoint: Groq, OpenRouter, Mistral, Ollama, etc.)

User-supplied API keys are used strictly in-memory for the single request and
are never logged or persisted.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

import httpx
from pydantic import ValidationError

from src.ai.document_ai import ExtractionError
from src.schemas import DocumentExtractionSchema

_PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"

PROVIDER_DEFAULTS: dict[str, dict] = {
    "anthropic": {
        "label": "Anthropic (Claude)",
        "default_model": "claude-sonnet-4-6",
        "base_url": "https://api.anthropic.com",
        "requires_key": True,
        "notes": "Uses Claude Messages API with strict tool-use JSON schema.",
    },
    "openai": {
        "label": "OpenAI (GPT)",
        "default_model": "gpt-4o-mini",
        "base_url": "https://api.openai.com/v1",
        "requires_key": True,
        "notes": "Uses Chat Completions API with JSON object mode.",
    },
    "gemini": {
        "label": "Google Gemini",
        "default_model": "gemini-3.5-flash-lite",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "requires_key": True,
        "notes": "Uses Gemini generateContent API with JSON response MIME type.",
    },
    "custom": {
        "label": "Custom / OpenAI-Compatible",
        "default_model": "llama-3.1-8b-instant",
        "base_url": "https://api.openai.com/v1",
        "requires_key": False,
        "notes": "Works with Groq, OpenRouter, Mistral, DeepSeek, Ollama, LM Studio, etc.",
    },
}


def _load_prompt(name: str) -> str:
    return (_PROMPTS_DIR / name).read_text(encoding="utf-8")


def _extract_json_object(raw_text: str) -> dict:
    """Parse JSON from a model response, tolerating markdown code fences."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        # Fallback: locate the outermost JSON object.
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ExtractionError(f"AI response did not contain valid JSON: {exc}") from exc
        try:
            data = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc2:
            raise ExtractionError(f"AI response contained malformed JSON: {exc2}") from exc2

    if not isinstance(data, dict):
        raise ExtractionError("AI response JSON must be an object.")
    return data


def _build_json_instructions(system_prompt: str, user_prompt: str) -> tuple[str, str]:
    schema_str = json.dumps(DocumentExtractionSchema.model_json_schema(), indent=2)
    augmented_system = (
        f"{system_prompt}\n\n"
        "Respond ONLY with a valid JSON object matching this schema (no extra commentary):\n"
        f"{schema_str}"
    )
    return augmented_system, user_prompt


def extract_with_provider(
    document_text: str,
    provider: str,
    api_key: str,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    max_tokens: int = 2000,
    timeout: float = 60.0,
) -> tuple[DocumentExtractionSchema, dict]:
    """Run structured extraction using the user-selected AI provider and key."""
    if not document_text or not document_text.strip():
        raise ExtractionError("Cannot extract from empty document text.")

    provider_key = provider.strip().lower()
    if provider_key not in PROVIDER_DEFAULTS:
        raise ExtractionError(
            f"Unsupported provider '{provider}'. Choose one of: {', '.join(PROVIDER_DEFAULTS)}."
        )

    cfg = PROVIDER_DEFAULTS[provider_key]
    resolved_model = (model or cfg["default_model"]).strip()
    resolved_base_url = (base_url or cfg["base_url"]).strip().rstrip("/")
    resolved_key = (api_key or "").strip()

    if cfg["requires_key"] and not resolved_key:
        raise ExtractionError(f"An API key is required for provider '{cfg['label']}'.")

    system_prompt = _load_prompt("system_prompt.txt")
    extraction_template = _load_prompt("extraction_prompt.txt")
    user_prompt = extraction_template.format(document_text=document_text)

    if provider_key == "anthropic":
        raw_input, usage = _call_anthropic(
            resolved_key, resolved_model, resolved_base_url, system_prompt, user_prompt, max_tokens, timeout
        )
    elif provider_key in ("openai", "custom"):
        aug_system, aug_user = _build_json_instructions(system_prompt, user_prompt)
        raw_input, usage = _call_openai_compatible(
            resolved_key, resolved_model, resolved_base_url, aug_system, aug_user, max_tokens, timeout
        )
    elif provider_key == "gemini":
        aug_system, aug_user = _build_json_instructions(system_prompt, user_prompt)
        raw_input, usage = _call_gemini(
            resolved_key, resolved_model, resolved_base_url, aug_system, aug_user, max_tokens, timeout
        )
    else:
        raise ExtractionError(f"Unhandled provider: {provider_key}")

    try:
        validated = DocumentExtractionSchema.model_validate(raw_input)
    except ValidationError as exc:
        raise ExtractionError(f"AI output failed schema validation: {exc}") from exc

    usage["provider"] = provider_key
    usage["model"] = f"{provider_key}:{resolved_model}"
    usage["extraction_mode"] = "ai"
    return validated, usage


def _raise_for_http_error(response: httpx.Response, label: str) -> None:
    if response.status_code >= 400:
        detail = response.text[:300]
        raise ExtractionError(f"{label} API error ({response.status_code}): {detail}")


def _call_anthropic(
    api_key: str,
    model: str,
    base_url: str,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int,
    timeout: float,
) -> tuple[dict, dict]:
    schema = DocumentExtractionSchema.model_json_schema()
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "tools": [
            {
                "name": "record_extracted_document_data",
                "description": "Record the structured fields extracted from the document text.",
                "input_schema": schema,
            }
        ],
        "tool_choice": {"type": "tool", "name": "record_extracted_document_data"},
        "messages": [{"role": "user", "content": user_prompt}],
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(f"{base_url}/v1/messages", json=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise ExtractionError(f"Failed to reach Anthropic API: {exc}") from exc

    _raise_for_http_error(response, "Anthropic")
    body = response.json()
    tool_block = next((b for b in body.get("content", []) if b.get("type") == "tool_use"), None)
    if not tool_block or not isinstance(tool_block.get("input"), dict):
        raise ExtractionError("Anthropic did not return a valid tool_use JSON block.")

    usage = body.get("usage", {})
    return tool_block["input"], {
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
    }


def _call_openai_compatible(
    api_key: str,
    model: str,
    base_url: str,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int,
    timeout: float,
) -> tuple[dict, dict]:
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {"content-type": "application/json"}
    if api_key:
        headers["authorization"] = f"Bearer {api_key}"

    url = f"{base_url}/chat/completions"
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=payload, headers=headers)
            # Some OpenAI-compatible providers reject response_format; retry once without it.
            if response.status_code == 400 and "response_format" in response.text:
                payload.pop("response_format", None)
                response = client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise ExtractionError(f"Failed to reach AI endpoint ({base_url}): {exc}") from exc

    _raise_for_http_error(response, "AI endpoint")
    body = response.json()
    choices = body.get("choices", [])
    if not choices:
        raise ExtractionError("AI endpoint returned no choices.")
    content = choices[0].get("message", {}).get("content", "")
    usage = body.get("usage", {})
    return _extract_json_object(content), {
        "input_tokens": usage.get("prompt_tokens"),
        "output_tokens": usage.get("completion_tokens"),
    }


def _call_gemini(
    api_key: str,
    model: str,
    base_url: str,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int,
    timeout: float,
) -> tuple[dict, dict]:
    url = f"{base_url}/models/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=payload, headers={"x-goog-api-key": api_key})
    except httpx.HTTPError as exc:
        raise ExtractionError(f"Failed to reach Gemini API: {exc}") from exc

    _raise_for_http_error(response, "Gemini")
    body = response.json()
    candidates = body.get("candidates", [])
    if not candidates:
        raise ExtractionError("Gemini returned no candidates.")
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts)
    usage = body.get("usageMetadata", {})
    return _extract_json_object(text), {
        "input_tokens": usage.get("promptTokenCount"),
        "output_tokens": usage.get("candidatesTokenCount"),
    }
