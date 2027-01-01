"""quick_setup.py: the models chosen where you are, saved in config.json.
No network and no real model: questions go through a scripted Prompter,
the model servers are fake functions, and the test call is a fake too."""

from __future__ import annotations

import io
import json
import os
import stat

from certo import quick_setup as qs
from certo.config import forget_settings_files, load_config, load_settings_files
from certo.init_cmd import Prompter, load_providers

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


def _no_server(url, key):
    raise qs.ServerError("connection refused")


def _run(script, tmp_path, env, fetch=_no_ollama, server=_no_server, ok=True, old=None):
    checked = []

    def check(values, out):
        checked.append(dict(values))
        print("Checking the model... ok" if ok else "Checking the model... failed", file=out)
        return ok

    folder = tmp_path / "config" / "certo"
    old_path = folder / ".env"
    if old is not None:
        folder.mkdir(parents=True, exist_ok=True)
        old_path.write_text(old, encoding="utf-8")
    path = str(folder / "config.json")
    result = qs.quick_setup(
        script.prompter(),
        env=env,
        path=path,
        old_path=str(old_path),
        fetch_models=fetch,
        fetch_server=server,
        check=check,
        again="/setup",
    )
    return result, path, checked


def _data(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def test_detect_keys_finds_each_exported_key_in_the_providers_order():
    found = qs.detect_keys(load_providers(), {"ANTHROPIC_API_KEY": SECRET, "OPENAI_API_KEY": "x"})
    assert [c.model.split("/")[0] for c in found] == ["openai", "anthropic"]
    assert "with the key in ANTHROPIC_API_KEY" in found[1].label
    assert qs.detect_keys(load_providers(), {"OPENAI_API_KEY": "  "}) == []


def test_an_exported_key_is_one_answer_away_and_is_never_copied(tmp_path):
    script = Script(answers=["", ""])  # Enter: the key's model; Enter: no local model
    ok, path, checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET})
    assert ok
    data = _data(path)
    assert data["model"].startswith("anthropic/")
    assert data["models"] == {data["model"]: {}}
    assert SECRET not in open(path, encoding="utf-8").read()
    if os.name != "nt":  # Windows has no owner-only file mode
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert checked[0]["CERTO_LLM_API_KEY"] == SECRET  # the test call uses the real key
    shown = script.out.getvalue()
    assert "Which model do you want to use?" in shown and "Do you also use a local model?" in shown
    assert SECRET not in shown and f"Saved in {path}" in shown


def test_a_cloud_key_and_a_local_ollama_are_both_saved_and_both_tested(tmp_path):
    # The key's model; Ollama on this computer (its only model); use the local one now.
    script = Script(answers=["1", "1", "2"])
    ok, path, checked = _run(
        script, tmp_path, {"OPENAI_API_KEY": SECRET}, fetch=lambda url: ["qwen3.8:27b"]
    )
    assert ok
    data = _data(path)
    assert data["model"] == "ollama/qwen3.8:27b"
    assert data["models"]["ollama/qwen3.8:27b"] == {
        "base_url": "http://localhost:11434",
        "timeout_seconds": 1200,
    }
    assert data["models"][next(m for m in data["models"] if m.startswith("openai/"))] == {}
    assert [c["CERTO_LLM_MODEL"].split("/")[0] for c in checked] == ["ollama", "openai"]
    assert "CERTO_LLM_API_KEY" not in checked[0]


def test_a_server_at_an_address_with_a_key_in_a_variable(tmp_path):
    asked = []

    def server(url, key):
        asked.append((url, key))
        return "openai", "http://gpu:8001/v1", ["qwen4"]

    # Nothing exported; a server at an address; its key is in a variable.
    script = Script(answers=["1", "gpu:8001", "3", "MISSING", "SERVER_KEY"])
    ok, path, checked = _run(script, tmp_path, {"SERVER_KEY": SECRET}, server=server)
    assert ok
    data = _data(path)
    assert data["model"] == "hosted_vllm/qwen4"
    assert data["models"]["hosted_vllm/qwen4"]["api_key"] == "${SERVER_KEY}"
    assert data["models"]["hosted_vllm/qwen4"]["base_url"] == "http://gpu:8001/v1"
    assert checked[0]["CERTO_LLM_API_KEY"] == SECRET
    assert "MISSING isn't set in this shell" in script.out.getvalue()
    assert asked == [("gpu:8001", None)]


def test_a_server_that_wants_a_key_gets_the_typed_one_in_the_file(tmp_path):
    def server(url, key):
        if key != SECRET:
            raise qs.NeedsKey("401")
        return "openai", "http://gpu:8001/v1", ["a", "b"]

    # A server at an address; type the key; the second model.
    script = Script(answers=["1", "gpu:8001", "2", "2"], secrets=[SECRET])
    ok, path, _ = _run(script, tmp_path, {}, server=server)
    assert ok
    assert _data(path)["models"]["hosted_vllm/b"]["api_key"] == SECRET
    assert "The server wants a key." in script.out.getvalue()
    assert SECRET not in script.out.getvalue()


