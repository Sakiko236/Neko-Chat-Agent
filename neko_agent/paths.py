"""Path helpers for persistent %APPDATA% storage and bundled static resources."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "NekoChatAgent"


def get_data_dir() -> Path:
    """Return the persistent user data directory (%APPDATA%\\NekoChatAgent\\)."""
    override = os.environ.get("NEKO_DATA_DIR")
    if override:
        base = Path(override)
    else:
        appdata = os.environ.get("APPDATA")
        if appdata:
            base = Path(appdata) / APP_DIR_NAME
        else:
            base = Path.home() / "AppData" / "Roaming" / APP_DIR_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_web_dir() -> Path:
    """Return the web frontend asset directory (supports PyInstaller _MEIPASS)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "web"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent / "web"
