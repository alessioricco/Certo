"""session.py: the interactive session. No terminal and no model: runs and
commands are fakes, and the input loop reads prompt_toolkit's pipe input."""

from __future__ import annotations

import os
import threading
import time

import pytest

from certo import __version__, cli, session
from certo.session import (
    Actions,
    SessionState,
    completions,
    first_task,
    handle,
    header,
    status_lines,
    task_argv,
)


def _state(**kw) -> SessionState:
    return SessionState(folder="/work", model="anthropic/claude-haiku-5-5", **kw)


def _actions(results=None):
    runs, commands, said = [], [], []
    results = list(results or [])

    def run(argv, live=None):
        runs.append(argv)
        return results.pop(0) if results else None

    def command(name, argv):
        commands.append((name, argv))
        return 0

    return (
        Actions(
            run=run,
            command=command,
            say=said.append,
            clear=lambda: said.append("CLEAR"),
            start=lambda work: work(),  # the run right away, in the test's thread
        ),
        runs,
        commands,
        said,
    )


_RESULT = {
    "verdict": "verified",
    "project": "ledger",
    "workspace": "/work/projects/ledger",
    "usage": {"duration_seconds": 252.0, "cost": 0.03},
}


def test_the_header_shows_the_version_model_and_folder():
    home = os.path.expanduser("~")
    lines = header(
        SessionState(folder=os.path.join(home, "certo"), model="anthropic/claude-haiku-5-5")
    )
    text = "\n".join(lines)
    assert lines[0].startswith("╭") and lines[-1].startswith("╰")
    assert f"✓ certo {__version__}" in text
    assert "model    anthropic/claude-haiku-5-5" in text
    assert f"folder   ~{os.sep}certo" in text
    assert len({len(line) for line in lines}) == 1  # a closed box
    assert "none yet: the setup below chooses one" in "\n".join(header(SessionState(folder="/x")))


def test_the_status_line_shows_the_last_run_and_the_switches():
    state = _state()
    state.note_result(_RESULT)
    facts, switches = status_lines(state)
    assert facts == "haiku-5-5 · manual · ledger · verified · 4m 12s · $0.03"
    assert switches.startswith("ask before actions: off · mode: manual · effort: default")
    state.cycle("ask")
    state.cycle("mode")
    state.cycle("effort")
    assert status_lines(state)[1].startswith("ask before actions: on · mode: auto · effort: low")


def test_a_message_is_a_task_and_the_next_one_continues_it(monkeypatch):
    monkeypatch.delenv("CERTO_CONFIRM_MODE", raising=False)
    state = _state()
    actions, runs, _, _ = _actions([_RESULT, _RESULT])
    handle(state, "Build a ledger", actions)
    handle(state, "Add a total command", actions)
    assert runs == [["Build a ledger"], ["--resume", "--project", "ledger", "Add a total command"]]
    assert os.environ["CERTO_CONFIRM_MODE"] == "never"
    assert round(state.total_cost, 2) == 0.06
    handle(state, "/new", actions)
    handle(state, "Something else", actions)
    assert runs[-1] == ["Something else"]


def test_the_switches_become_flags_for_the_next_task(monkeypatch):
    monkeypatch.delenv("CERTO_CONFIRM_MODE", raising=False)
    state = _state(mode="escalate", effort="high", ask_before=True)
    actions, runs, _, _ = _actions()
    handle(state, "Fix the crash", actions)
    assert runs == [["--escalate", "--reasoning-effort", "high", "Fix the crash"]]
    assert os.environ["CERTO_CONFIRM_MODE"] == "always"
    assert task_argv(_state(model_override="sonnet"), "x") == ["--model", "sonnet", "x"]
    assert task_argv(_state(mode="auto"), "x") == ["--auto-model", "x"]


def test_commands_run_in_the_last_runs_project():
    state = _state()
    actions, runs, commands, said = _actions([_RESULT])
    handle(state, "Build a ledger", actions)
    for line in (
        "/verify",
        "/report it hung",
        "/checkpoints",
        "/rollback 2",
        "/ask what is unchanged?",
    ):
        handle(state, line, actions)
    where = "/work/projects/ledger"
    assert commands == [
        ("verify", [where]),
        ("report", [where, "--note", "it hung"]),
        ("checkpoints", [where]),
        ("rollback", ["2", where]),
        ("ask", ["what is unchanged?"]),
    ]


