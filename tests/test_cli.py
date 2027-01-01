"""CLI tests. No LLM/network: load_config and run_task are monkeypatched so
these exercise only argument parsing and control flow.
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import shlex
import sys
import tomllib
import urllib.error
from dataclasses import replace
from pathlib import Path

import pytest

from certo import cli
from certo.config import Config, ConfigError
from certo.run_report import report_relpath
from certo.run_summary import ModelUsage, RunSummary
from certo.runner import CompletionContract, TaskOutcome, TaskResult


@pytest.fixture(autouse=True)
def recorded_runs(monkeypatch):
    """Most tests here use workspace ".", the checkout itself: catch the
    .certo/RUNS.md entries instead of writing them there."""
    entries = []
    monkeypatch.setattr(cli, "append_run", lambda workspace, entry: entries.append(entry))
    return entries


@pytest.fixture(autouse=True)
def written_reports(monkeypatch):
    """The same for the run reports in .certo/reports/: (result, path) each."""
    reports = []

    def _write(workspace, result, started_at):
        path = os.path.join(workspace, ".certo", report_relpath(started_at))
        reports.append((result, path))
        return path

    monkeypatch.setattr(cli, "write_report", _write)
    return reports


def _fake_result(messages=(), verification_state="verified", limitations=()):
    """Build the same `TaskResult` shape `run_task` now returns, for tests
    that monkeypatch `run_task` — `messages[-1]`/`if messages:` behave
    exactly like a plain list, plus `.outcome` for the new verification
    state the CLI now reports."""
    contract = CompletionContract(
        goal="", acceptance_criteria=[], verification_checks=[], limitations=list(limitations)
    )
    outcome = TaskOutcome(verification_state=verification_state, completion_contract=contract)
    return TaskResult(list(messages), outcome)


def _cfg(**overrides) -> Config:
    base = {
        "model": "openai/gpt-4o",
        "api_key": "key",
        "base_url": None,
        "workspace": ".",
        "max_iterations": 10,
        "confirm_mode": "never",
        "execution": "local",
    }
    base.update(overrides)
    return Config(**base)


class _FakeContent:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeMessage:
    def __init__(self, text: str) -> None:
        self.content = [_FakeContent(text)]


class _FakeUrlResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def read(self) -> bytes:
        return self._body


def test_resolve_task_source_returns_literal_text_unchanged():
    assert cli.resolve_task_source("Refactor utils.py") == "Refactor utils.py"


def test_resolve_task_source_reads_existing_file(tmp_path):
    task_file = tmp_path / "task.md"
    task_file.write_text("Do the thing described here.\n")

    assert cli.resolve_task_source(str(task_file)) == "Do the thing described here."


def test_resolve_task_source_fetches_url(monkeypatch):
    monkeypatch.setattr(
        cli.urllib.request,
        "urlopen",
        lambda url, timeout: _FakeUrlResponse(b"Task fetched from the web."),
    )

    assert cli.resolve_task_source("https://example.com/task.md") == "Task fetched from the web."


def test_resolve_task_source_url_fetch_error_raises_value_error(monkeypatch):
    def _raise(url, timeout):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(cli.urllib.request, "urlopen", _raise)

    with pytest.raises(ValueError, match="Failed to fetch task from URL"):
        cli.resolve_task_source("https://example.com/task.md")


def test_resolve_task_source_empty_file_raises_value_error(tmp_path):
    task_file = tmp_path / "empty.md"
    task_file.write_text("   \n")

    with pytest.raises(ValueError, match="is empty"):
        cli.resolve_task_source(str(task_file))


def test_main_reads_task_from_file(monkeypatch, tmp_path, capsys):
    task_file = tmp_path / "task.md"
    task_file.write_text("Create HELLO.txt with the line: hi.")
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["task"] = task
        return _fake_result([_FakeMessage("done")])

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main([str(task_file)])

    assert exit_code == 0
    assert calls["task"] == "Create HELLO.txt with the line: hi."


def test_main_reports_task_resolution_error(monkeypatch, capsys):
    def _fail_if_called(*args, **kwargs):
        raise AssertionError("run_task should not be called")

    def _raise(url, timeout):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(cli.urllib.request, "urlopen", _raise)
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    exit_code = cli.main(["https://example.com/task.md"])

    assert exit_code == 1
    assert "Failed to fetch task from URL" in capsys.readouterr().err


def test_config_error_is_reported_and_exits_nonzero(monkeypatch, capsys):
    def _raise() -> Config:
        raise ConfigError("CERTO_LLM_MODEL is required")

    monkeypatch.setattr(cli, "load_config", _raise)

    exit_code = cli.main(["do something"])

    assert exit_code == 1
    assert "CERTO_LLM_MODEL is required" in capsys.readouterr().err


def test_docker_execution_is_passed_through_to_run_task(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--execution", "docker"])

    assert exit_code == 0
    assert calls["cfg"].execution == "docker"


def test_run_task_error_is_reported_and_exits_nonzero(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        raise RuntimeError("CERTO_EXECUTION=docker requires the 'sandbox' extra")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--execution", "docker"])

    assert exit_code == 1
    assert "sandbox" in capsys.readouterr().err.lower()


def test_project_flag_creates_subfolder_and_overrides_workspace(monkeypatch, tmp_path):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        calls["project"] = project
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--project", "myapp"])

    expected = str(tmp_path / "myapp")
    assert exit_code == 0
    assert calls["cfg"].workspace == expected
    assert calls["project"] == "myapp"
    assert (tmp_path / "myapp").is_dir()
    assert (tmp_path / ".certo-created-projects").read_text() == "myapp\n"


@pytest.mark.parametrize(
    ("options", "error"),
    [
        (["--auto-model"], "No models.yaml found"),
        (["--escalate"], "No models.yaml found"),
        (["--acceptance-checks", "not json"], "--acceptance-checks must be valid JSON"),
    ],
)
@pytest.mark.parametrize("existing_registry", [False, True])
def test_project_configuration_error_creates_no_folder_or_registry_entry(
    monkeypatch, tmp_path, capsys, options, error, existing_registry
):
    projects_dir = tmp_path / "projects"
    registry = projects_dir / ".certo-created-projects"
    if existing_registry:
        projects_dir.mkdir()
        registry.write_text("earlier\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(projects_dir)))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["hi", "--project", "leap", *options]) == 1

    captured = capsys.readouterr()
    assert f"Configuration error: {error}" in captured.err
    assert captured.out == ""
    assert not (projects_dir / "leap").exists()
    if existing_registry:
        assert registry.read_text() == "earlier\n"
    else:
        assert not projects_dir.exists()


@pytest.mark.parametrize("mode", ["--auto-model", "--escalate"])
@pytest.mark.parametrize("with_file", [False, True])
def test_project_configuration_error_preserves_existing_folder(
    monkeypatch, tmp_path, capsys, mode, with_file
):
    project_dir = tmp_path / "leap"
    project_dir.mkdir()
    if with_file:
        (project_dir / "notes.txt").write_text("keep me\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["hi", "--project", "leap", mode]) == 1

    assert "Configuration error: No models.yaml found" in capsys.readouterr().err
    assert project_dir.is_dir()
    assert not (tmp_path / ".certo-created-projects").exists()
    if with_file:
        assert (project_dir / "notes.txt").read_text() == "keep me\n"
    else:
        assert list(project_dir.iterdir()) == []


def test_a_run_starts_with_the_banner(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", lambda *a, **k: _fake_result())

    assert cli.main(["do something", "--project", "myapp"]) == 0

    out = capsys.readouterr().out
    assert out.startswith(f"── Certo {cli.__version__} ")
    assert f"Folder   {tmp_path / 'myapp'} (project myapp)" in out


def test_a_refused_run_prints_no_banner(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))

    assert cli.main(["do something", "--project", "../escaped"]) == 1

    assert "Certo" not in capsys.readouterr().out


def test_project_flag_rejects_a_path_escape_attempt(monkeypatch, tmp_path, capsys):
    def _fail_if_called(*args, **kwargs):
        raise AssertionError("run_task should not be called")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    exit_code = cli.main(["do something", "--project", "../escaped"])

    assert exit_code == 1
    assert "Configuration error" in capsys.readouterr().err
    assert not (tmp_path.parent / "escaped").exists()


def test_local_execution_runs_task_and_prints_the_verdict_not_the_message_again(
    monkeypatch, capsys
):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["task"] = task
        calls["cfg"] = cfg
        return _fake_result([_FakeMessage("all done")])

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    assert exit_code == 0
    assert calls["task"] == "do something"
    assert calls["cfg"].execution == "local"
    out = capsys.readouterr().out
    # The SDK's visualizer already printed the agent's last message.
    assert "all done" not in out
    assert "Verification: verified" in out


def test_agents_md_without_project_is_rejected(monkeypatch, capsys):
    def _fail_if_called(*args, **kwargs):
        raise AssertionError("run_task should not be called")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    exit_code = cli.main(["do something", "--agents-md", "some content"])

    assert exit_code == 1
    assert "--agents-md requires --project" in capsys.readouterr().err


def test_agents_md_with_project_writes_file(monkeypatch, tmp_path):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(
        ["do something", "--project", "myapp", "--agents-md", "This project uses FastAPI."]
    )

    assert exit_code == 0
    assert (tmp_path / "myapp" / "AGENTS.md").read_text() == "This project uses FastAPI."


def test_model_flag_overrides_llm_model_without_touching_env(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(
        cli, "load_config", lambda: _cfg(model="anthropic/claude-sonnet-4-5-20250929")
    )
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--model", "openai/gpt-4o"])

    assert exit_code == 0
    assert calls["cfg"].model == "openai/gpt-4o"


def test_api_key_and_base_url_flags_override_config(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(
        [
            "do something",
            "--api-key",
            "sk-other",
            "--base-url",
            "http://localhost:11434",
        ]
    )

    assert exit_code == 0
    assert calls["cfg"].api_key == "sk-other"
    assert calls["cfg"].base_url == "http://localhost:11434"


def test_no_llm_override_flags_leaves_config_untouched(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    assert exit_code == 0
    assert calls["cfg"].model == "openai/gpt-4o"
    assert calls["cfg"].api_key == "key"


def test_reasoning_effort_flag_overrides_config(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--reasoning-effort", "low"])

    assert exit_code == 0
    assert calls["cfg"].reasoning_effort == "low"
    # Untouched fields keep their configured values.
    assert calls["cfg"].model == "openai/gpt-4o"


def test_blank_model_override_reports_config_error(monkeypatch, capsys):
    def _fail_if_called(*args, **kwargs):
        raise AssertionError("run_task should not be called")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    exit_code = cli.main(["do something", "--model", "   "])

    assert exit_code == 1
    assert "Model override must not be blank" in capsys.readouterr().err


def _clear_llm_settings(monkeypatch, tmp_path):
    """No CERTO_LLM_* in the environment, no folder .env, no user settings."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    for name in (
        "CERTO_LLM_MODEL",
        "CERTO_LLM_API_KEY",
        "CERTO_LLM_BASE_URL",
        "CERTO_LLM_REASONING_EFFORT",
        "LLM_MODEL",
        "LLM_API_KEY",
        "LLM_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)


def test_model_and_api_key_flags_work_with_no_configured_model(monkeypatch, tmp_path):
    """Issue #11: --model alone must satisfy CERTO_LLM_MODEL before checks run."""
    _clear_llm_settings(monkeypatch, tmp_path)
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["hi", "--model", "openai/gpt-5.6-luna", "--api-key", "sk-test"])

    assert exit_code == 0
    assert calls["cfg"].model == "openai/gpt-5.6-luna"
    assert calls["cfg"].api_key == "sk-test"


def test_model_and_base_url_flags_work_with_no_api_key(monkeypatch, tmp_path):
    """Issue #11: a local model needs no key when --base-url is set."""
    _clear_llm_settings(monkeypatch, tmp_path)
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(
        [
            "hi",
            "--model",
            "ollama/qwen3.8:27b",
            "--base-url",
            "http://localhost:11434",
        ]
    )

    assert exit_code == 0
    assert calls["cfg"].model == "ollama/qwen3.8:27b"
    assert calls["cfg"].base_url == "http://localhost:11434"
    assert calls["cfg"].api_key is None


def test_no_model_and_no_flag_keeps_required_error(monkeypatch, tmp_path, capsys):
    """Issue #11: with neither setting nor flag, the error stays the same."""
    _clear_llm_settings(monkeypatch, tmp_path)

    def _fail_if_called(*args, **kwargs):
        raise AssertionError("run_task should not be called")

    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    exit_code = cli.main(["hi"])

    assert exit_code == 1
    err = capsys.readouterr().err
    assert "CERTO_LLM_MODEL is required" in err
    assert "any of the places" in err and "config.json" in err


