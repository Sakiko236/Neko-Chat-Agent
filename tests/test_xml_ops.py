"""Tests for XML local file operations, thinking filter, and send2trash deletion."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from neko_agent.xml_ops import (
    execute_file_operation,
    parse_file_operations,
    strip_thinking,
)


def test_strip_thinking_complete_and_unclosed() -> None:
    assert strip_thinking("<think>secret thought</think>Final answer") == "Final answer"
    assert strip_thinking("Before<think>still thinking...") == "Before"


def test_create_change_and_delete_operations(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "dir" / "hello.py"

    # 1. Create file (auto-creating missing parent directories)
    create_xml = f"""
<think>
<create_local_file path="{tmp_path / 'should_not_run.txt'}">
ignored inside think
</create_local_file>
</think>
好的，我来创建文件：
<create_local_file path="{target}">
def greet(name):
    return f"Hello, {{name}}!"

print(greet("Neko"))
</create_local_file>
"""
    ops = parse_file_operations(create_xml)
    assert len(ops) == 1
    assert ops[0].op == "create"
    res = execute_file_operation(ops[0])
    assert res.ok is True
    assert target.exists()
    assert target.read_text(encoding="utf-8") == (
        'def greet(name):\n    return f"Hello, {name}!"\n\nprint(greet("Neko"))'
    )

    # 2. Change file with multiple sequential SEARCH/REPLACE blocks
    change_xml = f"""
<change_local_file path="{target}">
<<<<<<< SEARCH
def greet(name):
    return f"Hello, {{name}}!"
=======
def greet(name: str) -> str:
    return f"Hi, {{name}}!"
>>>>>>> REPLACE
<<<<<<< SEARCH
print(greet("Neko"))
=======
print(greet("Agent"))
>>>>>>> REPLACE
</change_local_file>
"""
    ops2 = parse_file_operations(change_xml)
    assert len(ops2) == 1
    res2 = execute_file_operation(ops2[0])
    assert res2.ok is True
    assert target.read_text(encoding="utf-8") == (
        'def greet(name: str) -> str:\n    return f"Hi, {name}!"\n\nprint(greet("Agent"))'
    )

    # 3. Failed change (non-unique or missing SEARCH) must abort without partial write
    dup_file = tmp_path / "dup.txt"
    dup_file.write_text("alpha\nbeta\nalpha\n", encoding="utf-8")
    bad_change = f"""
<change_local_file path="{dup_file}">
<<<<<<< SEARCH
beta
=======
BETA_CHANGED
>>>>>>> REPLACE
<<<<<<< SEARCH
alpha
=======
ALPHA_CHANGED
>>>>>>> REPLACE
</change_local_file>
"""
    ops_bad = parse_file_operations(bad_change)
    res_bad = execute_file_operation(ops_bad[0])
    assert res_bad.ok is False
    assert "不唯一" in res_bad.message
    # First block MUST NOT have been written to disk
    assert dup_file.read_text(encoding="utf-8") == "alpha\nbeta\nalpha\n"

    # 4. Delete file invokes send2trash
    delete_xml = f'<delete_local_file path="{target}" />'
    ops_del = parse_file_operations(delete_xml)
    assert len(ops_del) == 1
    with patch("neko_agent.xml_ops.send2trash") as mock_trash:
        res_del = execute_file_operation(ops_del[0])
        assert res_del.ok is True
        mock_trash.assert_called_once_with(str(target))


def test_fenced_code_block_xml_is_not_executed(tmp_path: Path) -> None:
    sample = f"""示例用法如下：
```xml
<create_local_file path="{tmp_path / 'example.txt'}">
demo
</create_local_file>
```
"""
    assert parse_file_operations(sample) == []
