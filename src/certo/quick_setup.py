"""Quick setup: one model, chosen where you are, with as few questions as
it takes (DECISIONS.md, 2026-12-08).

`certo init` builds a workspace with sample tasks and asks where to save
the settings. This is the short way, for someone who typed `certo` in a
project folder and has no model yet: it looks for what the computer
already has (a provider's key exported in the shell, an Ollama server with
models on this machine), offers that first, saves the choice for all
projects, and makes the same test call as `certo check`. The interactive
session runs it by itself when no model is set, and as `/setup`; `certo
"task"` in a terminal offers it instead of stopping with an error.

Only the model's own lines of the user settings file change: every other
setting in it is kept. Questions go through `init_cmd.Prompter`, so the
same code asks in the session's input box, in arrow-key menus, or as
numbered questions in a test.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TextIO

from .config import forget_settings_files, load_settings_files, user_settings_path
from .init_cmd import (
    Cancelled,
    Prompter,
    Provider,
    Settings,
    _active_lines,
    _preferred_installed,
    _settings_env,
    _write_private,
    describe_settings_file,
    fetch_ollama_models,
    gather_settings,
    load_providers,
    render_env,
    run_check,
)

# How long to wait for an Ollama server on this computer before deciding
# there is none: it answers at once when it runs.
OLLAMA_PROBE_SECONDS = 1.0
OTHER = "Another provider or model (a few questions)"
# The model's own settings: the lines quick setup replaces in a settings
# file. Everything else in the file stays as it is.
MODEL_SETTINGS = (
    "CERTO_LLM_MODEL",
    "CERTO_LLM_API_KEY",
    "CERTO_LLM_BASE_URL",
    "CERTO_LLM_TIMEOUT_SECONDS",
)


@dataclass(frozen=True)
class Found:
    """A model this computer can already use, with no key to type."""

    settings: Settings
    label: str


def detect(
    providers: list[Provider],
    env: Mapping[str, str],
    fetch_models: Callable[[str], list[str]] | None = None,
) -> list[Found]:
    """What is ready to use: each provider whose key is exported, in the
    providers' order, then an Ollama server on this computer that has a
    model installed."""
    found = []
    for provider in providers:
        if provider.key_env and provider.model and (env.get(provider.key_env) or "").strip():
            found.append(
                Found(
                    Settings(provider, provider.model, key_env=provider.key_env),
                    f"{provider.label.split(' (', 1)[0]}: {provider.model}, "
                    f"with the key in {provider.key_env}",
                )
            )
    ollama = next((p for p in providers if p.id == "ollama" and p.base_url), None)
    if ollama is not None:
        fetch = fetch_models or (lambda url: fetch_ollama_models(url, OLLAMA_PROBE_SECONDS))
        try:
            installed = fetch(ollama.base_url or "")
        except (OSError, ValueError):
            installed = []
        if installed:
            name = installed[_preferred_installed(ollama, installed)]
            found.append(
                Found(
                    Settings(ollama, f"ollama/{name}", base_url=ollama.base_url),
                    f"Ollama on this computer: {name} (local, no key, no cost)",
                )
            )
    return found


def _setting_name(line: str) -> str | None:
    """The variable an active `.env` line sets, or None (a comment, a blank)."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None
    return stripped.removeprefix("export ").split("=", 1)[0].strip()


def merge_env(old: str, settings: Settings) -> str:
    """`old` (a settings file's text) with its model lines replaced by
    `settings`; every other line is kept, in place. The new lines go where
    the first old model line was, or at the top."""
    new = _active_lines(settings)
    kept: list[str] = []
    at = None
    for line in old.splitlines():
        if _setting_name(line) in MODEL_SETTINGS:
            # The comments right above the line were about it.
            while kept and kept[-1].lstrip().startswith("#"):
                kept.pop()
            if at is None:
                at = len(kept)
            continue
        kept.append(line)
    if at is None:
        at = 0
        new = [*new, ""] if kept else new
    kept[at:at] = new
    return "\n".join(kept).rstrip("\n") + "\n"