def test_milestone_commands_and_switch_commands():
    state = _state()
    actions, runs, _, said = _actions()
    handle(state, "/make-milestones Build a ledger", actions)
    handle(state, "/milestones plan.md", actions)
    handle(state, "/mode auto", actions)
    handle(state, "/effort medium", actions)
    assert runs == [["--make-milestones", "Build a ledger"], ["--milestones", "plan.md"]]
    assert (state.mode, state.effort) == ("auto", "medium")
    handle(state, "/mode fast", actions)
    handle(state, "/rollback two", actions)
    handle(state, "/nope", actions)
    assert said[-3:] == [
        "Usage: /mode manual|auto|escalate",
        "Usage: /rollback N (the number from /checkpoints)",
        "Unknown command /nope. /help lists them.",
    ]


def test_help_clear_and_quit():
    actions, _, _, said = _actions()
    assert handle(_state(), "/help", actions)
    assert said[0] == "Commands:" and any("/make-milestones [N] TASK" in line for line in said)
    assert handle(_state(), "/clear", actions) and said[-1] == "CLEAR"
    assert handle(_state(), "/quit", actions) is False
    assert handle(_state(), "/exit", actions) is False


def test_slash_completes_the_commands():
    assert [name for name, _, _ in completions("/re")] == ["/resume", "/report"]
    assert completions("hello") == [] and completions("/ask how") == []


def _with_models(**kw) -> SessionState:
    from certo.named_models import ModelChoice

    models = (
        ModelChoice("qwen4-35b-local", "ollama/qwen4:35b-a3b-q4_K_M", "local, turing.local:11434"),
        ModelChoice("claude-haiku-5-5", "anthropic/claude-haiku-5-5", "cloud, $0.1/$0.5"),
        ModelChoice("claude-sonnet-5-5", "anthropic/claude-sonnet-5-5", "cloud, $2/$10"),
    )
    return _state(models=models, **kw)


def test_model_alone_lists_the_enabled_models_and_marks_the_current_one():
    state = _with_models()
    actions, runs, _, said = _actions()
    handle(state, "/model", actions)
    assert said == [
        "Your models (now: claude-haiku-5-5):",
        "   1. qwen4-35b-local     local, turing.local:11434",
        "   2. claude-haiku-5-5  ▸ cloud, $0.1/$0.5",
        "   3. claude-sonnet-5-5   cloud, $2/$10",
        "/model NAME or /model N uses one for the next tasks; /model default goes back "
        "to the configured one (claude-haiku-5-5).",
    ]
    assert runs == [] and state.model_override == ""


def test_model_picks_by_number_or_name_and_the_tasks_get_it():
    state = _with_models(mode="auto")
    actions, runs, _, said = _actions()
    handle(state, "/model 1", actions)
    assert state.model_override == "qwen4-35b-local" and state.mode == "manual"
    assert said[-1] == "Model for the next tasks: qwen4-35b-local."
    handle(state, "Build a ledger", actions)
    assert runs[-1][:2] == ["--model", "qwen4-35b-local"]
    handle(state, "/model claude-sonnet-5-5", actions)
    assert state.model_override == "claude-sonnet-5-5"
    handle(state, "/model", actions)
    assert "   3. claude-sonnet-5-5 ▸ cloud, $2/$10" in said
    handle(state, "/model default", actions)
    assert state.model_override == ""
    assert said[-1] == "Model for the next tasks: anthropic/claude-haiku-5-5."


def test_model_refuses_a_typo_or_a_wrong_number_and_keeps_the_model():
    state = _with_models(model_override="claude-haiku-5-5")
    actions, _, _, said = _actions()
    handle(state, "/model qwen4-35b", actions)
    assert said[-1] == (
        "'qwen4-35b' isn't one of your models. Did you mean qwen4-35b-local? "
        "The model is unchanged."
    )
    handle(state, "/model 9", actions)
    assert said[-1] == "Pick a number from 1 to 3 (/model lists them)."
    assert state.model_override == "claude-haiku-5-5"


def test_model_takes_a_litellm_id_and_without_models_any_name():
    state = _with_models()
    actions, _, _, said = _actions()
    handle(state, "/model openai/gpt-6-luna", actions)
    assert state.model_override == "openai/gpt-6-luna"
    bare = _state()
    handle(bare, "/model", actions)
    assert said[-1].startswith("No list of models yet")
    handle(bare, "/model whatever", actions)
    assert bare.model_override == "whatever"


