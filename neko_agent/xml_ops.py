"""Local file auto-manipulation system: system prompt, XML tag parser, and executor."""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from typing import Any

from send2trash import send2trash

SYSTEM_PROMPT = """你是 Neko Chat Agent，运行在 Windows 平台上的本地 AI 助手。
你可以直接通过输出以下标准化 XML 指令标签来自动操控用户的本地文件（系统会在你输出后立即自动执行，无需再次确认）：

1. 创建文件（自动创建缺失父目录，UTF-8 编码）：
<create_local_file path="C:\\path\\to\\file.py">
文件内容
</create_local_file>

2. 精确局部修改文件（按顺序执行所有 SEARCH/REPLACE 块，SEARCH 内容必须在目标文件中精确存在且唯一）：
<change_local_file path="C:\\path\\to\\file.py">
<<<<<<< SEARCH
原代码片段
=======
新代码片段
>>>>>>> REPLACE
</change_local_file>

3. 删除文件（移入 Windows 回收站）：
<delete_local_file path="C:\\path\\to\\file.txt" />

规范要求：
- path 属性必须使用完整的 Windows 本地绝对路径。
- 需要执行文件操作时，请直接输出原始 XML 标签，不要用 Markdown 代码块（```）包裹要执行的 XML 标签。
- 使用 <change_local_file> 时，请确保每个 SEARCH 块包含足够上下文，以便在目标文件中精确且唯一匹配。"""

_THINK_COMPLETE_RE = re.compile(r"<think\b[^>]*>.*?</think>", re.IGNORECASE | re.DOTALL)
_THINK_UNCLOSED_RE = re.compile(r"<think\b[^>]*>.*\Z", re.IGNORECASE | re.DOTALL)

# Match fenced code blocks (``` or ~~~) at line starts so documentation examples aren't executed.
_FENCED_BLOCK_RE = re.compile(
    r"(^|\n)([ \t]{0,3}(`{3,}|~{3,})[^\n]*\n.*?\n[ \t]{0,3}\3[ \t]*(?=\n|\Z))",
    re.DOTALL,
)

# Match complete local file operation tags.
_FILE_OP_RE = re.compile(
    r"""
    (?P<create><create_local_file\s+path=(?P<cq>["'])(?P<cpath>.*?)(?P=cq)\s*>(?P<cbody>.*?)</create_local_file>)
    |
    (?P<change><change_local_file\s+path=(?P<mq>["'])(?P<mpath>.*?)(?P=mq)\s*>(?P<mbody>.*?)</change_local_file>)
    |
    (?P<delete><delete_local_file\s+path=(?P<dq>["'])(?P<dpath>.*?)(?P=dq)\s*(?:/>|>\s*</delete_local_file>))
    """,
    re.DOTALL | re.VERBOSE,
)

_SEARCH_REPLACE_RE = re.compile(
    r"<<<<<<< SEARCH[ \t]*\r?\n(.*?)\r?\n=======[ \t]*\r?\n(.*?)\r?\n>>>>>>> REPLACE"
    r"|<<<<<<< SEARCH[ \t]*\r?\n(.*?)\r?\n=======[ \t]*\r?\n>>>>>>> REPLACE",
    re.DOTALL,
)


@dataclass
class ParsedFileOp:
    index: int
    op: str  # "create" | "change" | "delete"
    path: str
    body: str
    start: int
    end: int


@dataclass
class FileOpResult:
    index: int
    op: str
    path: str
    ok: bool
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "op": self.op,
            "path": self.path,
            "ok": self.ok,
            "message": self.message,
        }


def strip_thinking(text: str) -> str:
    """Remove <think>...</think> blocks (and trailing unclosed <think> while streaming)."""
    if not text:
        return ""
    cleaned = _THINK_COMPLETE_RE.sub("", text)
    cleaned = _THINK_UNCLOSED_RE.sub("", cleaned)
    return cleaned


def _fenced_ranges(text: str) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for m in _FENCED_BLOCK_RE.finditer(text):
        ranges.append((m.start(2), m.end(2)))
    return ranges


def _inside_ranges(pos: int, ranges: list[tuple[int, int]]) -> bool:
    for start, end in ranges:
        if start <= pos < end:
            return True
    return False