def _has_model(path: str) -> bool:
    from dotenv import dotenv_values

    return bool((dotenv_values(path, interpolate=False).get("CERTO_LLM_MODEL") or "").strip())


def _no_flags() -> argparse.Namespace:
    return argparse.Namespace(provider=None, model=None, base_url=None, yes=False)


def quick_setup(
    prompter: Prompter,
    *,
    env: Mapping[str, str] | None = None,
    user_path: str | None = None,
    fetch_models: Callable[[str], list[str]] | None = None,
    check: Callable[[Mapping[str, str] | None, TextIO], bool] = run_check,
    again: str = "certo init",
) -> bool:
    """Ask for a model, save it for all projects, and test it. True when a
    model is saved and its test call passed. `again`: what to type to run
    the setup once more, for the messages."""
    env = os.environ if env is None else env
    user_path = user_settings_path() if user_path is None else user_path
    providers = load_providers()
    say = prompter.say
    try:
        found = detect(providers, env, fetch_models)
        settings = None
        if found:
            options = [f.label for f in found] + [OTHER]
            index = prompter.choose("Which model do you want to use?", options, 0)
            if index < len(found):
                settings = found[index].settings
        else:
            say(
                "Nothing ready was found on this computer: no provider key in the "
                "environment, and no Ollama server with a model."
            )
        if settings is None:
            settings = gather_settings(
                _no_flags(),
                prompter,
                providers=providers,
                env=env,
                interactive=True,
                **({"fetch_models": fetch_models} if fetch_models else {}),
            )
        if settings is None:  # never, with interactive=True
            return False
        if not settings.has_key and not settings.base_url:
            where = f" Get one at {settings.provider.key_url}." if settings.provider.key_url else ""
            say(f"No API key given, so nothing was saved.{where} To try again: {again}")
            return False
        if os.path.isfile(user_path) and _has_model(user_path):
            say(
                f"You already have a model for all projects in {user_path}: "
                f"{describe_settings_file(user_path)}."
            )
            if not prompter.confirm(f"Replace it with {settings.model}?"):
                say("Kept your settings; nothing was written.")
                return False
    except Cancelled:
        say(f"\nSetup cancelled. Nothing was written. To start it again: {again}")
        return False
    except ValueError as exc:
        say(f"Error: {exc}")
        return False

    if os.path.isfile(user_path):
        with open(user_path, encoding="utf-8") as f:
            text = merge_env(f.read(), settings)
    else:
        text = render_env(providers, settings)
    os.makedirs(os.path.dirname(user_path), exist_ok=True)
    _write_private(user_path, text)
    say(f"Saved for all projects in {user_path}")
    if env is os.environ:
        forget_settings_files()  # the next run reads the file again
        _say_what_wins(settings, say)
    ok = check(_settings_env(settings, env), prompter.out)
    if not ok:
        say(f"Fix what the check says in {user_path}, or run the setup again: {again}")
    return ok


def _say_what_wins(settings: Settings, say: Callable[[str], None]) -> None:
    """One line when the saved model isn't the one a run here will use:
    the shell or this folder's `.env` sets another, and those come first."""
    sources = load_settings_files()
    source = sources.get("CERTO_LLM_MODEL")
    using = (os.environ.get("CERTO_LLM_MODEL") or "").strip()
    if source is None or source.kind in ("user", "settings") or using == settings.model:
        return
    if source.kind == "environment":
        say(
            f"Note: CERTO_LLM_MODEL is set in your shell ({using}), and the shell comes "
            "first. Unset it there to use the model you just saved."
        )
    else:
        say(
            f"Note: this folder's .env sets its own model ({using}), which comes first "
            "in this folder. Other folders use the model you just saved."
        )