def test_model_flag_without_key_or_base_url_still_errors(monkeypatch, tmp_path, capsys):
    """Issue #11: checks apply to final values; a cloud model needs a key."""
    _clear_llm_settings(monkeypatch, tmp_path)

    def _fail_if_called(*args, **kwargs):
        raise AssertionError("run_task should not be called")

    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    exit_code = cli.main(["hi", "--model", "openai/gpt-5.6-luna"])

    assert exit_code == 1
    assert "CERTO_LLM_API_KEY is required" in capsys.readouterr().err


def test_prints_verification_state_and_exits_zero_when_verified(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result([_FakeMessage("all done")], verification_state="verified")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    assert exit_code == 0
    assert "Verification: verified" in capsys.readouterr().out


def test_exits_nonzero_when_verification_retries_are_exhausted(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            [_FakeMessage("I gave up")],
            verification_state="retry_exhausted",
            limitations=["pytest: 2 failed"],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "Verification: retry_exhausted" in out
    assert "pytest: 2 failed" in out


def test_exits_nonzero_when_verification_keeps_timing_out(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            [_FakeMessage("still going")],
            verification_state="timed_out",
            limitations=["cargo test: exceeded its 300s timeout and was killed"],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "Verification: timed_out" in out


def test_exits_nonzero_when_a_fix_attempt_made_no_progress(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result([_FakeMessage("tried a fix")], verification_state="no_progress")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "Verification: no_progress" in out


def test_exits_nonzero_when_task_tracker_left_incomplete(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            [_FakeMessage("finished")],
            verification_state="incomplete",
            limitations=["The agent's own task_tracker list still shows unfinished item(s)"],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "Verification: incomplete" in out


def test_exits_nonzero_when_agent_got_stuck(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result([], verification_state="stuck")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    assert exit_code == 1
    assert "Verification: stuck" in capsys.readouterr().out


def test_exits_nonzero_when_task_budget_is_exhausted(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            [_FakeMessage("ran out of time")],
            verification_state="budget_exhausted",
            limitations=[
                (
                    "The task's shared wall-clock budget (CERTO_MAX_TASK_SECONDS=1800) "
                    "ran out before the task reached a normal finish, so its own "
                    "completion claim, if any, was not verified."
                )
            ],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "Verification: budget_exhausted" in out
    assert "CERTO_MAX_TASK_SECONDS" in out


def test_cost_exhausted_exits_nonzero(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(
        cli,
        "run_task",
        lambda *_a, **_k: _fake_result([_FakeMessage("done")], verification_state="cost_exhausted"),
    )

    assert cli.main(["do something"]) == 1
    assert "Verification: cost_exhausted" in capsys.readouterr().out


def test_independent_tests_strict_flag_turns_them_on_and_exits_nonzero(monkeypatch, capsys):
    from certo.independent_tests import IndependentTestsResult

    seen = {}

    def _fake_run_task(task, cfg=None, **_kwargs):
        seen["cfg"] = cfg
        result = _fake_result([_FakeMessage("done")], verification_state="independent_failed")
        result.outcome = replace(
            result.outcome,
            independent_tests=IndependentTestsResult("failed", "2 of 3 sets failed", "m"),
        )
        return result

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["--independent-tests-strict", "do something"])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert seen["cfg"].independent_tests and seen["cfg"].independent_tests_strict
    assert "Verification: independent_failed" in out
    assert "Independent tests: failed, 2 of 3 sets failed (written from the task by m)." in out


def test_inconclusive_verification_still_exits_zero_but_is_visible(monkeypatch, capsys):
    # Inconclusive isn't an error (nothing was proven broken), but it must
    # not look like a silent, confirmed success either.
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            [_FakeMessage("done, probably")],
            verification_state="inconclusive",
            limitations=["No automated check could be run for this project."],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    out = capsys.readouterr().out
    assert exit_code == 0
    assert "Verification: inconclusive" in out
    assert "No automated check could be run" in out


# --- --require-verification: opt-in strict treatment of "inconclusive" -----


def test_require_verification_flag_defaults_to_off(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["called"] = True
        return _fake_result(verification_state="inconclusive")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    assert calls["called"] is True
    assert exit_code == 0


def test_require_verification_flag_makes_unknown_project_type_a_failure(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            verification_state="inconclusive",
            limitations=["No automated check could be run for this project."],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--require-verification"])

    assert exit_code == 1
    assert "Verification: inconclusive" in capsys.readouterr().out


def test_require_verification_flag_makes_a_missing_tool_a_failure(monkeypatch):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            verification_state="inconclusive",
            limitations=["npm is required to verify this project but was not found on PATH."],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--require-verification"])

    assert exit_code == 1


def test_require_verification_flag_makes_no_tests_collected_a_failure(monkeypatch):
    # Even the quiet, otherwise-non-blocking "pytest collected zero tests"
    # case is still just "inconclusive" — --require-verification doesn't
    # special-case it, since the whole point of opting in is "no evidence
    # is not good enough," regardless of which specific reason produced it.
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(verification_state="inconclusive", limitations=[])

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--require-verification"])

    assert exit_code == 1


def test_require_verification_flag_does_not_affect_a_real_verified_pass(monkeypatch):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(verification_state="verified")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--require-verification"])

    assert exit_code == 0


def test_require_verification_flag_does_not_change_other_failure_states(monkeypatch):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(verification_state="retry_exhausted")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--require-verification"])

    assert exit_code == 1


def test_execution_flag_overrides_configured_docker_default(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg(execution="docker"))
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something", "--execution", "local"])

    assert exit_code == 0
    assert calls["cfg"].execution == "local"


# --- CERTO_CONFIRM_MODE=always wiring -------------------------------------


def test_exits_nonzero_when_confirmation_required_with_no_handler(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            [_FakeMessage("stopped")],
            verification_state="confirmation_required",
            limitations=["The agent proposed an action that required confirmation"],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "Verification: confirmation_required" in out


def test_confirm_mode_never_passes_no_confirm_handler_to_run_task(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["on_confirm"] = on_confirm
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg(confirm_mode="never"))
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    cli.main(["do something"])

    assert calls["on_confirm"] is None


def test_confirm_mode_always_passes_the_interactive_handler_to_run_task(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["on_confirm"] = on_confirm
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg(confirm_mode="always"))
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    cli.main(["do something"])

    assert calls["on_confirm"] is cli._confirm_pending_actions


def test_confirm_pending_actions_approves_only_on_explicit_yes(monkeypatch):
    from types import SimpleNamespace

    pending = [SimpleNamespace(tool_name="terminal", action="rm -rf /tmp/x")]

    monkeypatch.setattr("builtins.input", lambda _prompt: "y")
    assert cli._confirm_pending_actions(pending) is True

    monkeypatch.setattr("builtins.input", lambda _prompt: "yes")
    assert cli._confirm_pending_actions(pending) is True

    for reply in ("n", "no", "", "sure", "YOLO"):
        monkeypatch.setattr("builtins.input", lambda _prompt, reply=reply: reply)
        assert cli._confirm_pending_actions(pending) is False


# --- --interactive: opt-in interactive checkpoint ---------------------------


def test_interactive_flag_off_by_default_passes_no_callback(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        calls["on_awaiting_input"] = on_awaiting_input
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    cli.main(["do something"])

    assert calls["cfg"].interactive is False
    assert calls["on_awaiting_input"] is None


def test_interactive_flag_sets_config_and_passes_the_terminal_handler(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        calls["on_awaiting_input"] = on_awaiting_input
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    cli.main(["do something", "--interactive"])

    assert calls["cfg"].interactive is True
    assert calls["on_awaiting_input"] is cli._prompt_for_continuation


def test_prompt_for_continuation_prints_narrative_and_returns_the_reply(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _prompt: "please also add tests")

    reply = cli._prompt_for_continuation("Anything else you'd like?")

    assert reply == "please also add tests"
    assert "Anything else you'd like?" in capsys.readouterr().out


def test_prompt_for_continuation_returns_none_on_empty_reply(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _prompt: "   ")

    assert cli._prompt_for_continuation("some narrative") is None


def test_prompt_for_continuation_handles_empty_narrative(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _prompt: "")

    reply = cli._prompt_for_continuation("")

    assert reply is None
    assert capsys.readouterr().out == ""  # nothing to show, no blank block printed


# --- --auto-model: opt-in deterministic model selection ---------------------

_AUTO_MODEL_CATALOG = """
models:
  - name: local
    model: ollama/qwen
    base_url: http://localhost:11434
    ratings: {code: 2, cost: 5}
  - name: cloud
    model: openai/luna
    api_key: k
    ratings: {code: 5, cost: 2}
task_profiles:
  default:
    weights: {code: 1}
"""


def _auto_model_cfg(tmp_path, **overrides):
    from model_file_helpers import model_file_config

    return _cfg(
        workspace=str(tmp_path), **model_file_config(tmp_path, _AUTO_MODEL_CATALOG), **overrides
    )


@pytest.mark.parametrize("mode", ["--auto-model", "--escalate"])
def test_project_can_use_model_files_inside_existing_folder(monkeypatch, tmp_path, mode):
    project_dir = tmp_path / "leap"
    project_dir.mkdir()
    cfg = replace(_auto_model_cfg(project_dir, projects_dir=str(tmp_path)), workspace=str(tmp_path))
    calls = []

    def fake_run_task(task, cfg=None, **kwargs):
        assert project_dir.is_dir()
        calls.append(cfg)
        return _fake_result()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "load_config", lambda: cfg)
    monkeypatch.setattr(cli, "run_task", fake_run_task)

    assert cli.main(["hi", "--project", "leap", mode]) == 0

    assert calls[0].workspace == str(project_dir)
    assert not (tmp_path / ".certo-created-projects").exists()


def test_auto_model_flag_off_by_default(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        calls["on_model_choice"] = on_model_choice
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    cli.main(["do something"])

    assert calls["cfg"].model_selection == "manual"
    assert calls["on_model_choice"] is None


def test_auto_model_flag_sets_config(monkeypatch, tmp_path):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["cfg"] = cfg
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _auto_model_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    cli.main(["do something", "--auto-model"])

    assert calls["cfg"].model_selection == "auto"


def test_auto_model_without_task_profiles_uses_certos_own(monkeypatch, tmp_path, capsys):
    # Before 0.2.3 this was refused (live 2026-11-10: with no profiles every
    # model scored 0). Certo's own profiles are now the lowest layer.
    from model_file_helpers import model_file_config

    files = model_file_config(tmp_path, _AUTO_MODEL_CATALOG.split("task_profiles:")[0])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path), **files))
    calls: list = []
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    cli.main(["do something", "--auto-model"])

    assert calls, capsys.readouterr().err
    assert calls[0]["cfg"].model_selection == "auto"


def test_auto_model_only_passes_the_prompt_when_also_interactive(monkeypatch, tmp_path):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["on_model_choice"] = on_model_choice
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _auto_model_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    cli.main(["do something", "--auto-model"])
    assert calls["on_model_choice"] is None  # auto-model without --interactive: no prompt

    cli.main(["do something", "--auto-model", "--interactive"])
    assert calls["on_model_choice"] is cli._prompt_for_model_choice


def test_in_the_session_auto_model_asks_but_never_the_continuation(monkeypatch, tmp_path):
    calls = {}

    def _fake_run_task(task, cfg=None, on_awaiting_input=None, on_model_choice=None, **_kw):
        calls.update(on_model_choice=on_model_choice, on_awaiting_input=on_awaiting_input)
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _auto_model_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fake_run_task)
    monkeypatch.setattr(cli, "_asker", lambda prompt: "")  # the session's prompt

    cli.main(["do something", "--auto-model"])
    assert calls["on_model_choice"] is cli._prompt_for_model_choice
    # The next message in the session continues the task instead.
    assert calls["on_awaiting_input"] is None


def test_auto_model_without_a_catalog_prints_only_the_error(monkeypatch, tmp_path, capsys):
    """Missing model files must stop before the banner or any run record (#12)."""
    from certo import run_history

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        cli, "load_config", lambda: _cfg(workspace=str(tmp_path), projects_dir=str(tmp_path))
    )
    monkeypatch.setattr(cli, "run_task", _fail_if_called)
    monkeypatch.setattr(cli, "append_run", run_history.append_run)

    assert cli.main(["hi", "--auto-model", "--project", "leap"]) == 1
    captured = capsys.readouterr()
    assert "Configuration error" in captured.err
    assert "No models.yaml found" in captured.err
    assert "models.yaml.example" in captured.err
    assert "Continue with" not in captured.err
    assert "Certo" not in captured.out
    assert not (tmp_path / "leap" / ".certo").exists()
    assert not (tmp_path / "leap").exists()
    assert not (tmp_path / ".certo-created-projects").exists()


def test_auto_model_with_broken_model_files_prints_only_the_error(monkeypatch, tmp_path, capsys):
    from certo import run_history

    (tmp_path / "models_list.yaml").write_text(
        "models:\n  - name: local\n    model: ollama/q\n  - name: local\n    model: ollama/r\n"
    )
    (tmp_path / "models.yaml").write_text(
        "models:\n  - name: local\n    base_url: http://localhost:11434\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        cli,
        "load_config",
        lambda: _cfg(
            workspace=str(tmp_path),
            models_file=str(tmp_path / "models.yaml"),
            models_list_file=str(tmp_path / "models_list.yaml"),
        ),
    )
    monkeypatch.setattr(cli, "run_task", _fail_if_called)
    monkeypatch.setattr(cli, "append_run", run_history.append_run)

    assert cli.main(["hi", "--auto-model"]) == 1
    captured = capsys.readouterr()
    assert "Configuration error" in captured.err
    assert "named 'local'" in captured.err
    assert "Continue with" not in captured.err
    assert "Certo" not in captured.out
    assert not (tmp_path / ".certo").exists()


def test_prompt_for_model_choice_accepts_the_recommendation_on_enter(monkeypatch, capsys):
    from certo.model_catalog import ModelCatalogEntry

    candidates = [
        ModelCatalogEntry(name="cheap", model="a", ratings={"cost": 5}, description="Fast."),
        ModelCatalogEntry(name="strong", model="b", ratings={"reasoning": 5}),
    ]
    monkeypatch.setattr("builtins.input", lambda _prompt: "")

    choice = cli._prompt_for_model_choice(candidates, 0, "Task classified as 'default'.")

    assert choice == 0
    out = capsys.readouterr().out
    assert "cheap" in out
    assert "strong" in out
    assert "Fast." in out


def test_prompt_for_model_choice_describes_only_the_first_few(monkeypatch, capsys):
    from certo.model_catalog import ModelCatalogEntry

    long = "First sentence here. " + "More detail. " * 40
    candidates = [
        ModelCatalogEntry(
            name=f"m{i}",
            model="a",
            ratings={"code": 4.0, "cost": 3.5},
            description=f"Model {i}. {long}",
        )
        for i in range(6)
    ]
    monkeypatch.setattr("builtins.input", lambda _prompt: "")

    cli._prompt_for_model_choice(candidates, 4, "reason")

    out = capsys.readouterr().out
    assert "  [0] m0 — code=4, cost=3.5" in out
    assert [n for n in range(6) if f"Model {n}." in out] == [0, 1, 2, 4]  # + the recommended
    assert "More detail" not in out
    assert "  [4] m4 (recommended) — code=4, cost=3.5" in out


def test_first_sentence_is_cut_to_one_short_line():
    assert cli._first_sentence("Fast.  Cheap and\nlocal.") == "Fast."
    assert cli._first_sentence("v1.5 is good. Next.") == "v1.5 is good."
    assert cli._first_sentence("x" * 200, limit=10) == "x" * 9 + "…"


def test_prompt_for_model_choice_accepts_a_typed_index(monkeypatch):
    from certo.model_catalog import ModelCatalogEntry

    candidates = [
        ModelCatalogEntry(name="cheap", model="a", ratings={}),
        ModelCatalogEntry(name="strong", model="b", ratings={}),
    ]
    monkeypatch.setattr("builtins.input", lambda _prompt: "1")

    choice = cli._prompt_for_model_choice(candidates, 0, "reason")

    assert choice == 1


def test_prompt_for_model_choice_falls_back_to_recommended_on_invalid_input(monkeypatch):
    from certo.model_catalog import ModelCatalogEntry

    candidates = [ModelCatalogEntry(name="only", model="a", ratings={})]
    monkeypatch.setattr("builtins.input", lambda _prompt: "not a number")

    assert cli._prompt_for_model_choice(candidates, 0, "reason") == 0


def test_prompt_for_model_choice_falls_back_to_recommended_on_out_of_range_index(monkeypatch):
    from certo.model_catalog import ModelCatalogEntry

    candidates = [ModelCatalogEntry(name="only", model="a", ratings={})]
    monkeypatch.setattr("builtins.input", lambda _prompt: "99")

    assert cli._prompt_for_model_choice(candidates, 0, "reason") == 0


# --- --acceptance-checks: opt-in machine-checkable acceptance criteria ------


def test_resolve_acceptance_checks_parses_inline_json():
    checks = cli.resolve_acceptance_checks('[{"kind": "file_exists", "path": "README.md"}]')

    assert len(checks) == 1
    assert checks[0].kind == "file_exists"
    assert checks[0].path == "README.md"


def test_resolve_acceptance_checks_reads_a_file(tmp_path):
    checks_file = tmp_path / "checks.json"
    checks_file.write_text('[{"kind": "file_exists", "path": "OUTPUT.txt"}]')

    checks = cli.resolve_acceptance_checks(str(checks_file))

    assert checks[0].path == "OUTPUT.txt"


def test_resolve_acceptance_checks_rejects_invalid_json():
    with pytest.raises(ValueError, match="must be valid JSON"):
        cli.resolve_acceptance_checks("not json")


def test_resolve_acceptance_checks_rejects_a_non_array():
    with pytest.raises(ValueError, match="must be a JSON array"):
        cli.resolve_acceptance_checks('{"kind": "file_exists", "path": "x"}')


def test_resolve_acceptance_checks_rejects_an_invalid_check():
    with pytest.raises(ValueError, match="Unknown acceptance check kind"):
        cli.resolve_acceptance_checks('[{"kind": "run_command", "path": "x"}]')


def test_main_rejects_bad_acceptance_checks_json(monkeypatch, capsys):
    def _fail_if_called(*args, **kwargs):
        raise AssertionError("run_task should not be called")

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    exit_code = cli.main(["do something", "--acceptance-checks", "not json"])

    assert exit_code == 1
    assert "Configuration error" in capsys.readouterr().err


def test_main_passes_parsed_acceptance_checks_to_run_task(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["acceptance_checks"] = acceptance_checks
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(
        [
            "do something",
            "--acceptance-checks",
            '[{"kind": "file_exists", "path": "OUTPUT.txt"}]',
        ]
    )

    assert exit_code == 0
    assert calls["acceptance_checks"][0].path == "OUTPUT.txt"


def test_main_without_acceptance_checks_flag_passes_none(monkeypatch):
    calls = {}

    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        calls["acceptance_checks"] = acceptance_checks
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    cli.main(["do something"])

    assert calls["acceptance_checks"] is None


def test_exits_nonzero_when_acceptance_check_failed(monkeypatch, capsys):
    def _fake_run_task(
        task,
        cfg=None,
        on_confirm=None,
        acceptance_checks=None,
        on_awaiting_input=None,
        on_model_choice=None,
        run_id=None,
        project=None,
        **_state,
    ):
        return _fake_result(
            [_FakeMessage("done, I think")],
            verification_state="acceptance_failed",
            limitations=[
                "Required acceptance check failed (OUTPUT.txt): OUTPUT.txt does not exist"
            ],
        )

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["do something"])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "Verification: acceptance_failed" in out


def test_cli_prints_run_summary_at_the_end(monkeypatch, capsys):
    result = _fake_result([_FakeMessage("done")])
    result.outcome = TaskOutcome(
        verification_state="verified",
        completion_contract=result.outcome.completion_contract,
        run_summary=RunSummary(
            duration_seconds=242.6,
            models=(
                ModelUsage(
                    model="openai/gpt-4o", prompt_tokens=900, completion_tokens=100, cost=0.05
                ),
            ),
        ),
    )
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", lambda *a, **kw: result)

    assert cli.main(["do something"]) == 0

    out = capsys.readouterr().out
    assert out.index("Verification: verified") < out.index("Run summary:")
    assert "Total running time: 4m 03s" in out
    assert "Models: openai/gpt-4o" in out
    assert "Total tokens: 1,000" in out
    assert "Total cost: $0.0500" in out


# --- Console scripts: exactly the certo-* commands --------------------------

_REPO_ROOT = Path(__file__).resolve().parent.parent

# The pre-rename `harness*` aliases were dropped before the first PyPI
# release: a bare `harness` on a user's PATH could shadow another tool.
_SCRIPTS = {
    "certo": "certo.cli:main",
    "certo-server": "certo.server:main",
    "certo-admin": "certo.admin_cli:main",
}


def _declared_scripts() -> dict[str, str]:
    with open(_REPO_ROOT / "pyproject.toml", "rb") as fh:
        return tomllib.load(fh)["project"]["scripts"]


def test_console_scripts_are_exactly_the_certo_commands():
    assert _declared_scripts() == _SCRIPTS


def test_installed_console_scripts_are_exactly_the_certo_commands():
    """Same check against the installed distribution's metadata, so a stale
    install (pyproject edited, package not reinstalled) is caught too."""
    try:
        eps = importlib.metadata.distribution("certo").entry_points
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("certo distribution is not installed")
    by_name = {ep.name: ep.value for ep in eps if ep.group == "console_scripts"}
    assert by_name == _SCRIPTS


def test_parser_prog_is_certo():
    assert cli._build_parser().prog == "certo"


# --- OpenHands SDK startup banner -----------------------------------------


def _run_help(env_overrides: dict[str, str]) -> str:
    """Run `python -m certo --help` in a fresh process (the banner prints on
    the SDK's first import, which in this test process already happened)."""
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "OPENHANDS_SUPPRESS_BANNER"}
    env["PYTHONPATH"] = str(_REPO_ROOT / "src")
    env.update(env_overrides)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "import certo.cli, sys; sys.argv=['certo','--help']; certo.cli.main()",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return proc.stdout + proc.stderr


def test_sdk_banner_is_suppressed_by_default():
    out = _run_help({})
    assert "usage: certo" in out
    assert "OpenHands SDK v" not in out


def _run_sdk_import(env_overrides: dict[str, str]) -> str:
    """Import certo, then the SDK, as a command that runs an agent does."""
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "OPENHANDS_SUPPRESS_BANNER"}
    env["PYTHONPATH"] = str(_REPO_ROOT / "src")
    env.update(env_overrides)
    proc = subprocess.run(
        [sys.executable, "-c", "import certo, openhands.sdk"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return proc.stdout + proc.stderr


def test_sdk_banner_is_suppressed_when_the_sdk_loads():
    assert "OpenHands SDK v" not in _run_sdk_import({})


def test_sdk_banner_shows_when_explicitly_enabled():
    # --help no longer loads the SDK at all, so load it directly.
    assert "OpenHands SDK v" in _run_sdk_import({"OPENHANDS_SUPPRESS_BANNER": "0"})


def test_help_and_version_do_not_load_the_sdk():
    """The SDK takes about 2 seconds to import; commands that run no agent
    must not pay for it."""
    import os
    import subprocess
    import sys

    env = dict(os.environ, PYTHONPATH=str(_REPO_ROOT / "src"))
    code = (
        "import sys, certo.cli\n"
        "for argv in (['--version'], ['--help'], ['verify', '--help']):\n"
        "    try:\n"
        "        certo.cli.main(argv)\n"
        "    except SystemExit:\n"
        "        pass\n"
        "print('SDK' if any(m.startswith('openhands') for m in sys.modules) else 'none')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True
    )
    assert proc.stdout.strip().splitlines()[-1] == "none"


# --- certo verify -------------------------------------------------------------


def _capture_task(monkeypatch):
    calls = {}

    def _fake_run_task(task, **_kwargs):
        calls["task"] = task
        return _fake_result([_FakeMessage("done")])

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _fake_run_task)
    monkeypatch.setattr(cli, "verify_main", lambda _argv: pytest.fail("verify must not run"))
    return calls


@pytest.mark.parametrize(
    "argv",
    [
        ["verify the login flow"],
        ["Verify"],
        ["verify:"],
        ["--", "verify"],
        ["--model", "x/y", "verify the app"],
    ],
)
def test_a_task_mentioning_verify_is_still_a_task(monkeypatch, argv):
    calls = _capture_task(monkeypatch)

    assert cli.main(argv) == 0
    assert calls["task"] == argv[-1]


def test_verify_subcommand_needs_no_llm_config(monkeypatch, tmp_path, project_venv, capsys):
    project_venv(tmp_path)
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    monkeypatch.setattr(cli, "load_config", lambda: pytest.fail("verify must not load LLM config"))
    monkeypatch.setattr(
        cli, "run_task", lambda *a, **kw: pytest.fail("verify must not run an agent")
    )

    exit_code = cli.main(["verify", str(tmp_path)])

    out = capsys.readouterr().out
    assert exit_code == 0
    assert f"Project: {tmp_path} (python)" in out
    assert "Verification: verified" in out


def test_verify_defaults_to_the_current_directory(monkeypatch, tmp_path, project_venv, capsys):
    project_venv(tmp_path)
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    monkeypatch.chdir(tmp_path)

    assert cli.main(["verify"]) == 0
    assert "Verification: verified" in capsys.readouterr().out


def test_verify_failing_project_exits_nonzero_and_shows_the_output(tmp_path, project_venv, capsys):
    project_venv(tmp_path)
    (tmp_path / "test_bad.py").write_text("def test_bad():\n    assert 1 == 2, 'boom'\n")

    exit_code = cli.main(["verify", str(tmp_path)])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "Verification: failed" in out
    assert "boom" in out


def test_verify_inconclusive_exits_zero_unless_verification_is_required(tmp_path, capsys):
    (tmp_path / "notes.md").write_text("nothing to run\n")

    assert cli.main(["verify", str(tmp_path)]) == 0
    assert "Verification: inconclusive" in capsys.readouterr().out
    assert cli.main(["verify", str(tmp_path), "--require-verification"]) == 1


def test_verify_starts_the_app_when_the_setting_asks(monkeypatch, tmp_path, project_venv, capsys):
    project_venv(tmp_path)
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    (tmp_path / "app.py").write_text("raise SystemExit('cannot start')\n")
    monkeypatch.chdir(tmp_path)  # no .env here: only the environment is read
    monkeypatch.setenv("CERTO_APP_START", f'"{sys.executable}" app.py')

    exit_code = cli.main(["verify", str(tmp_path)])

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "failed      app start" in out
    assert "cannot start" in out and "Verification: failed" in out


def test_verify_refuses_app_settings_it_cannot_use(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CERTO_APP_START", "python app.py")
    monkeypatch.setenv("CERTO_APP_URL", "health")

    assert cli.main(["verify", str(tmp_path)]) == 1
    assert "CERTO_APP_URL" in capsys.readouterr().err


def test_verify_rejects_a_missing_directory(tmp_path, capsys):
    assert cli.main(["verify", str(tmp_path / "nope")]) == 1
    assert "is not a directory" in capsys.readouterr().err


def test_task_help_lists_every_subcommand():
    import inspect
    import re

    dispatched = re.findall(r'argv\[0\] == "(\w+)"', inspect.getsource(cli._main))
    listed = [name.split()[0] for name, _ in cli._COMMANDS]
    assert sorted(listed) == sorted(dispatched)
    help_text = cli._build_parser().format_help()
    assert "\ncommands:\n  init [FOLDER]" in help_text
    assert "verify [PATH]" in help_text


def test_commands_help_wraps_like_the_options():
    text = cli._commands_help(width=60)
    lines = text.splitlines()
    assert lines[1].startswith("  init [FOLDER]") and lines[1][24] != " "
    assert all(len(line) <= 60 for line in lines)
    # a wrapped line starts at the help column
    assert lines[2].startswith(" " * 24) and lines[2][24] != " "


# --- certo --resume ------------------------------------------------------------


def _saved_run(workspace, **overrides):
    from certo.project_state import RunRecord, save_record

    values = {
        "task": "Build a Wordle game",
        "conversation_id": "b" * 32,
        "model": "openai/gpt-4o",
        "execution": "local",
        "started_at": "2026-10-16T10:00:00+00:00",
        "updated_at": "2026-10-16T10:00:00+00:00",
        "status": "finished",
        "verdict": "retry_exhausted",
    }
    values.update(overrides)
    save_record(str(workspace), RunRecord(**values))


def _fail_if_called(*_args, **_kwargs):
    raise AssertionError("run_task must not be called")


def _recording_run_task(calls, verification_state="verified"):
    def fake(task, **kwargs):
        calls.append({"task": task, **kwargs})
        return _fake_result([_FakeMessage("done")], verification_state=verification_state)

    return fake


def test_task_is_required_without_resume(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    with pytest.raises(SystemExit):
        cli.main([])
    assert "required: task" in capsys.readouterr().err


def test_a_normal_run_asks_the_runner_to_save_state(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    assert cli.main(["do it"]) == 0
    assert calls[0]["save_state"] is True
    assert calls[0]["resume_from"] is None


def test_certo_save_state_off_is_passed_on(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path), save_state=False))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    cli.main(["do it"])
    assert calls[0]["save_state"] is False


def test_resume_with_nothing_saved_is_an_error(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--resume"]) == 1
    assert "nothing to resume" in capsys.readouterr().err


def test_resume_continues_the_saved_task_with_the_optional_instruction(monkeypatch, tmp_path):
    _saved_run(tmp_path)
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    assert cli.main(["--resume", "use port 8080"]) == 0
    assert calls[0]["task"] == "Build a Wordle game"
    assert calls[0]["resume_from"].verdict == "retry_exhausted"
    assert calls[0]["resume_instruction"] == "use port 8080"
    assert calls[0]["save_state"] is True


def test_resume_keeps_auto_model_from_the_run_it_continues(monkeypatch, tmp_path, capsys):
    # Live 2026-11-14: a milestone run with --auto-model, resumed without the
    # flag, ran on CERTO_LLM_MODEL instead.
    from model_file_helpers import model_file_config

    files = model_file_config(tmp_path, _AUTO_MODEL_CATALOG)
    _saved_run(tmp_path, model_selection="auto")
    monkeypatch.delenv("CERTO_MODEL_SELECTION", raising=False)
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path), **files))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    assert cli.main(["--resume"]) == 0
    assert calls[0]["cfg"].model_selection == "auto"
    assert "continuing with --auto-model" in capsys.readouterr().out


def test_resume_with_model_runs_that_model(monkeypatch, tmp_path):
    _saved_run(tmp_path, model_selection="auto")
    monkeypatch.delenv("CERTO_MODEL_SELECTION", raising=False)
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    assert cli.main(["--resume", "--model", "openai/other"]) == 0
    assert calls[0]["cfg"].model_selection == "manual"


def test_resume_saves_state_even_when_saving_is_off(monkeypatch, tmp_path):
    _saved_run(tmp_path)
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path), save_state=False))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    cli.main(["--resume"])
    assert calls[0]["save_state"] is True


def test_resume_of_a_verified_run_needs_an_instruction(monkeypatch, tmp_path, capsys):
    _saved_run(tmp_path, verdict="verified")
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--resume"]) == 0
    assert "already ended with 'verified'" in capsys.readouterr().out


def test_resume_of_a_verified_run_cut_short_continues_it(monkeypatch, tmp_path):
    _saved_run(tmp_path, verdict="verified", cut_short=True)
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    cli.main(["--resume"])
    assert calls[0]["resume_from"].cut_short is True
    assert calls[0]["resume_instruction"] is None


def test_resume_of_a_missing_project_is_an_error(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--resume", "--project", "nope"]) == 1
    assert "nothing to resume" in capsys.readouterr().err
    assert not (tmp_path / "nope").exists()


@pytest.mark.parametrize("different_drive", [False, True])
def test_a_failing_verdict_points_at_status_md_and_resume(
    monkeypatch, tmp_path, capsys, different_drive
):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls, "retry_exhausted"))
    if different_drive:

        def cross_drive(_path):
            raise ValueError("path is on a different drive")

        monkeypatch.setattr(cli.os.path, "relpath", cross_drive)

    assert cli.main(["do it", "--project", "game"]) == 1
    out = capsys.readouterr().out
    assert "STATUS.md" in out
    assert "certo --resume --project game" in out
    if different_drive:
        assert str(tmp_path / "game" / ".certo" / "STATUS.md") in out


def test_resume_hint_includes_projects_dir_only_when_not_default(monkeypatch, tmp_path, capsys):
    """The printed resume command must carry CERTO_PROJECTS_DIR when the
    run used a non-default projects folder; with the default it stays plain.
    """
    import shlex

    from certo.config import DEFAULT_PROJECTS_DIR

    calls: list = []
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls, "retry_exhausted"))
    monkeypatch.chdir(tmp_path)

    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=DEFAULT_PROJECTS_DIR))
    assert cli.main(["do it", "--project", "leap"]) == 1
    default_out = capsys.readouterr().out
    assert "Continue with: certo --resume --project leap" in default_out
    assert "CERTO_PROJECTS_DIR=" not in default_out

    custom = str(tmp_path / "my work")
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=custom))
    assert cli.main(["do it", "--project", "leap"]) == 1
    custom_out = capsys.readouterr().out
    assert (
        f"Continue with: CERTO_PROJECTS_DIR={shlex.quote(custom)} certo --resume --project leap"
    ) in custom_out