def test_an_ollama_server_at_an_address_needs_no_key_question(tmp_path):
    def server(url, key):
        return "ollama", "http://turing:11434", ["qwen4:35b"]

    script = Script(answers=["1", "turing:11434"])
    ok, path, _ = _run(script, tmp_path, {}, server=server)
    assert ok
    assert _data(path)["models"] == {
        "ollama/qwen4:35b": {"base_url": "http://turing:11434", "timeout_seconds": 1200}
    }


def test_a_server_that_does_not_answer_falls_back_to_the_usual_questions(tmp_path):
    # A server; its address; then Anthropic (provider 2), its model, a typed key.
    script = Script(answers=["1", "nowhere:1", "2", ""], secrets=[SECRET])
    ok, path, _ = _run(script, tmp_path, {})
    assert ok
    assert "No model server answered at nowhere:1" in script.out.getvalue()
    data = _data(path)
    assert data["model"].startswith("anthropic/")
    assert data["models"][data["model"]] == {"api_key": SECRET}


def test_no_key_given_saves_nothing(tmp_path):
    script = Script(answers=["2", "2", ""], secrets=[""])  # no local; Anthropic; no key
    ok, path, _ = _run(script, tmp_path, {})
    assert not ok and not os.path.exists(path)
    assert "No model was chosen, so nothing was saved. To try again: /setup" in (
        script.out.getvalue()
    )


def test_the_0_2_model_is_offered_and_its_key_reference_kept(tmp_path):
    old = (
        "CERTO_LLM_MODEL=anthropic/claude-haiku-5\n"
        "CERTO_LLM_API_KEY=${ANTHROPIC_API_KEY}\n"
        "CERTO_MAX_TASK_SECONDS=99\n"
    )
    script = Script(answers=["y"])
    ok, path, checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET}, old=old)
    assert ok
    assert _data(path)["models"] == {
        "anthropic/claude-haiku-5": {"api_key": "${ANTHROPIC_API_KEY}"}
    }
    assert checked[0]["CERTO_LLM_API_KEY"] == SECRET
    assert "Use your model from Certo 0.2?" in script.out.getvalue()


def test_the_0_2_model_is_not_offered_once_there_is_a_config_file(tmp_path):
    folder = tmp_path / "config" / "certo"
    folder.mkdir(parents=True)
    (folder / "config.json").write_text('{"model": "openai/x", "models": {"openai/x": {}}}')
    script = Script(answers=["", ""])
    ok, path, _ = _run(
        script, tmp_path, {"ANTHROPIC_API_KEY": SECRET}, old="CERTO_LLM_MODEL=ollama/q\n"
    )
    assert ok
    assert "Certo 0.2" not in script.out.getvalue()
    assert "openai/x" in _data(path)["models"]  # kept next to the new one


def test_a_failed_test_call_keeps_the_settings_and_says_how_to_go_on(tmp_path):
    script = Script(answers=["", ""])
    ok, path, _ = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET}, ok=False)
    assert not ok and os.path.exists(path)
    assert f"Fix what the check says in {path}, or run the setup again: /setup" in (
        script.out.getvalue()
    )


def test_ctrl_c_in_a_question_writes_nothing(tmp_path):
    def interrupted(prompt):
        raise KeyboardInterrupt

    out = io.StringIO()
    path = str(tmp_path / "config.json")
    ok = qs.quick_setup(
        Prompter(input_fn=interrupted, secret_fn=interrupted, out=out),
        env={"ANTHROPIC_API_KEY": SECRET},
        path=path,
        old_path=str(tmp_path / ".env"),
        fetch_models=_no_ollama,
        check=lambda values, out: True,
    )
    assert not ok and not os.path.exists(path)
    assert "Setup cancelled. Nothing was written." in out.getvalue()


def test_the_saved_file_is_read_again_after_forget(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    monkeypatch.delenv("CERTO_LLM_MODEL", raising=False)
    monkeypatch.chdir(tmp_path)
    forget_settings_files()
    path = tmp_path / "xdg" / "certo" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"model": "anthropic/claude-haiku-5"}')
    try:
        assert load_config().model == "anthropic/claude-haiku-5"
        path.write_text('{"model": "anthropic/claude-sonnet-5-5"}')
        assert load_config().model == "anthropic/claude-haiku-5"  # still in os.environ
        forget_settings_files()
        assert load_config().model == "anthropic/claude-sonnet-5-5"
        assert load_settings_files()["CERTO_LLM_MODEL"].kind == "config"
    finally:
        forget_settings_files()
