"""Tests for atomic storage (config.json, sessions/index.json, sessions/<id>.json)."""

from __future__ import annotations

import json
from pathlib import Path

from neko_agent.storage import Storage, make_session_title


def test_default_initialization_and_profiles(tmp_path: Path) -> None:
    store = Storage(data_dir=tmp_path)
    assert (tmp_path / "config.json").exists()
    assert (tmp_path / "sessions" / "index.json").exists()

    cfg = store.get_config()
    assert len(cfg["profiles"]) == 1
    assert cfg["active_profile_id"] == cfg["profiles"][0]["id"]

    # Create second profile
    cfg2, created = store.create_profile("DeepSeek")
    assert len(cfg2["profiles"]) == 2
    assert cfg2["active_profile_id"] == created["id"]

    # Upsert profile fields including reasoning_effort
    created["api_base"] = "https://api.deepseek.com/v1"
    created["api_key"] = "sk-test"
    created["model"] = "deepseek-reasoner"
    created["reasoning_effort"] = "high"
    cfg3 = store.upsert_profile(created)
    active = store.get_active_profile()
    assert active is not None
    assert active["model"] == "deepseek-reasoner"
    assert active["reasoning_effort"] == "high"
    assert len(cfg3["profiles"]) == 2

    # Switch active profile and delete
    first_id = cfg["profiles"][0]["id"]
    cfg4 = store.set_active_profile(first_id)
    assert cfg4["active_profile_id"] == first_id

    cfg5 = store.delete_profile(first_id)
    assert len(cfg5["profiles"]) == 1
    assert cfg5["active_profile_id"] == created["id"]


def test_session_title_truncation_and_crud(tmp_path: Path) -> None:
    assert make_session_title("一二三四五六七八九十甲乙丙丁戊己庚") == "一二三四五六七八九十甲乙丙丁戊"
    assert make_session_title("   ", ["report_very_long_filename_test.pdf"]) == "report_very_lon"

    store = Storage(data_dir=tmp_path)
    s1 = store.create_session("这是第一条超过十五个字的用户提问内容测试")
    assert s1["title"] == "这是第一条超过十五个字的用户提"

    s1["messages"].append({"id": "m1", "role": "user", "content": "hello", "attachments": ["a.py"]})
    store.save_session(s1)

    loaded = store.get_session(s1["session_id"])
    assert loaded is not None
    assert loaded["messages"][0]["attachments"] == ["a.py"]

    index = store.list_sessions()
    assert len(index) == 1
    assert index[0]["session_id"] == s1["session_id"]
    assert index[0]["title"] == s1["title"]

    # Verify no stray .tmp files left behind
    tmp_files = list(tmp_path.rglob("*.tmp"))
    assert tmp_files == []

    # Delete session
    remaining = store.delete_session(s1["session_id"])
    assert remaining == []
    assert not (tmp_path / "sessions" / f"{s1['session_id']}.json").exists()
    assert json.loads((tmp_path / "sessions" / "index.json").read_text(encoding="utf-8")) == []
