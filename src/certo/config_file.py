"""The user's configuration file: one JSON file with the models (NEXT.md,
slice 1).

`~/.config/certo/config.json` (or under `$XDG_CONFIG_HOME`) says which
model is in use and lists the models the user set up:

    {
      "model": "anthropic/claude-sonnet-5-5",
      "models": {
        "anthropic/claude-sonnet-5-5": {},
        "hosted_vllm/qwen4": {"base_url": "http://server:8001/v1",
                              "api_key": "${SERVER_KEY}"}
      }
    }

A model of a provider with a standard key variable (`OPENAI_API_KEY`,
`ANTHROPIC_API_KEY`, ... from `starter/providers.toml`) needs no key in
the file: that variable is read. Any string value may be written as
`${NAME}`, replaced with the variable's value when the file is read, so a
key can stay in the environment; or the key is written out, and the file
is kept readable by its owner only.

The file feeds the same `CERTO_LLM_*` settings every other source does
(`config.load_settings_files`), so the rest of Certo doesn't know it exists.
No SDK import.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from .config import ConfigError

CONFIG_NAME = "config.json"
# The settings one model entry fills, by field in the file.
_FIELDS = {
    "api_key": "CERTO_LLM_API_KEY",
    "base_url": "CERTO_LLM_BASE_URL",
    "timeout_seconds": "CERTO_LLM_TIMEOUT_SECONDS",
}
_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def config_path(environ: Mapping[str, str] | None = None) -> str:
    """`$XDG_CONFIG_HOME/certo/config.json`, else `~/.config/certo/config.json`,
    next to the 0.2 settings file. A relative XDG_CONFIG_HOME is ignored."""
    environ = os.environ if environ is None else environ
    xdg = (environ.get("XDG_CONFIG_HOME") or "").strip()
    base = xdg if os.path.isabs(xdg) else os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "certo", CONFIG_NAME)


@dataclass(frozen=True)
class ModelEntry:
    """One model of the file, as written: `${NAME}` not yet replaced."""

    base_url: str | None = None
    api_key: str | None = field(default=None, repr=False)
    timeout_seconds: int | None = None


@dataclass(frozen=True)
class ConfigFile:
    path: str
    model: str | None
    models: dict[str, ModelEntry]
    # The whole file, so a write keeps what this version doesn't know.
    data: dict


def _error(path: str, text: str) -> ConfigError:
    return ConfigError(f"{path}: {text}")


def _entry(path: str, name: str, value: object) -> ModelEntry:
    if value is None:
        return ModelEntry()
    if not isinstance(value, dict):
        raise _error(path, f'the model "{name}" must be an object, like {{}}.')
    values: dict = {}
    for key in ("base_url", "api_key"):
        item = value.get(key)
        if item is not None and not isinstance(item, str):
            raise _error(path, f'"{key}" of the model "{name}" must be text.')
        values[key] = (item.strip() or None) if isinstance(item, str) else None
    timeout = value.get("timeout_seconds")
    if timeout is not None and (
        isinstance(timeout, bool) or not isinstance(timeout, int) or timeout < 0
    ):
        raise _error(path, f'"timeout_seconds" of the model "{name}" must be a whole number.')
    return ModelEntry(values["base_url"], values["api_key"], timeout)


def read_config_file(path: str | None = None) -> ConfigFile | None:
    """The file at `path` (default `config_path()`), or None when there is
    none. Raises ConfigError, naming the file, when it isn't valid."""
    path = config_path() if path is None else path
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise _error(path, f"not valid JSON, line {exc.lineno} column {exc.colno}: {exc.msg}.")
    except (OSError, UnicodeDecodeError) as exc:
        raise _error(path, f"can't be read ({exc}).") from None
    if not isinstance(data, dict):
        raise _error(path, "must be a JSON object, starting with {.")
    model = data.get("model")
    if model is not None and not isinstance(model, str):
        raise _error(path, '"model" must be text, like "anthropic/claude-sonnet-5-5".')
    models = data.get("models")
    models = {} if models is None else models
    if not isinstance(models, dict):
        raise _error(path, '"models" must be an object: each model id with its settings.')
    entries = {str(name).strip(): _entry(path, name, v) for name, v in models.items()}
    return ConfigFile(path, (model or "").strip() or None, entries, data)