def test_model_completes_the_names_of_the_enabled_models():
    models = _with_models().models
    assert [(n, r) for n, _, r in completions("/model cl", models)] == [
        ("claude-haiku-5-5", 2),
        ("claude-sonnet-5-5", 2),
    ]
    assert completions("/model qwen", models)[0][1] == "local, turing.local:11434"
    assert [n for n, _, _ in completions("/model ", models)][0] == "qwen4-35b-local"
    assert [n for n, _, _ in completions("/mo", models)] == ["/model", "/mode"]


def test_the_input_loop_reads_lines_and_keys():
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    state = _state()
    actions, runs, _, said = _actions()
    with create_pipe_input() as pipe:
        # Shift+Tab (ESC [ Z) turns on "ask before actions"; then a task; then /quit.
        pipe.send_text("\x1b[ZBuild it\r/quit\r")
        code = session.run_loop(state, actions, input=pipe, output=DummyOutput())
    assert code == 0
    assert state.ask_before is True
    assert runs == [["Build it"]]
    assert said[0].startswith("╭")


def test_first_task_drops_the_interactive_flag():
    assert first_task(["-i", "Build it", "--project", "x"]) == ["Build it", "--project", "x"]


@pytest.mark.parametrize(
    ("argv", "first"),
    [
        ([], []),
        (["-i"], []),
        (["-i", "Build it", "--project", "x"], ["Build it", "--project", "x"]),
        (["Build it", "--interactive"], ["Build it"]),
    ],
)
def test_in_a_terminal_certo_opens_the_session(monkeypatch, argv, first):
    seen = []
    monkeypatch.setattr(session, "is_terminal", lambda: True)
    monkeypatch.setattr(cli, "_session", lambda f: seen.append(f) or 0)
    assert cli.main(argv) == 0
    assert seen == [first]


