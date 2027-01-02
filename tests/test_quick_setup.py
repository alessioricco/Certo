"""quick_setup.py: the models chosen where you are, saved in config.json.
No network and no real model: questions go through a scripted Prompter,
the model servers are fake functions, and the test call is a fake too."""

from __future__ import annotations

import io
import json
import os
import stat
from datetime import date

from certo import quick_setup as qs
from certo.config import forget_settings_files, load_config, load_settings_files
from certo.init_cmd import Prompter, load_providers
from certo.provider_models import Listed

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


def _recommended(provider, key):
    """A provider's list with only its recommended model."""
    return [provider.model.split("/", 1)[1]]


def _run(
    script,
    tmp_path,
    env,
    fetch=_no_ollama,
    server=_no_server,
    ok=True,
    old=None,
    listed=_recommended,
):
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
        list_provider_models=listed,
        check=check,
        again="/setup",
    )
    return result, path, checked


def _data(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# The menu with nothing exported and no file: 1 OpenAI, 2 Anthropic, 3 Gemini,
# 4 DeepSeek, 5 Kimi, 6 MiniMax, 7 Ollama, 8 a server at an address, 9 another
# provider. Several numbers tick several; 0 ticks none.
OLLAMA, SERVER, ANOTHER = "7", "8", "9"


def test_the_menu_puts_exported_keys_first_and_ticks_them():
    items, labels, ticked = qs.setup_menu(
        load_providers(), {"ANTHROPIC_API_KEY": SECRET, "GEMINI_API_KEY": " "}, {}, False
    )
    assert labels[0] == "Anthropic (key found in ANTHROPIC_API_KEY)"
    assert labels[1:3] == ["OpenAI", "Google Gemini"]
    assert labels[-3:] == [qs.OLLAMA, qs.SERVER, qs.ANOTHER]
    assert ticked == {0}
    _items, labels, ticked = qs.setup_menu(load_providers(), {}, {}, True)
    assert labels[6] == qs.OLLAMA + " · running on this computer" and ticked == {6}


def test_with_a_file_the_menu_ticks_what_it_has_not_what_the_shell_has():
    from certo.config_file import ModelEntry

    existing = {"ollama/q": ModelEntry(), "openai/gpt-6.1-sol": ModelEntry(), "x/y": ModelEntry()}
    items, labels, ticked = qs.setup_menu(
        load_providers(), {"ANTHROPIC_API_KEY": SECRET}, existing, True
    )
    assert [labels[i] for i in sorted(ticked)] == [
        "OpenAI · 1 model set up",
        qs.OLLAMA + " · running on this computer · 1 model set up",
        qs.ANOTHER + " · 1 model set up",
    ]


def test_an_exported_key_lists_the_providers_models_and_is_never_copied(tmp_path):
    asked = []

    def listed(provider, key):
        asked.append((provider.id, key))
        return ["claude-opus-5-5", "claude-sonnet-5-5", "some-embedding-model"]

    script = Script(answers=["", ""])  # Enter: Anthropic, ticked; Enter: the recommended
    ok, path, checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET}, listed=listed)
    assert ok
    assert _data(path) == {
        "model": "anthropic/claude-sonnet-5-5",
        "models": {"anthropic/claude-sonnet-5-5": {}},
    }
    assert asked == [("anthropic", SECRET)]
    if os.name != "nt":  # Windows has no owner-only file mode
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert checked[0]["CERTO_LLM_API_KEY"] == SECRET  # the test call uses the real key
    shown = script.out.getvalue()
    # The provider's order (newest first), the recommended one marked and
    # ticked; the chosen provider named above the menu.
    assert "You picked: Anthropic\nWhich Anthropic models? Newest first\n" in shown
    assert "1. claude-opus-5-5\n  2. claude-sonnet-5-5 · recommended\n" in shown
    assert "[2]:" in shown
    assert "some-embedding-model" not in shown  # not a model Certo can drive
    assert SECRET not in shown and f"Saved in {path}" in shown