def expand(value: str, env: Mapping[str, str], path: str, what: str) -> str:
    """`value` with each `${NAME}` replaced by the variable's value. Raises
    ConfigError when a named variable isn't set (or is blank)."""

    def one(match: re.Match[str]) -> str:
        name = match.group(1)
        found = (env.get(name) or "").strip()
        if not found:
            raise _error(path, f"{what} uses ${{{name}}}, but {name} isn't set in the environment.")
        return found

    return _VARIABLE.sub(one, value)


def standard_key_env(model: str) -> str | None:
    """The key variable of the model's provider (`OPENAI_API_KEY` for
    `openai/...`), from the providers list; None for one with no standard
    variable (Ollama, a server at an address)."""
    from .init_cmd import load_providers

    prefix = model.split("/", 1)[0] if "/" in model else ""
    return next((p.key_env for p in load_providers() if p.id == prefix and p.key_env), None)


def llm_values(
    config: ConfigFile, env: Mapping[str, str], model: str | None = None
) -> dict[str, str]:
    """The `CERTO_LLM_*` settings the file gives for `model` (default: its
    own `model`, which is then among them). Empty when no model is chosen.
    A model the file doesn't list gets only its provider's standard key."""
    values: dict[str, str] = {}
    if model is None:
        model = config.model
        if model:
            values["CERTO_LLM_MODEL"] = model
    if not model:
        return values
    entry = config.models.get(model, ModelEntry())
    what = f'the model "{model}"'
    if entry.api_key:
        values["CERTO_LLM_API_KEY"] = expand(entry.api_key, env, config.path, f"{what}'s api_key")
    else:
        key_env = standard_key_env(model)
        key = (env.get(key_env) or "").strip() if key_env else ""
        if key:
            values["CERTO_LLM_API_KEY"] = key
    if entry.base_url:
        values["CERTO_LLM_BASE_URL"] = expand(
            entry.base_url, env, config.path, f"{what}'s base_url"
        )
    if entry.timeout_seconds is not None:
        values["CERTO_LLM_TIMEOUT_SECONDS"] = str(entry.timeout_seconds)
    return values


def _write_private(path: str, text: str) -> None:
    """Write `path` readable by the owner only (600), even if it existed."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, 0o600)


def save_model(
    model: str,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    timeout_seconds: int | None = None,
    use: bool = True,
    path: str | None = None,
) -> str:
    """Add `model` to the file (replacing its entry if it was there) and,
    with `use`, make it the model in use. Everything else in the file is
    kept. Returns the file's path."""
    path = config_path() if path is None else path
    existing = read_config_file(path)
    data = dict(existing.data) if existing else {}
    models = dict(data.get("models") or {})
    entry: dict = {}
    if base_url:
        entry["base_url"] = base_url
    if api_key:
        entry["api_key"] = api_key
    if timeout_seconds is not None:
        entry["timeout_seconds"] = timeout_seconds
    models[model] = entry
    if use or not data.get("model"):
        data["model"] = model
    data["models"] = models
    # "model" first: it is what a reader looks for.
    ordered = {"model": data.pop("model"), **data}
    _write_private(path, json.dumps(ordered, indent=2) + "\n")
    return path


def use_model(model: str, path: str | None = None) -> str:
    """Make `model`, already in the file, the one in use."""
    path = config_path() if path is None else path
    existing = read_config_file(path)
    if existing is None or model not in existing.models:
        raise ConfigError(f"{model} isn't in {path}.")
    data = dict(existing.data)
    data.pop("model", None)
    _write_private(path, json.dumps({"model": model, **data}, indent=2) + "\n")
    return path


def replace_models(models: dict[str, dict], model: str, path: str | None = None) -> str:
    """Make `models` (id → its settings, as written in the file) the
    file's whole list, with `model` in use. The file's other fields are
    kept. Returns the file's path."""
    path = config_path() if path is None else path
    existing = read_config_file(path)
    data = dict(existing.data) if existing else {}
    data.pop("model", None)
    data["models"] = models
    _write_private(path, json.dumps({"model": model, **data}, indent=2) + "\n")
    return path


def entry_fields(entry: ModelEntry) -> dict:
    """An entry as the file writes it: only the fields it has."""
    fields: dict = {}
    if entry.base_url:
        fields["base_url"] = entry.base_url
    if entry.api_key:
        fields["api_key"] = entry.api_key
    if entry.timeout_seconds is not None:
        fields["timeout_seconds"] = entry.timeout_seconds
    return fields
