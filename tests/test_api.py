"""certo.api: the shared core the CLI, the server and the MCP server call.
No LLM or network: `load` returns a constructed Config."""

from __future__ import annotations

import os

import pytest

from certo.api import RunOptions, UsageError, prepare_workspace, resolve_config
from certo.config import Config, ConfigError
from certo.worktree import was_created_by_certo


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


def _flag(name: str) -> str:
    return "--" + name.replace("_", "-")


def test_the_options_go_on_top_of_the_settings():
    cfg = resolve_config(
        RunOptions(model="anthropic/x", execution="docker", verbose=True),
        load=lambda: _cfg(),
    )
    assert cfg.model == "anthropic/x"
    assert cfg.execution == "docker"
    assert cfg.verbose is True


def test_max_steps_sets_the_step_limit_for_this_run():
    assert resolve_config(RunOptions(), load=lambda: _cfg()).max_iterations == 10
    cfg = resolve_config(RunOptions(max_steps=200), load=lambda: _cfg())
    assert cfg.max_iterations == 200
    # One run's limit for any model, local ones too.
    assert cfg.max_iterations_local == 200


def test_max_time_sets_the_time_budget_for_this_run_in_minutes():
    cfg = resolve_config(RunOptions(max_minutes=90), load=lambda: _cfg())
    assert cfg.max_task_seconds == 5400


def test_max_time_below_one_is_refused():
    with pytest.raises(UsageError, match="--max-time must be 1 or more"):
        resolve_config(RunOptions(max_minutes=0), load=lambda: _cfg(), spell=_flag)


def test_max_steps_below_one_is_refused():
    with pytest.raises(UsageError, match="--max-steps must be 1 or more"):
        resolve_config(RunOptions(max_steps=0), load=lambda: _cfg(), spell=_flag)


def test_a_model_given_as_an_option_is_enough_without_one_in_the_settings():
    cfg = resolve_config(
        RunOptions(model="openai/gpt-4o", api_key="k"), load=lambda: _cfg(model="", api_key=None)
    )
    assert cfg.model == "openai/gpt-4o"


def test_a_run_with_no_model_anywhere_is_refused():
    with pytest.raises(ConfigError):
        resolve_config(RunOptions(), load=lambda: _cfg(model="", api_key=None))


def test_a_ladder_needs_no_model_in_the_settings():
    cfg = resolve_config(RunOptions(escalate=""), load=lambda: _cfg(model="", api_key=None))
    assert cfg.model_selection == "escalate"
    assert cfg.escalation_ladder == ""


@pytest.mark.parametrize(
    ("options", "spell", "message"),
    [
        (RunOptions(agents_md="x"), str, "agents_md requires project"),
        (RunOptions(agents_md="x"), _flag, "--agents-md requires --project"),
        (RunOptions(escalate="", model="openai/x"), str, "escalate can't be combined with model"),
        (
            RunOptions(escalate="", auto_model=True),
            _flag,
            "--escalate can't be combined with --auto-model or --model",
        ),
    ],
)
def test_options_that_dont_go_together_are_named_as_the_interface_spells_them(
    options, spell, message
):
    with pytest.raises(UsageError, match=message):
        resolve_config(options, load=lambda: _cfg(), spell=spell)


def test_a_model_while_the_settings_escalate_is_refused():
    with pytest.raises(UsageError, match="CERTO_MODEL_SELECTION=escalate"):
        resolve_config(RunOptions(model="openai/x"), load=lambda: _cfg(model_selection="escalate"))


def test_independent_tests_off_also_turns_strict_off():
    cfg = resolve_config(
        RunOptions(independent_tests=False),
        load=lambda: _cfg(independent_tests=True, independent_tests_strict=True),
    )
    assert (cfg.independent_tests, cfg.independent_tests_strict) == (False, False)