def test_ctrl_c_prints_how_to_resume_and_exits_130(monkeypatch, tmp_path, capsys):
    def interrupted(task, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", interrupted)

    assert cli.main(["do it"]) == 130
    assert "Continue with: certo --resume" in capsys.readouterr().err


# --- --escalate -------------------------------------------------------------------------

_ESCALATION_CATALOG = """
models:
  - name: local
    model: ollama/qwen
    base_url: http://localhost:11434
    ratings: {code: 2, cost: 5}
  - name: cloud
    model: openai/luna
    api_key: k
    ratings: {code: 5, cost: 2}
task_profiles:
  default:
    weights: {code: 1}
escalation:
  ladders:
    default: [{model: local}, {model: cloud}]
    cloud-only: [{model: cloud}]
"""


def _escalation_cfg(tmp_path, **overrides):
    from model_file_helpers import model_file_config

    return _cfg(
        workspace=str(tmp_path), **model_file_config(tmp_path, _ESCALATION_CATALOG), **overrides
    )


@pytest.mark.parametrize(
    ("argv", "ladder_name"),
    [
        (["do it", "--escalate"], "default"),
        (["do it", "--escalate", "cloud-only"], "cloud-only"),
        # The flag first: a lone value is the task (seen failing 2026-10-20).
        (["--escalate", "do it"], "default"),
        (["--escalate", "cloud-only", "do it"], "cloud-only"),
    ],
)
def test_escalate_resolves_the_ladder_and_passes_it(monkeypatch, tmp_path, argv, ladder_name):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _escalation_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    assert cli.main(argv) == 0
    assert calls[0]["task"] == "do it"
    assert calls[0]["cfg"].model_selection == "escalate"
    assert calls[0]["ladder"].name == ladder_name


def test_the_escalate_setting_works_without_the_flag(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(
        cli, "load_config", lambda: _escalation_cfg(tmp_path, model_selection="escalate")
    )
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    assert cli.main(["do it"]) == 0
    assert calls[0]["ladder"].name == "default"


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["do it", "--escalate", "--auto-model"], "can't be combined with --auto-model or --model"),
        (["do it", "--escalate", "--model", "openai/x"], "can't be combined"),
        (
            ["do it", "--escalate", "fast"],
            "no escalation ladder named 'fast' in escalation.yaml. Ladders: cloud-only, default.",
        ),
        (["--resume", "--escalate"], "--resume can't be combined with escalation"),
    ],
)
def test_escalate_errors(monkeypatch, tmp_path, capsys, argv, message):
    monkeypatch.setattr(cli, "load_config", lambda: _escalation_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(argv) == 1
    assert message in capsys.readouterr().err


def test_model_flag_with_the_escalate_setting_is_an_error(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(
        cli, "load_config", lambda: _escalation_cfg(tmp_path, model_selection="escalate")
    )
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["do it", "--model", "openai/x"]) == 1
    assert "--model can't be used while CERTO_MODEL_SELECTION=escalate" in capsys.readouterr().err


def test_in_the_session_escalate_asks_before_each_climb(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _escalation_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))
    monkeypatch.setattr(cli, "_asker", lambda prompt: "")

    cli.main(["do it", "--escalate"])
    assert calls[0]["on_escalate"] is cli._confirm_escalation


