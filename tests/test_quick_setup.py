"""quick_setup.py: one model chosen where you are. No network and no real
model: questions go through a scripted Prompter, the Ollama model list is
a fake function, and the test call is a fake too."""

from __future__ import annotations

import io
import os
import stat

from dotenv import dotenv_values

from certo import quick_setup as qs
from certo.config import forget_settings_files, load_config, load_settings_files
from certo.init_cmd import Prompter, Settings, load_providers

SECRET = "sk-test-SECRET-value-1234"


class Script:
    """A scripted terminal: answers in order, every prompt recorded."""

    def __init__(self, answers=(), secrets=()):
        self.answers = list(answers)
        self.secrets = list(secrets)
        self.out = io.StringIO()

    def _input(self, prompt):
        self.out.write(prompt)
        if not self.answers:
            raise AssertionError(f"unexpected question: {prompt!r}")
        return self.answers.pop(0)

    def _secret(self, prompt):
        self.out.write(prompt + "\n")
        if not self.secrets:
            raise AssertionError(f"unexpected secret prompt: {prompt!r}")
        return self.secrets.pop(0)

    def prompter(self):
        return Prompter(input_fn=self._input, secret_fn=self._secret, out=self.out)


def _no_ollama(url):
    raise OSError("connection refused")


def _run(script, tmp_path, env, fetch=_no_ollama, ok=True):
    checked = []

    def check(values, out):
        checked.append(dict(values))
        print("Checking the model... ok" if ok else "Checking the model... failed", file=out)
        return ok

    path = str(tmp_path / "config" / "certo" / ".env")
    result = qs.quick_setup(
        script.prompter(), env=env, user_path=path, fetch_models=fetch, check=check, again="/setup"
    )
    return result, path, checked


def test_detect_finds_exported_keys_and_a_local_ollama_with_models():
    providers = load_providers()
    found = qs.detect(
        providers,
        {"ANTHROPIC_API_KEY": SECRET, "OPENAI_API_KEY": "  "},
        lambda url: ["llama3:8b", "qwen3.8:27b"],
    )
    assert [f.settings.provider.id for f in found] == ["anthropic", "ollama"]
    assert found[0].settings.key_env == "ANTHROPIC_API_KEY"
    assert "ANTHROPIC_API_KEY" in found[0].label and SECRET not in found[0].label
    # The installed model Certo recommends first, not the first in the list.
    assert found[1].settings.model == "ollama/qwen3.8:27b"
    assert found[1].settings.base_url == "http://localhost:11434"


def test_detect_finds_nothing_without_keys_or_an_ollama_server():
    assert qs.detect(load_providers(), {}, _no_ollama) == []
    assert qs.detect(load_providers(), {}, lambda url: []) == []


def test_an_exported_key_is_one_answer_away_and_is_never_copied(tmp_path):
    script = Script(answers=[""])  # Enter: the first choice
    ok, path, checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET})
    assert ok
    text = open(path, encoding="utf-8").read()
    assert "CERTO_LLM_API_KEY=${ANTHROPIC_API_KEY}" in text and SECRET not in text
    if os.name != "nt":  # Windows has no owner-only file mode
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert checked[0]["CERTO_LLM_MODEL"].startswith("anthropic/")
    assert checked[0]["CERTO_LLM_API_KEY"] == SECRET  # the test call uses the real key
    shown = script.out.getvalue()
    assert "Which model do you want to use?" in shown and SECRET not in shown
    assert f"Saved for all projects in {path}" in shown


def test_a_local_ollama_is_offered_with_its_longer_timeout(tmp_path):
    script = Script(answers=["1"])
    ok, path, checked = _run(script, tmp_path, {}, fetch=lambda url: ["qwen3.8:27b"])
    assert ok
    values = dotenv_values(path)
    assert values["CERTO_LLM_MODEL"] == "ollama/qwen3.8:27b"
    assert values["CERTO_LLM_BASE_URL"] == "http://localhost:11434"
    assert values["CERTO_LLM_TIMEOUT_SECONDS"] == "1200"
    assert "CERTO_LLM_API_KEY" not in checked[0]


def test_with_nothing_found_the_usual_questions_are_asked_and_the_key_is_hidden(tmp_path):
    # Provider 2 (Anthropic), the default model, then the key at the hidden prompt.
    script = Script(answers=["2", ""], secrets=[SECRET])
    ok, path, _checked = _run(script, tmp_path, {})
    assert ok
    assert dotenv_values(path)["CERTO_LLM_API_KEY"] == SECRET
    shown = script.out.getvalue()
    assert "Nothing ready was found" in shown and SECRET not in shown


def test_no_key_given_saves_nothing(tmp_path):
    script = Script(answers=["2", ""], secrets=[""])
    ok, path, checked = _run(script, tmp_path, {})
    assert not ok and not os.path.exists(path) and not checked
    assert "nothing was saved" in script.out.getvalue()
    assert "/setup" in script.out.getvalue()


