from unittest.mock import patch

import pytest

from src.ai.estimates import _local_encoding, estimate_tokens
from src.ai.precision import ScanError


def test_cache_miss_does_not_download(tmp_path, monkeypatch):
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    _local_encoding.cache_clear()
    try:
        with patch("tiktoken.get_encoding") as encoder:
            counts = estimate_tokens("PAN card", "Name: Example")
            assert "o200k" not in counts
            encoder.assert_not_called()
    finally:
        _local_encoding.cache_clear()


def test_estimate_tracks_prompt_and_profile():
    text = "Name: Asha Example\nPAN: ABCDE1234F\nDate of birth: 14/05/1993"
    pan = estimate_tokens("PAN card", text)
    longer = estimate_tokens("PAN card", text + "\nनाम उदाहरण")
    passport = estimate_tokens("Passport", text)
    for key, row in pan.items():
        assert longer[key]["input"] > row["input"]
        assert longer[key]["output"] == row["output"]
        assert passport[key]["output"] > row["output"]
    if "o200k" in pan:
        assert pan["o200k"]["input"] == 179


@pytest.mark.parametrize("text", ["", "1234 5678 9012", "x" * 80001],
                         ids=["empty", "unmasked", "oversize"])
def test_no_estimate_for_blocked_source(text):
    with pytest.raises(ScanError):
        estimate_tokens("PAN card", text)
