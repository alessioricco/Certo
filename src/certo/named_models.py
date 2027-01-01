"""Models by the name `models.yaml` enables them under, for `--model NAME`
and the session's `/model`.

`--model` takes either a LiteLLM model id (`provider/model`, as before) or
the name of a model enabled in `models.yaml`. A name brings the whole
entry: its model id, key, address, reasoning effort, timeout and context
window, so `--model qwen4-35b-local` runs on the Ollama server that entry
names, not on whatever `.env` points at (DECISIONS.md, 2026-12-06).

No SDK import: the session lists the models at start.
"""

from __future__ import annotations

import difflib
import os
from collections.abc import Sequence
from dataclasses import dataclass

from .config import Config, ConfigError, override_llm
from .model_catalog import ModelCatalogEntry, ModelCatalogError


def is_model_id(value: str) -> bool:
    """A LiteLLM model id (`provider/model`), not a name from models.yaml."""
    return "/" in value


def enabled_models(cfg: Config, project_dir: str = "") -> list[ModelCatalogEntry]:
    """The models `models.yaml` enables, in the list's order. Raises
    `ModelCatalogError` when the model files can't be found or read."""
    from .catalog_check import load_checked_catalog

    catalog = load_checked_catalog(
        cfg.models_file,
        cfg.models_list_file,
        task_profiles_file=cfg.task_profiles_file,
        escalation_file=cfg.escalation_file,
        mode="named",
        project_dir=project_dir,
    )
    return [m for m in catalog.models if m.activated]


def has_models_file(cfg: Config, project_dir: str = "") -> bool:
    """Whether a `models.yaml` is found: without one, `--model` takes only
    LiteLLM ids, as before names existed."""
    from .model_files import MODELS_FILE, find_layers

    path = find_layers(MODELS_FILE, cfg.models_file, project_dir)
    return path is not None and os.path.isfile(path)


def closest(name: str, names: Sequence[str]) -> str | None:
    """The name in `names` that `name` most likely meant, or None."""
    found = difflib.get_close_matches(name, list(names), n=1, cutoff=0.6)
    if found:
        return found[0]
    starting = [n for n in names if n.startswith(name)]
    return starting[0] if len(starting) == 1 else None


def unknown_name_message(name: str, names: Sequence[str]) -> str:
    """What to say about a name that isn't an enabled model."""
    guess = closest(name, names)
    if guess:
        return f"{name!r} isn't one of your models. Did you mean {guess}?"
    listed = ", ".join(names) or "none"
    return f"{name!r} isn't one of your models (enabled in models.yaml: {listed})."


def config_for_entry(cfg: Config, entry: ModelCatalogEntry) -> Config:
    """`cfg` with the LLM fields fully replaced by one catalog entry. A
    field the entry leaves unset is cleared ("" not None), so a keyless
    local model never inherits another provider's key from `cfg`."""
    return override_llm(
        cfg,
        model=entry.model,
        api_key=entry.api_key or "",
        base_url=entry.base_url or "",
        reasoning_effort=entry.reasoning_effort or "",
        timeout_seconds=entry.timeout_seconds,
        context_tokens=entry.context_tokens,
    )


def _config_file_entry(cfg: Config, model: str) -> Config | None:
    """`cfg` with the LLM fields replaced by config.json's entry for
    `model`, or None when the file doesn't list it. A field the entry
    leaves unset is cleared, as in `config_for_entry`."""
    from .config_file import llm_values, read_config_file

    config = read_config_file()
    if config is None or model not in config.models:
        return None
    values = llm_values(config, os.environ, model)
    timeout = values.get("CERTO_LLM_TIMEOUT_SECONDS")
    return override_llm(
        cfg,
        model=model,
        api_key=values.get("CERTO_LLM_API_KEY", ""),
        base_url=values.get("CERTO_LLM_BASE_URL", ""),
        timeout_seconds=int(timeout) if timeout else None,
    )


def config_for_model_flag(
    cfg: Config, value: str, *, project_dir: str = "", setting: str = "--model"
) -> tuple[Config, bool]:
    """`cfg` with the model `--model VALUE` asks for, and whether VALUE was
    a name from models.yaml. A model listed in config.json brings its entry
    there (key, address, timeout). Another model id (with a `/`) replaces
    only the model, as before. A name brings its models.yaml entry; without
    a models.yaml it is taken as a model id. Raises ConfigError for a name
    that isn't an enabled model, with the closest one."""
    from_file = _config_file_entry(cfg, value)
    if from_file is not None:
        return from_file, False
    if is_model_id(value) or not has_models_file(cfg, project_dir):
        return override_llm(cfg, model=value), False
    try:
        enabled = enabled_models(cfg, project_dir)
    except ModelCatalogError as exc:
        raise ConfigError(f"{setting} {value} needs the model files: {exc}") from exc
    entry = next((m for m in enabled if m.name == value), None)
    if entry is None:
        raise ConfigError(
            f"{setting}: {unknown_name_message(value, [m.name for m in enabled])} "
            "A LiteLLM model id (provider/model) also works."
        )
    return config_for_entry(cfg, entry), True


@dataclass(frozen=True)
class ModelChoice:
    """One line of the session's `/model` list."""

    name: str
    model: str
    where: str  # "local, turing.local:11434" or "cloud, $0.1/$0.5"


def _where_url(model: str, base_url: str | None) -> str:
    """ "local, host:port" for a local model, else its price."""
    from urllib.parse import urlparse

    from .model_pricing import is_local_model, litellm_price

    if is_local_model(model, base_url):
        host = urlparse(base_url or "").netloc
        return f"local, {host}" if host else "local"
    price = litellm_price(model)
    return f"cloud, ${price[0]:g}/${price[1]:g}" if price else "cloud, price unknown"


def _where(entry: ModelCatalogEntry) -> str:
    from urllib.parse import urlparse

    from .model_pricing import described_price, is_local, litellm_price

    if is_local(entry):
        host = urlparse(entry.base_url or "").netloc
        return f"local, {host}" if host else "local"
    price = litellm_price(entry.model) or described_price(entry.description)
    return f"cloud, ${price[0]:g}/${price[1]:g}" if price else "cloud, price unknown"


def model_choices(cfg: Config, project_dir: str = "") -> tuple[ModelChoice, ...]:
    """The models for the session's `/model`: config.json's, else the ones
    models.yaml enables; () when there are none or they can't be read (then
    `/model` takes model ids)."""
    from .config_file import read_config_file

    try:
        config = read_config_file()
    except ConfigError:
        config = None
    if config is not None and config.models:
        return tuple(
            ModelChoice(model, model, _where_url(model, entry.base_url))
            for model, entry in config.models.items()
        )
    if not has_models_file(cfg, project_dir):
        return ()
    try:
        enabled = enabled_models(cfg, project_dir)
    except (ModelCatalogError, ConfigError, OSError):
        return ()
    return tuple(ModelChoice(m.name, m.model, _where(m)) for m in enabled)