def test_a_question_mark_at_a_prompt_asks_the_docs_then_asks_again(monkeypatch):
    answers = iter(["?  what is a rung  ", "?", "y"])
    asked: list[list[str]] = []
    monkeypatch.setattr(cli, "_asker", lambda prompt: next(answers))
    monkeypatch.setattr(cli, "_main", lambda argv: asked.append(argv) or 0)

    assert cli._ask_line("Climb? ") == "?"  # a bare ? is an answer, not a question
    assert asked == [["ask", "what is a rung"]]
    assert cli._ask_line("Climb? ") == "y"


def test_a_failing_docs_question_doesnt_stop_the_prompt(monkeypatch, capsys):
    answers = iter(["?why", ""])
    monkeypatch.setattr(cli, "_asker", lambda prompt: next(answers))

    def broken(argv):
        raise RuntimeError("no docs")

    monkeypatch.setattr(cli, "_main", broken)
    assert cli._ask_line("Climb? ") == ""
    assert "certo ask failed: no docs" in capsys.readouterr().err


def test_the_continue_hint_in_the_session_is_a_message(monkeypatch):
    assert cli._continue_hint("certo --resume") == "certo --resume"
    monkeypatch.setattr(cli, "_asker", lambda prompt: "")
    assert cli._continue_hint("certo --resume") == "type a message to continue it"


