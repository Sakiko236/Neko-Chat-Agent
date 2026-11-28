"""pywebview JS API Bridge and streaming chat orchestration."""

from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import webview

from .attachments import prepare_turn_content
from .llm_client import LLMClientError, stream_chat_completion
from .storage import Storage
from .xml_ops import (
    SYSTEM_PROMPT,
    execute_file_operation,
    parse_file_operations,
    strip_thinking,
)


def _format_message_for_ui(msg: dict[str, Any]) -> dict[str, Any]:
    role = msg.get("role", "user")
    content = str(msg.get("content", ""))
    if role == "assistant":
        content = strip_thinking(content)
    return {
        "id": str(msg.get("id", "")),
        "role": role,
        "content": content,
        "attachments": list(msg.get("attachments") or []),
        "file_ops": list(msg.get("file_ops") or []),
    }


class NekoAPI:
    """Backend controller exposed to the pywebview frontend via js_api."""

    def __init__(
        self,
        storage: Storage | None = None,
        emit_fn: Callable[[str, dict[str, Any]], None] | None = None,
        stream_fn: Callable[..., Any] | None = None,
    ) -> None:
        self._storage = storage or Storage()
        self._window: Any = None
        self._chrome: Any = None
        self._custom_emit = emit_fn
        self._stream_fn = stream_fn or stream_chat_completion
        self._stream_lock = threading.Lock()
        self._is_streaming = False
        self._cancel_event: threading.Event | None = None
        self._active_thread: threading.Thread | None = None

    def _attach_window(self, window: Any, chrome: Any = None) -> None:
        self._window = window
        self._chrome = chrome

    def _emit(self, event_name: str, payload: dict[str, Any]) -> None:
        if self._custom_emit is not None:
            self._custom_emit(event_name, payload)
            return
        if self._window is None:
            return
        try:
            encoded = json.dumps(payload, ensure_ascii=False)
            js = f"window.__nekoDispatch && window.__nekoDispatch({json.dumps(event_name)}, {encoded});"
            self._window.evaluate_js(js)
        except Exception:
            pass

    def _handle_dom_drop(self, event: dict[str, Any]) -> None:
        """Extract Windows absolute paths from pywebview DOM drop event and notify frontend."""
        files = (event.get("dataTransfer") or {}).get("files") or []
        items: list[dict[str, str]] = []
        for f in files:
            if not isinstance(f, dict):
                continue
            full_path = f.get("pywebviewFullPath")
            if not full_path:
                continue
            p = Path(str(full_path))
            if p.exists() and p.is_file():
                items.append({"path": str(p.resolve()), "name": p.name})
        if items:
            self._emit("files_dropped", {"files": items})
        else:
            self._emit("drag_ended", {})

    # ------------------------------------------------------------------
    # Public JS API Methods
    # ------------------------------------------------------------------

    def get_initial_state(self) -> dict[str, Any]:
        return {
            "config": self._storage.get_config(),
            "sessions": self._storage.list_sessions(),
        }

    def get_config(self) -> dict[str, Any]:
        return self._storage.get_config()

    def set_active_profile(self, profile_id: str) -> dict[str, Any]:
        return self._storage.set_active_profile(profile_id)

    def upsert_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        return self._storage.upsert_profile(profile)

    def create_profile(self, name: str = "New Profile") -> dict[str, Any]:
        cfg, created = self._storage.create_profile(name=name)
        return {"config": cfg, "created": created}

    def delete_profile(self, profile_id: str) -> dict[str, Any]:
        return self._storage.delete_profile(profile_id)

    def list_sessions(self) -> list[dict[str, Any]]:
        return self._storage.list_sessions()

    def load_session(self, session_id: str) -> dict[str, Any] | None:
        session = self._storage.get_session(session_id)
        if session is None:
            return None
        return {
            "session_id": session["session_id"],
            "title": session.get("title", ""),
            "updated_at": session.get("updated_at", ""),
            "messages": [_format_message_for_ui(m) for m in session.get("messages", [])],
        }

    def delete_session(self, session_id: str) -> list[dict[str, Any]]:
        return self._storage.delete_session(session_id)

    def pick_files(self) -> list[dict[str, str]]:
        if self._window is None:
            return []
        try:
            selected = self._window.create_file_dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
            )
        except Exception:
            return []
        if not selected:
            return []
        items: list[dict[str, str]] = []
        for raw_path in selected:
            p = Path(str(raw_path))
            if p.exists() and p.is_file():
                items.append({"path": str(p.resolve()), "name": p.name})
        return items

    def stop_generation(self) -> dict[str, Any]:
        with self._stream_lock:
            if self._cancel_event is not None:
                self._cancel_event.set()
            return {"ok": True}

    def window_minimize(self) -> dict[str, Any]:
        if self._chrome is not None:
            self._chrome.minimize()
        elif self._window is not None:
            self._window.minimize()
        return {"ok": True}

    def window_toggle_maximize(self) -> dict[str, Any]:
        maximized = False
        if self._chrome is not None:
            maximized = self._chrome.toggle_maximize()
        return {"ok": True, "maximized": maximized}

    def window_close(self) -> dict[str, Any]:
        if self._chrome is not None:
            self._chrome.close()
        elif self._window is not None:
            self._window.destroy()
        return {"ok": True}

    def window_start_drag(self) -> dict[str, Any]:
        maximized = False
        if self._chrome is not None:
            maximized = self._chrome.start_drag()
        return {"ok": True, "maximized": maximized}

    def window_start_resize(self, edge: str) -> dict[str, Any]:
        if self._chrome is not None:
            self._chrome.start_resize(str(edge))
        return {"ok": True}

    def send_message(
        self,
        session_id: str | None,
        user_text: str,
        attachment_paths: list[str] | None = None,
    ) -> dict[str, Any]:
        text = (user_text or "").strip()
        paths = [p for p in (attachment_paths or []) if isinstance(p, str) and p.strip()]
        if not text and not paths:
            return {"ok": False, "error": "请输入消息或添加附件。"}

        profile = self._storage.get_active_profile()
        if not profile:
            return {"ok": False, "error": "未找到 API 配置，请点击右上角设置图标添加。"}
        if not str(profile.get("api_base", "")).strip():
            return {"ok": False, "error": "当前配置缺少 API Endpoint，请前往设置页填写。"}
        if not str(profile.get("model", "")).strip():
            return {"ok": False, "error": "当前配置缺少 Model Name，请前往设置页填写。"}

        with self._stream_lock:
            if self._is_streaming:
                return {"ok": False, "error": "上一条回复仍在生成中。"}
            self._is_streaming = True
            cancel_event = threading.Event()
            self._cancel_event = cancel_event

        try:
            prepared = prepare_turn_content(text, paths)

            session = self._storage.get_session(session_id) if session_id else None
            if session is None:
                session = self._storage.create_session(text, prepared.filenames)

            # Build API messages: system prompt + plain text history + current turn (with single-turn attachments)
            api_messages: list[dict[str, Any]] = [
                {"role": "system", "content": SYSTEM_PROMPT}
            ]
            for prev in session.get("messages", []):
                role = prev.get("role")
                if role not in ("user", "assistant"):
                    continue
                item: dict[str, Any] = {"role": role, "content": str(prev.get("content", ""))}
                if role == "assistant" and prev.get("reasoning_content"):
                    item["reasoning_content"] = prev["reasoning_content"]
                api_messages.append(item)
            api_messages.append({"role": "user", "content": prepared.api_content})

            # Persist only plain text + attachment filenames (no Base64 / large code blobs)
            user_msg = {
                "id": str(uuid.uuid4()),
                "role": "user",
                "content": text,
                "attachments": prepared.filenames,
            }
            session["messages"].append(user_msg)
            self._storage.save_session(session)

            assistant_msg_id = str(uuid.uuid4())
            target_session_id = session["session_id"]

            worker = threading.Thread(
                target=self._run_stream_worker,
                args=(
                    target_session_id,
                    assistant_msg_id,
                    dict(profile),
                    api_messages,
                    cancel_event,
                ),
                daemon=True,
            )
            self._active_thread = worker
            worker.start()

            return {
                "ok": True,
                "session_id": target_session_id,
                "title": session["title"],
                "sessions": self._storage.list_sessions(),
                "user_message": _format_message_for_ui(user_msg),
                "assistant_message_id": assistant_msg_id,
                "warnings": prepared.warnings,
            }
        except Exception as exc:
            with self._stream_lock:
                self._is_streaming = False
                self._cancel_event = None
            return {"ok": False, "error": str(exc)}

    def _run_stream_worker(
        self,
        session_id: str,
        assistant_msg_id: str,
        profile: dict[str, Any],
        api_messages: list[dict[str, Any]],
        cancel_event: threading.Event,
    ) -> None:
        raw_parts: list[str] = []
        reasoning_parts: list[str] = []
        file_op_results: list[dict[str, Any]] = []
        executed_count = 0
        last_emit_time = 0.0
        error_msg: str | None = None

        def _process_completed_ops(raw_text: str) -> bool:
            nonlocal executed_count
            ops = parse_file_operations(raw_text)
            changed = False
            while executed_count < len(ops):
                op = ops[executed_count]
                res = execute_file_operation(op)
                file_op_results.append(res.to_dict())
                executed_count += 1
                changed = True
            return changed

        try:
            for delta in self._stream_fn(profile, api_messages, cancel_event=cancel_event):
                if cancel_event.is_set():
                    break
                if delta.kind == "reasoning":
                    reasoning_parts.append(delta.text)
                    continue
                if delta.kind == "content":
                    raw_parts.append(delta.text)
                    raw_text = "".join(raw_parts)
                    ops_changed = _process_completed_ops(raw_text)
                    now = time.monotonic()
                    if ops_changed or (now - last_emit_time) >= 0.035:
                        last_emit_time = now
                        self._emit(
                            "stream_update",
                            {
                                "session_id": session_id,
                                "message_id": assistant_msg_id,
                                "visible_content": strip_thinking(raw_text),
                                "file_ops": list(file_op_results),
                            },
                        )
        except LLMClientError as exc:
            error_msg = str(exc)
        except Exception as exc:
            error_msg = f"内部错误: {exc}"
        finally:
            raw_text = "".join(raw_parts)
            reasoning_text = "".join(reasoning_parts)
            if raw_text:
                _process_completed_ops(raw_text)

            visible_content = strip_thinking(raw_text)

            # Persist assistant message if any content/reasoning/ops arrived
            if raw_text or reasoning_text or file_op_results:
                session = self._storage.get_session(session_id)
                if session is not None:
                    assistant_msg: dict[str, Any] = {
                        "id": assistant_msg_id,
                        "role": "assistant",
                        "content": raw_text,
                        "file_ops": list(file_op_results),
                    }
                    if reasoning_text:
                        assistant_msg["reasoning_content"] = reasoning_text
                    session["messages"].append(assistant_msg)
                    self._storage.save_session(session)

            with self._stream_lock:
                self._is_streaming = False
                self._cancel_event = None

            sessions_list = self._storage.list_sessions()
            if error_msg:
                self._emit(
                    "stream_error",
                    {
                        "session_id": session_id,
                        "message_id": assistant_msg_id,
                        "error": error_msg,
                        "visible_content": visible_content,
                        "file_ops": list(file_op_results),
                        "sessions": sessions_list,
                    },
                )
            else:
                self._emit(
                    "stream_done",
                    {
                        "session_id": session_id,
                        "message_id": assistant_msg_id,
                        "visible_content": visible_content,
                        "file_ops": list(file_op_results),
                        "cancelled": cancel_event.is_set(),
                        "sessions": sessions_list,
                    },
                )