def test_a_provider_with_no_exported_key_asks_for_one_and_lists_its_models(tmp_path):
    def listed(provider, key):
        assert key == SECRET
        return ["claude-sonnet-5-5", "claude-opus-5-5"]

    # Anthropic; type the key; the second model.
    script = Script(answers=["2", "1", "2"], secrets=[SECRET])
    ok, path, _ = _run(script, tmp_path, {}, listed=listed)
    assert ok
    assert _data(path)["models"] == {"anthropic/claude-opus-5-5": {"api_key": SECRET}}
    shown = script.out.getvalue()
    assert "Certo needs your Anthropic API key. Get one at https://" in shown
    assert "Your Anthropic key:" in shown and SECRET not in shown


def test_other_versions_are_one_choice_away_and_dates_are_shown(tmp_path):
    names = [
        Listed("gpt-6.2-sol", date(2026, 11, 2)),
        Listed("gpt-6.2-sol-healthcare", date(2026, 11, 2)),
        Listed("gpt-5.5-2026-04-23", date(2026, 4, 22)),
        Listed("gpt-5.5", date(2026, 4, 22)),
        Listed("gpt-audio", date(2025, 8, 28)),
    ]
    # OpenAI; "3 more versions"; the dated copy (fourth in the full list).
    script = Script(answers=["", "3", "4"])
    ok, path, _ = _run(script, tmp_path, {"OPENAI_API_KEY": SECRET}, listed=lambda p, k: names)
    assert ok
    assert _data(path)["model"] == "openai/gpt-5.5-2026-04-23"
    shown = script.out.getvalue()
    assert "1. gpt-6.2-sol · Nov 2026\n  2. gpt-5.5 · Apr 2026\n" in shown
    assert "3. 3 more versions (dated copies, audio, search...)\n" in shown
    assert "4. gpt-5.5-2026-04-23 · Apr 2026\n" in shown


def test_a_new_model_with_no_price_is_offered_with_a_warning(tmp_path):
    names = [Listed("claude-opus-9-9", date(2026, 12, 20)), "claude-opus-5-5", "claude-sonnet-5-5"]
    script = Script(answers=["", "1"])
    ok, path, _ = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET}, listed=lambda p, k: names)
    assert ok and _data(path)["model"] == "anthropic/claude-opus-9-9"
    shown = script.out.getvalue()
    assert "1. claude-opus-9-9 · Dec 2026 · new: no price yet\n" in shown
    assert "anthropic/claude-opus-9-9 is too new for Certo's price list" in shown


def test_several_picks_say_which_one_each_menu_is_for(tmp_path):
    def listed(provider, key):
        return {"openai": ["gpt-6.1-sol"], "anthropic": ["claude-sonnet-5-5"]}[provider.id]

    script = Script(answers=["", "", "", "1"])
    env = {"OPENAI_API_KEY": SECRET, "ANTHROPIC_API_KEY": SECRET}
    ok, _, _ = _run(script, tmp_path, env, listed=listed)
    assert ok
    shown = script.out.getvalue()
    picked = "You picked: OpenAI, Anthropic\n"
    assert picked + "Now: OpenAI (1 of 2)\nWhich OpenAI models?" in shown
    assert picked + "Now: Anthropic (2 of 2)\nWhich Anthropic models?" in shown


def test_a_refused_key_leaves_the_provider_out(tmp_path):
    def listed(provider, key):
        raise qs.KeyRefused("HTTP 401")

    script = Script(answers=[""])  # OpenAI (key found, ticked) is refused
    ok, path, _ = _run(script, tmp_path, {"OPENAI_API_KEY": SECRET}, listed=listed)
    assert not ok and not os.path.exists(path)
    shown = script.out.getvalue()
    assert "OpenAI refused the key in OPENAI_API_KEY (HTTP 401), so it is left out." in shown
    assert "No model was chosen, so nothing was saved. To try again: /setup" in shown


