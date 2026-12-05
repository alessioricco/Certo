"""`certo models draft-profiles`: a model drafts task profiles, Certo checks
them. No model is called: the completion is a fake."""

from __future__ import annotations

import argparse
import io
import os

import pytest
import yaml

from certo.catalog_check import load_checked_catalog
from certo.init_cmd import Prompter
from certo.model_catalog import ModelCatalogEntry, TaskProfile
from certo.models_cmd import DRAFT_FILE, build_parser, draft_profiles_main
from certo.profile_draft import (
    Draft,
    DraftError,
    check_profiles,
    draft_profiles,
    draft_prompt,
    parse_reply,
    render,
)

_MODELS = [
    ModelCatalogEntry(name="cheap", model="openai/cheap", ratings={"code": 3, "cost": 5}),
    ModelCatalogEntry(name="strong", model="openai/strong", ratings={"code": 5, "cost": 1}),
]
_PROFILES = [
    TaskProfile(name="architecture", triggers=("architecture", "design"), needs={"reasoning": 5}),
    TaskProfile(name="default"),
]
_GOOD = "task_profiles:\n  architecture:\n    model: strong\n  default:\n    needs: {code: 3}\n"


def _fake(*replies):
    calls = []

    def complete(cfg, prompt):
        calls.append(prompt)
        return replies[len(calls) - 1], 0.01

    return complete, calls


def test_the_prompt_names_the_models_the_profiles_and_the_policy():
    prompt = draft_prompt("cheap first, strong only for architecture", _MODELS, _PROFILES)

    assert "- cheap (cloud): code 3, cost 5" in prompt
    assert "- architecture: tasks with architecture, design; needs reasoning 5" in prompt
    assert "- default: tasks with any task no other profile matches" in prompt
    assert "cheap first, strong only for architecture" in prompt


def test_a_good_draft_is_returned_after_one_call():
    complete, calls = _fake(_GOOD)

    draft = draft_profiles("cheap first", None, _MODELS, _PROFILES, complete)

    assert draft.profiles == {
        "architecture": {"model": "strong"},
        "default": {"needs": {"code": 3}},
    }
    assert (draft.calls, len(calls)) == (1, 1)
    assert draft.cost == pytest.approx(0.01)


def test_a_fenced_reply_is_read():
    assert (
        parse_reply(f"Here it is:\n```yaml\n{_GOOD}```\n") == yaml.safe_load(_GOOD)["task_profiles"]
    )
    assert parse_reply("task_profiles: {}") == {}


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        ("not: [valid", "isn't valid YAML"),
        ("profiles: {}", "no top-level 'task_profiles' key"),
        ("task_profiles: [a]", "must be a mapping"),
    ],
)
def test_a_reply_that_isnt_profiles_is_refused(reply, error):
    with pytest.raises(DraftError, match=error):
        parse_reply(reply)


@pytest.mark.parametrize(
    ("profile", "error"),
    [
        ({"model": "opus"}, "model 'opus' isn't one of the user's models"),
        ({"needs": {"smell": 3}}, "unknown axis 'smell'"),
        ({"needs": {"code": 9}}, "'needs' code must be a number from 1 to 5"),
        ({"needs": {"code": True}}, "'needs' code must be a number from 1 to 5"),
        ({"weights": {"code": 1}}, "unknown key"),
        ({"triggers": []}, "'triggers' must be a list"),
        ({}, "must be a mapping with 'model' or 'needs'"),
    ],
)
def test_check_profiles_names_each_problem(profile, error):
    _, errors = check_profiles({"default": profile}, ["cheap", "strong"], ["default"])

    assert any(error in e for e in errors), errors


def test_a_new_profile_needs_triggers():
    _, errors = check_profiles({"games": {"model": "cheap"}}, ["cheap"], ["default"])
    assert any("a new profile needs 'triggers'" in e for e in errors)

    cleaned, errors = check_profiles(
        {"games": {"model": "cheap", "triggers": ["Game", "arcade"]}}, ["cheap"], ["default"]
    )
    assert errors == []
    assert cleaned == {"games": {"model": "cheap", "triggers": ["game", "arcade"]}}


def test_a_bad_draft_is_sent_back_once_with_its_errors():
    bad = "task_profiles:\n  default:\n    model: opus\n"
    complete, calls = _fake(bad, _GOOD)

    draft = draft_profiles("cheap first", None, _MODELS, _PROFILES, complete)

    assert draft.calls == 2 and draft.cost == pytest.approx(0.02)
    assert "model 'opus' isn't one of the user's models (cheap, strong)" in calls[1]
    assert "model: opus" in calls[1]


def test_two_bad_drafts_are_an_error():
    bad = "task_profiles:\n  default:\n    model: opus\n"
    complete, calls = _fake(bad, bad)

    with pytest.raises(DraftError, match="after one correction.*'opus'"):
        draft_profiles("cheap first", None, _MODELS, _PROFILES, complete)
    assert len(calls) == 2


def test_an_empty_or_huge_description_calls_no_model():
    complete, calls = _fake()

    with pytest.raises(DraftError, match="describe how you want models chosen"):
        draft_profiles("   ", None, _MODELS, _PROFILES, complete)
    with pytest.raises(DraftError, match="too long"):
        draft_profiles("x" * 5000, None, _MODELS, _PROFILES, complete)
    assert calls == []


