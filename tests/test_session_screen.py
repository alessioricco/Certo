"""session_screen.py: the session's full screen. No terminal: the screen
reads prompt_toolkit's pipe input and draws on its dummy output."""

from __future__ import annotations

import builtins
import io
import logging
import sys
import threading
import time

from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from certo import session
from certo.session_screen import OutputPane, printing_to, without_controls


def test_the_pane_keeps_colors_and_drops_other_control_codes():
    pane = OutputPane()
    pane.write("\x1b[?2004lplain \x1b[32mgreen\x1b[0m\n50%\r100%\npartial")
    assert pane.line_count() == 3
    fragments = pane.fragments()
    text = "".join(t for _, t in fragments)
    assert text == "plain green\n100%\npartial"
    assert ("ansigreen", "green") in fragments
    # The printed-back transcript is what was written, codes and all.
    assert pane.transcript().startswith("\x1b[?2004lplain")
    assert without_controls("\x1b]0;title\x07ok\x07") == "ok"


def test_the_pane_scrolls_within_its_lines_and_clear_empties_the_screen():
    pane = OutputPane()
    pane.write("".join(f"line {i}\n" for i in range(10)))
    pane.scroll_by(4)
    assert pane.scroll == 4
    pane.scroll_by(100)
    assert pane.scroll == 9
    pane.scroll_by(-100)
    assert pane.scroll == 0
    pane.clear()
    assert pane.line_count() == 0 and "line 9" in pane.transcript()


def test_while_the_screen_is_up_prints_logs_and_input_go_through_it():
    pane = OutputPane()
    handler = logging.StreamHandler(sys.stderr)
    logger = logging.getLogger("certo-test-screen")
    logger.addHandler(handler)
    try:
        with printing_to(pane, lambda prompt: f"answer to {prompt}"):
            print("printed")
            logger.warning("logged")
            assert builtins.input("Go ahead? ") == "answer to Go ahead? "
        assert sys.stdout is not pane and handler.stream is sys.stderr
    finally:
        logger.removeHandler(handler)
    assert "printed\n" in pane.transcript() and "logged\n" in pane.transcript()


def _wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def test_a_command_runs_in_a_thread_and_its_question_is_asked_in_the_box(monkeypatch):
    state = session.SessionState(folder="/work", workspace="/work/p")
    asked = []

    def command(name, argv):
        asked.append((name, argv, input("Go ahead? [y/N] ")))
        return 0

    actions = session.Actions(run=lambda argv, live: None, command=command, say=lambda _l: None)
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    with create_pipe_input() as pipe:

        def feed():
            pipe.send_text("/rollback 2\r")
            _wait_for(lambda: state.live is not None and state.live.question)
            assert state.live.label == "/rollback"
            pipe.send_text("n\r")
            _wait_for(lambda: state.live is None)
            pipe.send_text("/quit\r")

        threading.Thread(target=feed, daemon=True).start()
        code = session.run_loop(state, actions, input=pipe, output=DummyOutput())
    assert code == 0
    assert asked == [("rollback", ["2", "/work/p"], "n")]
    # Back on the terminal: the transcript, with the answer, in the scrollback.
    printed = out.getvalue()
    assert "> /rollback 2\n" in printed and "Go ahead? [y/N] n\n" in printed


def test_with_no_model_the_session_starts_with_the_setup_and_hides_the_key(monkeypatch):
    """No model set: the setup's questions are asked in the input box, the
    key typed hidden, and neither the screen nor the history keeps it."""
    from certo import quick_setup

    state = session.SessionState(folder="/work", setup_needed="CERTO_LLM_MODEL is required")
    got = {}

    def fake_setup(prompter, again="certo init"):
        got["provider"] = prompter.ask("Provider", "openai")
        got["key"] = prompter.secret("API key (hidden)")
        got["again"] = again
        return True

    def read_settings(st):
        st.setup_needed, st.model = "", "openai/some-model"

    monkeypatch.setattr(quick_setup, "quick_setup", fake_setup)
    monkeypatch.setattr(session, "read_settings", read_settings)
    runs = []

    def command(name, argv):
        assert name == "setup"
        return 0 if session._setup(state) else 1

    actions = session.Actions(
        run=lambda argv, live: runs.append(argv), command=command, say=lambda _l: None
    )
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    with create_pipe_input() as pipe:

        def feed():
            _wait_for(lambda: state.live is not None and state.live.question)
            assert state.live.label == "/setup" and not state.live.secret
            pipe.send_text("anthropic\r")
            _wait_for(lambda: state.live is not None and state.live.secret)
            pipe.send_text("sk-SECRET-123\r")
            _wait_for(lambda: state.live is None)
            pipe.send_text("/quit\r")

        threading.Thread(target=feed, daemon=True).start()
        code = session.run_loop(state, actions, input=pipe, output=DummyOutput())
    assert code == 0
    assert got == {"provider": "anthropic", "key": "sk-SECRET-123", "again": "/setup"}
    printed = out.getvalue()
    assert "No model is set up yet" in printed
    assert "API key (hidden): (hidden)\n" in printed and "sk-SECRET-123" not in printed
    assert "Ready. Type what you want done" in printed
    assert state.model == "openai/some-model" and not state.setup_needed and not runs


