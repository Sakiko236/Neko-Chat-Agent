# Neko Chat Agent

运行于 Windows 平台的轻量级单文件桌面 AI Agent，基于 `pywebview`（Edge WebView2）前后端分离架构，支持自定义无边框纯黑暗色界面、Markdown / 代码高亮 / KaTeX 公式流式渲染、多套 OpenAI 兼容 API 配置切换，以及本地文件自动创建、精确修改与回收站删除。

## 功能特性

- **极简纯黑暗色 & 自定义无边框窗口**：固定低对比度暗色主题（`#121212` / `#1E1E1E` / `#E4E4E7`），无边框圆角与一体化顶栏拖动、8 方向边缘缩放、任务栏安全最大化。
- **离线富文本流式渲染**：离线内置 `markdown-it`、`highlight.js` 与 `KaTeX`（含全部 woff2 字体），无外部 CDN 依赖；支持行内公式 `$...$` 与块级公式 `$$...$$`，代码块右上角单图标一键复制。
- **多套 OpenAI 兼容 API 配置**：统一使用标准 OpenAI Chat Completions 流式协议，支持自定义 Endpoint、API Key、Model Name 与可选 `reasoning_effort`；后端静默保留 `reasoning_content` 与 `<think>...</think>` 提高缓存命中，前端仅展示最终正文。
- **单轮有效附件管线**：支持原生文件选择对话框与窗口拖拽，图片/PDF 自动 Base64 多模态编码，文本/代码文件自动检测 UTF-8/GBK 编码并附带绝对路径头；仅当轮发送，历史记录不存 Base64 或代码正文。
- **本地文件自动操控**：支持 `<create_local_file>`、`<change_local_file>`（精确唯一 `SEARCH/REPLACE` 匹配）与 `<delete_local_file>`（`send2trash` 移入 Windows 回收站），前端自动隐藏原始标签并渲染紧凑状态条。
- **安全本地持久化**：配置与历史会话统一以原子写入方式保存在 `%APPDATA%\NekoChatAgent\`，与程序本体完全隔离。

## 下载与使用

前往 [Releases](https://github.com/Sakiko236/Neko-Chat-Agent/releases) 下载独立单文件 `NekoChatAgent.exe`，双击即可运行（需 Windows 10/11 及系统内置 Edge WebView2 运行时）。

## 源码运行与自行打包

```powershell
# 1. 创建并激活虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 安装依赖
pip install -r requirements.txt

# 3. 源码运行
python main.py

# 4. 运行测试
pytest -v

# 5. 打包为单文件 dist\NekoChatAgent.exe
python build_exe.py
```