def test_a_project_is_resolved_inside_the_projects_folder_but_not_created(tmp_path):
    cfg = resolve_config(RunOptions(project="demo"), load=lambda: _cfg(projects_dir=str(tmp_path)))
    assert cfg.workspace == os.path.join(str(tmp_path), "demo")
    assert not os.path.exists(cfg.workspace)


def test_a_project_name_that_leaves_the_projects_folder_is_refused(tmp_path):
    with pytest.raises(ConfigError):
        resolve_config(RunOptions(project="../out"), load=lambda: _cfg(projects_dir=str(tmp_path)))


def test_prepare_workspace_creates_the_project_and_remembers_it(tmp_path):
    options = RunOptions(project="demo", agents_md="Use tabs.")
    cfg = resolve_config(options, load=lambda: _cfg(projects_dir=str(tmp_path)))
    assert prepare_workspace(cfg, options) is True
    assert os.path.isdir(cfg.workspace)
    assert was_created_by_certo(str(tmp_path), "demo")
    assert prepare_workspace(cfg, options) is False


# --- a resume keeps how its run chose models (continue_model_selection) ------


def _saved(selection, ladder=""):
    from certo.project_state import RunRecord

    return RunRecord(
        task="t",
        conversation_id="c",
        model="m",
        execution="local",
        started_at="s",
        updated_at="u",
        model_selection=selection,
        escalation_ladder=ladder,
    )


def test_a_resume_keeps_auto_model():
    from certo.api import continue_model_selection

    cfg, note = continue_model_selection(_cfg(), _saved("auto"), model_flag=False, environ={})

    assert cfg.model_selection == "auto"
    assert note.startswith("Certo: continuing with --auto-model")


def test_a_resume_keeps_the_ladder():
    from certo.api import continue_model_selection

    cfg, note = continue_model_selection(
        _cfg(), _saved("escalate", "cheap-first"), model_flag=False, environ={}
    )

    assert (cfg.model_selection, cfg.escalation_ladder) == ("escalate", "cheap-first")
    assert "--escalate cheap-first" in note


def test_a_choice_made_now_wins_over_the_saved_mode():
    from certo.api import continue_model_selection

    for kwargs in (
        {"model_flag": True, "environ": {}},
        {"model_flag": False, "environ": {"CERTO_MODEL_SELECTION": "manual"}},
    ):
        cfg, note = continue_model_selection(_cfg(), _saved("auto"), **kwargs)
        assert cfg.model_selection == "manual" and note is None
    # a project's certo-models.yaml already chose
    cfg, note = continue_model_selection(
        _cfg(model_selection="escalate"), _saved("auto"), model_flag=False, environ={}
    )
    assert cfg.model_selection == "escalate" and note is None


def test_an_old_record_or_a_manual_run_changes_nothing():
    from certo.api import continue_model_selection
    from certo.project_state import RunRecord

    old = RunRecord.from_dict(
        {
            "task": "t",
            "conversation_id": "c",
            "model": "m",
            "execution": "local",
            "started_at": "s",
            "updated_at": "u",
        }
    )
    for record in (old, _saved("manual"), None):
        cfg, note = continue_model_selection(_cfg(), record, model_flag=False, environ={})
        assert cfg.model_selection == "manual" and note is None


def _budgeted(seconds, steps):
    record = _saved("manual")
    record.max_task_seconds = seconds
    record.max_iterations = steps
    return record


def test_a_resume_keeps_the_time_budget_and_step_limit():
    from certo.api import continue_budgets

    cfg, note = continue_budgets(
        _cfg(max_task_seconds=1800),
        _budgeted(3600, 150),
        time_flag=False,
        steps_flag=False,
        environ={},
    )

    assert (cfg.max_task_seconds, cfg.max_iterations) == (3600, 150)
    assert note == (
        "Certo: keeping the budget of the run it continues: 60 minutes and 150 steps "
        "(--max-time or --max-steps sets another)."
    )