def test_escalate_without_a_catalog_says_what_to_do(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["do it", "--escalate"]) == 1
    err = capsys.readouterr().err
    assert "No models.yaml found" in err
    assert "models.yaml.example" in err


def test_escalate_prints_progress_and_asks_only_when_interactive(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _escalation_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    cli.main(["do it", "--escalate"])
    cli.main(["do it", "--escalate", "--interactive"])

    # Escalation lines are Certo's notices, printed once through on_notice
    # (live 2026-10-22: with on_progress too, each line printed twice).
    assert "on_progress" not in calls[0]
    assert callable(calls[0]["on_notice"])
    assert calls[0]["on_escalate"] is None
    assert calls[1]["on_escalate"] is cli._confirm_escalation


def _settings_without_a_model(monkeypatch, tmp_path, **extra):
    """The real load_config, with no CERTO_LLM_* anywhere: no variable, no
    .env in the folder, no user settings file. Only the model files."""
    from model_file_helpers import model_file_config

    for name in list(os.environ):
        if name.startswith(("CERTO_", "LLM_")):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("CERTO_WORKSPACE", str(tmp_path / "project"))
    for field, path in model_file_config(tmp_path, _ESCALATION_CATALOG).items():
        if path:
            monkeypatch.setenv(f"CERTO_{field.upper()}", path)
    for name, value in extra.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize(
    ("argv", "env"),
    [
        (["do it", "--escalate"], {}),
        (["--auto-model", "do it"], {}),
        (["do it"], {"CERTO_MODEL_SELECTION": "escalate"}),
    ],
)
def test_model_files_need_no_certo_llm_model(monkeypatch, tmp_path, argv, env):
    _settings_without_a_model(monkeypatch, tmp_path, **env)
    calls: list = []
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    assert cli.main(argv) == 0
    assert len(calls) == 1
    assert calls[0]["cfg"].model == ""  # the model files pick every model


def test_a_plain_run_still_needs_certo_llm_model(monkeypatch, tmp_path, capsys):
    _settings_without_a_model(monkeypatch, tmp_path)
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["do it"]) == 1
    assert "CERTO_LLM_MODEL is required" in capsys.readouterr().err


@pytest.mark.parametrize(("answer", "climbs"), [("", True), ("y", True), ("n", False)])
def test_the_escalation_prompt(monkeypatch, answer, climbs):
    monkeypatch.setattr("builtins.input", lambda prompt: answer)
    assert cli._confirm_escalation("Try mid next?") is climbs


def test_an_escalation_run_prints_one_line_per_rung(monkeypatch, tmp_path, capsys):
    from certo.escalation import RungResult
    from certo.run_summary import RunSummary

    def fake(task, **kwargs):
        result = _fake_result([_FakeMessage("done")])
        result.outcome = replace(
            result.outcome,
            run_summary=RunSummary(duration_seconds=1.0),
            rungs=(
                RungResult(1, "local", "ollama/q", "no_progress", 1, 60.0, RunSummary(60.0)),
                RungResult(2, "mid", "openai/m", "verified", 0, 30.0, RunSummary(30.0)),
            ),
            final_rung=2,
        )
        return result

    monkeypatch.setattr(cli, "load_config", lambda: _escalation_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", fake)

    assert cli.main(["do it", "--escalate"]) == 0
    out = capsys.readouterr().out
    assert "  Rungs:" in out
    assert (
        "    1. local (ollama/q, effort default): no_progress, 1 fix attempt, 1m 00s, 0 tokens, "
        "$0.0000" in out
    )
    assert "  Final result from rung 2 (mid)." in out


@pytest.mark.parametrize(("flag", "expected"), [([], 0), (["--require-verification"], 1)])
def test_unchanged_exits_like_inconclusive(monkeypatch, capsys, flag, expected):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(
        cli, "run_task", lambda task, **_kw: _fake_result(verification_state="unchanged")
    )

    assert cli.main(["do something", *flag]) == expected
    assert "Verification: unchanged" in capsys.readouterr().out


def test_a_finished_run_is_recorded_with_its_model_and_verdict(monkeypatch, recorded_runs):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(
        cli, "run_task", lambda *a, **k: _fake_result(verification_state="verified")
    )

    assert cli.main(["Build a CLI todo app\nwith tests"]) == 0

    (entry,) = recorded_runs
    assert entry.ended == "verified"
    assert entry.models == ["openai/gpt-4o (effort default)"]
    assert entry.task.startswith("Build a CLI todo app")


def test_an_interrupted_run_is_recorded_too(monkeypatch, recorded_runs):
    def _interrupt(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _interrupt)

    assert cli.main(["do something"]) == 130
    assert [e.ended for e in recorded_runs] == ["interrupted"]


@pytest.mark.parametrize(
    ("error", "code", "ended"),
    [(KeyboardInterrupt(), 130, "interrupted"), (RuntimeError("boom"), 1, "error: boom")],
)
def test_a_run_that_stopped_early_records_what_it_used(
    monkeypatch, recorded_runs, error, code, ended
):
    from certo.run_summary import RunSummary

    # As the runner does: the usage up to the stop travels on the exception.
    error.run_summary = RunSummary(duration_seconds=41.0)

    def _stop(*a, **k):
        raise error

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _stop)

    assert cli.main(["do something"]) == code
    (entry,) = recorded_runs
    assert entry.ended == ended
    assert entry.summary is error.run_summary


def test_no_run_is_recorded_when_saving_state_is_off(monkeypatch, recorded_runs, written_reports):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(save_state=False))
    monkeypatch.setattr(cli, "run_task", lambda *a, **k: _fake_result())

    assert cli.main(["do something"]) == 0
    assert recorded_runs == []
    assert written_reports == []


def test_a_run_writes_its_report_and_runs_md_links_it(
    monkeypatch, capsys, recorded_runs, written_reports
):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", lambda *a, **k: _fake_result())

    assert cli.main(["do something"]) == 0
    ((result, path),) = written_reports
    assert (result["task"], result["verdict"]) == ("do something", "verified")
    (entry,) = recorded_runs
    assert entry.report.startswith("reports/") and path.endswith(entry.report)
    assert f"Report: {os.path.relpath(path)}" in capsys.readouterr().out


def test_certos_notices_are_printed_and_kept_in_the_result(monkeypatch, capsys, written_reports):
    def _run(*a, on_notice, **k):
        on_notice("Certo: the step limit is near.")
        return _fake_result()

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _run)

    assert cli.main(["do something"]) == 0
    assert "Certo: the step limit is near." in capsys.readouterr().out
    ((result, _path),) = written_reports
    assert result["notices"] == ["Certo: the step limit is near."]


def test_an_interrupted_run_still_gets_its_report(monkeypatch, written_reports):
    def _stop(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", _stop)

    assert cli.main(["do something"]) == 130
    ((result, _path),) = written_reports
    assert (result["verdict"], result["error"]) == (None, "interrupted")


def test_a_report_that_cant_be_written_never_fails_the_run(monkeypatch, capsys):
    def _fail(workspace, result, started_at):
        raise OSError("read-only file system")

    monkeypatch.setattr(cli, "write_report", _fail)
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", lambda *a, **k: _fake_result())

    assert cli.main(["do something"]) == 0
    captured = capsys.readouterr()
    assert "couldn't write the run report (read-only file system)" in captured.err
    assert "Report:" not in captured.out


def test_a_history_write_that_fails_never_fails_the_run(monkeypatch, capsys):
    def _fail(workspace, entry):
        raise OSError("read-only file system")

    monkeypatch.setattr(cli, "append_run", _fail)
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(cli, "run_task", lambda *a, **k: _fake_result())

    assert cli.main(["do something"]) == 0
    assert "couldn't add this run to .certo/RUNS.md" in capsys.readouterr().err


def _builds_a_readme(cfg_holder):
    def _fake_run_task(task, cfg=None, **_):
        Path(cfg.workspace, "README.md").write_text("# App\n")
        cfg_holder.append(cfg)
        summary = RunSummary(duration_seconds=1.0, models=(ModelUsage(model="openai/gpt-4o"),))
        return TaskResult([], replace(_fake_result().outcome, run_summary=summary))

    return _fake_run_task


def test_a_project_certo_created_gets_the_model_note_in_its_readme(monkeypatch, tmp_path):
    cfgs = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _builds_a_readme(cfgs))

    assert cli.main(["build an app", "--project", "app"]) == 0

    text = (tmp_path / "app" / "README.md").read_text()
    assert "<!-- certo:models -->" in text
    assert "using `openai/gpt-4o`." in text


def test_a_folder_certo_did_not_create_keeps_its_readme(monkeypatch, tmp_path):
    (tmp_path / "mine").mkdir()
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir=str(tmp_path)))
    monkeypatch.setattr(cli, "run_task", _builds_a_readme([]))

    assert cli.main(["build an app", "--project", "mine"]) == 0

    assert (tmp_path / "mine" / "README.md").read_text() == "# App\n"


def test_a_run_says_when_a_third_party_skill_replaces_an_official_one(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    skills = tmp_path / "xdg" / "certo" / "skills"
    skills.mkdir(parents=True)
    (skills / "pytest-conventions.md").write_text(
        "---\nname: pytest-conventions\ntriggers:\n  - pytest\n---\nMine.\n"
    )
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path)))
    monkeypatch.setattr(
        cli, "run_task", lambda *a, **k: _fake_result(verification_state="verified")
    )

    assert cli.main(["do it"]) == 0
    assert (
        "Certo: your global skill 'pytest-conventions' replaces the official one."
        in capsys.readouterr().out
    )


# --- certo --milestones --------------------------------------------------------

_MILESTONE_TASK = """A todo app.

## Milestone 1: storage
Save items.
```acceptance
[{"kind": "file_exists", "path": "todo.py"}]
```

## Milestone 2: due dates
Add due dates.
"""


def _milestone_file(tmp_path, text=_MILESTONE_TASK):
    path = tmp_path / "task.md"
    path.write_text(text)
    return str(path)


def _milestone_run_task(calls, verdicts, summary=None):
    """A fake run_task giving each call the next verdict in `verdicts`."""
    states = iter(verdicts)

    def fake(task, **kwargs):
        calls.append({"task": task, **kwargs})
        result = _fake_result([_FakeMessage("done")], verification_state=next(states))
        if summary is not None:
            result.outcome = replace(result.outcome, run_summary=summary)
        return result

    return fake


def _saved_milestones(tmp_path, verdicts, current=None):
    """A milestone plan started from task.md and saved in tmp_path/project."""
    from certo.milestones import MilestoneState, save_state
    from certo.project_state import ensure_state_dir

    path = _milestone_file(tmp_path)
    state = MilestoneState.from_text(_MILESTONE_TASK.strip(), path)
    state.verdicts.update(verdicts)
    state.current = current
    workspace = tmp_path / "project"
    ensure_state_dir(str(workspace))
    save_state(str(workspace), state)
    return workspace, state.plan


def _milestone_cfg(tmp_path, **overrides):
    return _cfg(workspace=str(tmp_path / "project"), checkpoints=False, **overrides)