def test_the_rendered_file_says_where_it_came_from_and_parses():
    text = render(
        Draft({"default": {"needs": {"code": 3}}}, 0.0, 1), "cheap first\nalways", "openai/x"
    )

    assert "# Drafted by openai/x from this description:\n#   cheap first\n#   always\n" in text
    assert yaml.safe_load(text) == {"task_profiles": {"default": {"needs": {"code": 3}}}}


# --- the command -----------------------------------------------------------------

_CATALOG = """
models:
  - name: cheap
    model: openai/cheap
    api_key: sk-test-cheap
    ratings: {reasoning: 3, precision: 3, code: 4, cost: 5}
  - name: strong
    model: openai/strong
    api_key: sk-test-strong
    ratings: {reasoning: 5, precision: 5, code: 5, cost: 1}
"""


@pytest.fixture
def project(tmp_path, monkeypatch, model_files):
    config = tmp_path / "config"
    (config / "certo").mkdir(parents=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    list_path, models_path = model_files(tmp_path, _CATALOG)
    monkeypatch.setenv("CERTO_MODELS_LIST_FILE", list_path)
    monkeypatch.setenv("CERTO_MODELS_FILE", models_path)
    monkeypatch.setenv("CERTO_LLM_MODEL", "openai/cheap")
    monkeypatch.setenv("CERTO_LLM_API_KEY", "sk-test-cheap")
    for name in ("CERTO_TASK_PROFILES_FILE", "CERTO_WORKSPACE", "CERTO_PROJECTS_DIR"):
        monkeypatch.delenv(name, raising=False)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return work


def _draft(complete, *argv):
    out = io.StringIO()
    args = build_parser().parse_args(["draft-profiles", *argv])
    assert isinstance(args, argparse.Namespace)
    code = draft_profiles_main(args, prompter=Prompter(out=out), complete=complete)
    return code, out.getvalue()


def test_the_command_writes_a_draft_file_no_run_reads(project):
    complete, calls = _fake(_GOOD)

    code, text = _draft(complete, "cheap first, strong only for architecture")

    assert code == 0, text
    draft = project / DRAFT_FILE
    assert yaml.safe_load(draft.read_text())["task_profiles"]["architecture"] == {"model": "strong"}
    assert not (project / "task_profiles.yaml").exists()
    assert not (project / (DRAFT_FILE + ".check")).exists()
    assert "Asking openai/cheap for a draft..." in text
    assert f"checked by Certo, written to {draft}" in text
    assert "No run reads task_profiles.draft.yaml" in text
    assert "sk-test" not in text and "sk-test" not in calls[0]


def test_write_puts_it_in_place_and_runs_read_it(project):
    complete, _ = _fake(_GOOD)

    code, text = _draft(complete, "cheap first", "--write")

    assert code == 0, text
    assert (project / "task_profiles.yaml").is_file() and not (project / DRAFT_FILE).exists()
    catalog = load_checked_catalog(
        os.environ["CERTO_MODELS_FILE"],
        os.environ["CERTO_MODELS_LIST_FILE"],
        mode="auto",
        project_dir=str(project),
    )
    architecture = next(p for p in catalog.task_profiles if p.name == "architecture")
    assert architecture.model == "strong"
    # Certo's own profiles are still there under it.
    assert any(p.name == "debugging" for p in catalog.task_profiles)


def test_write_never_replaces_an_existing_file(project):
    (project / "task_profiles.yaml").write_text("task_profiles: {}\n")
    complete, calls = _fake(_GOOD)

    code, text = _draft(complete, "cheap first", "--write")

    assert code == 1 and "already exists, and --write never replaces it" in text
    assert calls == []
    assert (project / "task_profiles.yaml").read_text() == "task_profiles: {}\n"


def test_with_model_names_the_writer(project):
    complete, _ = _fake(_GOOD)

    code, text = _draft(complete, "cheap first", "--with-model", "strong")
    assert code == 0 and "Asking openai/strong for a draft..." in text

    code, text = _draft(complete, "cheap first", "--with-model", "nowhere")
    assert code == 1 and "nowhere" in text


def test_a_policy_that_changes_nothing_writes_no_file(project):
    complete, _ = _fake("task_profiles: {}")

    code, text = _draft(complete, "do as you do now")

    assert code == 0 and "No file was written" in text
    assert list(project.iterdir()) == []


def test_a_draft_that_stays_wrong_writes_no_file(project):
    bad = "task_profiles:\n  default:\n    model: opus\n"
    complete, _ = _fake(bad, bad)

    code, text = _draft(complete, "cheap first")

    assert code == 1 and "can't be used, after one correction" in text
    assert list(project.iterdir()) == []


def test_a_failed_model_call_is_one_line(project):
    def complete(cfg, prompt):
        raise RuntimeError("no credit")

    code, text = _draft(complete, "cheap first")

    assert code == 1 and "the model call failed (RuntimeError: no credit)" in text
    assert list(project.iterdir()) == []
