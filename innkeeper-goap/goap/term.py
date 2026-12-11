"""Tiny ANSI color helper for console output (no third-party packages).

Colors are on when output goes to a terminal (or FORCE_COLOR is set), and
off when the NO_COLOR environment variable is set or main.py is run with
--no-color.
"""

from __future__ import annotations

import os
import sys

_CODES = {
    "bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33",
    "blue": "34", "magenta": "35", "cyan": "36", "gray": "90",
}

_enabled = (sys.stdout.isatty() or "FORCE_COLOR" in os.environ) and "NO_COLOR" not in os.environ

if os.name == "nt":  # makes Windows consoles understand ANSI color codes
    os.system("")


def set_color(enabled: bool) -> None:
    global _enabled
    _enabled = enabled


def paint(text: str, *styles: str) -> str:
    if not _enabled or not styles:
        return text
    codes = ";".join(_CODES[s] for s in styles)
    return f"\033[{codes}m{text}\033[0m"