def test_milestones_run_one_at_a_time_with_their_checks_adding_up(monkeypatch, tmp_path, capsys):
    from certo.milestones import load_state

    calls: list = []
    usage = RunSummary(5.0, (ModelUsage("openai/gpt-4o", 100, 10, cost=0.01),))
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(
        cli, "run_task", _milestone_run_task(calls, ["verified", "verified"], usage)
    )

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0

    assert len(calls) == 2
    assert "milestone 1 of 2: storage" in calls[0]["task"]
    assert "milestone 2 of 2: due dates" in calls[1]["task"]
    assert all(call["resume_from"] is None and call["save_state"] for call in calls)
    assert [c.path for c in calls[0]["acceptance_checks"]] == ["todo.py"]
    assert [c.path for c in calls[1]["acceptance_checks"]] == ["todo.py"]
    state = load_state(str(tmp_path / "project"))
    assert state.verdicts == {1: "verified", 2: "verified"}
    out = capsys.readouterr().out
    assert "Milestones: 2, each verified before the next starts" in out
    assert "1. storage: verified\n  2. due dates: verified" in out
    assert "Total running time: 10.0s" in out  # both milestones' summaries
    assert "Verification: verified" in out


_PLANNED = "## Milestone 1: Record\nAdd ledger.py.\n\n## Milestone 2: Totals\nAdd totals.\n"


def _fake_planner(monkeypatch, answer=_PLANNED):
    """--make-milestones with the planner's answer given, no model called."""
    from certo import milestone_planner

    real = milestone_planner.plan_milestones

    def fake(task, cfg, complete=None, *, count=None):
        asked.append(count)
        return real(task, cfg, lambda c, p: (answer, 0.001), count=count)

    asked: list = []

    monkeypatch.setattr(milestone_planner, "plan_milestones", fake)
    return asked


def test_make_milestones_saves_the_plan_and_runs_it_in_milestones(monkeypatch, tmp_path, capsys):
    from certo.milestones import load_state

    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))
    _fake_planner(monkeypatch)

    assert cli.main(["--make-milestones", "Build a ledger"]) == 0
    plan = tmp_path / "project" / ".certo" / "milestones.md"
    assert plan.read_text() == "Build a ledger\n\n" + _PLANNED
    assert len(calls) == 2
    assert "milestone 1 of 2: Record" in calls[0]["task"]
    assert calls[1]["task"].startswith("Build a ledger")  # every milestone gets the task
    assert load_state(str(tmp_path / "project")).source == str(plan)
    out = capsys.readouterr().out
    assert "Plan: 2 milestones, written by openai/gpt-4o" in out
    assert "  1. Record\n  2. Totals\n" in out
    assert f"certo --milestones {shlex.quote(str(plan))}" in out


def test_make_milestones_runs_a_small_task_as_one(monkeypatch, tmp_path, capsys):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))
    _fake_planner(monkeypatch, "ONE MILESTONE")

    assert cli.main(["--make-milestones", "Add a --version flag"]) == 0
    assert [c["task"] for c in calls] == ["Add a --version flag"]
    assert "The task runs as one, as it is." in capsys.readouterr().out
    assert not (tmp_path / "project" / ".certo" / "milestones.md").exists()


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--make-milestones", "--resume"], "can't be combined with --resume"),
        (["--make-milestones", "--from-milestone", "2", "x"], "can't be combined with --from"),
    ],
)
def test_make_milestones_is_refused_with_resume_or_from_milestone(
    monkeypatch, tmp_path, capsys, argv, message
):
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)
    assert cli.main(argv) == 1
    assert message in capsys.readouterr().err


def test_make_milestones_is_refused_for_a_task_already_in_milestones(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)
    assert cli.main(["--make-milestones", _milestone_file(tmp_path)]) == 1
    assert "already written in milestones" in capsys.readouterr().err


@pytest.mark.parametrize("other", ["--milestones", "--no-milestones"])
def test_make_milestones_and_the_other_milestone_flags_exclude_each_other(
    monkeypatch, capsys, other
):
    monkeypatch.setattr(cli, "run_task", _fail_if_called)
    with pytest.raises(SystemExit):
        cli.main(["--make-milestones", other, "x"])
    assert "not allowed with argument" in capsys.readouterr().err


def test_interactive_make_milestones_can_stop_before_the_first(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path, interactive=True))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)
    monkeypatch.setattr("builtins.input", lambda prompt="": "3")
    _fake_planner(monkeypatch)

    assert cli.main(["--make-milestones", "Build a ledger"]) == 0
    assert "Stopped before the first milestone. The plan is kept." in capsys.readouterr().out
    assert (tmp_path / "project" / ".certo" / "milestones.md").exists()


def test_interactive_make_milestones_runs_the_plan_as_the_user_edited_it(monkeypatch, tmp_path):
    calls: list = []
    plan = tmp_path / "project" / ".certo" / "milestones.md"
    answers = iter(["2", "edited", "1", "", ""])  # then Enter between milestones

    def answer(prompt=""):
        reply = next(answers)
        if reply == "edited":  # the user edits the file, then presses Enter
            plan.write_text(plan.read_text() + "\n## Milestone 3: Export\nAdd CSV export.\n")
            return ""
        return reply

    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path, interactive=True))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"] * 3))
    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr(cli, "_prompt_for_continuation", lambda narrative: None)
    _fake_planner(monkeypatch)

    assert cli.main(["--make-milestones", "Build a ledger"]) == 0
    assert len(calls) == 3
    assert "milestone 3 of 3: Export" in calls[2]["task"]


def test_the_next_milestone_gets_what_the_last_one_left(monkeypatch, tmp_path):
    calls: list = []
    finish = _FakeMessage("Built todo.py.")
    finish.role, finish.name = "tool", "finish"

    def fake(task, **kwargs):
        calls.append(task)
        (tmp_path / "project" / "todo.py").write_text("items = []\n")
        return _fake_result([finish])

    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", fake)

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0

    assert "What milestone" not in calls[0]
    assert "## What milestone 1 left" in calls[1]
    assert "- todo.py (1 line)" in calls[1]
    assert "Built todo.py." in calls[1]


def test_milestones_stop_at_the_first_that_is_not_verified(monkeypatch, tmp_path, capsys):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["retry_exhausted"]))

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 1

    assert len(calls) == 1
    out = capsys.readouterr().out
    assert "1. storage: retry_exhausted\n  2. due dates: not started" in out
    assert "Verification: retry_exhausted" in out
    assert "Continue with: certo --resume" in out


def _timing_out_run_task(calls, verdicts, tmp_path, write=True):
    """Like _milestone_run_task, and each call writes a file (when `write`)."""
    states = iter(verdicts)

    def fake(task, **kwargs):
        calls.append(task)
        if write:
            (tmp_path / "project" / f"work{len(calls)}.py").write_text("x = 1\n")
        state = next(states)
        notes = ["The agent's own task list still had unfinished item(s): 'gates'."]
        return _fake_result(
            [_FakeMessage("done")],
            verification_state=state,
            limitations=notes if state == "budget_exhausted" else (),
        )

    return fake


def test_a_milestone_out_of_time_after_changing_files_goes_on_in_a_fresh_conversation(
    monkeypatch, tmp_path, capsys
):
    # Live 2026-11-11 (a user's milestone project, M5): 30 minutes of real work, 3 of 4
    # items done, and the whole sequence stopped.
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(
        cli,
        "run_task",
        _timing_out_run_task(calls, ["budget_exhausted", "verified", "verified"], tmp_path),
    )

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0

    assert len(calls) == 3
    assert "milestone 1 of 2: storage" in calls[1]
    assert "ran out of its time (30 minutes)" in calls[1]
    assert "- The agent's own task list still had unfinished item(s): 'gates'." in calls[1]
    assert "ran out of its time" not in calls[2]
    out = capsys.readouterr().out
    assert "it goes on in a fresh conversation (1 of 1, CERTO_MILESTONE_TIME_RETRIES)" in out
    assert "1. storage: verified\n  2. due dates: verified" in out


@pytest.mark.parametrize(
    ("verdicts", "write", "retries", "runs"),
    [
        (["budget_exhausted", "budget_exhausted"], True, 1, 2),  # one more go only
        (["budget_exhausted"], False, 1, 1),  # no file changed: no progress
        (["budget_exhausted"], True, 0, 1),  # turned off
        (["cost_exhausted"], True, 1, 1),  # a cost limit is the user's to raise
    ],
    ids=["once", "no-change", "off", "cost"],
)
def test_a_milestone_out_of_time_stops_when_it_may_not_go_on(
    monkeypatch, tmp_path, verdicts, write, retries, runs
):
    calls: list = []
    monkeypatch.setattr(
        cli, "load_config", lambda: _milestone_cfg(tmp_path, milestone_time_retries=retries)
    )
    monkeypatch.setattr(cli, "run_task", _timing_out_run_task(calls, verdicts, tmp_path, write))

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 1

    assert len(calls) == runs


def test_max_time_gives_each_milestone_its_minutes(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(
        cli,
        "run_task",
        _timing_out_run_task(calls, ["budget_exhausted", "verified", "verified"], tmp_path),
    )

    assert cli.main(["--milestones", _milestone_file(tmp_path), "--max-time", "90"]) == 0

    assert "ran out of its time (90 minutes)" in calls[1]


def test_resume_continues_the_first_milestone_not_verified(monkeypatch, tmp_path):
    from certo.milestones import milestone_task

    workspace, plan = _saved_milestones(tmp_path, {1: "verified", 2: "retry_exhausted"}, 2)
    # Milestone 2 was given a handover the new session can't rebuild.
    _saved_run(workspace, task=milestone_task(plan, 2, "## What milestone 1 left\n\nDone."))
    (workspace / "todo.py").write_text("items = []\n")
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))

    assert cli.main(["--resume", "use sqlite"]) == 0

    assert len(calls) == 1
    assert "## Now: milestone 2 of 2" in calls[0]["task"]
    assert calls[0]["resume_from"].verdict == "retry_exhausted"
    assert calls[0]["resume_instruction"] == "use sqlite"


def test_only_the_resumed_milestone_is_marked_resumed_in_runs_md(
    monkeypatch, tmp_path, recorded_runs
):
    from certo.milestones import milestone_task

    workspace, plan = _saved_milestones(tmp_path, {1: "retry_exhausted"}, 1)
    _saved_run(workspace, task=milestone_task(plan, 1))
    (workspace / "todo.py").write_text("items = []\n")
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))

    assert cli.main(["--resume"]) == 0

    assert [entry.resumed for entry in recorded_runs] == [True, False]


def test_resume_starts_a_milestone_afresh_when_the_saved_run_was_another(monkeypatch, tmp_path):
    from certo.milestones import milestone_task

    # Milestone 1 was verified, then the run stopped before milestone 2 began.
    workspace, plan = _saved_milestones(tmp_path, {1: "verified"}, 1)
    _saved_run(workspace, task=milestone_task(plan, 1), verdict="verified")
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))

    assert cli.main(["--resume", "use sqlite"]) == 0

    assert calls[0]["resume_from"] is None
    assert calls[0]["task"].startswith(milestone_task(plan, 2))
    assert calls[0]["task"].endswith("Additional instruction from the user:\nuse sqlite")


def test_resume_when_every_milestone_is_verified_runs_nothing(monkeypatch, tmp_path, capsys):
    _saved_milestones(tmp_path, {1: "verified", 2: "verified"})
    (tmp_path / "task.md").unlink()  # not needed: nothing is left to run
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--resume"]) == 0
    assert "All 2 milestones here are already 'verified'" in capsys.readouterr().out


def test_a_new_task_forgets_the_old_milestones(monkeypatch, tmp_path):
    from certo.milestones import load_state

    workspace, _ = _saved_milestones(tmp_path, {})
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))

    assert cli.main(["something else"]) == 0
    assert load_state(str(workspace)) is None


def test_resume_after_a_new_plan_of_a_file_ending_in_a_newline(monkeypatch, tmp_path, capsys):
    # Until 0.2.3 a new plan saved the fingerprint of the raw file and a
    # resume compared the stripped one: every resume read the file as edited.
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "stuck"]))
    path = _milestone_file(tmp_path, _MILESTONE_TASK.strip() + "\n")
    assert cli.main(["--milestones", path]) == 1

    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))
    assert cli.main(["--resume"]) == 0
    assert "## Now: milestone 2 of 2" in calls[-1]["task"]
    assert "changed since" not in capsys.readouterr().err


