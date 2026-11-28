"""Build single-file NekoChatAgent.exe via PyInstaller using the workspace venv."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> None:
    web_dir = ROOT / "web"
    if not (web_dir / "vendor" / "katex.min.js").exists():
        raise FileNotFoundError(
            "Offline vendor assets missing under web/vendor/. Run scripts/fetch_vendor.py first."
        )

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "NekoChatAgent",
        "--add-data",
        f"{web_dir};web",
        "--collect-all",
        "webview",
        "--hidden-import",
        "clr",
        "--hidden-import",
        "pythonnet",
        "--hidden-import",
        "bottle",
        "--hidden-import",
        "send2trash",
        str(ROOT / "main.py"),
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)
    exe_path = ROOT / "dist" / "NekoChatAgent.exe"
    if exe_path.exists():
        print(f"Build succeeded: {exe_path} ({exe_path.stat().st_size:,} bytes)")
    else:
        raise RuntimeError("Build finished but dist/NekoChatAgent.exe was not found.")


if __name__ == "__main__":
    main()
