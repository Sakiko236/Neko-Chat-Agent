"""OpenAI Chat Completions compatible SSE streaming client."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class StreamDelta:
    kind: str  # "content" | "reasoning"
    text: str


class LLMClientError(Exception):
    """Raised when an upstream API request fails."""


def build_completions_url(api_base: str) -> str:
    base = (api_base or "").strip().rstrip("/")
    if not base:
        raise LLMClientError("未配置 API Endpoint，请前往设置页填写。")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def build_request_payload(
    profile: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    include_reasoning_history: bool = True,
) -> dict[str, Any]:
    model = str(profile.get("model", "")).strip()
    if not model:
        raise LLMClientError("未配置 Model Name，请前往设置页填写。")

    clean_messages: list[dict[str, Any]] = []
    for msg in messages:
        role = msg["role"]
        item: dict[str, Any] = {"role": role, "content": msg["content"]}
        if (
            include_reasoning_history
            and role == "assistant"
            and msg.get("reasoning_content")
        ):
            item["reasoning_content"] = msg["reasoning_content"]
        clean_messages.append(item)

    payload: dict[str, Any] = {
        "model": model,
        "messages": clean_messages,
        "stream": True,
    }
    reasoning_effort = str(profile.get("reasoning_effort", "")).strip()
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    return payload


def _extract_error_message(resp: httpx.Response) -> str:
    try:
        raw = resp.read().decode("utf-8", errors="replace")
    except Exception:
        raw = ""
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            err = parsed.get("error")
            if isinstance(err, dict) and err.get("message"):
                return f"HTTP {resp.status_code}: {err['message']}"
            if isinstance(err, str) and err:
                return f"HTTP {resp.status_code}: {err}"
    except json.JSONDecodeError:
        pass
    snippet = raw.strip()[:300]
    return f"HTTP {resp.status_code}: {snippet}" if snippet else f"HTTP {resp.status_code}"


def stream_chat_completion(
    profile: dict[str, Any],
    messages: list[dict[str, Any]],
    cancel_event: threading.Event | None = None,
    transport: httpx.BaseTransport | None = None,
) -> Iterator[StreamDelta]:
    """Stream tokens from an OpenAI-compatible Chat Completions endpoint."""
    url = build_completions_url(str(profile.get("api_base", "")))
    api_key = str(profile.get("api_key", "")).strip()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    has_reasoning_history = any(
        m.get("role") == "assistant" and m.get("reasoning_content") for m in messages
    )
    attempts = [True, False] if has_reasoning_history else [True]

    timeout = httpx.Timeout(connect=20.0, read=300.0, write=30.0, pool=20.0)
    client_kwargs: dict[str, Any] = {"timeout": timeout, "follow_redirects": True}
    if transport is not None:
        client_kwargs["transport"] = transport

    with httpx.Client(**client_kwargs) as client:
        for attempt_idx, include_reasoning in enumerate(attempts):
            payload = build_request_payload(
                profile, messages, include_reasoning_history=include_reasoning
            )
            try:
                with client.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code >= 400:
                        err_msg = _extract_error_message(resp)
                        # Fallback automatically if provider rejects historical reasoning_content field
                        if (
                            resp.status_code == 400
                            and include_reasoning
                            and attempt_idx + 1 < len(attempts)
                            and "reasoning_content" in err_msg.lower()
                        ):
                            continue
                        raise LLMClientError(err_msg)

                    for line in resp.iter_lines():
                        if cancel_event is not None and cancel_event.is_set():
                            return
                        if not line:
                            continue
                        if isinstance(line, bytes):
                            line = line.decode("utf-8", errors="replace")
                        line = line.strip()
                        if not line or line.startswith(":"):
                            continue
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            return
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices")
                        if not choices or not isinstance(choices, list):
                            continue
                        delta = choices[0].get("delta") or {}
                        if not isinstance(delta, dict):
                            continue

                        reasoning = delta.get("reasoning_content")
                        if reasoning is None:
                            reasoning = delta.get("reasoning")
                        if isinstance(reasoning, str) and reasoning:
                            yield StreamDelta(kind="reasoning", text=reasoning)

                        content = delta.get("content")
                        if isinstance(content, str) and content:
                            yield StreamDelta(kind="content", text=content)
                    return
            except LLMClientError:
                raise
            except httpx.TimeoutException as exc:
                raise LLMClientError(f"请求超时: {exc}") from exc
            except httpx.HTTPError as exc:
                raise LLMClientError(f"网络请求失败: {exc}") from exc
