"""Provider contracts and evidence checks. No paid API calls."""
import json
from unittest.mock import patch

import httpx
import pytest

from src.ai.precision import ScanError, ScanRequest, scan, verify

TEXT = "Name: Asha Example\nPAN: ABCDE1234F\nDate of birth: 14/05/1993"
FIELDS = {
    "holder_name": {"value": "Asha Example", "line": 1},
    "pan": {"value": "ABCDE1234F", "line": 2},
    "date_of_birth": {"value": "14/05/1993", "line": 3},
}


def request(provider, **extra):
    return ScanRequest(provider=provider, model="example", api_key="test-secret",
                       profile="PAN card", consent=True, **extra)


@pytest.mark.parametrize("provider, path, count_data, output, usage", [
    ("openai", "/responses/input_tokens", {"input_tokens": 63},
     {"status": "completed", "output": [{"type": "message", "content": [
         {"type": "output_text", "text": json.dumps(FIELDS)}]}],
      "model": "snapshot", "usage": {"input_tokens": 65, "output_tokens": 25, "total_tokens": 90}},
     (65, 25, 90)),
    ("anthropic", "/v1/messages/count_tokens", {"input_tokens": 63},
     {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(FIELDS)}],
      "usage": {"input_tokens": 50, "output_tokens": 20, "cache_read_input_tokens": 10,
                "cache_creation_input_tokens": 5}}, (65, 20, 85)),
    ("gemini", ":countTokens", {"totalTokens": 63},
     {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(FIELDS)}]}}],
      "usageMetadata": {"promptTokenCount": 64, "candidatesTokenCount": 10,
                        "thoughtsTokenCount": 9, "totalTokenCount": 83}}, (64, 19, 83)),
])
def test_preview_and_actual_usage(provider, path, count_data, output, usage):
    with patch("src.ai.precision.httpx.post", side_effect=[
        httpx.Response(200, json=count_data), httpx.Response(200, json=output)
    ]) as post:
        preview = scan(request(provider), TEXT, True)
        assert preview["input_tokens"] == 63
        assert "output_tokens" not in preview
        actual = scan(request(provider), TEXT, False)
    assert actual["status"] == "review_required"
    assert [x["value"] for x in actual["fields"]] == ["Asha Example", "ABCDE1234F", "14/05/1993"]
    assert tuple(actual[k] for k in ("input_tokens", "output_tokens", "total_tokens")) == usage
    assert post.call_args_list[0].args[0].endswith(path)
    for call in post.call_args_list:
        assert "test-secret" not in call.args[0]
        assert "test-secret" not in json.dumps(call.kwargs["json"])
        assert "2: PAN: ABCDE1234F" in json.dumps(call.kwargs["json"])


def test_custom_unknown_usage():
    with patch("src.ai.precision.httpx.post", return_value=httpx.Response(200, json={
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(FIELDS)}}]
    })) as post:
        with pytest.raises(ScanError):
            scan(request("custom"), TEXT, True)
        actual = scan(request("custom"), TEXT, False)
        assert post.call_count == 1
        assert actual["total_tokens"] is None
        assert actual["input_tokens"] is None


@pytest.mark.parametrize("bad", ["{}", "[]", "not json", '{"pan": 1, "pan": 2}', json.dumps({**FIELDS, "key": "extra"})])
def test_bad_model_response_still_reports_usage(bad):
    body = {"stop_reason": "end_turn", "content": [{"type": "text", "text": bad}],
            "usage": {"input_tokens": 28, "output_tokens": 11}}
    with patch("src.ai.precision.httpx.post", return_value=httpx.Response(200, json=body)):
        actual = scan(request("anthropic"), TEXT, False)
        assert actual["status"] == "blocked" and not actual["fields"]
        assert actual["total_tokens"] == 39


def test_untrusted_evidence():
    for text, candidate in [
        (TEXT, {"value": "ABCDE1234F", "line": 1}),
        (TEXT, {"value": "ABCDE1234G", "line": 2}),
        (TEXT + "\nSecond: ZZZZZ0000Z", FIELDS["pan"]),
        (TEXT.replace("1234F", "1234FX"), FIELDS["pan"]),
        (TEXT, None),
    ]:
        result = verify("PAN card", text.splitlines(), json.dumps({**FIELDS, "pan": candidate}))
        assert result[1]["issue"] and "value" not in result[1]


def test_no_call_for_unapproved_or_unmasked_text():
    with patch("src.ai.precision.httpx.post") as post:
        req = request("openai")
        with pytest.raises(ScanError):
            scan(req, "1234 5678 9012", True)
        req.consent = False
        with pytest.raises(ScanError):
            scan(req, TEXT, False)
        post.assert_not_called()


def test_provider_failure_is_sanitised_and_never_retried():
    with patch("src.ai.precision.httpx.post", return_value=httpx.Response(403, text=TEXT)) as post:
        with pytest.raises(ScanError) as err:
            scan(request("openai"), TEXT, False)
        assert "403" in str(err.value) and "Asha" not in str(err.value)
        post.assert_called_once()


def test_invalid_date_even_when_in_source():
    fields = {**FIELDS, "date_of_birth": {"line": 3, "value": "31/02/1993"}}
    lines = TEXT.replace("14/05", "31/02").splitlines()
    assert verify("PAN card", lines, json.dumps(fields))[2]["issue"]
