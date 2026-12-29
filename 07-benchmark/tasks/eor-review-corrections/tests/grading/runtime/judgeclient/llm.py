from __future__ import annotations

import asyncio
import ipaddress
import json
import os
import urllib.error
import urllib.request
from types import SimpleNamespace
from urllib.parse import urlsplit, urlunsplit

_MAX_RESPONSE_BYTES = 4 * 1024 * 1024


def _endpoint(base: str) -> str:
    parsed = urlsplit(base.strip())
    host = parsed.hostname or ""
    is_loopback = host == "localhost"
    if host:
        try:
            is_loopback = is_loopback or ipaddress.ip_address(host).is_loopback
        except ValueError:
            pass
    if parsed.scheme != "https" and not (parsed.scheme == "http" and is_loopback):
        raise RuntimeError("judge proxy must use HTTPS")
    if not host or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise RuntimeError("judge proxy URL is invalid")
    path = parsed.path.rstrip("/")
    if path.endswith("/v1"):
        path += "/chat/completions"
    else:
        path += "/v1/chat/completions"
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def _model(logical_model: str) -> str:
    selected = os.environ.get("REWARDKIT_JUDGE", "").strip() or logical_model.strip()
    prefix = "litellm_proxy/"
    if selected.casefold().startswith(prefix):
        selected = selected[len(prefix):]
    if not selected or any(ch in selected for ch in "\r\n\x00") or len(selected) > 128:
        raise RuntimeError("judge model is invalid")
    return selected


def _request(pool, logical_model: str, messages: list[dict], timeout: float,
             extra_args: dict) -> SimpleNamespace:
    payload = {
        "model": _model(logical_model),
        "messages": messages,
        "max_tokens": int(extra_args.get("max_tokens", 3000)),
        "temperature": float(extra_args.get("temperature", 0)),
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        _endpoint(pool.proxy_base),
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {pool.proxy_key}",
            "Content-Type": "application/json",
            "User-Agent": "grader-judge-client/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=max(1.0, min(float(timeout), 300.0))) as response:
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"judge proxy returned HTTP {exc.code}") from None
    except urllib.error.URLError:
        raise RuntimeError("judge proxy request failed") from None
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise RuntimeError("judge proxy response is too large")
    try:
        decoded = json.loads(raw)
        choices = decoded["choices"]
        content = choices[0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError):
        raise RuntimeError("judge proxy returned an invalid response") from None
    if not isinstance(content, str):
        raise RuntimeError("judge proxy returned non-text content")
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


async def generate_response(*, pool, logical_model: str, messages: list[dict],
                            tools, llm_response_timeout: float,
                            extra_args: dict | None = None):
    if tools not in (None, []):
        raise RuntimeError("judges do not support tools")
    if not isinstance(messages, list) or not messages:
        raise RuntimeError("judge messages are invalid")
    return await asyncio.to_thread(
        _request,
        pool,
        logical_model,
        messages,
        llm_response_timeout,
        extra_args or {},
    )
