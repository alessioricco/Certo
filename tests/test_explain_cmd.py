"""explain_cmd.py: `certo explain`, with a fake conversation (no model)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from openhands.sdk.tool.builtins.finish import FinishAction

from certo import explain_cmd
from certo.cancel import RunCancelled, cancel_token
from certo.custom_tools.project_reader import ReadFileAction


def _event(action=None, text="", source="agent"):
    message = SimpleNamespace(content=[SimpleNamespace(text=text)]) if text else None
    return SimpleNamespace(
        action=action,
        tool_name=type(action).__name__ if action is not None else None,
        source=source,
        llm_message=message,
    )


def _converse(events, cost=0.0012, seen=None):
    def converse(system, message, root, cfg, on_event):
        if seen is not None:
            seen.update(system=system, message=message, root=root, cfg=cfg)
        for event in events:
            on_event(event)
        return cost

    return converse


_READS = [
    _event(text="What port?", source="user"),
    _event(ReadFileAction(path="src/server.py")),
    _event(ReadFileAction(path="src/server.py", offset=200)),
    _event(ReadFileAction(path="README.md")),
]


def test_the_answer_is_the_finish_message_and_the_files_it_read():
    seen = {}
    events = [*_READS, _event(FinishAction(message="Port 8080, set in src/server.py:11."))]
    answer = explain_cmd.explain("What port?", "/p", "CFG", converse=_converse(events, seen=seen))
    assert answer.text == "Port 8080, set in src/server.py:11."
    assert answer.files == ["src/server.py", "README.md"] and answer.steps == 4
    assert answer.cost == 0.0012 and answer.finished
    assert seen["root"] == "/p" and "Question: What port?" in seen["message"]
    assert "can't change anything" in seen["system"]


def test_a_plain_reply_is_the_answer_too():
    events = [*_READS, _event(text="It listens on 8080.")]
    answer = explain_cmd.explain("q", "/p", "CFG", converse=_converse(events))
    assert answer.text == "It listens on 8080."


def test_no_reply_is_no_answer():
    answer = explain_cmd.explain("q", "/p", "CFG", converse=_converse(_READS))
    assert answer.text == "" and not answer.finished


def test_footer_says_nothing_was_changed_or_checked():
    answer = explain_cmd.Explained("q", "a", files=["a.py"], seconds=7.4, cost=0.0021)
    assert explain_cmd.footer(answer, "m/x") == (
        "(Answered by m/x after reading 1 file, in 7s, $0.0021. Nothing was changed or checked.)"
    )


@pytest.fixture
def model(monkeypatch, tmp_path):
    monkeypatch.setenv("CERTO_LLM_MODEL", "openai/test-model")
    monkeypatch.setenv("CERTO_LLM_BASE_URL", "http://localhost:9")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_explain_main_prints_the_answer_and_the_footer(model, capsys):
    events = [_event(ReadFileAction(path="a.py")), _event(FinishAction(message="Because."))]
    code = explain_cmd.explain_main(["why", "is", "it"], converse=_converse(events))
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("Because.\n\n(Answered by openai/test-model after reading 1 file")


def test_explain_main_reads_the_given_folder(model, capsys):
    seen = {}
    folder = model / "proj"
    folder.mkdir()
    events = [_event(FinishAction(message="ok"))]
    explain_cmd.explain_main(
        ["--path", str(folder), "--", "-x?"], converse=_converse(events, seen=seen)
    )
    assert seen["root"] == str(folder) and "Question: -x?" in seen["message"]
    assert explain_cmd.explain_main(["--path", str(model / "no"), "q"]) == 1
    assert "is not a folder" in capsys.readouterr().err


def test_explain_main_without_an_answer_fails(model, capsys):
    assert explain_cmd.explain_main(["q"], converse=_converse(_READS)) == 1
    assert "No answer" in capsys.readouterr().out


def test_explain_main_reports_a_model_failure(model, capsys):
    def broken(*args):
        raise RuntimeError("model down")

    assert explain_cmd.explain_main(["q"], converse=broken) == 1
    assert "couldn't answer: RuntimeError: model down" in capsys.readouterr().err


def test_a_stopped_explain_is_cancelled_not_failed(model):
    import threading

    def stopped(*args):
        raise RunCancelled()

    with cancel_token(threading.Event()), pytest.raises(RunCancelled):
        explain_cmd.explain_main(["q"], converse=stopped)


def test_certo_explain_is_a_command(model, monkeypatch):
    from certo import cli

    got = []
    monkeypatch.setattr(explain_cmd, "explain_main", lambda argv: got.append(argv) or 0)
    assert cli.main(["explain", "where", "is", "it"]) == 0
    assert got == [["where", "is", "it"]]
