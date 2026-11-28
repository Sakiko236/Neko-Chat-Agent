"""Tests for OpenAI Chat Completions SSE streaming client and end-to-end NekoAPI flow."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import httpx

from neko_agent.api import NekoAPI
from neko_agent.llm_client import StreamDelta, build_request_payload, stream_chat_completion
from neko_agent.storage import Storage


def test_payload_reasoning_effort_injection_and_omission() -> None:
    profile_with = {"model": "o3-mini", "reasoning_effort": "high"}
    p1 = build_request_payload(profile_with, [{"role": "user", "content": "hi"}])
    assert p1["reasoning_effort"] == "high"
    assert p1["stream"] is True

    profile_without = {"model": "gpt-4o", "reasoning_effort": "   "}
    p2 = build_request_payload(profile_without, [{"role": "user", "content": "hi"}])
    assert "reasoning_effort" not in p2


def test_sse_streaming_with_reasoning_content() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        sse = (
            'data: {"choices":[{"delta":{"reasoning_content":"step 1"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"Hello "}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"World"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"))

    transport = httpx.MockTransport(handler)
    profile = {
        "api_base": "https://api.example.com/v1/",
        "api_key": "sk-secret",
        "model": "deepseek-reasoner",
        "reasoning_effort": "medium",
    }
    deltas = list(
        stream_chat_completion(
            profile,
            [{"role": "user", "content": "test"}],
            transport=transport,
        )
    )

    assert captured["url"] == "https://api.example.com/v1/chat/completions"
    assert captured["auth"] == "Bearer sk-secret"
    assert captured["body"]["reasoning_effort"] == "medium"
    assert deltas == [
        StreamDelta(kind="reasoning", text="step 1"),
        StreamDelta(kind="content", text="Hello "),
        StreamDelta(kind="content", text="World"),
    ]


def test_api_end_to_end_single_turn_attachments_and_xml_exec(tmp_path: Path) -> None:
    store = Storage(data_dir=tmp_path / "appdata")
    cfg = store.get_config()
    p = cfg["profiles"][0]
    p["name"] = "Mock"
    p["api_base"] = "https://mock.local/v1"
    p["api_key"] = "sk-mock"
    p["model"] = "mock-model"
    store.upsert_profile(p)

    # Create a local file to attach on turn 1
    attached_file = tmp_path / "input.py"
    attached_file.write_text("x = 1\n", encoding="utf-8")
    created_output = tmp_path / "out.txt"

    seen_requests: list[list[dict[str, Any]]] = []
    events: list[tuple[str, dict[str, Any]]] = []
    done_evt = threading.Event()

    def fake_emit(name: str, payload: dict[str, Any]) -> None:
        events.append((name, payload))
        if name in ("stream_done", "stream_error"):
            done_evt.set()

    def fake_stream(profile: dict[str, Any], messages: list[dict[str, Any]], cancel_event=None):
        seen_requests.append(messages)
        if len(seen_requests) == 1:
            yield StreamDelta("reasoning", "internal thought")
            yield StreamDelta("content", "<think>hidden</think>已处理：\n")
            yield StreamDelta(
                "content",
                f'<create_local_file path="{created_output}">\nhello from agent\n</create_local_file>',
            )
        else:
            yield StreamDelta("content", "第二轮回复")

    api = NekoAPI(storage=store, emit_fn=fake_emit, stream_fn=fake_stream)

    # Turn 1 with attachment
    r1 = api.send_message(None, "请根据附件生成文件", [str(attached_file)])
    assert r1["ok"] is True
    assert done_evt.wait(timeout=5)
    assert created_output.read_text(encoding="utf-8") == "hello from agent"

    # Verify session JSON persisted plain text + reasoning_content + filenames (NO file body!)
    saved = store.get_session(r1["session_id"])
    assert saved is not None
    assert saved["messages"][0]["content"] == "请根据附件生成文件"
    assert saved["messages"][0]["attachments"] == ["input.py"]
    assert "x = 1" not in json.dumps(saved)
    assert saved["messages"][1]["reasoning_content"] == "internal thought"
    assert "<think>hidden</think>" in saved["messages"][1]["content"]
    assert saved["messages"][1]["file_ops"][0]["ok"] is True

    # UI view strips thinking and omits reasoning_content
    ui_session = api.load_session(r1["session_id"])
    assert ui_session is not None
    assert "<think>" not in ui_session["messages"][1]["content"]
    assert "reasoning_content" not in ui_session["messages"][1]

    # Turn 2: verify turn-1 attachment contents are NOT resent, while reasoning_content is preserved
    done_evt.clear()
    r2 = api.send_message(r1["session_id"], "继续", [])
    assert r2["ok"] is True
    assert done_evt.wait(timeout=5)

    turn2_msgs = seen_requests[1]
    assert turn2_msgs[0]["role"] == "system"
    assert turn2_msgs[1] == {"role": "user", "content": "请根据附件生成文件"}
    assert "x = 1" not in str(turn2_msgs)
    assert turn2_msgs[2]["reasoning_content"] == "internal thought"
    assert turn2_msgs[3] == {"role": "user", "content": "继续"}