def test_without_a_terminal_or_with_json_the_plain_run_stays(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_session", lambda f: pytest.fail("no session"))
    monkeypatch.setattr(session, "is_terminal", lambda: False)
    with pytest.raises(SystemExit):
        cli.main([])
    monkeypatch.setattr(session, "is_terminal", lambda: True)
    monkeypatch.setattr(cli, "_run_task_command", lambda args, parser, holder: 0)
    assert cli.main(["-i", "Build it", "--json"]) == 0


# --- a run working in its thread: live status, questions, waiting, stopping --


def _progress(**kw):
    from certo.run_progress import RunProgress

    return RunProgress(say=lambda _l: None, every_seconds=0, **kw)


def test_while_a_run_works_the_status_line_shows_it_live():
    state = _state()
    live = session.LiveRun(mode="manual", model="anthropic/claude-haiku-5-5")
    state.live = live
    progress = _progress(cost_before=0.012)
    progress.steps, progress.action = 14, "terminal pytest -q"
    live.watch(progress)
    facts, keys = status_lines(state, now=live.started + 102)
    assert facts.endswith("haiku-5-5 · step 14 · 1m 42s · $0.0120 · last: terminal pytest -q")
    assert facts[0] in session.SPINNER
    assert keys.startswith("ctrl+c stops · ask before actions: off")
    state.queued = "Add a README"
    assert status_lines(state)[1].startswith("ctrl+c stops · queued: Add a README · ")


@pytest.mark.parametrize(
    ("mode", "before"), [("escalate", "starting the ladder"), ("auto", "choosing a model")]
)
def test_on_a_ladder_or_auto_model_the_status_line_names_the_model_running_now(mode, before):
    state = _state(mode=mode)
    live = session.LiveRun(mode=mode, model="anthropic/claude-haiku-5-5")
    state.live = live
    assert status_lines(state)[0][2:].startswith(before)  # before Certo picked one
    progress = _progress()
    live.watch(progress)
    progress.model, progress.rung = "anthropic/claude-sonnet-5-5", "rung 2 of 3"
    assert status_lines(state)[0][2:].startswith("sonnet-5-5 · rung 2 of 3 · ")


def test_after_an_auto_run_the_status_line_keeps_the_model_that_ended_it():
    state = _state(mode="auto")
    assert status_lines(state)[0].startswith("model per task · auto")

    def run(argv, live):
        progress = _progress()
        live.watch(progress)
        progress.model = "sonnet-5-5"
        return _RESULT

    actions = Actions(run=run, command=lambda *_: 0, say=lambda _l: None, start=lambda w: w())
    handle(state, "Build it", actions)
    assert status_lines(state)[0].startswith("sonnet-5-5 · auto · ledger · verified")
    state.cycle("mode")  # escalate: another way of choosing, so no model yet
    assert status_lines(state)[0].startswith("model per task · escalate")


def test_during_a_run_a_message_waits_for_it_and_run_commands_wait_too():
    state = _state()
    actions, runs, commands, said = _actions([_RESULT, _RESULT])
    later: list = []
    actions.start = later.append  # the run's work, held until the test lets it end
    handle(state, "Build it", actions)
    assert state.live is not None and runs == []
    handle(state, "Add a README", actions)
    assert state.queued == "Add a README"
    handle(state, "/verify", actions)
    handle(state, "/effort high", actions)  # a switch is fine: it changes the next task
    assert commands == [] and state.effort == "high"
    assert said[-1] == "/verify waits for the run to end (Ctrl-C stops it)."
    later.pop(0)()  # the first run ends: the waiting message goes, continuing it
    assert said[-1] == "> Add a README"
    later.pop(0)()
    assert runs == [
        ["Build it"],
        ["--resume", "--project", "ledger", "--reasoning-effort", "high", "Add a README"],
    ]
    assert state.live is None and state.queued == ""


def test_ctrl_c_stops_the_run_and_its_question_and_drops_the_waiting_message():
    from certo.cancel import RunCancelled

    state = _state()
    actions, _, _, said = _actions()
    later: list = []
    actions.start = later.append
    handle(state, "Build it", actions)
    live = state.live
    handle(state, "Add a README", actions)
    asked: list = []

    def ask():
        try:
            live.ask("\n--- Confirmation required ---\nApprove? [y/N] ")
        except RunCancelled:
            asked.append("cancelled")

    thread = threading.Thread(target=ask)
    thread.start()
    _wait_for(lambda: live.question)
    assert live.question == "Approve? [y/N] "
    session._stop(state, actions)
    thread.join(timeout=5)
    assert asked == ["cancelled"] and live.cancel.is_set()
    later.pop(0)()  # the run ends, as cancelled
    assert said[-2:] == [
        "Stopped. Your next message continues it, or /new starts another.",
        "Not sent, since the run was stopped: Add a README",
    ]


def _wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def test_the_loop_answers_the_runs_question_at_its_prompt():
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    state = _state()
    answers: list = []

    def run(argv, live):
        answers.append(live.ask("Approve? [y/N] "))
        return _RESULT

    actions = Actions(run=run, command=lambda *_: 0, say=lambda _l: None)  # a real thread
    with create_pipe_input() as pipe:

        def feed():
            _wait_for(lambda: state.live is not None and state.live.question)
            pipe.send_text("y\r")
            _wait_for(lambda: state.live is None)
            pipe.send_text("/quit\r")

        threading.Thread(target=feed, daemon=True).start()
        code = session.run_loop(
            state, actions, first=["Build it"], input=pipe, output=DummyOutput()
        )
    assert code == 0 and answers == ["y"]
    assert state.last_verdict == "verified" and state.continuing


def test_a_run_error_shows_as_its_first_line_cut_short():
    state = _state()
    long = "Conversation run failed: litellm.AuthenticationError: invalid x-api-key"
    state.note_result({"error": long + "\nConversation logs are stored at: .certo/x"})
    assert state.last_verdict == "error: Conversation run failed: litellm.Authent…"
    assert "\n" not in status_lines(state)[0]


def test_a_stopped_run_says_interrupted_with_the_sessions_time_and_its_folder():
    state = _state()
    actions, *_ = _actions([{"error": "interrupted", "workspace": "/work/hello"}])
    handle(state, "Build it", actions)
    facts = status_lines(state)[0]
    assert facts.startswith("haiku-5-5 · manual · /work/hello · interrupted · 0s")


def test_a_question_mark_asks_the_docs_even_while_a_run_works():
    state = _state()
    actions, runs, commands, _ = _actions()
    handle(state, "? what is a rung", actions)
    handle(state, "?", actions)  # a bare ? is a message, a task
    assert commands == [("ask", ["what is a rung"])]
    assert runs == [["?"]]
    state.live = session.LiveRun(mode="manual", model="m", refresh=lambda: None)
    handle(state, "?why did it pick Opus", actions)
    assert commands[-1] == ("ask", ["why did it pick Opus"])
    assert state.queued == ""


def test_make_milestones_takes_a_count_first():
    actions, runs, _, _ = _actions()
    handle(_state(), "/make-milestones 5 Build a ledger", actions)
    # A number alone is a task, not a count.
    handle(_state(), "/make-milestones 42", actions)
    assert runs == [
        ["--make-milestones", "--milestone-count", "5", "Build a ledger"],
        ["--make-milestones", "42"],
    ]


def test_setup_is_a_command_and_a_task_waits_for_a_model(monkeypatch):
    state = _state(setup_needed="CERTO_LLM_MODEL is required")
    state.model = ""
    actions, runs, commands, said = _actions()
    monkeypatch.setattr(session, "read_settings", lambda st: None)  # still not set
    assert handle(state, "fix the bug", actions)
    assert not runs and "/setup" in said[-1]
    assert handle(state, "/setup", actions)
    assert commands == [("setup", [])]
    assert "none yet" in "\n".join(header(state))

    # Fixed meanwhile (in an editor, say): the settings are read again.
    def fixed(st):
        st.setup_needed, st.model = "", "openai/m"

    monkeypatch.setattr(session, "read_settings", fixed)
    assert handle(state, "fix the bug", actions)
    assert runs == [["fix the bug"]]


def test_read_settings_says_why_no_task_can_run(monkeypatch, tmp_path):
    from certo.config import forget_settings_files

    forget_settings_files()
    for name in ("CERTO_LLM_MODEL", "CERTO_LLM_API_KEY", "CERTO_LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.chdir(tmp_path)
    state = SessionState(folder=str(tmp_path))
    session.read_settings(state)
    assert "CERTO_LLM_MODEL is required" in state.setup_needed and state.model == ""
    # A model with no key: its name is known, and the setup is still needed.
    monkeypatch.setenv("CERTO_LLM_MODEL", "openai/some-model")
    session.read_settings(state)
    assert "CERTO_LLM_API_KEY" in state.setup_needed and state.model == "openai/some-model"
    monkeypatch.setenv("CERTO_LLM_BASE_URL", "http://localhost:11434")
    session.read_settings(state)
    assert state.setup_needed == "" and state.model == "openai/some-model"
    # A model works, but there is no config.json yet: the setup still comes first.
    assert state.no_config
    (tmp_path / "config" / "certo").mkdir(parents=True)
    (tmp_path / "config" / "certo" / "config.json").write_text("{}")
    session.read_settings(state)
    assert not state.no_config


# --- the header, files, the shell, /diff and /undo (0.2.7) -------------------


def test_the_header_has_the_logo_and_what_the_session_uses(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/feature/x\n")
    state = SessionState(
        folder=str(tmp_path),
        model="anthropic/claude-haiku-5-5",
        models=(object(), object()),
        last_here="verified, 2 hours ago · /resume continues it",
    )
    lines = header(state)
    text = "\n".join(lines)
    assert session.LOGO[0] in lines[2] and f"✓ certo {__version__}" in lines[2]
    assert "(feature/x)" in text and "2 in your list" in text
    assert "last run verified, 2 hours ago" in text
    assert "@ files · ! shell" in text
    assert len({len(line) for line in lines}) == 1  # a box: every line as wide
    assert "\x1b[" not in text

    colored = header(state, color=True)
    assert "\x1b[32m" + session.LOGO[0] in colored[2]
    from certo.session_screen import without_controls

    # The colors change nothing but the colors.
    import re

    assert [re.sub(r"\x1b\[[0-9;]*m", "", line) for line in colored] == lines
    assert without_controls(colored[0]) == colored[0]  # the pane keeps them

    # A narrow terminal: the same facts, without the big letters.
    narrow = header(state, width=len(lines[0]) - 1)
    assert session.LOGO[0] not in "\n".join(narrow) and f"✓ certo {__version__}" in narrow[2]
    assert session.git_branch(str(tmp_path / "nowhere")) == ""


def test_the_header_says_how_the_last_run_here_ended(tmp_path):
    from certo.project_state import RunRecord, save_record

    assert session.last_run_here(str(tmp_path)) == ""
    record = RunRecord(
        task="t", conversation_id="0" * 32, model="m", execution="local",
        started_at="2026-12-08T10:00:00+00:00", updated_at="", status="finished",
        verdict="verified",
    )  # fmt: skip
    save_record(str(tmp_path), record)
    from datetime import datetime

    then = datetime.fromisoformat(record.updated_at).timestamp()
    assert session.last_run_here(str(tmp_path), now=then + 7300) == (
        "verified, 2 hours ago · /resume continues it"
    )
    assert session._ago(20) == "just now" and session._ago(60) == "1 minute ago"
    assert session._ago(3 * 86400) == "3 days ago"


def test_at_completes_files_one_level_at_a_time(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("")
    (tmp_path / "src" / "api.py").write_text("")
    (tmp_path / "setup.cfg").write_text("")
    (tmp_path / ".env").write_text("")
    for skipped in (".git", "node_modules", ".venv"):
        (tmp_path / skipped).mkdir()
    folder = str(tmp_path)
    assert session.file_completions("", folder) == [("setup.cfg", ""), ("src/", "folder")]
    assert session.file_completions("S", folder) == [("setup.cfg", ""), ("src/", "folder")]
    assert session.file_completions("src/a", folder) == [("src/api.py", ""), ("src/app.py", "")]
    assert session.file_completions(".", folder) == [(".env", "")]  # hidden: only when asked
    assert session.file_completions("../", folder) == []
    assert session.file_completions("/etc/", folder) == []
    assert session.file_completions("nowhere/", folder) == []

    assert completions("fix @src/app", folder=folder) == [("@src/app.py", "", 8)]
    assert completions("fix @", folder=folder)[0] == ("@setup.cfg", "", 1)
    assert completions("fix @src/ap") == []  # no folder: nothing to complete
    assert completions("/he", folder=folder)[0][0] == "/help"  # commands as before
    assert completions("!ls @s", folder=folder) == []


def test_an_at_before_a_real_file_is_dropped_from_the_task(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("")
    folder = str(tmp_path)
    assert session.expand_mentions("fix @src/app.py, then run it", folder) == (
        "fix src/app.py, then run it"
    )
    assert session.expand_mentions("mail me@example.com about @decorator", folder) == (
        "mail me@example.com about @decorator"
    )
    state = _state(workspace=folder)
    actions, runs, _commands, _said = _actions()
    handle(state, "explain @src/app.py", actions)
    assert runs == [["explain src/app.py"]]


def test_bang_runs_a_shell_command_and_the_new_commands_are_dispatched():
    state = _state(workspace="/work/p")
    actions, runs, commands, said = _actions()
    handle(state, "!git status", actions)
    handle(state, "/diff", actions)
    handle(state, "/diff src/app.py", actions)
    handle(state, "/undo", actions)
    handle(state, "/check", actions)
    assert not runs
    assert commands == [
        ("shell", ["git status"]),
        ("diff", []),
        ("diff", ["src/app.py"]),
        ("undo", []),
        ("check", []),
    ]
    assert handle(state, "!", actions) and runs == [["!"]]  # a bare ! is a message
    # While a run works, a shell command waits: the agent is using the folder.
    state.live = session.LiveRun()
    handle(state, "!rm -rf build", actions)
    assert commands[-1] == ("check", []) and "waits for the run" in said[-1]
    names = [c.name for c in session.COMMANDS]
    assert {"/diff", "/undo", "/check", "/setup"} <= set(names)
    assert "@ completes a file" in "\n".join(session.help_lines())


def test_the_shell_command_runs_in_the_project_folder(tmp_path, capsys):
    (tmp_path / "hello.txt").write_text("hi\n")
    state = SessionState(folder="/nowhere", workspace=str(tmp_path))
    listing = "dir /b" if os.name == "nt" else "ls"
    assert session._shell(state, listing) == 0
    assert "hello.txt" in capsys.readouterr().out
    assert session._shell(state, "exit 3") == 3
    assert "(exit 3)" in capsys.readouterr().out


def test_diff_and_undo_work_from_the_checkpoint_before_the_last_task(tmp_path, capsys):
    from certo import checkpoints

    if not checkpoints.git_available():
        pytest.skip("needs git")
    state = SessionState(folder=str(tmp_path))
    called = []

    def command(name, argv):
        called.append((name, argv))
        return 0

    assert session._diff_or_undo(state, "diff", [], command) == 1
    assert "No task ran here yet" in capsys.readouterr().out

    (tmp_path / "app.py").write_text("print('one')\n")
    start = checkpoints.snapshot(str(tmp_path), "before the agent", always=True)
    assert session._diff_or_undo(state, "diff", [], command) == 0
    assert "No file has changed since the last task started" in capsys.readouterr().out
    # /undo only undoes a task of this session: an earlier run isn't guessed at.
    assert session._diff_or_undo(state, "undo", [], command) == 1
    assert "nothing to undo" in capsys.readouterr().out and not called
    state.undo_point = (str(tmp_path), start.number)
    assert session._diff_or_undo(state, "undo", [], command) == 0
    assert "Nothing to undo" in capsys.readouterr().out and not called

    (tmp_path / "app.py").write_text("print('two')\n")
    (tmp_path / "new.py").write_text("x = 1\n")
    assert session._diff_or_undo(state, "diff", [], command) == 0
    out = capsys.readouterr().out
    assert "app.py" in out and "new.py" in out and "2 files changed" in out
    assert session._diff_or_undo(state, "diff", ["app.py"], command) == 0
    out = capsys.readouterr().out
    assert "-print('one')" in out and "+print('two')" in out and "new.py" not in out
    assert session._diff_or_undo(state, "undo", [], command) == 0
    assert called == [("rollback", [str(start.number), str(tmp_path)])]
    assert "/new starts a clean task" in capsys.readouterr().out

    # After a task of this session, its own start is used, not the label.
    later = checkpoints.snapshot(str(tmp_path), "checks 1: verified")
    (tmp_path / "app.py").write_text("print('three')\n")
    state.undo_point = (str(tmp_path), later.number)
    assert session._diff_or_undo(state, "diff", [], command) == 0
    out = capsys.readouterr().out
    assert f"Since checkpoint {later.number} (checks 1: verified" in out
    assert "app.py" in out and "new.py" not in out and "1 file changed" in out


def test_a_finished_run_leaves_its_start_for_diff_and_undo():
    state = _state()
    actions, _runs, _commands, _said = _actions([_RESULT])
    seen = []
    plain_run = actions.run

    def run(argv, live=None):
        live.undo_point = ("/work/projects/ledger", 4)
        seen.append(live)
        return plain_run(argv, live)

    actions.run = run
    handle(state, "Build it", actions)
    assert state.undo_point == ("/work/projects/ledger", 4)


def test_the_history_file_is_private_and_next_to_the_settings(tmp_path, monkeypatch):
    import stat

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = session.history_path()
    assert path == str(tmp_path / "certo" / "session_history")
    if os.name != "nt":
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_a_command_typed_in_part_works_when_only_one_starts_that_way():
    state = _state(workspace="/work/p")
    actions, _runs, commands, said = _actions()
    assert handle(state, "/ver", actions) and commands == [("verify", ["/work/p"])]
    assert handle(state, "/q", actions) is False
    handle(state, "/che", actions)  # /check or /checkpoints: not guessed
    assert "Unknown command /che" in said[-1]
    handle(state, "/mode auto", actions)  # an exact name wins over /model
    assert state.mode == "auto"
    handle(state, "/nope", actions)
    assert "Unknown command /nope" in said[-1]


def test_explain_reads_the_session_folder_with_the_picked_model(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    state = SessionState(folder=str(tmp_path), model="anthropic/claude-haiku-5-5")
    actions, runs, commands, said = _actions()
    handle(state, "/explain what does @app.py do?", actions)
    state.model_override = "haiku"
    handle(state, "/exp -v means what?", actions)  # a command typed in part
    handle(state, "/explain", actions)
    folder = str(tmp_path)
    assert commands == [
        ("explain", ["--path", folder, "--", "what does app.py do?"]),
        ("explain", ["--path", folder, "--model", "haiku", "--", "-v means what?"]),
    ]
    assert runs == [] and said == ["Usage: /explain QUESTION"]


def test_explain_waits_for_a_run_to_end():
    state = _state()
    actions, _, commands, said = _actions()
    state.live = session.LiveRun()
    handle(state, "/explain why", actions)
    assert commands == [] and said == ["/explain waits for the run to end (Ctrl-C stops it)."]
