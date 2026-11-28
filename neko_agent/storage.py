"""Atomic JSON persistence for API profiles and chat sessions under %APPDATA%\\NekoChatAgent."""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import get_data_dir


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, data: Any) -> None:
    """Atomically persist JSON using a sibling .tmp file and os.replace()."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return default


def make_session_title(first_user_text: str, attachments: list[str] | None = None) -> str:
    """Extract the first 15 characters of the first user message as session title."""
    cleaned = " ".join((first_user_text or "").split()).strip()
    if not cleaned and attachments:
        cleaned = attachments[0]
    if not cleaned:
        return "新对话"
    return cleaned[:15]


class Storage:
    """Thread-safe local storage manager for config and sessions."""

    def __init__(self, data_dir: Path | str | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else get_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "config.json"
        self.sessions_dir = self.data_dir / "sessions"
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.sessions_dir / "index.json"
        self._lock = threading.RLock()
        self._ensure_initialized()

    def _ensure_initialized(self) -> None:
        with self._lock:
            if not self.config_path.exists():
                default_id = str(uuid.uuid4())
                default_config = {
                    "active_profile_id": default_id,
                    "profiles": [
                        {
                            "id": default_id,
                            "name": "Default",
                            "api_base": "https://api.openai.com/v1",
                            "api_key": "",
                            "model": "",
                            "reasoning_effort": "",
                        }
                    ],
                }
                _atomic_write_json(self.config_path, default_config)
            if not self.index_path.exists():
                _atomic_write_json(self.index_path, [])

    # ------------------------------------------------------------------
    # API Profiles (config.json)
    # ------------------------------------------------------------------

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            cfg = _read_json(self.config_path, {"active_profile_id": "", "profiles": []})
            if not isinstance(cfg, dict):
                cfg = {"active_profile_id": "", "profiles": []}
            profiles = cfg.get("profiles")
            if not isinstance(profiles, list):
                profiles = []
            normalized = []
            for p in profiles:
                if not isinstance(p, dict):
                    continue
                normalized.append(
                    {
                        "id": str(p.get("id") or uuid.uuid4()),
                        "name": str(p.get("name", "")),
                        "api_base": str(p.get("api_base", "")),
                        "api_key": str(p.get("api_key", "")),
                        "model": str(p.get("model", "")),
                        "reasoning_effort": str(p.get("reasoning_effort", "")),
                    }
                )
            active_id = str(cfg.get("active_profile_id", ""))
            valid_ids = {p["id"] for p in normalized}
            if active_id not in valid_ids:
                active_id = normalized[0]["id"] if normalized else ""
            return {"active_profile_id": active_id, "profiles": normalized}

    def save_config(self, config: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            profiles = config.get("profiles", [])
            cleaned_profiles = []
            for p in profiles:
                cleaned_profiles.append(
                    {
                        "id": str(p.get("id") or uuid.uuid4()),
                        "name": str(p.get("name", "")),
                        "api_base": str(p.get("api_base", "")),
                        "api_key": str(p.get("api_key", "")),
                        "model": str(p.get("model", "")),
                        "reasoning_effort": str(p.get("reasoning_effort", "")),
                    }
                )
            active_id = str(config.get("active_profile_id", ""))
            valid_ids = {p["id"] for p in cleaned_profiles}
            if active_id not in valid_ids:
                active_id = cleaned_profiles[0]["id"] if cleaned_profiles else ""
            result = {"active_profile_id": active_id, "profiles": cleaned_profiles}
            _atomic_write_json(self.config_path, result)
            return result

    def set_active_profile(self, profile_id: str) -> dict[str, Any]:
        with self._lock:
            cfg = self.get_config()
            if any(p["id"] == profile_id for p in cfg["profiles"]):
                cfg["active_profile_id"] = profile_id
                return self.save_config(cfg)
            return cfg

    def get_active_profile(self) -> dict[str, Any] | None:
        with self._lock:
            cfg = self.get_config()
            active_id = cfg["active_profile_id"]
            for p in cfg["profiles"]:
                if p["id"] == active_id:
                    return p
            return cfg["profiles"][0] if cfg["profiles"] else None

    def upsert_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            cfg = self.get_config()
            pid = str(profile.get("id") or uuid.uuid4())
            entry = {
                "id": pid,
                "name": str(profile.get("name", "")),
                "api_base": str(profile.get("api_base", "")),
                "api_key": str(profile.get("api_key", "")),
                "model": str(profile.get("model", "")),
                "reasoning_effort": str(profile.get("reasoning_effort", "")),
            }
            updated = False
            for idx, existing in enumerate(cfg["profiles"]):
                if existing["id"] == pid:
                    cfg["profiles"][idx] = entry
                    updated = True
                    break
            if not updated:
                cfg["profiles"].append(entry)
                if not cfg["active_profile_id"]:
                    cfg["active_profile_id"] = pid
            return self.save_config(cfg)

    def create_profile(self, name: str = "New Profile") -> tuple[dict[str, Any], dict[str, Any]]:
        with self._lock:
            cfg = self.get_config()
            new_profile = {
                "id": str(uuid.uuid4()),
                "name": name,
                "api_base": "https://api.openai.com/v1",
                "api_key": "",
                "model": "",
                "reasoning_effort": "",
            }
            cfg["profiles"].append(new_profile)
            cfg["active_profile_id"] = new_profile["id"]
            saved = self.save_config(cfg)
            return saved, new_profile

    def delete_profile(self, profile_id: str) -> dict[str, Any]:
        with self._lock:
            cfg = self.get_config()
            cfg["profiles"] = [p for p in cfg["profiles"] if p["id"] != profile_id]
            if cfg["active_profile_id"] == profile_id:
                cfg["active_profile_id"] = cfg["profiles"][0]["id"] if cfg["profiles"] else ""
            return self.save_config(cfg)

    # ------------------------------------------------------------------
    # Sessions (sessions/index.json & sessions/<session_id>.json)
    # ------------------------------------------------------------------

    def _session_path(self, session_id: str) -> Path:
        safe_id = "".join(ch for ch in session_id if ch.isalnum() or ch in ("-", "_"))
        if not safe_id:
            raise ValueError("Invalid session_id")
        return self.sessions_dir / f"{safe_id}.json"

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._lock:
            items = _read_json(self.index_path, [])
            if not isinstance(items, list):
                return []
            items = [i for i in items if isinstance(i, dict) and i.get("session_id")]
            items.sort(key=lambda x: str(x.get("updated_at", "")), reverse=True)
            return items

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._lock:
            path = self._session_path(session_id)
            data = _read_json(path, None)
            if not isinstance(data, dict):
                return None
            return data

    def create_session(self, first_user_text: str, attachments: list[str] | None = None) -> dict[str, Any]:
        with self._lock:
            session_id = str(uuid.uuid4())
            now = _utc_now_iso()
            title = make_session_title(first_user_text, attachments)
            session = {
                "session_id": session_id,
                "title": title,
                "created_at": now,
                "updated_at": now,
                "messages": [],
            }
            self.save_session(session)
            return session

    def save_session(self, session: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            session_id = str(session["session_id"])
            now = _utc_now_iso()
            session["updated_at"] = now
            if not session.get("created_at"):
                session["created_at"] = now

            # Persist session file atomically
            _atomic_write_json(self._session_path(session_id), session)

            # Update index.json atomically
            index = self.list_sessions()
            entry = {
                "session_id": session_id,
                "title": str(session.get("title", "新对话"))[:15],
                "updated_at": now,
            }
            index = [item for item in index if item.get("session_id") != session_id]
            index.insert(0, entry)
            _atomic_write_json(self.index_path, index)
            return session

    def delete_session(self, session_id: str) -> list[dict[str, Any]]:
        with self._lock:
            path = self._session_path(session_id)
            if path.exists():
                try:
                    path.unlink()
                except OSError:
                    pass
            index = [item for item in self.list_sessions() if item.get("session_id") != session_id]
            _atomic_write_json(self.index_path, index)
            return index