def test_several_providers_and_several_models_in_one_setup(tmp_path):
    def listed(provider, key):
        return {
            "openai": ["gpt-6.1-sol", "o4-mini"],
            "anthropic": ["claude-sonnet-5-5", "claude-opus-5-5"],
        }[provider.id]

    # Both found and ticked; OpenAI: the recommended; Anthropic: both; use the third.
    script = Script(answers=["", "", "1 2", "3"])
    env = {"OPENAI_API_KEY": SECRET, "ANTHROPIC_API_KEY": SECRET}
    ok, path, checked = _run(script, tmp_path, env, listed=listed)
    assert ok
    data = _data(path)
    assert data["model"] == "anthropic/claude-opus-5-5"
    assert set(data["models"]) == {
        "openai/gpt-6.1-sol",
        "anthropic/claude-sonnet-5-5",
        "anthropic/claude-opus-5-5",
    }
    assert len(checked) == 3 and checked[0]["CERTO_LLM_MODEL"] == "anthropic/claude-opus-5-5"
    assert "Choices (numbers, separated by spaces; 0 for none) [1 2]:" in script.out.getvalue()


def test_no_list_falls_back_to_the_recommended_model(tmp_path):
    def listed(provider, key):
        raise qs.ListError("timed out")

    script = Script(answers=["", ""])  # the provider; Enter: the model offered
    ok, path, _ = _run(script, tmp_path, {"OPENAI_API_KEY": SECRET}, listed=listed)
    assert ok
    assert _data(path)["model"] == "openai/gpt-6.1-sol"
    assert "Couldn't read OpenAI's list of models (timed out)." in script.out.getvalue()


def _ollama_at(address, names):
    def server(url, key):
        assert key is None
        return "ollama", address, names

    return server


def test_a_cloud_key_and_ollama_running_here_are_both_ticked_and_tested(tmp_path):
    # Enter: OpenAI and Ollama, ticked; OpenAI's model; Ollama's address as
    # shown; its model; use the local one now.
    script = Script(answers=["", "", "", "", "2"])
    ok, path, checked = _run(
        script,
        tmp_path,
        {"OPENAI_API_KEY": SECRET},
        fetch=lambda url: ["qwen3.8:27b"],
        server=_ollama_at("http://localhost:11434", ["qwen3.8:27b"]),
    )
    assert ok
    data = _data(path)
    assert data["model"] == "ollama/qwen3.8:27b"
    assert data["models"]["ollama/qwen3.8:27b"] == {
        "base_url": "http://localhost:11434",
        "timeout_seconds": 1200,
    }
    assert data["models"]["openai/gpt-6.1-sol"] == {}
    assert [c["CERTO_LLM_MODEL"].split("/")[0] for c in checked] == ["ollama", "openai"]
    assert "CERTO_LLM_API_KEY" not in checked[0]


def test_ollama_on_another_machine_asks_only_its_address(tmp_path):
    script = Script(answers=[OLLAMA, "turing:11434", ""])
    ok, path, _ = _run(
        script, tmp_path, {}, server=_ollama_at("http://turing:11434", ["qwen4:35b"])
    )
    assert ok
    assert _data(path)["models"] == {
        "ollama/qwen4:35b": {"base_url": "http://turing:11434", "timeout_seconds": 1200}
    }
    assert "Ollama's address (Enter for the one shown) [http://localhost:11434]:" in (
        script.out.getvalue()
    )


def test_a_server_at_an_address_with_a_key_in_a_variable(tmp_path):
    asked = []

    def server(url, key):
        asked.append((url, key))
        return "openai", "http://gpu:8001/v1", ["qwen4"]

    # A server at an address; its key is in a variable; its model.
    script = Script(answers=[SERVER, "gpu:8001", "3", "MISSING", "SERVER_KEY", ""])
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

    # A server; its address; type the key; the second model.
    script = Script(answers=[SERVER, "gpu:8001", "2", "2"], secrets=[SECRET])
    ok, path, _ = _run(script, tmp_path, {}, server=server)
    assert ok
    assert _data(path)["models"]["hosted_vllm/b"]["api_key"] == SECRET
    assert "The server wants a key." in script.out.getvalue()
    assert SECRET not in script.out.getvalue()


def test_enter_skips_every_typed_question(tmp_path):
    # A server and another provider, then Enter at the address and at the id.
    script = Script(answers=[f"{SERVER} {ANOTHER}", "", ""])
    ok, path, _ = _run(script, tmp_path, {})
    assert not ok and not os.path.exists(path)
    shown = script.out.getvalue()
    assert "No address given, so no model server is set up." in shown
    assert "(Enter to skip)" in shown


