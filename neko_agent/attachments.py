"""Single-turn local file attachment reader (Base64 for image/PDF, auto-decoded text for code/docs)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Any

IMAGE_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

PDF_EXTENSIONS: set[str] = {".pdf"}

TEXT_EXTENSIONS: set[str] = {
    ".txt",
    ".md",
    ".markdown",
    ".py",
    ".pyw",
    ".js",
    ".mjs",
    ".cjs",
    ".jsx",
    ".ts",
    ".tsx",
    ".json",
    ".jsonl",
    ".csv",
    ".tsv",
    ".html",
    ".htm",
    ".css",
    ".scss",
    ".less",
    ".xml",
    ".svg",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".env",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cc",
    ".cxx",
    ".cs",
    ".java",
    ".kt",
    ".kts",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".swift",
    ".scala",
    ".lua",
    ".r",
    ".sql",
    ".sh",
    ".bash",
    ".zsh",
    ".ps1",
    ".bat",
    ".cmd",
    ".dockerfile",
    ".gitignore",
    ".log",
    ".tex",
    ".vue",
    ".svelte",
}


@dataclass
class PreparedAttachments:
    """Result of preparing single-turn user message content with local attachments."""

    api_content: str | list[dict[str, Any]]
    filenames: list[str]
    warnings: list[str]


def decode_text_bytes(raw: bytes) -> str:
    """Decode text file bytes preferring UTF-8 (with BOM support) and falling back to GBK/GB18030."""
    for encoding in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _looks_like_text(raw: bytes, ext: str) -> bool:
    if ext in TEXT_EXTENSIONS:
        return True
    # Heuristic for extensionless or uncommon text files: reject files containing NUL bytes
    return b"\x00" not in raw[:8192]


def prepare_turn_content(user_text: str, file_paths: list[str] | None) -> PreparedAttachments:
    """Build OpenAI Chat Completions user `content` for the current turn only.

    - Images (.png/.jpg/.jpeg/.webp/.gif) -> `image_url` data URI (Base64)
    - PDFs (.pdf) -> `file` data URI (Base64)
    - Text/code files -> decoded text wrapped with absolute path header appended to user text
    """
    paths = [p for p in (file_paths or []) if isinstance(p, str) and p.strip()]
    if not paths:
        return PreparedAttachments(api_content=user_text, filenames=[], warnings=[])

    filenames: list[str] = []
    warnings: list[str] = []
    text_blocks: list[str] = []
    multimodal_parts: list[dict[str, Any]] = []

    for raw_path in paths:
        path = Path(raw_path).expanduser()
        try:
            abs_path = str(path.resolve())
        except OSError:
            abs_path = str(path)

        if not path.exists() or not path.is_file():
            warnings.append(f"无法读取文件（不存在或不是文件）: {abs_path}")
            continue

        filename = path.name
        ext = path.suffix.lower()
        try:
            data = path.read_bytes()
        except OSError as exc:
            warnings.append(f"读取文件失败 ({filename}): {exc}")
            continue

        if ext in IMAGE_MIME_TYPES:
            mime = IMAGE_MIME_TYPES[ext]
            b64 = base64.b64encode(data).decode("ascii")
            multimodal_parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{b64}"},
                }
            )
            filenames.append(filename)
        elif ext in PDF_EXTENSIONS:
            b64 = base64.b64encode(data).decode("ascii")
            multimodal_parts.append(
                {
                    "type": "file",
                    "file": {
                        "filename": filename,
                        "file_data": f"data:application/pdf;base64,{b64}",
                    },
                }
            )
            filenames.append(filename)
        elif _looks_like_text(data, ext):
            text_content = decode_text_bytes(data)
            text_blocks.append(
                f"--- File: {abs_path} ---\n{text_content}\n--- End of File: {abs_path} ---"
            )
            filenames.append(filename)
        else:
            warnings.append(f"暂不支持的二进制文件类型: {filename}")

    sections: list[str] = []
    if text_blocks:
        sections.append("\n\n".join(text_blocks))
    if user_text:
        sections.append(user_text)
    combined_text = "\n\n".join(sections)

    if multimodal_parts:
        parts: list[dict[str, Any]] = []
        if combined_text:
            parts.append({"type": "text", "text": combined_text})
        parts.extend(multimodal_parts)
        return PreparedAttachments(api_content=parts, filenames=filenames, warnings=warnings)

    return PreparedAttachments(api_content=combined_text, filenames=filenames, warnings=warnings)
