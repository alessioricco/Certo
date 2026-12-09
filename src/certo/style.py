"""Colors for what Certo prints itself: the session's header, the run
banner, the verdict. Only on a terminal, never when NO_COLOR is set
(https://no-color.org) or TERM is "dumb", so a pipe, a log file and
`--json` get plain text, as before."""

from __future__ import annotations

import os
import sys
from typing import Any

_CODES = {
    "bold": "1",
    "green": "32",
    "red": "31",
    "yellow": "33",
    "blue": "34",
    "cyan": "36",
    "dim": "90",  # bright black: shown as grey everywhere, unlike SGR 2
}
_RESET = "\x1b[0m"

# How a verdict is shown: passed, a failure, or nothing proven either way.
PASSED = "green"
FAILED = "red"
UNPROVEN = "yellow"


def use_color(stream: Any = None) -> bool:
    """Whether `stream` (stdout by default) should get colors."""
    if os.environ.get("NO_COLOR") or os.environ.get("TERM", "") == "dumb":
        return False
    stream = sys.stdout if stream is None else stream
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


def paint(text: str, *styles: str, on: bool = True) -> str:
    """`text` in `styles` ("green", "bold", ...); unchanged when `on` is
    false or no style is given."""
    codes = [_CODES[s] for s in styles if s]
    if not on or not codes or not text:
        return text
    return f"\x1b[{';'.join(codes)}m{text}{_RESET}"


def verdict_style(state: str, failing: tuple[str, ...], unproven: tuple[str, ...]) -> str:
    if state == "verified":
        return PASSED
    if state in failing:
        return FAILED
    return UNPROVEN if state in unproven else ""