def test_a_server_that_does_not_answer_is_left_out(tmp_path):
    script = Script(answers=[SERVER, "nowhere:1"])
    ok, _path, _ = _run(script, tmp_path, {})
    assert not ok
    assert "Nothing answered at nowhere:1 (connection refused), so the server is left out." in (
        script.out.getvalue()
    )


def test_another_provider_takes_any_litellm_id(tmp_path):
    script = Script(answers=[ANOTHER, "mistral/mistral-large", ""], secrets=[SECRET])
    ok, path, _ = _run(script, tmp_path, {})
    assert ok
    assert _data(path)["models"] == {"mistral/mistral-large": {"api_key": SECRET}}


def test_no_key_given_saves_nothing(tmp_path):
    # Anthropic; "in a variable" with no name.
    script = Script(answers=["2", "2", ""])
    ok, path, _ = _run(script, tmp_path, {})
    assert not ok and not os.path.exists(path)
    shown = script.out.getvalue()
    assert "No key given, so Anthropic is left out. /setup can add it later." in shown
    assert "No model was chosen, so nothing was saved. To try again: /setup" in shown


def _write_config(tmp_path, data):
    folder = tmp_path / "config" / "certo"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "config.json").write_text(json.dumps(data))


def test_the_setup_shows_the_file_and_edits_it(tmp_path):
    _write_config(
        tmp_path,
        {
            "model": "anthropic/claude-sonnet-5-5",
            "models": {
                "anthropic/claude-sonnet-5-5": {},
                "ollama/q": {"base_url": "http://localhost:11434"},
            },
            "later": 1,
        },
    )
    listed = lambda p, k: ["claude-sonnet-5-5", "claude-opus-5-5"]  # noqa: E731
    # Keep only Anthropic (line 1: its key is found); both its models; keep
    # the one in use (Enter).
    script = Script(answers=["1", "1 2", ""])
    ok, path, checked = _run(script, tmp_path, {"ANTHROPIC_API_KEY": SECRET}, listed=listed)
    assert ok
    data = _data(path)
    assert data["model"] == "anthropic/claude-sonnet-5-5" and data["later"] == 1
    assert set(data["models"]) == {"anthropic/claude-sonnet-5-5", "anthropic/claude-opus-5-5"}
    shown = script.out.getvalue()
    assert f"Your models now ({path}):" in shown
    assert "  • anthropic/claude-sonnet-5-5 (in use)" in shown
    assert "  • ollama/q at http://localhost:11434" in shown
    assert "Anthropic (key found in ANTHROPIC_API_KEY) · 1 model set up" in shown
    assert "(removed: ollama/q)" in shown
    assert "(in use now)" in shown
    assert [c["CERTO_LLM_MODEL"] for c in checked] == ["anthropic/claude-opus-5-5"]  # new only


def test_a_saved_key_is_used_again_and_nothing_old_is_tested(tmp_path):
    _write_config(tmp_path, {"model": "openai/x", "models": {"openai/x": {"api_key": "saved-key"}}})
    keys = []

    def listed(provider, key):
        keys.append(key)
        return []  # nothing LiteLLM knows: the file's model is still offered

    script = Script(answers=["", ""])  # OpenAI, ticked; keep its model
    ok, path, checked = _run(
        script,
        tmp_path,
        {"ANTHROPIC_API_KEY": SECRET},
        old="CERTO_LLM_MODEL=ollama/q\n",
        listed=listed,
    )
    assert ok and keys == ["saved-key"] and checked == []
    assert _data(path)["models"] == {"openai/x": {"api_key": "saved-key"}}
    shown = script.out.getvalue()
    assert "Certo 0.2" not in shown and "Your OpenAI key" not in shown


def test_unticking_everything_keeps_the_file(tmp_path):
    _write_config(tmp_path, {"model": "openai/x", "models": {"openai/x": {}}})
    script = Script(answers=["0"])
    ok, path, _ = _run(script, tmp_path, {})
    assert not ok
    assert _data(path)["models"] == {"openai/x": {}}
    assert "Your configuration is unchanged." in script.out.getvalue()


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
