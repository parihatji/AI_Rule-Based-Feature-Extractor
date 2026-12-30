"""Keyless planning counts. Only local data is used, even on a cold install."""
import hashlib
import json
import math
import os
import tempfile
from functools import lru_cache
from pathlib import Path

from src.ai.precision import PROFILES, prompts, scan_lines


@lru_cache(maxsize=1)
def _local_encoding():
    # tiktoken 0.14 would download a missing or damaged file. Check its
    # cache first, and fall back to a character estimate on a cold install.
    cache = os.getenv("TIKTOKEN_CACHE_DIR", os.getenv(
        "DATA_GYM_CACHE_DIR", str(Path(tempfile.gettempdir()) / "data-gym-cache")))
    if not cache:
        return None
    vocab = Path(cache) / "fb374d419588a4632f3f557e76b4b70aebbca790"
    try:
        if hashlib.sha256(vocab.read_bytes()).hexdigest() != (
            "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"
        ):
            return None
        import tiktoken
        return tiktoken.get_encoding("o200k_base")
    except (ImportError, OSError, ValueError):
        return None


def estimate_tokens(profile: str, text: str) -> dict:
    lines = scan_lines(profile, text)
    system, user = prompts(profile, lines)
    # Project a compact successful response. Never try to predict actual values.
    sample = {}
    for field in PROFILES[profile].split():
        value = "Example text"
        if "address" in field:
            value = "12 Sample Road, New Delhi, Delhi 110001"
        elif "date" in field or field == "valid_until":
            value = "01/01/2000"
        elif field == "pan":
            value = "ABCDE1234F"
        elif "number" in field:
            value = "AB12345678"
        sample[field] = {"value": value, "line": 1}
    output = json.dumps(sample, separators=(",", ":"))

    def sizes(counter):
        return {"input": counter(system) + counter(user), "output": counter(output)}

    # English character guides are rough. Charge non-ASCII text by UTF-8
    # size as a proxy so Hindi and other scripts aren't counted as English.
    def approximate(ratio):
        return sizes(lambda part: math.ceil(len(part.encode("utf-8")) / ratio))

    counts = {"generic": approximate(4), "sonnet": approximate(3.5)}
    encoding = _local_encoding()
    if encoding:
        counts["o200k"] = sizes(lambda part: len(encoding.encode_ordinary(part)))
    return counts