def test_messages_are_kept_between_sessions_but_answers_are_not(monkeypatch, tmp_path):
    """The input history is a file: what was typed as a message comes back
    in the next session; an answer to a question never goes in."""
    history = tmp_path / "session_history"
    state = session.SessionState(folder="/work", workspace="/work/p")

    def command(name, argv):
        input("Go ahead? [y/N] ")
        return 0

    actions = session.Actions(
        run=lambda argv, live: None,
        command=command,
        say=lambda _l: None,
        history_file=str(history),
    )
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    with create_pipe_input() as pipe:

        def feed():
            pipe.send_text("/rollback 2\r")
            _wait_for(lambda: state.live is not None and state.live.question)
            pipe.send_text("secret-answer\r")
            _wait_for(lambda: state.live is None)
            pipe.send_text("/quit\r")

        threading.Thread(target=feed, daemon=True).start()
        assert session.run_loop(state, actions, input=pipe, output=DummyOutput()) == 0
    saved = history.read_text(encoding="utf-8")
    assert "+/rollback 2" in saved and "secret-answer" not in saved


def test_a_line_printed_during_a_redraw_never_puts_the_view_past_the_text():
    """The pane's text and the row to show come from one read: a run's
    thread printing between two reads made a redraw fail (seen live)."""
    from certo.session_screen import PaneView

    pane = OutputPane()
    pane.write("one\ntwo\n")
    view = PaneView(pane)
    shown = "".join(text for _, text in view.text()).split("\n")
    pane.write("three\nfour\nfive\n")  # a run prints before the row is asked for
    assert view.row() == len(shown) - 1 == 1
    assert view.row() < len(shown)
    # Scrolled further than this redraw's text is long: still inside it.
    pane.scroll = 4
    assert 0 <= view.row() < len(shown)
    # The next redraw sees everything.
    pane.scroll = 0
    assert view.row() == 1 and len(view.text()) and view.row() == 4
    assert PaneView(OutputPane()).row() == 0


def test_tab_after_an_at_completes_the_file_and_the_task_gets_its_path(monkeypatch, tmp_path):
    (tmp_path / "source").mkdir()
    (tmp_path / "source" / "app.py").write_text("")
    state = session.SessionState(folder=str(tmp_path), model="openai/m")
    runs = []
    actions = session.Actions(
        run=lambda argv, live: runs.append(argv),
        command=lambda name, argv: 0,
        say=lambda _l: None,
        start=lambda work: work(),
    )
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    with create_pipe_input() as pipe:

        def feed():
            pipe.send_text("explain @sou")
            time.sleep(0.4)
            pipe.send_text("\t")
            time.sleep(0.4)
            pipe.send_text("ap")
            time.sleep(0.4)
            pipe.send_text("\t")
            time.sleep(0.4)
            pipe.send_text("\r")
            _wait_for(lambda: runs)
            pipe.send_text("/quit\r")

        threading.Thread(target=feed, daemon=True).start()
        assert session.run_loop(state, actions, input=pipe, output=DummyOutput()) == 0
    assert runs == [["explain source/app.py"]]


def test_with_no_config_file_the_setup_comes_first_and_ctrl_c_keeps_the_model(monkeypatch):
    """A model works (from the 0.2 settings), but there is no config.json:
    the session starts with the setup; leaving it, the session goes on."""
    from certo import quick_setup
    from certo.init_cmd import Cancelled

    state = session.SessionState(folder="/work", model="openai/old-model", no_config=True)

    def fake_setup(prompter, again="certo init"):
        try:
            prompter.ask("Which model")
        except Cancelled:
            return False
        return True

    monkeypatch.setattr(quick_setup, "quick_setup", fake_setup)
    monkeypatch.setattr(session, "read_settings", lambda st: None)
    runs = []

    def command(name, argv):
        return 0 if session._setup(state) else 1

    actions = session.Actions(
        run=lambda argv, live: runs.append(argv), command=command, say=lambda _l: None
    )
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    with create_pipe_input() as pipe:

        def feed():
            _wait_for(lambda: state.live is not None and state.live.question)
            pipe.send_text("\x03")  # Ctrl-C in the setup's question
            _wait_for(lambda: state.live is None)
            pipe.send_text("/quit\r")

        threading.Thread(target=feed, daemon=True).start()
        code = session.run_loop(state, actions, input=pipe, output=DummyOutput())
    assert code == 0
    printed = out.getvalue()
    assert "No configuration yet (" in printed and "config.json" in printed
    assert "the session goes on with openai/old-model" in printed
    assert state.model == "openai/old-model" and not state.setup_needed


