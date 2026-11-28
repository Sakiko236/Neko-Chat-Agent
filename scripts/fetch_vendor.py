"""Download offline frontend vendor assets (markdown-it, highlight.js, KaTeX + fonts)."""

from __future__ import annotations

import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR_DIR = ROOT / "web" / "vendor"
FONTS_DIR = VENDOR_DIR / "fonts"

CDN_BASES = {
    "markdown-it": "https://cdn.jsdelivr.net/npm/markdown-it@14.1.0/dist",
    "highlight": "https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.10.0/build",
    "katex": "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist",
}

FILES = [
    (f"{CDN_BASES['markdown-it']}/markdown-it.min.js", VENDOR_DIR / "markdown-it.min.js"),
    (f"{CDN_BASES['highlight']}/highlight.min.js", VENDOR_DIR / "highlight.min.js"),
    (f"{CDN_BASES['highlight']}/styles/github-dark.min.css", VENDOR_DIR / "github-dark.min.css"),
    (f"{CDN_BASES['katex']}/katex.min.js", VENDOR_DIR / "katex.min.js"),
    (f"{CDN_BASES['katex']}/katex.min.css", VENDOR_DIR / "katex.min.css"),
]


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    dest.write_bytes(data)
    print(f"Downloaded {dest.relative_to(ROOT)} ({len(data):,} bytes)")


def main() -> None:
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    FONTS_DIR.mkdir(parents=True, exist_ok=True)

    for url, dest in FILES:
        download(url, dest)

    # Parse all woff2 font files referenced in katex.min.css and download them
    css_path = VENDOR_DIR / "katex.min.css"
    css_text = css_path.read_text(encoding="utf-8")
    woff2_names = sorted(set(re.findall(r"fonts/(KaTeX_[^)\"']+\.woff2)", css_text)))
    print(f"Found {len(woff2_names)} KaTeX woff2 fonts.")

    for name in woff2_names:
        download(f"{CDN_BASES['katex']}/fonts/{name}", FONTS_DIR / name)

    # Keep only woff2 font sources in katex.min.css so offline WebView2 never logs 404s for .woff/.ttf
    cleaned_css = re.sub(
        r",url\(fonts/[^)]+\.(?:woff|ttf)\)format\([^)]+\)",
        "",
        css_text,
    )
    css_path.write_text(cleaned_css, encoding="utf-8")
    print("Vendor assets ready.")


if __name__ == "__main__":
    main()
