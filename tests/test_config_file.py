"""config_file.py: the user's JSON configuration, and how it feeds the
settings. No network, no real model."""

from __future__ import annotations

import json
import os
import stat

import pytest

from certo import config_file as cf
from certo.config import ConfigError, load_config, load_settings_files, use_settings_file
from certo.named_models import config_for_model_flag, model_choices

KEY = "sk-test-SECRET-value-1234"


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")
    return str(path)


def test_the_file_sits_in_the_user_config_folder(tmp_path):
    assert cf.config_path({"XDG_CONFIG_HOME": str(tmp_path)}) == str(
        tmp_path / "certo" / "config.json"
    )
    home = cf.config_path({"XDG_CONFIG_HOME": "relative"})
    assert home == os.path.join(os.path.expanduser("~"), ".config", "certo", "config.json")


def test_no_file_is_no_configuration(tmp_path):
    assert cf.read_config_file(str(tmp_path / "config.json")) is None


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ('{"model": "a/b",}', "not valid JSON, line 1"),
        ("[]", "must be a JSON object"),
        ('{"model": 3}', '"model" must be text'),
        ('{"models": []}', '"models" must be an object'),
        ('{"models": {"a/b": "x"}}', 'the model "a/b" must be an object'),
        ('{"models": {"a/b": {"timeout_seconds": "9"}}}', "must be a whole number"),
        ('{"models": {"a/b": {"api_key": 5}}}', '"api_key" of the model "a/b" must be text'),
    ],
)
def test_a_wrong_file_is_an_error_that_names_it(tmp_path, text, said):
    path = _write(tmp_path / "config.json", text)
    with pytest.raises(ConfigError) as err:
        cf.read_config_file(path)
    assert path in str(err.value) and said in str(err.value)


def test_a_standard_provider_reads_its_own_key_variable(tmp_path):
    path = _write(tmp_path / "config.json", {"model": "anthropic/claude-sonnet-5-5"})
    config = cf.read_config_file(path)
    values = cf.llm_values(config, {"ANTHROPIC_API_KEY": KEY})
    assert values == {"CERTO_LLM_MODEL": "anthropic/claude-sonnet-5-5", "CERTO_LLM_API_KEY": KEY}
    # Not exported: no key, and load_config then says a key is missing.
    assert "CERTO_LLM_API_KEY" not in cf.llm_values(config, {})


def test_a_key_can_be_written_or_named_as_a_variable(tmp_path):
    path = _write(
        tmp_path / "config.json",
        {
            "model": "hosted_vllm/qwen4",
            "models": {
                "hosted_vllm/qwen4": {
                    "base_url": "http://server:8001/v1",
                    "api_key": "${SERVER_KEY}",
                    "timeout_seconds": 1200,
                },
                "ollama/qwen4": {"base_url": "http://localhost:11434", "api_key": "written"},
            },
        },
    )
    config = cf.read_config_file(path)
    values = cf.llm_values(config, {"SERVER_KEY": KEY})
    assert values["CERTO_LLM_API_KEY"] == KEY
    assert values["CERTO_LLM_BASE_URL"] == "http://server:8001/v1"
    assert values["CERTO_LLM_TIMEOUT_SECONDS"] == "1200"
    assert cf.llm_values(config, {}, "ollama/qwen4")["CERTO_LLM_API_KEY"] == "written"
    with pytest.raises(ConfigError) as err:
        cf.llm_values(config, {})
    assert "${SERVER_KEY}" in str(err.value) and "SERVER_KEY isn't set" in str(err.value)


def test_the_key_is_never_in_a_repr(tmp_path):
    entry = cf.ModelEntry(api_key=KEY)
    assert KEY not in repr(entry)


def test_saving_keeps_the_rest_of_the_file_and_only_its_owner_reads_it(tmp_path):
    path = _write(tmp_path / "certo" / "config.json", {"later": {"x": 1}, "model": "a/b"})
    cf.save_model("ollama/q", base_url="http://h:11434", timeout_seconds=1200, path=path)
    cf.save_model("openai/gpt", use=False, path=path)
    data = json.loads(open(path, encoding="utf-8").read())
    assert list(data)[0] == "model" and data["model"] == "ollama/q"
    assert data["later"] == {"x": 1}
    assert data["models"] == {
        "ollama/q": {"base_url": "http://h:11434", "timeout_seconds": 1200},
        "openai/gpt": {},
    }
    if os.name != "nt":  # Windows has no owner-only file mode
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    cf.use_model("openai/gpt", path=path)
    assert cf.read_config_file(path).model == "openai/gpt"
    with pytest.raises(ConfigError):
        cf.use_model("not/there", path=path)


def _folder(tmp_path):
    user = tmp_path / "xdg" / "certo"
    user.mkdir(parents=True)
    return user