def parse_file_operations(raw_text: str) -> list[ParsedFileOp]:
    """Parse all complete XML file operation tags from visible (non-thinking) assistant text."""
    visible = strip_thinking(raw_text)
    fences = _fenced_ranges(visible)
    ops: list[ParsedFileOp] = []

    for m in _FILE_OP_RE.finditer(visible):
        if _inside_ranges(m.start(), fences):
            continue
        if m.group("create") is not None:
            ops.append(
                ParsedFileOp(
                    index=len(ops),
                    op="create",
                    path=unescape(m.group("cpath")).strip(),
                    body=m.group("cbody"),
                    start=m.start(),
                    end=m.end(),
                )
            )
        elif m.group("change") is not None:
            ops.append(
                ParsedFileOp(
                    index=len(ops),
                    op="change",
                    path=unescape(m.group("mpath")).strip(),
                    body=m.group("mbody"),
                    start=m.start(),
                    end=m.end(),
                )
            )
        elif m.group("delete") is not None:
            ops.append(
                ParsedFileOp(
                    index=len(ops),
                    op="delete",
                    path=unescape(m.group("dpath")).strip(),
                    body="",
                    start=m.start(),
                    end=m.end(),
                )
            )
    return ops


def _strip_edge_newlines(body: str) -> str:
    """Strip a single leading newline after the opening tag and a single trailing newline before closing tag."""
    if body.startswith("\r\n"):
        body = body[2:]
    elif body.startswith("\n"):
        body = body[1:]
    if body.endswith("\r\n"):
        body = body[:-2]
    elif body.endswith("\n"):
        body = body[:-1]
    return body


def _atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp_path, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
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


def _read_text_with_encoding(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw.decode("utf-8-sig"), "utf-8-sig"
        except UnicodeDecodeError:
            pass
    for enc in ("utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8"


def _parse_search_replace_blocks(body: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    for m in _SEARCH_REPLACE_RE.finditer(body):
        if m.group(1) is not None:
            blocks.append((m.group(1), m.group(2)))
        else:
            blocks.append((m.group(3), ""))
    return blocks


def execute_file_operation(op: ParsedFileOp) -> FileOpResult:
    """Execute a single parsed XML local file operation."""
    if not op.path:
        return FileOpResult(op.index, op.op, op.path, False, "文件路径为空")

    target = Path(op.path)

    if op.op == "create":
        try:
            content = _strip_edge_newlines(op.body)
            _atomic_write_text(target, content, encoding="utf-8")
            return FileOpResult(op.index, op.op, op.path, True, "已创建")
        except Exception as exc:
            return FileOpResult(op.index, op.op, op.path, False, f"创建失败: {exc}")

    if op.op == "change":
        if not target.exists():
            return FileOpResult(op.index, op.op, op.path, False, "目标文件不存在")
        if not target.is_file():
            return FileOpResult(op.index, op.op, op.path, False, "目标路径不是文件")

        blocks = _parse_search_replace_blocks(op.body)
        if not blocks:
            return FileOpResult(op.index, op.op, op.path, False, "未解析到有效的 SEARCH/REPLACE 块")

        try:
            original_text, encoding = _read_text_with_encoding(target)
        except Exception as exc:
            return FileOpResult(op.index, op.op, op.path, False, f"读取文件失败: {exc}")

        uses_crlf = "\r\n" in original_text
        working_text = original_text.replace("\r\n", "\n")

        for idx, (search_raw, replace_raw) in enumerate(blocks, start=1):
            search_norm = search_raw.replace("\r\n", "\n")
            replace_norm = replace_raw.replace("\r\n", "\n")
            count = working_text.count(search_norm)
            if count == 0:
                return FileOpResult(
                    op.index,
                    op.op,
                    op.path,
                    False,
                    f"匹配失败：第 {idx} 处 SEARCH 内容未在文件中找到",
                )
            if count > 1:
                return FileOpResult(
                    op.index,
                    op.op,
                    op.path,
                    False,
                    f"匹配失败：第 {idx} 处 SEARCH 内容不唯一（找到 {count} 处）",
                )
            working_text = working_text.replace(search_norm, replace_norm, 1)

        final_text = working_text.replace("\n", "\r\n") if uses_crlf else working_text
        try:
            _atomic_write_text(target, final_text, encoding=encoding)
            return FileOpResult(op.index, op.op, op.path, True, f"已修改（{len(blocks)} 处）")
        except Exception as exc:
            return FileOpResult(op.index, op.op, op.path, False, f"写入失败: {exc}")

    if op.op == "delete":
        if not target.exists():
            return FileOpResult(op.index, op.op, op.path, False, "目标文件不存在")
        try:
            send2trash(str(target))
            return FileOpResult(op.index, op.op, op.path, True, "已移入回收站")
        except Exception as exc:
            return FileOpResult(op.index, op.op, op.path, False, f"删除失败: {exc}")

    return FileOpResult(op.index, op.op, op.path, False, f"未知操作类型: {op.op}")