def test_running_the_milestones_file_again_goes_on_from_where_it_stopped(
    monkeypatch, tmp_path, capsys
):
    # Live 2026-11-10: the file run again started over from milestone 1 and
    # wiped the verdicts of the three verified ones.
    from certo.milestones import load_state, milestone_task

    workspace, plan = _saved_milestones(tmp_path, {1: "verified", 2: "stuck"}, 2)
    _saved_run(workspace, task=milestone_task(plan, 2), verdict="stuck")
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))

    assert cli.main(["--milestones", str(tmp_path / "task.md")]) == 0

    assert len(calls) == 1
    assert "## Now: milestone 2 of 2" in calls[0]["task"]
    assert calls[0]["resume_from"] is None  # a fresh conversation...
    assert "An earlier try at this milestone didn't pass" in calls[0]["task"]  # ...told why
    out = capsys.readouterr().out
    assert (
        "Milestones: 1 of 2 already verified here (.certo/milestones.json); starting at 2: "
        "due dates. To start again: --from-milestone 1." in out
    )
    assert load_state(str(workspace)).verdicts == {1: "verified", 2: "verified"}


def test_from_milestone_1_starts_again(monkeypatch, tmp_path, capsys):
    _saved_milestones(tmp_path, {1: "verified", 2: "verified"})
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))

    assert cli.main(["--milestones", str(tmp_path / "task.md"), "--from-milestone", "1"]) == 0
    assert len(calls) == 2
    assert "Milestones: starting at 1 of 2, as asked." in capsys.readouterr().out


def test_from_milestone_skips_the_earlier_ones_and_a_resume_keeps_it(monkeypatch, tmp_path, capsys):
    from certo.milestones import load_state, status_lines

    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["stuck"]))
    path = _milestone_file(tmp_path)

    assert cli.main(["--milestones", path, "--from-milestone", "2"]) == 1
    assert "## Now: milestone 2 of 2" in calls[0]["task"]
    workspace = str(tmp_path / "project")
    assert load_state(workspace).start == 2
    assert "1. storage: skipped (--from-milestone)" in status_lines(workspace)

    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))
    assert cli.main(["--resume"]) == 0
    assert "## Now: milestone 2 of 2" in calls[-1]["task"]  # not back to 1


def test_all_milestones_verified_runs_nothing_and_says_how_to_redo(monkeypatch, tmp_path, capsys):
    _saved_milestones(tmp_path, {1: "verified", 2: "verified"})
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--milestones", str(tmp_path / "task.md")]) == 0
    out = capsys.readouterr().out
    assert "milestones of" in out and "To run them again: --from-milestone 1." in out


def test_an_edited_milestones_file_starts_from_the_first(monkeypatch, tmp_path, capsys):
    _saved_milestones(tmp_path, {1: "verified"})
    (tmp_path / "task.md").write_text(_MILESTONE_TASK + "\nOne more line.\n")
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))

    assert cli.main(["--milestones", str(tmp_path / "task.md")]) == 0
    assert len(calls) == 2
    assert "the task file changed since its last run here" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--from-milestone", "3"], "--from-milestone must be between 1 and 2"),
        (["--from-milestone", "0"], "--from-milestone must be between 1 and 2"),
    ],
)
def test_a_bad_from_milestone_is_refused(monkeypatch, tmp_path, capsys, argv, message):
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)
    assert cli.main(["--milestones", _milestone_file(tmp_path), *argv]) == 1
    assert message in capsys.readouterr().err


def test_from_milestone_needs_a_milestones_file(monkeypatch, tmp_path, capsys):
    _saved_milestones(tmp_path, {1: "verified"})
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)
    assert cli.main(["--resume", "--from-milestone", "2"]) == 1
    assert "--from-milestone needs a task file in milestones" in capsys.readouterr().err


def test_a_task_file_without_milestones_is_refused(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--milestones", _milestone_file(tmp_path, "Just a task.")]) == 1
    assert "no milestone found" in capsys.readouterr().err


def test_milestones_climb_a_ladder_each_from_its_first_rung(monkeypatch, tmp_path):
    from model_file_helpers import model_file_config

    calls: list = []
    monkeypatch.setattr(
        cli,
        "load_config",
        lambda: _milestone_cfg(tmp_path, **model_file_config(tmp_path, _ESCALATION_CATALOG)),
    )
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))

    assert cli.main(["--milestones", "--escalate", _milestone_file(tmp_path)]) == 0

    # One escalation per milestone: run_task starts each on the ladder's rung 1.
    assert [call["ladder"].name for call in calls] == ["default", "default"]
    assert all(call["resume_from"] is None for call in calls)


def test_milestones_print_each_milestones_rungs_under_its_verdict(monkeypatch, tmp_path, capsys):
    from certo.escalation import RungResult
    from certo.run_summary import RunSummary
    from model_file_helpers import model_file_config

    rungs = iter(
        [
            (
                RungResult(1, "local", "ollama/q", "no_progress", 1, 60.0, RunSummary(60.0)),
                RungResult(2, "mid", "openai/m", "verified", 0, 30.0, RunSummary(30.0)),
            ),
            (RungResult(1, "local", "ollama/q", "verified", 0, 20.0, RunSummary(20.0)),),
        ]
    )
    calls: list = []
    run_one = _milestone_run_task(calls, ["verified", "verified"])

    def fake(task, **kwargs):
        result = run_one(task, **kwargs)
        ran = next(rungs)
        result.outcome = replace(result.outcome, rungs=ran, final_rung=ran[-1].number)
        return result

    monkeypatch.setattr(
        cli,
        "load_config",
        lambda: _milestone_cfg(tmp_path, **model_file_config(tmp_path, _ESCALATION_CATALOG)),
    )
    monkeypatch.setattr(cli, "run_task", fake)

    assert cli.main(["--milestones", "--escalate", _milestone_file(tmp_path)]) == 0

    out = capsys.readouterr().out
    first, second = out.split("Milestone 1 of 2: verified")[1].split("Milestone 2 of 2: verified")
    assert "  Final result from rung 2 (mid)." in first
    assert "  Final result from rung 1 (local)." in second.split("Milestones:")[0]
    # The end of the run covers every milestone: no rung list of the last one alone.
    assert "Rungs:" not in out.split("Milestones:")[-1]
    assert out.count("Rungs:") == 2


def test_milestones_pass_independent_tests_on_to_each_milestone(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))

    argv = ["--milestones", "--independent-tests-strict", _milestone_file(tmp_path)]
    assert cli.main(argv) == 0

    assert len(calls) == 2
    assert all(c["cfg"].independent_tests and c["cfg"].independent_tests_strict for c in calls)


def test_resume_with_escalate_restarts_the_milestone_on_the_first_rung(monkeypatch, tmp_path):
    from model_file_helpers import model_file_config

    from certo.milestones import milestone_task

    workspace, plan = _saved_milestones(tmp_path, {1: "verified", 2: "retry_exhausted"}, 2)
    _saved_run(workspace, task=milestone_task(plan, 2))
    calls: list = []
    monkeypatch.setattr(
        cli,
        "load_config",
        lambda: _milestone_cfg(tmp_path, **model_file_config(tmp_path, _ESCALATION_CATALOG)),
    )
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))

    assert cli.main(["--resume", "use sqlite", "--escalate"]) == 0

    assert len(calls) == 1
    assert calls[0]["resume_from"] is None  # a fresh conversation on rung 1
    assert calls[0]["ladder"].name == "default"
    text = calls[0]["task"]
    assert text.startswith(milestone_task(plan, 2))
    assert "An earlier try at this milestone didn't pass" in text
    assert "verdict `retry_exhausted`" in text
    assert text.endswith("Additional instruction from the user:\nuse sqlite")


def test_resume_with_milestones_and_no_plan_is_an_error(monkeypatch, tmp_path, capsys):
    (tmp_path / "project").mkdir()
    _saved_run(tmp_path / "project")
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--milestones", "--resume"]) == 1
    assert "no milestones to resume" in capsys.readouterr().err


def test_resume_refuses_an_edited_task_file(monkeypatch, tmp_path, capsys):
    _saved_milestones(tmp_path, {1: "verified"})
    (tmp_path / "task.md").write_text(_MILESTONE_TASK + "\nMore.\n")
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--resume"]) == 1
    assert "changed since its milestones started" in capsys.readouterr().err


def test_milestones_need_a_task_file(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _fail_if_called)

    assert cli.main(["--milestones", "## Milestone 1: a\nDo it."]) == 1
    assert "--milestones needs a task file" in capsys.readouterr().err


def test_json_prints_only_the_result_on_stdout(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    monkeypatch.setattr(
        cli,
        "run_task",
        lambda task, **_kw: (print("agent chatter"), _fake_result([_FakeMessage("done")]))[1],
    )
    assert cli.main(["do it", "--json"]) == 0
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["result_version"] == 1
    assert result["task"] == "do it"
    assert result["verdict"] == "verified"
    assert "agent chatter" in captured.err
    assert "Verification: verified" in captured.err
    assert "key" not in captured.out.replace("cache_read_tokens", "")


def test_json_reports_an_error_that_stops_the_run(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())

    def fail(task, **_kw):
        raise RuntimeError("provider down")

    monkeypatch.setattr(cli, "run_task", fail)
    assert cli.main(["do it", "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["verdict"] is None
    assert result["error"] == "provider down"


def test_json_prints_nothing_on_stdout_when_the_run_is_refused(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _cfg())
    assert cli.main(["do it", "--json", "--agents-md", "x"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--agents-md requires --project" in captured.err


def test_a_far_project_is_shown_by_its_full_path_not_a_long_relative_one(tmp_path, monkeypatch):
    # From deep in the temp folder, the filesystem root is a short full
    # path and a long `../..` chain.
    root = tmp_path.anchor
    (tmp_path / "here" / "proj").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "here")

    assert cli._short_path(str(tmp_path / "here" / "proj")) == "proj"
    assert cli._short_path(".") == "."
    assert cli._short_path(root) == root


def test_the_checkpoints_hint_names_a_far_project_by_its_full_path(tmp_path, monkeypatch):
    import certo.checkpoints as checkpoints

    root = tmp_path.anchor
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(checkpoints, "git_available", lambda: True)
    monkeypatch.setattr(checkpoints, "list_checkpoints", lambda _w: [object(), object()])

    hint = cli._checkpoints_hint(root)
    root = shlex.quote(root)  # 'C:\\' on Windows

    assert hint == (
        f"Checkpoints: 2 (list them: certo checkpoints {root}; go back to one: certo rollback N {root})"
    )


def test_a_run_gets_one_progress_line_that_names_the_milestone_and_counts_earlier_costs(
    monkeypatch, tmp_path
):
    seen: list = []
    usage = RunSummary(5.0, (ModelUsage("openai/gpt-4o", 100, 10, cost=0.01),))
    fake = _milestone_run_task([], ["verified", "verified"], usage)

    def run_task(task, **kwargs):
        progress = kwargs["run_progress"]
        seen.append((progress, progress.where, progress.cost_before))
        return fake(task, **kwargs)

    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", run_task)

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0

    assert seen[0][0] is seen[1][0]  # one line for the whole run
    assert [(where, cost) for _p, where, cost in seen] == [
        ("milestone 1 of 2", 0.0),
        ("milestone 2 of 2", 0.01),
    ]
    assert seen[0][0].every_seconds == 120


def test_progress_seconds_zero_turns_the_line_off(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(
        cli, "load_config", lambda: replace(_milestone_cfg(tmp_path), progress_seconds=0)
    )
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0

    assert [call["run_progress"] for call in calls] == [None, None]


# --- the project root, named after the task (project_root.py) -----------------


def _capture_run(monkeypatch, calls):
    def _fake_run_task(task, cfg=None, project=None, **_kw):
        calls["cfg"] = cfg
        calls["project"] = project
        return _fake_result()

    monkeypatch.setattr(cli, "run_task", _fake_run_task)
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(projects_dir="./projects"))


def test_in_a_workspace_a_task_gets_a_project_named_after_it(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "projects" / "mazeman").mkdir(parents=True)
    (tmp_path / "projects" / "mazeman" / "package.json").write_text("{}")
    (tmp_path / "tasks").mkdir()
    (tmp_path / "tasks" / "wordle.md").write_text("# Wordle\n\nA terminal Wordle game.")
    calls = {}
    _capture_run(monkeypatch, calls)

    assert cli.main(["tasks/wordle.md"]) == 0

    assert calls["project"] == "wordle"
    assert os.path.realpath(calls["cfg"].workspace) == os.path.realpath(
        tmp_path / "projects" / "wordle"
    )
    out = capsys.readouterr().out
    where = os.path.join("projects", "wordle")
    assert f"Project: {where}, named after the task." in out


def test_a_task_whose_folder_exists_gets_a_new_one(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "projects" / "tower-hanoi").mkdir(parents=True)
    calls = {}
    _capture_run(monkeypatch, calls)

    assert cli.main(["# Tower of Hanoi\nIn the terminal."]) == 0

    assert calls["project"] == "tower-hanoi-2"
    out = capsys.readouterr().out
    old = os.path.join("projects", "tower-hanoi")
    assert f"{old} already exists; --project tower-hanoi works on it instead." in out


@pytest.mark.parametrize(
    ("argv", "setup"),
    [
        (["do something", "--project", "mine"], "workspace"),  # a project given
        (["do something"], "project"),  # the folder is a project itself
        (["do something"], "no-projects"),  # not a Certo workspace
    ],
)
def test_otherwise_the_folder_stays_as_it_was(monkeypatch, tmp_path, argv, setup):
    monkeypatch.chdir(tmp_path)
    if setup != "no-projects":
        (tmp_path / "projects").mkdir()
    if setup == "project":
        (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    calls = {}
    _capture_run(monkeypatch, calls)

    assert cli.main(argv) == 0

    expected = "mine" if "--project" in argv else None
    assert calls["project"] == expected
    if expected is None:
        assert calls["cfg"].workspace == "."


# --- a task file written in milestones runs in milestones without the flag ------


def test_a_file_written_in_milestones_runs_in_milestones(monkeypatch, tmp_path, capsys):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))
    path = _milestone_file(tmp_path)

    assert cli.main([path]) == 0

    assert len(calls) == 2
    assert "milestone 1 of 2: storage" in calls[0]["task"]
    out = capsys.readouterr().out
    assert (
        f"Certo: {path} is written in 2 milestones, so it runs milestone by milestone "
        "(--no-milestones runs it as one task)."
    ) in out


def test_no_milestones_sends_the_file_whole(monkeypatch, tmp_path, capsys):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))

    assert cli.main(["--no-milestones", _milestone_file(tmp_path)]) == 0

    assert len(calls) == 1
    assert "## Milestone 2: due dates" in calls[0]["task"]  # sent as written
    assert "is written in" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "text",
    [
        "A todo app.\n\n## Milestone 1: storage\nSave items.\n",  # one heading
        "## Milestone 2: b\nx\n\n## Milestone 1: a\ny\n",  # out of order
        "Example:\n```\n## Milestone 1: a\n## Milestone 2: b\n```\n",  # in a code block
    ],
)
def test_other_files_run_as_one_task(monkeypatch, tmp_path, text):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))

    assert cli.main([_milestone_file(tmp_path, text)]) == 0

    assert len(calls) == 1