def test_the_setups_menus_are_drawn_over_the_prompt_and_answered_by_keys(monkeypatch):
    """In the session, a menu is drawn as Claude Code draws one: ↑↓ and
    Space tick, Enter confirms, a number answers, Esc leaves."""
    from certo import quick_setup
    from certo.init_cmd import Cancelled

    state = session.SessionState(folder="/work", model="openai/m", no_config=True)
    got = {}

    def fake_setup(prompter, again="certo init"):
        got["many"] = prompter.choose_many(
            "Which providers?", ["OpenAI", "Anthropic", "Gemini"], {0}
        )
        got["one"] = prompter.choose("Use which now?", ["a", "b", "c"])
        try:
            prompter.choose("Leave?", ["x", "y"])
        except Cancelled:
            got["left"] = True
        return False

    monkeypatch.setattr(quick_setup, "quick_setup", fake_setup)
    monkeypatch.setattr(session, "read_settings", lambda st: None)
    actions = session.Actions(
        run=lambda argv, live: None,
        command=lambda name, argv: 0 if session._setup(state) else 1,
        say=lambda _l: None,
    )
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)

    def menu_is(question):
        return lambda: (
            state.live is not None and getattr(state.live.menu, "question", "") == question
        )

    with create_pipe_input() as pipe:

        def feed():
            _wait_for(menu_is("Which providers?"))
            pipe.send_text("\x1b[B \x1b[B \r")  # down, tick Anthropic, down, tick Gemini, Enter
            _wait_for(menu_is("Use which now?"))
            pipe.send_text("3")  # a number answers at once
            _wait_for(menu_is("Leave?"))
            pipe.send_text("\x1b")
            _wait_for(lambda: state.live is None)
            pipe.send_text("/quit\r")

        threading.Thread(target=feed, daemon=True).start()
        code = session.run_loop(state, actions, input=pipe, output=DummyOutput())
    assert code == 0
    assert got == {"many": [0, 1, 2], "one": 2, "left": True}
    printed = out.getvalue()
    assert "Which providers? OpenAI, Anthropic, Gemini" in printed
    assert "Use which now? c" in printed
    assert "Leave?" not in printed  # left with Esc: no answer to keep


def test_model_opens_a_menu_of_the_files_models_and_the_setup(monkeypatch, tmp_path):
    import json

    from certo import quick_setup
    from certo.config import forget_settings_files

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    for name in ("CERTO_LLM_MODEL", "CERTO_LLM_API_KEY", "CERTO_LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "certo" / "config.json"
    path.parent.mkdir()
    local = {"base_url": "http://localhost:11434"}
    path.write_text(
        json.dumps({"model": "ollama/a", "models": {"ollama/a": local, "ollama/b": local}})
    )
    forget_settings_files()
    setups = []
    monkeypatch.setattr(quick_setup, "quick_setup", lambda prompter, again="": setups.append(1))
    state = session.SessionState(folder=str(tmp_path))
    session.read_settings(state)
    assert state.model == "ollama/a" and not state.no_config

    def command(name, argv):
        assert name == "model-menu"
        return session._model_menu(state)

    actions = session.Actions(run=lambda argv, live: None, command=command, say=print)
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)

    def menu_open():
        return state.live is not None and state.live.menu is not None

    try:
        with create_pipe_input() as pipe:

            def feed():
                pipe.send_text("/model\r")
                _wait_for(menu_open)
                pipe.send_text("2")  # ollama/b
                _wait_for(lambda: state.live is None)
                pipe.send_text("/model\r")
                _wait_for(menu_open)
                pipe.send_text("3")  # change models: the setup
                _wait_for(lambda: state.live is None)
                pipe.send_text("/quit\r")

            threading.Thread(target=feed, daemon=True).start()
            code = session.run_loop(state, actions, input=pipe, output=DummyOutput())
    finally:
        forget_settings_files()
    assert code == 0
    assert json.loads(path.read_text())["model"] == "ollama/b"
    assert state.model == "ollama/b" and state.model_override == ""
    assert setups == [1]
    printed = out.getvalue()
    assert (
        "Which model? ollama/b" in printed
        and "Model: ollama/b, saved as the one in use." in printed
    )
    assert "Which model? Change models" in printed
