"""LLM client: fail-fast on missing key, retry only with budget remaining."""

from unittest.mock import MagicMock, patch

import pytest

from k8s_upgrader.llm import LLMError, call_llm, get_settings


def test_missing_key_fails_fast(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr("k8s_upgrader.llm.Path.is_file", lambda self: False)
    with pytest.raises(LLMError, match="LLM_API_KEY"):
        get_settings()


def test_settings_defaults(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setattr("k8s_upgrader.llm.Path.is_file", lambda self: False)
    key, base, model = get_settings()
    assert key == "test-key"
    assert "xiaomimimo" in base
    assert model == "mimo-v2.6-flash"


def _resp(status: int, content: str = "ok") -> MagicMock:
    r = MagicMock()
    r.status_code = status
    r.json.return_value = {"choices": [{"message": {"content": content}}]}
    return r


def test_retry_on_500_then_success():
    responses = [_resp(500), _resp(200, "hello")]
    with (
        patch("k8s_upgrader.llm.get_settings", return_value=("k", "http://x", "m")),
        patch("k8s_upgrader.llm._http_post", side_effect=responses),
    ):
        out = call_llm([{"role": "user", "content": "hi"}])
    assert out == "hello"


def test_no_retry_when_budget_exhausted():
    import httpx

    # Clock: deadline set at t=0 (budget 600); after first attempt t=500 → 100s left < 120s floor.
    with (
        patch("k8s_upgrader.llm.get_settings", return_value=("k", "http://x", "m")),
        patch("k8s_upgrader.llm._http_post", side_effect=httpx.TimeoutException("slow")) as m,
        patch("k8s_upgrader.llm.time.monotonic", side_effect=[0.0, 0.0, 500.0]),
        pytest.raises(LLMError, match="timed out"),
    ):
        call_llm([{"role": "user", "content": "hi"}])
    assert m.call_count == 1  # no retry when budget floor not met


def test_nonretryable_4xx_raises_immediately():
    with (
        patch("k8s_upgrader.llm.get_settings", return_value=("k", "http://x", "m")),
        patch("k8s_upgrader.llm._http_post", return_value=_resp(401)) as m,
        pytest.raises(LLMError, match="401"),
    ):
        call_llm([{"role": "user", "content": "hi"}])
    assert m.call_count == 1