def test_flags_and_settings_set_the_budget_now():
    from certo.api import continue_budgets

    cfg, note = continue_budgets(
        _cfg(max_task_seconds=600),
        _budgeted(3600, 150),
        time_flag=True,
        steps_flag=False,
        environ={"CERTO_MAX_ITERATIONS": "40"},
    )
    assert (cfg.max_task_seconds, cfg.max_iterations) == (600, 10) and note is None


def test_an_old_record_keeps_todays_budget():
    from certo.api import continue_budgets

    cfg, note = continue_budgets(
        _cfg(), _budgeted(0, 0), time_flag=False, steps_flag=False, environ={}
    )
    assert note is None and cfg == _cfg()


def test_an_independent_tests_model_not_enabled_refuses_the_run(tmp_path):
    from model_file_helpers import model_file_config

    files = model_file_config(
        tmp_path, "models:\n  - name: cheap\n    model: openai/cheap\n    api_key: k\n"
    )
    load = lambda **o: lambda: _cfg(independent_tests_model="nowhere", **files, **o)  # noqa: E731
    with pytest.raises(
        ConfigError, match="CERTO_INDEPENDENT_TESTS_MODEL: 'nowhere' isn't one of your models"
    ):
        resolve_config(RunOptions(independent_tests=True), load=load())
    # Without independent tests the setting isn't looked at.
    assert resolve_config(RunOptions(), load=load()).independent_tests is False


_TWO_MODELS = (
    "models:\n"
    "  - name: qwen4-local\n    model: ollama/qwen4:35b\n    base_url: http://gpu-box:11434\n"
    "    timeout_seconds: 900\n"
    "  - name: haiku\n    model: anthropic/claude-haiku-5-5\n    api_key: hk\n"
    "    reasoning_effort: low\n"
)


def test_model_flag_with_a_name_uses_the_whole_models_yaml_entry(tmp_path):
    from model_file_helpers import model_file_config

    files = model_file_config(tmp_path, _TWO_MODELS)
    cfg = resolve_config(RunOptions(model="qwen4-local"), load=lambda: _cfg(**files))
    # The entry's address and timeout, and not the OpenAI key of the settings.
    assert (cfg.model, cfg.base_url, cfg.api_key, cfg.llm_timeout_seconds) == (
        "ollama/qwen4:35b",
        "http://gpu-box:11434",
        None,
        900,
    )
    cfg = resolve_config(RunOptions(model="haiku"), load=lambda: _cfg(**files))
    assert (cfg.model, cfg.api_key, cfg.reasoning_effort) == (
        "anthropic/claude-haiku-5-5",
        "hk",
        "low",
    )
    # Flags still go on top of the entry.
    cfg = resolve_config(
        RunOptions(model="haiku", reasoning_effort="high"), load=lambda: _cfg(**files)
    )
    assert cfg.reasoning_effort == "high"


def test_model_flag_with_a_model_id_replaces_only_the_model(tmp_path):
    from model_file_helpers import model_file_config

    files = model_file_config(tmp_path, _TWO_MODELS)
    cfg = resolve_config(RunOptions(model="openai/gpt-6-luna"), load=lambda: _cfg(**files))
    assert (cfg.model, cfg.api_key) == ("openai/gpt-6-luna", "key")


def test_model_flag_refuses_a_name_not_enabled_with_the_closest_one(tmp_path):
    from model_file_helpers import model_file_config

    files = model_file_config(tmp_path, _TWO_MODELS)
    with pytest.raises(
        ConfigError, match="'qwen4' isn't one of your models. Did you mean qwen4-local?"
    ):
        resolve_config(RunOptions(model="qwen4"), load=lambda: _cfg(**files))


def test_model_flag_without_a_models_yaml_takes_any_name_as_a_model_id(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path))
    cfg = resolve_config(
        RunOptions(model="gpt-6-luna"),
        load=lambda: _cfg(models_file=str(tmp_path / "none.yaml"), workspace=str(tmp_path)),
    )
    assert (cfg.model, cfg.api_key) == ("gpt-6-luna", "key")
