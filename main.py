"""Neko Chat Agent desktop application entry point."""

from __future__ import annotations

import webview
from webview.dom import DOMEventHandler

from neko_agent.api import NekoAPI
from neko_agent.paths import get_web_dir
from neko_agent.storage import Storage
from neko_agent.window_chrome import WindowChromeController

APP_TITLE = "Neko Chat Agent"


def main() -> None:
    storage = Storage()
    api = NekoAPI(storage=storage)

    web_dir = get_web_dir()
    index_file = web_dir / "index.html"
    if not index_file.exists():
        raise FileNotFoundError(f"Frontend entry not found: {index_file}")

    window = webview.create_window(
        title=APP_TITLE,
        url=str(index_file),
        js_api=api,
        width=980,
        height=720,
        min_size=(640, 480),
        background_color="#121212",
        frameless=True,
        easy_drag=False,
        shadow=True,
        text_select=True,
        menu=[],
    )
    chrome = WindowChromeController(
        window,
        title=APP_TITLE,
        min_width=640,
        min_height=480,
        on_maximize_changed=lambda is_max: api._emit("window_maximized", {"maximized": is_max}),
    )
    api._attach_window(window, chrome=chrome)

    def _on_loaded() -> None:
        chrome.apply_initial_chrome()
        try:
            doc_events = window.dom.document.events
            doc_events.dragenter += DOMEventHandler(
                lambda _e: None, prevent_default=True, stop_propagation=False
            )
            doc_events.dragover += DOMEventHandler(
                lambda _e: None, prevent_default=True, stop_propagation=False
            )
            doc_events.drop += DOMEventHandler(
                api._handle_dom_drop, prevent_default=True, stop_propagation=False
            )
        except Exception:
            pass

    window.events.loaded += _on_loaded
    webview.start(gui="edgechromium", http_server=True, debug=False)


if __name__ == "__main__":
    main()