def test_another_provider_can_be_chosen_when_something_was_found(tmp_path):
    # Found: Anthropic. Choice 2 = another; then provider 7 (Ollama), its
    # address, and the model name (the server isn't there).
    script = Script(answers=["2", "7", "", "qwen3.8:27b"])
    ok, path, _checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET})
    assert ok
    assert dotenv_values(path)["CERTO_LLM_MODEL"] == "ollama/qwen3.8:27b"


def test_an_existing_model_is_replaced_only_on_yes_and_other_settings_stay(tmp_path):
    path = tmp_path / "config" / "certo" / ".env"
    path.parent.mkdir(parents=True)
    old = (
        "# Certo settings\n\n# Your model: OpenAI\nCERTO_LLM_MODEL=openai/gpt-x\n"
        "# pasted\nCERTO_LLM_API_KEY='old-key'\n\n# My own limit\nCERTO_MAX_TASK_SECONDS=900\n"
    )
    path.write_text(old, encoding="utf-8")

    script = Script(answers=["", "n"])
    ok, _path, checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET})
    assert not ok and not checked and path.read_text(encoding="utf-8") == old
    assert "old-key" not in script.out.getvalue()

    script = Script(answers=["", "y"])
    ok, _path, _checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET})
    assert ok
    text = path.read_text(encoding="utf-8")
    values = dotenv_values(str(path), interpolate=False)
    assert values["CERTO_LLM_MODEL"].startswith("anthropic/")
    assert values["CERTO_LLM_API_KEY"] == "${ANTHROPIC_API_KEY}"
    assert values["CERTO_MAX_TASK_SECONDS"] == "900" and "# My own limit" in text
    assert "old-key" not in text and "gpt-x" not in text and "# pasted" not in text


def test_merge_env_puts_the_model_first_in_a_file_that_had_none():
    anthropic = next(p for p in load_providers() if p.id == "anthropic")
    settings = Settings(anthropic, "anthropic/m", key_env="ANTHROPIC_API_KEY")
    text = qs.merge_env("CERTO_VERBOSE=yes\n", settings)
    lines = text.splitlines()
    assert lines[1] == "CERTO_LLM_MODEL=anthropic/m" and lines[-1] == "CERTO_VERBOSE=yes"
    # No comment to the right of a value (python-dotenv would read it as the value).
    assert all("#" not in line for line in lines if line and not line.startswith("#"))


def test_a_failed_test_call_keeps_the_settings_and_says_how_to_go_on(tmp_path):
    script = Script(answers=[""])
    ok, path, _checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET}, ok=False)
    assert not ok and os.path.exists(path)
    assert "/setup" in script.out.getvalue()


def test_ctrl_c_in_a_question_writes_nothing(tmp_path):
    def interrupted(prompt):
        raise KeyboardInterrupt

    prompter = Prompter(input_fn=interrupted, secret_fn=interrupted, out=io.StringIO())
    path = str(tmp_path / ".env")
    ok = qs.quick_setup(
        prompter, env={"ANTHROPIC_API_KEY": SECRET}, user_path=path, fetch_models=_no_ollama
    )
    assert not ok and not os.path.exists(path)
    assert "Nothing was written" in prompter.out.getvalue()


def test_settings_files_are_read_again_after_forget(tmp_path, monkeypatch):
    """A settings file changed while Certo runs (the session's /setup) is
    read again; what the shell exported stays and comes first."""
    for name in ("CERTO_LLM_MODEL", "CERTO_LLM_API_KEY", "CERTO_LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    user = tmp_path / "user.env"
    user.write_text("CERTO_LLM_MODEL=openai/one\nCERTO_LLM_API_KEY=k\n", encoding="utf-8")
    try:
        assert load_config(user_dotenv_path=str(user)).model == "openai/one"
        user.write_text("CERTO_LLM_MODEL=openai/two\nCERTO_LLM_API_KEY=k\n", encoding="utf-8")
        assert load_config(user_dotenv_path=str(user)).model == "openai/one"  # still carried
        sources = load_settings_files(user_path=str(user))
        assert sources["CERTO_LLM_MODEL"].kind == "user"  # not "environment"
        forget_settings_files()
        assert "CERTO_LLM_MODEL" not in os.environ
        assert load_config(user_dotenv_path=str(user)).model == "openai/two"
        # An exported value is the shell's: forgetting leaves it alone.
        forget_settings_files()
        monkeypatch.setenv("CERTO_LLM_MODEL", "openai/exported")
        assert load_config(user_dotenv_path=str(user)).model == "openai/exported"
        forget_settings_files()
        assert os.environ["CERTO_LLM_MODEL"] == "openai/exported"
    finally:
        forget_settings_files()
        for name in ("CERTO_LLM_MODEL", "CERTO_LLM_API_KEY"):
            os.environ.pop(name, None)
