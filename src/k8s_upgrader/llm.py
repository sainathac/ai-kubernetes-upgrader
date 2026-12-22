"""Budgeted OpenAI-compatible chat-completions client."""

from __future__ import annotations

import concurrent.futures
import os
import time
from pathlib import Path

import httpx

TOTAL_BUDGET_S = 600.0
ATTEMPT_TIMEOUT_S = 480.0
MIN_RETRY_REMAINING_S = 120.0


class LLMError(Exception):
    """Safe-to-surface LLM failure; never carries secrets."""


def _load_dotenv() -> None:
    """Minimal .env loader (no extra dependency)."""
    path = Path(".env")
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def get_settings() -> tuple[str, str, str]:
    """Return (api_key, base_url, model). Raises LLMError if key missing."""
    _load_dotenv()
    api_key = os.environ.get("LLM_API_KEY", "")
    if not api_key:
        raise LLMError(
            "LLM_API_KEY is not set. Copy .env.example to .env and add your key — "
            "no placeholder key will be used."
        )
    base_url = os.environ.get("LLM_BASE_URL", "https://token-plan-sgp.xiaomimimo.com/v1")
    model = os.environ.get("LLM_MODEL", "mimo-v2.6-flash")
    return api_key, base_url, model


def _http_post(url: str, *, json: dict, timeout: float, headers: dict) -> httpx.Response:
    return httpx.post(url, json=json, timeout=timeout, headers=headers)


def call_llm(messages: list[dict], *, deadline: float | None = None) -> str:
    """POST messages; return assistant text. Total wall-clock budget 600s,
    one retry only if >=120s remain after the first failure."""
    api_key, base_url, model = get_settings()
    if deadline is None:
        deadline = time.monotonic() + TOTAL_BUDGET_S

    url = f"{base_url.rstrip('/')}/chat/completions"
    payload = {"model": model, "messages": messages}
    headers = {"Authorization": f"Bearer {api_key}"}
    attempt = 0

    while True:
        attempt += 1
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise LLMError("LLM time budget exceeded")
        timeout = min(ATTEMPT_TIMEOUT_S, remaining)
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future = executor.submit(_http_post, url, json=payload, timeout=timeout, headers=headers)
        try:
            response = future.result(timeout=remaining)
        except concurrent.futures.TimeoutError:
            if attempt == 1 and (deadline - time.monotonic()) >= MIN_RETRY_REMAINING_S:
                continue
            raise LLMError("LLM time budget exceeded") from None
        except httpx.TimeoutException:
            if attempt == 1 and (deadline - time.monotonic()) >= MIN_RETRY_REMAINING_S:
                continue
            raise LLMError("LLM request timed out") from None
        except httpx.RequestError:
            raise LLMError("could not reach the LLM endpoint") from None
        finally:
            executor.shutdown(wait=False)

        if response.status_code == 200:
            try:
                content = response.json()["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise LLMError("LLM returned an unexpected response shape") from exc
            if not isinstance(content, str):
                raise LLMError("LLM returned a non-text reply")
            return content

        retryable = response.status_code == 429 or response.status_code >= 500
        if retryable and attempt == 1 and (deadline - time.monotonic()) >= MIN_RETRY_REMAINING_S:
            continue
        if retryable:
            raise LLMError(f"LLM request failed with status {response.status_code}")
        raise LLMError(f"LLM request rejected with status {response.status_code}")
