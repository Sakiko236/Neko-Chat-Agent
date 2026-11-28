"""Custom Win32 frameless window chrome: rounded corners, dark border, drag, 8-edge resize, maximize."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from typing import Any

# Win32 constants
WM_CLOSE = 0x0010
SW_MINIMIZE = 6
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
SM_SWAPBUTTON = 23
MONITOR_DEFAULTTONEAREST = 2
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWCP_DONOTROUND = 1
DWMWCP_ROUND = 2

# Subtle dark border color (#2A2A30 -> Win32 COLORREF 0x00BBGGRR)
DARK_BORDER_COLORREF = 0x00302A2A


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class _POINT(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _get_hwnd(window: Any, fallback_title: str = "") -> int | None:
    if sys.platform != "win32":
        return None
    try:
        native = getattr(window, "native", None)
        if native is not None and hasattr(native, "Handle"):
            handle = int(native.Handle.ToInt64())
            if handle:
                return handle
    except Exception:
        pass
    if fallback_title:
        try:
            hwnd = ctypes.windll.user32.FindWindowW(None, fallback_title)
            if hwnd:
                return int(hwnd)
        except Exception:
            pass
    return None


def apply_dwm_chrome(hwnd: int, *, maximized: bool = False) -> None:
    """Apply Windows 10/11 dark chrome, rounded corners, and subtle dark border color."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        hwnd_ptr = ctypes.c_void_p(hwnd)

        dark_val = ctypes.c_int(1)
        for attr in (DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_USE_IMMERSIVE_DARK_MODE_OLD):
            dwmapi.DwmSetWindowAttribute(
                hwnd_ptr,
                ctypes.c_uint(attr),
                ctypes.byref(dark_val),
                ctypes.sizeof(dark_val),
            )

        corner_val = ctypes.c_int(DWMWCP_DONOTROUND if maximized else DWMWCP_ROUND)
        dwmapi.DwmSetWindowAttribute(
            hwnd_ptr,
            ctypes.c_uint(DWMWA_WINDOW_CORNER_PREFERENCE),
            ctypes.byref(corner_val),
            ctypes.sizeof(corner_val),
        )

        border_val = ctypes.c_uint(DARK_BORDER_COLORREF)
        dwmapi.DwmSetWindowAttribute(
            hwnd_ptr,
            ctypes.c_uint(DWMWA_BORDER_COLOR),
            ctypes.byref(border_val),
            ctypes.sizeof(border_val),
        )
    except Exception:
        pass


