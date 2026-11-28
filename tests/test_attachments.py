"""Tests for single-turn file attachment encoding (UTF-8/GBK text, Base64 images & PDF)."""

from __future__ import annotations

import base64
from pathlib import Path

from neko_agent.attachments import prepare_turn_content


def test_text_and_gbk_attachments(tmp_path: Path) -> None:
    py_file = tmp_path / "demo.py"
    py_file.write_text("print('你好 UTF-8')\n", encoding="utf-8")

    gbk_file = tmp_path / "notes.txt"
    gbk_file.write_bytes("中文 GBK 编码测试".encode("gbk"))

    res = prepare_turn_content("请解释这两个文件", [str(py_file), str(gbk_file)])
    assert isinstance(res.api_content, str)
    assert res.filenames == ["demo.py", "notes.txt"]
    assert res.warnings == []
    assert str(py_file.resolve()) in res.api_content
    assert "print('你好 UTF-8')" in res.api_content
    assert "中文 GBK 编码测试" in res.api_content
    assert "请解释这两个文件" in res.api_content


def test_image_and_pdf_base64_multimodal(tmp_path: Path) -> None:
    img_bytes = b"\x89PNG\r\n\x1a\nfake-png-payload"
    img_file = tmp_path / "diagram.png"
    img_file.write_bytes(img_bytes)

    pdf_bytes = b"%PDF-1.4\n%fake-pdf"
    pdf_file = tmp_path / "spec.pdf"
    pdf_file.write_bytes(pdf_bytes)

    res = prepare_turn_content("总结图片和PDF", [str(img_file), str(pdf_file)])
    assert isinstance(res.api_content, list)
    assert res.filenames == ["diagram.png", "spec.pdf"]
    assert res.warnings == []

    assert res.api_content[0] == {"type": "text", "text": "总结图片和PDF"}
    assert res.api_content[1] == {
        "type": "image_url",
        "image_url": {
            "url": "data:image/png;base64," + base64.b64encode(img_bytes).decode("ascii")
        },
    }
    assert res.api_content[2] == {
        "type": "file",
        "file": {
            "filename": "spec.pdf",
            "file_data": "data:application/pdf;base64,"
            + base64.b64encode(pdf_bytes).decode("ascii"),
        },
    }
