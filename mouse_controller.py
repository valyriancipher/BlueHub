"""
mouse_controller.py
Native Windows User32 ctypes wrapper for controlling pointer speed, scroll wheel lines,
primary button swap, and Enhance Pointer Precision (acceleration).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

SPI_GETMOUSE = 0x0003
SPI_SETMOUSE = 0x0004
SPI_GETWHEELSCROLLLINES = 0x0068
SPI_SETWHEELSCROLLLINES = 0x0069
SPI_GETMOUSESPEED = 0x0070
SPI_SETMOUSESPEED = 0x0071

SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02
SPIF_FLAGS = SPIF_UPDATEINIFILE | SPIF_SENDCHANGE

SM_SWAPBUTTON = 23


@dataclass
class MouseSettings:
    speed: int               # 1..20 (Windows default: 10)
    scroll_lines: int        # 1..20 (Windows default: 3)
    buttons_swapped: bool    # True = left-handed primary button
    enhance_precision: bool  # True = Windows mouse acceleration enabled


MOUSE_PRESETS: dict[str, dict] = {
    "Precision": {"speed": 6, "scroll_lines": 3, "enhance_precision": False},
    "Balanced": {"speed": 10, "scroll_lines": 3, "enhance_precision": True},
    "Fast": {"speed": 15, "scroll_lines": 5, "enhance_precision": False},
    "Productivity": {"speed": 12, "scroll_lines": 6, "enhance_precision": True},
}


class MouseController:
    """Directly reads and updates Windows pointer settings via user32.dll."""

    def __init__(self) -> None:
        self._user32 = ctypes.windll.user32
        self._user32.SystemParametersInfoW.argtypes = [
            wintypes.UINT,
            wintypes.UINT,
            ctypes.c_void_p,
            wintypes.UINT,
        ]
        self._user32.SystemParametersInfoW.restype = wintypes.BOOL
        self._user32.SwapMouseButton.argtypes = [wintypes.BOOL]
        self._user32.SwapMouseButton.restype = wintypes.BOOL
        self._user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        self._user32.GetSystemMetrics.restype = ctypes.c_int

    def get_mouse_speed(self) -> int:
        speed = wintypes.INT(10)
        self._user32.SystemParametersInfoW(SPI_GETMOUSESPEED, 0, ctypes.byref(speed), 0)
        return max(1, min(20, int(speed.value)))

    def set_mouse_speed(self, speed: int) -> bool:
        clamped = max(1, min(20, int(speed)))
        return bool(
            self._user32.SystemParametersInfoW(
                SPI_SETMOUSESPEED, 0, ctypes.c_void_p(clamped), SPIF_FLAGS
            )
        )

    def get_scroll_lines(self) -> int:
        lines = wintypes.UINT(3)
        self._user32.SystemParametersInfoW(SPI_GETWHEELSCROLLLINES, 0, ctypes.byref(lines), 0)
        return max(1, min(20, int(lines.value)))

    def set_scroll_lines(self, lines: int) -> bool:
        clamped = max(1, min(20, int(lines)))
        return bool(
            self._user32.SystemParametersInfoW(SPI_SETWHEELSCROLLLINES, clamped, None, SPIF_FLAGS)
        )

    def get_buttons_swapped(self) -> bool:
        return bool(self._user32.GetSystemMetrics(SM_SWAPBUTTON))

    def set_buttons_swapped(self, swapped: bool) -> bool:
        self._user32.SwapMouseButton(bool(swapped))
        return True

    def get_enhance_precision(self) -> bool:
        params = (wintypes.INT * 3)(0, 0, 0)
        self._user32.SystemParametersInfoW(SPI_GETMOUSE, 0, ctypes.byref(params), 0)
        return bool(params[2])

    def set_enhance_precision(self, enabled: bool) -> bool:
        params = (wintypes.INT * 3)(6, 10, 1) if enabled else (wintypes.INT * 3)(0, 0, 0)
        return bool(
            self._user32.SystemParametersInfoW(SPI_SETMOUSE, 0, ctypes.byref(params), SPIF_FLAGS)
        )

    def get_settings(self) -> MouseSettings:
        return MouseSettings(
            speed=self.get_mouse_speed(),
            scroll_lines=self.get_scroll_lines(),
            buttons_swapped=self.get_buttons_swapped(),
            enhance_precision=self.get_enhance_precision(),
        )

    def apply_preset(self, preset_name: str) -> MouseSettings:
        preset = MOUSE_PRESETS.get(preset_name, MOUSE_PRESETS["Balanced"])
        self.set_mouse_speed(preset["speed"])
        self.set_scroll_lines(preset["scroll_lines"])
        self.set_enhance_precision(preset["enhance_precision"])
        return self.get_settings()

    def reset_defaults(self) -> MouseSettings:
        self.set_mouse_speed(10)
        self.set_scroll_lines(3)
        self.set_buttons_swapped(False)
        self.set_enhance_precision(True)
        return self.get_settings()
