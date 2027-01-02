"""Arrow-key menus for `certo init` and `certo init models`, on a real
terminal: one choice (`choose`, `confirm`) with prompt_toolkit's own
`choice()`, and a checklist (`checklist`) built from its application,
key-binding and layout pieces, since prompt_toolkit's only multi-select
is a full-screen dialog. `init_cmd.Prompter` uses them when stdin and
stdout are a terminal (and TERM isn't "dumb"); otherwise, and in every
test, the numbered questions are asked instead.

The checklist's state is `ChecklistState`, plain Python, so its keys are
tested without a terminal; only `checklist()` draws it.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field

HELP = "↑↓ move · Space select · Enter done, or open a line under More · ? ask Certo's docs"
DOCS_HINT = "? ask Certo's docs"
DOCS_URL = "https://github.com/alessioricco/certo/blob/main/docs/README.md"
# What a menu returns when "?" is pressed: never a valid index.
ASK = "?"


def answer_from_docs(question: str) -> None:
    """`certo ask QUESTION`, from a menu or a question; a failure prints one
    line (no model set up yet, say) and the menu goes on."""
    from .ask_cmd import _ask_config, ask_main
    from .config import ConfigError

    try:
        _ask_config()
    except ConfigError:
        # The usual case during the first `certo init`: no model yet.
        print(f"certo ask needs a model, and none is set up yet. The docs: {DOCS_URL}")
        return
    try:
        ask_main([question])
    except SystemExit:
        pass
    except Exception as exc:  # noqa: BLE001 - a help question must not end the setup
        print(f"certo ask failed: {exc}", file=sys.stderr)


def docs_question(read: Callable[[str], str] = input) -> None:
    """After "?" in a menu: ask for the question, then answer it."""
    try:
        question = read("Your question about Certo (Enter to go back): ").strip()
    except (EOFError, KeyboardInterrupt):
        return
    if question:
        answer_from_docs(question)


def available() -> bool:
    """Whether menus can be drawn: an interactive terminal on both ends."""
    if os.environ.get("TERM", "") in ("", "dumb"):
        return False
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def choose(question: str, options: list[str], default: int = 0) -> int:
    """One of `options`, by index. "?" asks Certo's docs, then shows the
    menu again. Ctrl-C raises KeyboardInterrupt."""
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.shortcuts import choice

    keys = KeyBindings()

    @keys.add("?")
    def _question(event) -> None:
        event.app.exit(result=ASK)

    while True:
        picked = choice(
            message=question,
            options=[(i, option) for i, option in enumerate(options)],
            default=default,
            symbol="▸",
            bottom_toolbar=DOCS_HINT,
            key_bindings=keys,
        )
        if picked != ASK:
            return picked
        docs_question()


def confirm(question: str, default: bool = True) -> bool:
    return choose(question, ["Yes", "No"], 0 if default else 1) == 0


@dataclass
class Row:
    """A line of a checklist: a group `header` (not selectable), an `item`
    (Space turns it on or off), or an `action` (Enter runs it)."""

    kind: str
    label: str
    note: str = ""
    checked: bool = False


@dataclass
class ChecklistState:
    rows: list[Row]
    position: int = field(default=-1)

    def __post_init__(self) -> None:
        if self.position < 0:
            self.position = self._selectable()[0]

    def _selectable(self) -> list[int]:
        return [i for i, row in enumerate(self.rows) if row.kind != "header"]

    def move(self, step: int) -> None:
        selectable = self._selectable()
        index = selectable.index(self.position) + step
        self.position = selectable[max(0, min(index, len(selectable) - 1))]

    def toggle(self) -> None:
        row = self.rows[self.position]
        if row.kind == "item":
            row.checked = not row.checked

    def enter(self) -> int | None:
        """The row index of the action to run, or None: the list is done."""
        return self.position if self.rows[self.position].kind == "action" else None

    def lines(self) -> list[tuple[str, str]]:
        """(style, text) fragments to draw."""
        out: list[tuple[str, str]] = []
        for i, row in enumerate(self.rows):
            pointer = "▸ " if i == self.position else "  "
            if row.kind == "header":
                out.append(("bold", f"  {row.label}\n"))
                continue
            mark = ("[x] " if row.checked else "[ ] ") if row.kind == "item" else ""
            style = "reverse" if i == self.position else ""
            out.append((style, f"{pointer}{mark}{row.label}"))
            if row.note:
                out.append(("fg:ansibrightblack", f"  {row.note}"))
            out.append(("", "\n"))
        out.append(("fg:ansibrightblack", f"\n{HELP}\n"))
        return out


def checklist(question: str, state: ChecklistState) -> int | None:
    """Draw `state` until Enter. Returns the action row to run, or None
    when the list is done; `state.rows[i].checked` holds the choice.
    "?" asks Certo's docs, then draws it again. Ctrl-C raises
    KeyboardInterrupt."""
    while True:
        picked = _checklist_once(question, state)
        if picked != ASK:
            return picked
        docs_question()


def _checklist_once(question: str, state: ChecklistState) -> int | str | None:
    from prompt_toolkit.application import Application
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.layout import HSplit, Layout, Window
    from prompt_toolkit.layout.controls import FormattedTextControl

    keys = KeyBindings()

    @keys.add("up")
    def _up(event) -> None:
        state.move(-1)

    @keys.add("down")
    def _down(event) -> None:
        state.move(1)

    @keys.add(" ")
    def _space(event) -> None:
        state.toggle()

    @keys.add("enter")
    def _enter(event) -> None:
        event.app.exit(result=state.enter())

    @keys.add("?")
    def _question(event) -> None:
        event.app.exit(result=ASK)

    @keys.add("c-c")
    def _cancel(event) -> None:
        event.app.exit(exception=KeyboardInterrupt())

    body = HSplit(
        [
            Window(FormattedTextControl([("bold", question + "\n")]), dont_extend_height=True),
            Window(
                FormattedTextControl(lambda: state.lines()),
                always_hide_cursor=True,
                dont_extend_height=True,
            ),
        ]
    )
    app = Application(layout=Layout(body), key_bindings=keys, full_screen=False)
    return app.run()


# --- The pick menu, as in Claude Code (NEXT.md) -------------------------------

PICK_HELP = "Enter to confirm · ↑↓ to move · Esc to cancel"
PICK_MANY_HELP = "Space to select · Enter to confirm · ↑↓ to move · Esc to cancel"
PICK_FILTER_HELP = "Type to filter · "
# The options a menu shows at once; a longer one scrolls and filters.
PICK_ROWS = 12
# The keys that type into a long menu's filter.
FILTER_KEYS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_/:"


@dataclass
class Pick:
    """A question with numbered options, drawn as Claude Code draws its
    menus: `❯` on the current line, a number key to jump (and, in a
    one-answer menu, to answer). With `many`, Space ticks options and
    Enter confirms the ticked ones. A menu longer than `rows` scrolls,
    and typing filters it (ticks stay on hidden options). `context`:
    lines shown above the question, such as the choices made so far.
    Plain Python: the keys are tested without a terminal; the session
    and the terminal only draw it."""

    question: str
    options: list[str]
    position: int = 0
    many: bool = False
    checked: set[int] = field(default_factory=set)
    context: list[str] = field(default_factory=list)
    rows: int = PICK_ROWS
    query: str = ""

    @property
    def searchable(self) -> bool:
        return len(self.options) > self.rows

    def visible(self) -> list[int]:
        """The options the filter lets through, by index."""
        wanted = self.query.lower()
        return [i for i, o in enumerate(self.options) if wanted in o.lower()]

    def move(self, step: int) -> None:
        shown = self.visible()
        if not shown:
            return
        here = shown.index(self.position) if self.position in shown else -step
        self.position = shown[(here + step) % len(shown)]

    def toggle(self) -> None:
        if self.many and self.position in self.visible():
            self.checked ^= {self.position}

    def digit(self, number: int) -> bool:
        """A number key: go to that option (a toggle too with `many`).
        True when it answers the menu (one-answer menus)."""
        if not 1 <= number <= len(self.options):
            return False
        self.position = number - 1
        if self.many:
            self.toggle()
            return False
        return True

    def typed(self, key: str) -> bool:
        """A letter, digit or sign: it filters a long menu; in a short
        one a digit jumps (see `digit`) and j/k move. True when it
        answers the menu."""
        if self.searchable:
            self.query += key
            self._refit()
        elif key.isdigit():
            return self.digit(int(key))
        elif key in ("j", "k"):
            self.move(1 if key == "j" else -1)
        return False

    def erase(self) -> None:
        """Backspace: one letter less in the filter."""
        self.query = self.query[:-1]
        self._refit()

    def _refit(self) -> None:
        shown = self.visible()
        if shown and self.position not in shown:
            self.position = shown[0]

    def can_answer(self) -> bool:
        """Enter answers a one-answer menu only on an option it shows."""
        return self.many or self.position in self.visible()

    def result(self) -> int | list[int]:
        return sorted(self.checked) if self.many else self.position

    def answer_text(self) -> str:
        """The answer, as the transcript keeps it."""
        if not self.many:
            return self.options[self.position]
        return ", ".join(self.options[i] for i in sorted(self.checked)) or "none"

    def lines(self) -> list[tuple[str, str]]:
        """(style, text) fragments to draw."""
        out: list[tuple[str, str]] = [("class:pick.context", f"{c}\n") for c in self.context]
        out.append(("class:pick.question", f"{self.question}\n"))
        shown = self.visible()
        if self.query:
            out.append(("class:pick.help", f"  Filter: {self.query}▏\n"))
        here = shown.index(self.position) if self.position in shown else 0
        top = max(0, min(here - self.rows // 2, len(shown) - self.rows))
        window = shown[top : top + self.rows]
        if top:
            out.append(("class:pick.help", f"  ↑ {top} more\n"))
        width = len(str(len(self.options)))
        for i in window:
            current = i == self.position
            pointer = "❯" if current else " "
            mark = ("[✔] " if i in self.checked else "[ ] ") if self.many else ""
            style = "class:pick.current" if current else ""
            out.append((style, f"{pointer} {i + 1:>{width}}. {mark}{self.options[i]}\n"))
        below = len(shown) - top - len(window)
        if below:
            out.append(("class:pick.help", f"  ↓ {below} more\n"))
        if not shown:
            out.append(("class:pick.help", f'  Nothing matches "{self.query}"\n'))
        hidden = len(self.checked - set(shown))
        if self.many and hidden:
            out.append(("class:pick.help", f"  ({hidden} selected, not shown)\n"))
        help_line = PICK_MANY_HELP if self.many else PICK_HELP
        if self.searchable:
            help_line = PICK_FILTER_HELP + help_line
        out.append(("class:pick.help", help_line))
        return out


PICK_STYLE = {
    "pick.context": "#8a8a8a",
    "pick.question": "bold",
    "pick.current": "#5fafff bold",
    "pick.help": "#8a8a8a",
}


def pick(state: Pick) -> int | list[int]:
    """Draw `state` on the terminal until it is answered. "?" asks
    Certo's docs, then draws it again. Esc and Ctrl-C raise
    KeyboardInterrupt."""
    while True:
        picked = _pick_once(state)
        if picked != ASK:
            return state.result()
        docs_question()


def _pick_once(state: Pick) -> str | None:
    from prompt_toolkit.application import Application
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.layout import Layout, Window
    from prompt_toolkit.layout.controls import FormattedTextControl
    from prompt_toolkit.styles import Style

    keys = KeyBindings()

    @keys.add("up")
    def _up(event) -> None:
        state.move(-1)

    @keys.add("down")
    def _down(event) -> None:
        state.move(1)

    @keys.add(" ")
    def _space(event) -> None:
        state.toggle()

    @keys.add("enter")
    def _enter(event) -> None:
        if state.can_answer():
            event.app.exit(result=None)

    @keys.add("backspace")
    def _erase(event) -> None:
        state.erase()

    for key in FILTER_KEYS:

        @keys.add(key)
        def _typed(event, key=key) -> None:
            if state.typed(key):
                event.app.exit(result=None)

    @keys.add("?")
    def _question(event) -> None:
        event.app.exit(result=ASK)

    @keys.add("escape", eager=True)
    @keys.add("c-c")
    def _cancel(event) -> None:
        event.app.exit(exception=KeyboardInterrupt())

    body = Window(
        FormattedTextControl(lambda: state.lines()),
        always_hide_cursor=True,
        dont_extend_height=True,
    )
    app = Application(
        layout=Layout(body), key_bindings=keys, style=Style.from_dict(PICK_STYLE), full_screen=False
    )
    return app.run()