def test_the_file_gives_the_model_and_the_old_file_only_the_rest(tmp_path):
    user = _folder(tmp_path)
    _write(user / "config.json", {"model": "anthropic/claude-sonnet-5-5"})
    (user / ".env").write_text(
        "CERTO_LLM_MODEL=openai/old\nCERTO_LLM_API_KEY=old-key\nCERTO_MAX_TASK_SECONDS=99\n",
        encoding="utf-8",
    )
    environ = {"ANTHROPIC_API_KEY": KEY}
    sources = load_settings_files(str(tmp_path / "none.env"), str(user / ".env"), environ)
    assert environ["CERTO_LLM_MODEL"] == "anthropic/claude-sonnet-5-5"
    assert environ["CERTO_LLM_API_KEY"] == KEY  # not the old file's key
    assert environ["CERTO_MAX_TASK_SECONDS"] == "99"
    assert sources["CERTO_LLM_MODEL"].kind == "config"
    assert sources["CERTO_LLM_MODEL"].describe().startswith("config file (")
    assert sources["CERTO_MAX_TASK_SECONDS"].kind == "user"


def test_a_model_set_in_the_environment_takes_its_entry_from_the_file(tmp_path):
    user = _folder(tmp_path)
    _write(
        user / "config.json",
        {
            "model": "anthropic/claude-sonnet-5-5",
            "models": {"ollama/q": {"base_url": "http://h:11434"}},
        },
    )
    environ = {"CERTO_LLM_MODEL": "ollama/q"}
    load_settings_files(str(tmp_path / "none.env"), str(user / ".env"), environ)
    assert environ["CERTO_LLM_MODEL"] == "ollama/q"
    assert environ["CERTO_LLM_BASE_URL"] == "http://h:11434"


def test_a_settings_file_given_by_flag_replaces_the_json_file_too(tmp_path):
    user = _folder(tmp_path)
    _write(user / "config.json", {"model": "anthropic/claude-sonnet-5-5"})
    given = tmp_path / "given.env"
    given.write_text("CERTO_LLM_MODEL=ollama/q\nCERTO_LLM_BASE_URL=http://h:1\n", encoding="utf-8")
    use_settings_file(str(given))
    try:
        environ: dict[str, str] = {}
        load_settings_files(str(tmp_path / "none.env"), environ=environ)
        assert environ["CERTO_LLM_MODEL"] == "ollama/q"
    finally:
        use_settings_file(None)


@pytest.fixture
def user_config(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    return tmp_path / "xdg" / "certo" / "config.json"


def test_model_flag_and_model_list_use_the_files_models(user_config, monkeypatch):
    monkeypatch.setenv("SERVER_KEY", KEY)
    _write(
        user_config,
        {
            "model": "anthropic/claude-sonnet-5-5",
            "models": {
                "anthropic/claude-sonnet-5-5": {},
                "hosted_vllm/qwen4": {
                    "base_url": "http://server:8001/v1",
                    "api_key": "${SERVER_KEY}",
                },
                "ollama/q": {"base_url": "http://localhost:11434", "timeout_seconds": 1200},
            },
        },
    )
    cfg = load_config(
        {"CERTO_LLM_MODEL": "anthropic/claude-sonnet-5-5", "CERTO_LLM_API_KEY": "cloud-key"}
    )
    local, named = config_for_model_flag(cfg, "ollama/q")
    assert (local.model, local.base_url, local.api_key, named) == (
        "ollama/q",
        "http://localhost:11434",
        None,  # never the cloud model's key
        False,
    )
    assert local.llm_timeout_seconds == 1200
    server, _ = config_for_model_flag(cfg, "hosted_vllm/qwen4")
    assert server.api_key == KEY
    other, _ = config_for_model_flag(cfg, "openai/not-listed")
    assert other.api_key == "cloud-key"  # as before: only the model changes
    choices = model_choices(cfg)
    assert [c.name for c in choices] == [
        "anthropic/claude-sonnet-5-5",
        "hosted_vllm/qwen4",
        "ollama/q",
    ]
    assert choices[2].where == "local, localhost:11434"


def test_the_session_never_reads_the_projects_env(tmp_path):
    from certo.config import skip_folder_env

    user = _folder(tmp_path)
    _write(user / "config.json", {"model": "anthropic/claude-sonnet-5-5"})
    project_env = tmp_path / ".env"
    project_env.write_text(
        "CERTO_LLM_MODEL=openai/from-the-project\nOPENAI_API_KEY=the-apps-key\nDB_PASSWORD=x\n",
        encoding="utf-8",
    )
    skip_folder_env(True)
    try:
        environ: dict[str, str] = {}
        sources = load_settings_files(str(project_env), str(user / ".env"), environ)
        assert environ == {"CERTO_LLM_MODEL": "anthropic/claude-sonnet-5-5"}
        assert "folder" not in {s.kind for s in sources.values()}
        with pytest.raises(ConfigError) as err:
            load_config({}, dotenv_path=str(project_env), user_dotenv_path=str(user / ".env"))
        assert "current folder" not in str(err.value)
        assert "1. the environment" in str(err.value) and '2. "model" in' in str(err.value)
    finally:
        skip_folder_env(False)
    environ = {}
    load_settings_files(str(project_env), str(user / ".env"), environ)
    assert environ["CERTO_LLM_MODEL"] == "openai/from-the-project"  # scripts still read it