class WindowChromeController:
    """Manages frameless window drag, 8-direction resize, minimize, and taskbar-safe maximize."""

    def __init__(
        self,
        window: Any,
        title: str = "Neko Chat Agent",
        min_width: int = 640,
        min_height: int = 480,
        on_maximize_changed: Any = None,
    ) -> None:
        self._window = window
        self._title = title
        self._min_w = min_width
        self._min_h = min_height
        self._on_maximize_changed = on_maximize_changed
        self._lock = threading.Lock()
        self._maximized = False
        self._restore_rect: tuple[int, int, int, int] | None = None
        self._dragging = False
        self._resizing = False

    def _primary_mouse_vk(self) -> int:
        try:
            if ctypes.windll.user32.GetSystemMetrics(SM_SWAPBUTTON):
                return VK_RBUTTON
        except Exception:
            pass
        return VK_LBUTTON

    def hwnd(self) -> int | None:
        return _get_hwnd(self._window, self._title)

    @property
    def is_maximized(self) -> bool:
        return self._maximized

    def apply_initial_chrome(self) -> None:
        h = self.hwnd()
        if h:
            apply_dwm_chrome(h, maximized=self._maximized)

    def _get_dpi_scale(self, hwnd: int) -> float:
        try:
            dpi = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(hwnd))
            if dpi and dpi > 0:
                return float(dpi) / 96.0
        except Exception:
            pass
        return 1.0

    def _get_window_rect(self, hwnd: int) -> tuple[int, int, int, int]:
        rect = _RECT()
        ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rect))
        return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top

    def _get_work_area(self, hwnd: int) -> tuple[int, int, int, int]:
        user32 = ctypes.windll.user32
        hmon = user32.MonitorFromWindow(ctypes.c_void_p(hwnd), MONITOR_DEFAULTTONEAREST)
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        user32.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(info))
        r = info.rcWork
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def _set_pos(self, hwnd: int, x: int, y: int, w: int, h: int) -> None:
        ctypes.windll.user32.SetWindowPos(
            ctypes.c_void_p(hwnd),
            None,
            int(x),
            int(y),
            int(w),
            int(h),
            SWP_NOZORDER | SWP_NOACTIVATE,
        )

    def minimize(self) -> None:
        h = self.hwnd()
        if h and sys.platform == "win32":
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(h), SW_MINIMIZE)
        elif self._window is not None:
            self._window.minimize()

    def toggle_maximize(self) -> bool:
        h = self.hwnd()
        if not h or sys.platform != "win32":
            return False
        with self._lock:
            if not self._maximized:
                self._restore_rect = self._get_window_rect(h)
                wx, wy, ww, wh = self._get_work_area(h)
                self._set_pos(h, wx, wy, ww, wh)
                self._maximized = True
                apply_dwm_chrome(h, maximized=True)
            else:
                if self._restore_rect:
                    rx, ry, rw, rh = self._restore_rect
                    self._set_pos(h, rx, ry, rw, rh)
                self._maximized = False
                apply_dwm_chrome(h, maximized=False)
            return self._maximized

    def close(self) -> None:
        if self._window is not None:
            try:
                self._window.destroy()
                return
            except Exception:
                pass
        h = self.hwnd()
        if h and sys.platform == "win32":
            ctypes.windll.user32.PostMessageW(ctypes.c_void_p(h), WM_CLOSE, 0, 0)

    def _move_only(self, hwnd: int, x: int, y: int) -> None:
        ctypes.windll.user32.SetWindowPos(
            ctypes.c_void_p(hwnd),
            None,
            int(x),
            int(y),
            0,
            0,
            SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE,
        )

    def start_drag(self) -> bool:
        """Smoothly drag the frameless window using physical cursor tracking (thread-safe across WebView2)."""
        h = self.hwnd()
        if not h or sys.platform != "win32":
            return self._maximized
        with self._lock:
            if self._dragging or self._resizing:
                return self._maximized
            self._dragging = True

        def _drag_loop() -> None:
            user32 = ctypes.windll.user32
            vk = self._primary_mouse_vk()
            try:
                start_pt = _POINT()
                user32.GetCursorPos(ctypes.byref(start_pt))
                start_x, start_y, start_w, start_h = self._get_window_rect(h)
                last_pos = (start_x, start_y)
                moved_past_threshold = False

                while user32.GetAsyncKeyState(vk) & 0x8000:
                    cur = _POINT()
                    user32.GetCursorPos(ctypes.byref(cur))
                    dx = cur.x - start_pt.x
                    dy = cur.y - start_pt.y

                    if not moved_past_threshold:
                        if abs(dx) < 3 and abs(dy) < 3:
                            time.sleep(0.006)
                            continue
                        moved_past_threshold = True

                        # If maximized, smoothly un-maximize under the cursor on drag
                        unmaximized = False
                        with self._lock:
                            if self._maximized and self._restore_rect:
                                _, _, rw, rh = self._restore_rect
                                wx, wy, ww, _ = self._get_work_area(h)
                                ratio = (cur.x - wx) / max(ww, 1)
                                new_x = int(cur.x - rw * ratio)
                                new_y = max(wy, cur.y - 20)
                                self._set_pos(h, new_x, new_y, rw, rh)
                                self._maximized = False
                                apply_dwm_chrome(h, maximized=False)
                                start_pt = cur
                                start_x, start_y = new_x, new_y
                                last_pos = (new_x, new_y)
                                dx = 0
                                dy = 0
                                unmaximized = True
                        if unmaximized and callable(self._on_maximize_changed):
                            try:
                                self._on_maximize_changed(False)
                            except Exception:
                                pass

                    new_pos = (start_x + dx, start_y + dy)
                    if new_pos != last_pos:
                        self._move_only(h, new_pos[0], new_pos[1])
                        last_pos = new_pos
                    time.sleep(0.006)
            finally:
                with self._lock:
                    self._dragging = False

        threading.Thread(target=_drag_loop, daemon=True).start()
        return self._maximized

    def start_resize(self, edge: str) -> None:
        """Smoothly resize the frameless window from one of 8 edges/corners."""
        valid = {"n", "s", "e", "w", "ne", "nw", "se", "sw"}
        if edge not in valid or sys.platform != "win32":
            return
        h = self.hwnd()
        if not h:
            return
        with self._lock:
            if self._maximized or self._resizing or self._dragging:
                return
            self._resizing = True

        def _resize_loop() -> None:
            user32 = ctypes.windll.user32
            vk = self._primary_mouse_vk()
            try:
                scale = self._get_dpi_scale(h)
                min_w = int(self._min_w * scale)
                min_h = int(self._min_h * scale)

                start_pt = _POINT()
                user32.GetCursorPos(ctypes.byref(start_pt))
                start_x, start_y, start_w, start_h = self._get_window_rect(h)
                start_right = start_x + start_w
                start_bottom = start_y + start_h

                last_rect = (start_x, start_y, start_w, start_h)

                while user32.GetAsyncKeyState(vk) & 0x8000:
                    cur = _POINT()
                    user32.GetCursorPos(ctypes.byref(cur))
                    dx = cur.x - start_pt.x
                    dy = cur.y - start_pt.y

                    left = start_x
                    top = start_y
                    right = start_right
                    bottom = start_bottom

                    if "e" in edge:
                        right = max(left + min_w, start_right + dx)
                    if "s" in edge:
                        bottom = max(top + min_h, start_bottom + dy)
                    if "w" in edge:
                        left = min(right - min_w, start_x + dx)
                    if "n" in edge:
                        top = min(bottom - min_h, start_y + dy)

                    new_rect = (left, top, right - left, bottom - top)
                    if new_rect != last_rect:
                        self._set_pos(h, *new_rect)
                        last_rect = new_rect
                    time.sleep(0.006)
            finally:
                with self._lock:
                    self._resizing = False

        threading.Thread(target=_resize_loop, daemon=True).start()
