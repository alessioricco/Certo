"""style.py: colors only on a terminal, never with NO_COLOR."""

from __future__ import annotations

import io

from certo import cli
from certo.style import paint, use_color, verdict_style


class _Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_colors_only_on_a_terminal_and_never_with_no_color(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    assert use_color(_Tty()) and not use_color(io.StringIO())
    monkeypatch.setenv("NO_COLOR", "1")
    assert not use_color(_Tty())
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setenv("TERM", "dumb")
    assert not use_color(_Tty())


def test_paint_wraps_text_in_its_styles_or_leaves_it():
    assert paint("ok", "bold", "green") == "\x1b[1;32mok\x1b[0m"
    assert paint("ok", "green", on=False) == "ok"
    assert paint("ok") == "ok" and paint("", "green") == ""


def test_the_verdict_is_green_red_or_yellow(monkeypatch):
    failing, unproven = ("retry_exhausted",), ("inconclusive", "unchanged")
    assert verdict_style("verified", failing, unproven) == "green"
    assert verdict_style("retry_exhausted", failing, unproven) == "red"
    assert verdict_style("unchanged", failing, unproven) == "yellow"
    assert verdict_style("something_else", failing, unproven) == ""

    assert cli._painted_verdict("verified") == "verified"  # a test's stdout: plain
    monkeypatch.setattr(cli, "use_color", lambda: True)
    assert cli._painted_verdict("verified") == "\x1b[1;32m✓ verified\x1b[0m"
    assert cli._painted_verdict("retry_exhausted") == "\x1b[1;31mretry_exhausted\x1b[0m"
    assert cli._painted_verdict("inconclusive") == "\x1b[1;33minconclusive\x1b[0m"