def test_text_with_milestone_headings_runs_as_one_task(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"]))

    assert cli.main([_MILESTONE_TASK]) == 0  # text, not a file

    assert len(calls) == 1


def test_a_broken_milestone_file_is_refused_with_the_way_out(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", lambda *a, **k: pytest.fail("no run expected"))
    broken = "## Milestone 1: a\nx\n```acceptance\nnot json\n```\n\n## Milestone 2: b\ny\n"

    assert cli.main([_milestone_file(tmp_path, broken)]) == 1

    err = capsys.readouterr().err
    assert "milestone 1" in err
    assert "--no-milestones sends it as one task" in err


def test_milestones_and_no_milestones_together_are_refused(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--milestones", "--no-milestones", "task.md"])
    assert "not allowed with argument" in capsys.readouterr().err


def test_interactive_asks_between_milestones_and_passes_a_note_on(monkeypatch, tmp_path, capsys):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path, interactive=True))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))
    prompts: list[str] = []
    monkeypatch.setattr(
        "builtins.input", lambda prompt="": prompts.append(prompt) or "keep dates as text"
    )

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0

    assert len(prompts) == 1  # after milestone 1 only: nothing follows milestone 2
    assert "Milestone 1 of 2 is verified. Next: milestone 2, due dates." in prompts[0]
    assert "A note from the user for this milestone:\nkeep dates as text" in calls[1]["task"]
    assert "A note from the user" not in calls[0]["task"]


def test_interactive_enter_goes_on_without_a_note(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path, interactive=True))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))
    monkeypatch.setattr("builtins.input", lambda prompt="": "")

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0
    assert len(calls) == 2
    assert "A note from the user" not in calls[1]["task"]


def test_interactive_s_stops_between_milestones_and_keeps_the_rest(monkeypatch, tmp_path, capsys):
    from certo.milestones import load_state

    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path, interactive=True))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))
    monkeypatch.setattr("builtins.input", lambda prompt="": "s")

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0

    assert len(calls) == 1
    out = capsys.readouterr().out
    assert "Stopped before milestone 2 of 2, as you asked." in out
    assert "1. storage: verified\n  2. due dates: not started" in out
    assert "The next milestones are kept. Continue with: certo --resume" in out
    assert load_state(str(tmp_path / "project")).next_number() == 2


def test_without_interactive_milestones_never_ask(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("asked"))

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0
    assert len(calls) == 2


def test_interactive_milestones_ask_for_a_reply_only_on_the_last_milestone(monkeypatch, tmp_path):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path, interactive=True))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified", "verified"]))
    monkeypatch.setattr("builtins.input", lambda prompt="": "")

    assert cli.main(["--milestones", _milestone_file(tmp_path)]) == 0

    assert calls[0]["on_awaiting_input"] is None  # the pause after it asks instead
    assert calls[1]["on_awaiting_input"] is not None  # nothing follows the last one


def test_milestone_count_turns_on_make_milestones_and_reaches_the_planner(
    monkeypatch, tmp_path, capsys
):
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    monkeypatch.setattr(cli, "run_task", _milestone_run_task(calls, ["verified"] * 3))
    asked = _fake_planner(monkeypatch)

    assert cli.main(["--milestone-count", "3", "Build a ledger"]) == 0
    assert asked == [3]
    # The fake planner wrote 2, asked again, wrote 2: they run, with a note.
    out = capsys.readouterr().out
    assert "Certo: you asked for 3 milestones; the planner wrote 2" in out
    assert len(calls) == 2


@pytest.mark.parametrize("count", ["1", "21"])
def test_a_milestone_count_out_of_range_is_refused(monkeypatch, tmp_path, capsys, count):
    monkeypatch.setattr(cli, "load_config", lambda: _milestone_cfg(tmp_path))
    with pytest.raises(SystemExit):
        cli.main(["--milestone-count", count, "Build a ledger"])
    assert "--milestone-count must be from 2 to 20" in capsys.readouterr().err


def test_the_end_of_a_run_names_a_plan_in_milestones_the_agent_wrote(tmp_path, monkeypatch):
    import argparse
    from types import SimpleNamespace

    from certo.escalation import FileChanges

    monkeypatch.chdir(tmp_path)
    (tmp_path / "PLAN.md").write_text("## 1. Model\nA.\n\n## 2. API\nB.\n")
    (tmp_path / "STEPS.md").write_text("## Step 1: Model\nA.\n\n## Step 2: API\nB.\n")
    args = argparse.Namespace(project=None)

    def outcome(*created):
        return SimpleNamespace(files_changed=FileChanges(created=created))

    assert cli._plan_hint(str(tmp_path), outcome("PLAN.md"), args) == (
        "The agent wrote a plan in milestones in PLAN.md. To run it milestone by "
        "milestone, each checked and with its own time budget: certo --milestones PLAN.md"
    )
    assert cli._plan_hint(str(tmp_path), outcome("STEPS.md"), args).endswith(": certo STEPS.md")
    named = cli._plan_hint(str(tmp_path), outcome("STEPS.md"), argparse.Namespace(project="shop"))
    assert named.endswith(": certo --project shop STEPS.md")
    assert cli._plan_hint(str(tmp_path), SimpleNamespace(files_changed=None), args) is None
    monkeypatch.setattr(cli, "_asker", object())  # inside the session
    assert cli._plan_hint(str(tmp_path), outcome("PLAN.md"), args).endswith(": /milestones PLAN.md")


def test_a_task_with_no_model_offers_the_setup_only_in_a_terminal(monkeypatch, tmp_path, capsys):
    """`certo "task"` with no model: a script gets the error as before; in a
    terminal the setup is offered, and the task goes on when it ends well."""
    from certo import quick_setup, session
    from certo.config import forget_settings_files

    forget_settings_files()
    for name in ("CERTO_LLM_MODEL", "CERTO_LLM_API_KEY", "CERTO_LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.chdir(tmp_path)
    offered = []
    monkeypatch.setattr(quick_setup, "quick_setup", lambda prompter: offered.append(1) or False)

    assert cli.main(["--json", "say hi"]) == 1  # no terminal: never asked
    assert not offered and "CERTO_LLM_MODEL is required" in capsys.readouterr().err

    monkeypatch.setattr(session, "is_terminal", lambda: True)
    monkeypatch.setattr("certo.init_cmd.Prompter.confirm", lambda self, question: True)
    assert cli._offer_setup() is False and offered == [1]  # the setup failed
    # A model named on the command line: its own error is the answer.
    assert cli.main(["--model", "openai/x", "say hi"]) == 1
    assert offered == [1]
    monkeypatch.setenv("CERTO_LLM_MODEL", "openai/x")
    assert cli._offer_setup() is False and offered == [1]


def test_in_the_session_later_runs_in_a_folder_are_quieter(monkeypatch, tmp_path, capsys):
    """The session: the whole banner and the uncommitted-changes note once
    per folder, then one line; a message that changes no file isn't pressed."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "app.py").write_text("print('hi')\n")
    calls: list = []
    monkeypatch.setattr(cli, "load_config", lambda: _cfg(workspace=str(tmp_path), save_state=False))
    monkeypatch.setattr(cli, "run_task", _recording_run_task(calls))
    monkeypatch.setattr(cli, "_asker", lambda prompt: "")
    monkeypatch.setattr(cli, "_session_folders", set())

    cli._main(["first message"])
    first = capsys.readouterr()
    assert "  Model    openai/gpt-4o" in first.out and "isn't a git repository" in first.err
    assert calls[0]["cfg"].ask_for_change is False

    cli._main(["second message"])
    second = capsys.readouterr()
    assert "  Model    " not in second.out and second.err == ""
    assert f"── openai/gpt-4o · {tmp_path.name} · 30 min · 10 steps ──" in second.out

    # Outside the session nothing changes.
    monkeypatch.setattr(cli, "_asker", None)
    monkeypatch.setattr(cli, "_session_folders", None)
    cli._main(["a plain run"])
    plain = capsys.readouterr()
    assert "  Model    openai/gpt-4o" in plain.out and "isn't a git repository" in plain.err
    assert calls[-1]["cfg"].ask_for_change is True


def test_api_key_file_is_read_then_deleted_before_the_run(monkeypatch, tmp_path):
    """--api-key-file (for CI): the key comes from the file, and the file is
    gone before the agent starts, so the agent's shell can't read it."""
    _clear_llm_settings(monkeypatch, tmp_path)
    key_file = tmp_path / "key"
    key_file.write_text("sk-from-file\n")
    calls = {}

    def _fake_run_task(task, cfg=None, **_state):
        calls["cfg"] = cfg
        calls["file_existed"] = key_file.exists()
        return _fake_result()

    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    exit_code = cli.main(["hi", "--model", "openai/gpt-5.6-luna", "--api-key-file", str(key_file)])

    assert exit_code == 0
    assert calls["cfg"].api_key == "sk-from-file"
    assert calls["file_existed"] is False


def test_api_key_file_that_is_missing_or_empty_stops_the_run(monkeypatch, tmp_path, capsys):
    _clear_llm_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(cli, "run_task", lambda *a, **k: pytest.fail("must not run"))

    missing = tmp_path / "missing"
    assert cli.main(["hi", "--model", "m/x", "--api-key-file", str(missing)]) == 1
    assert "can't read" in capsys.readouterr().err

    empty = tmp_path / "empty"
    empty.write_text("  \n")
    assert cli.main(["hi", "--model", "m/x", "--api-key-file", str(empty)]) == 1
    assert "is empty" in capsys.readouterr().err
    assert not empty.exists()


def test_api_key_and_api_key_file_together_are_refused(monkeypatch, tmp_path):
    key_file = tmp_path / "key"
    key_file.write_text("sk-x")
    with pytest.raises(SystemExit):
        cli.main(["hi", "--api-key", "sk-y", "--api-key-file", str(key_file)])
    assert key_file.exists()


def test_the_session_stops_reading_the_folders_env_while_it_runs(monkeypatch):
    from certo import config, session

    seen = []
    monkeypatch.setattr(
        session, "session_main", lambda run, command, first: seen.append(config._folder_env_off)
    )
    cli._session([])
    assert seen == [True] and config._folder_env_off is False
