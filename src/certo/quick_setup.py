"""Setup: the models, chosen where you are, saved in config.json (NEXT.md,
slice 1).

The order follows what the computer already has:

1. the Certo 0.2 settings file, when there is no config.json yet: its
   model is offered and copied over;
2. a cloud provider, from one menu: those whose key is exported in the
   shell (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, ...) first, then the
   others, whose key is typed (saved in the file) or named as `${NAME}`.
   The provider's own list of models for that key is then shown
   (provider_models.py). An exported standard key is never copied: the
   file keeps no key, and the variable is read each time;
3. then a local model: Ollama on this computer, or a server at an address
   the user gives (Ollama, or any OpenAI-compatible server such as vLLM),
   with the key it needs written in the file or named as `${NAME}`.

Each model saved is tested with the same call as `certo check`. The
interactive session runs this by itself when no model works, and as
`/setup`; `certo "task"` in a terminal offers it instead of stopping with
an error. Questions go through `init_cmd.Prompter`, so the same code asks
in the session's input box, in arrow-key menus, or in a test.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TextIO

from .config import ConfigError, forget_settings_files, load_settings_files, user_settings_path
from .config_file import config_path, llm_values, read_config_file, save_model
from .provider_models import KeyRefused, ListError, list_models, usable
from .init_cmd import (
    Cancelled,
    Prompter,
    Provider,
    _preferred_installed,
    fetch_ollama_models,
    _with_prefix,
    load_providers,
    normalize_base_url,
    run_check,
)

# How long to wait for an Ollama server on this computer before deciding
# there is none: it answers at once when it runs.
OLLAMA_PROBE_SECONDS = 1.0
SERVER_PROBE_SECONDS = 5.0
OLLAMA_HERE = "http://localhost:11434"
# How long one answer from a local model may take: it can need more than
# the default 300 seconds to think.
LOCAL_TIMEOUT_SECONDS = 1200
ANOTHER = "Another provider (any LiteLLM model id)"
TYPE_ID = "Another model (type its id)"
# The models shown at first in a provider's list; the rest one choice away.
SHOWN_MODELS = 12


@dataclass(frozen=True)
class Choice:
    """A model to save: what goes in config.json, and how to say it."""

    model: str
    label: str
    base_url: str | None = None
    # As written in the file: a key, or `${NAME}`. None for a provider
    # whose standard variable is read.
    api_key: str | None = field(default=None, repr=False)
    timeout_seconds: int | None = None


class ServerError(Exception):
    """A server at an address didn't answer as Ollama or OpenAI do."""


class NeedsKey(ServerError):
    """The server answered 401 or 403: it wants a key."""


def _get_json(url: str, key: str | None, timeout: float) -> dict:
    request = urllib.request.Request(url)
    if key:
        request.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise NeedsKey(str(exc)) from None
        raise ServerError(str(exc)) from None
    except (OSError, ValueError) as exc:
        raise ServerError(str(exc)) from None


def fetch_server_models(
    base_url: str, key: str | None = None, timeout: float = SERVER_PROBE_SECONDS
) -> tuple[str, str, list[str]]:
    """What a server at `base_url` serves: ("ollama", address, names) or
    ("openai", address ending in /v1, ids). Raises NeedsKey when it wants a
    key, ServerError when it answers neither way."""
    base = normalize_base_url(base_url)
    if not base.endswith("/v1"):
        try:
            data = _get_json(f"{base}/api/tags", None, timeout)
            names = [m["name"] for m in data.get("models", []) if m.get("name")]
            return "ollama", base, names
        except NeedsKey:
            raise
        except ServerError:
            pass
        api = f"{base}/v1"
    else:
        api = base
    data = _get_json(f"{api}/models", key, timeout)
    ids = [m["id"] for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
    return "openai", api, ids


def _name(provider: Provider) -> str:
    return provider.label.split(" (", 1)[0]


def provider_menu(providers: list[Provider], env: Mapping[str, str]) -> list[tuple[Provider, str]]:
    """The cloud providers with the label each gets: those whose key is
    exported first, in the providers' order, then the others."""
    cloud = [p for p in providers if p.key_env and p.model]
    found = [p for p in cloud if (env.get(p.key_env or "") or "").strip()]
    return [(p, f"{_name(p)} (key found in {p.key_env})") for p in found] + [
        (p, _name(p)) for p in cloud if p not in found
    ]


def _old_settings(path: str) -> Choice | None:
    """The model of a Certo 0.2 settings file, with its key as written (a
    `${NAME}` stays a reference), or None when it has none."""
    if not os.path.isfile(path):
        return None
    from dotenv import dotenv_values

    values = dotenv_values(path, interpolate=False)
    model = (values.get("CERTO_LLM_MODEL") or "").strip()
    if not model:
        return None
    timeout = (values.get("CERTO_LLM_TIMEOUT_SECONDS") or "").strip()
    return Choice(
        model,
        f"{model}, from your Certo 0.2 settings ({path})",
        base_url=(values.get("CERTO_LLM_BASE_URL") or "").strip() or None,
        api_key=(values.get("CERTO_LLM_API_KEY") or "").strip() or None,
        timeout_seconds=int(timeout) if timeout.isdigit() else None,
    )


def _ask_key(
    prompter: Prompter,
    env: Mapping[str, str],
    question: str = "Does this server need a key?",
    optional: bool = True,
) -> tuple[str | None, str | None]:
    """How a key is kept: (as written in the file, the value to try it
    with). The user chooses between the file and a variable."""
    options = [
        *(["No key"] if optional else []),
        "Type it: it is saved in the config file (readable only by you)",
        "It is in an environment variable: the file names the variable",
    ]
    index = prompter.choose(question, options, 0) + (0 if optional else 1)
    if index == 0:
        return None, None
    if index == 1:
        key = prompter.secret("Key (hidden)")
        return (key or None), (key or None)
    while True:
        name = prompter.ask("Variable name (for example SERVER_API_KEY)").strip().lstrip("$")
        name = name.strip("{}")
        if not name:
            return None, None
        value = (env.get(name) or "").strip()
        if value:
            return f"${{{name}}}", value
        prompter.say(f"{name} isn't set in this shell. Export it first, or type another name.")


def _pick(prompter: Prompter, names: list[str], preferred: int, what: str) -> str:
    if len(names) == 1:
        return names[0]
    return names[prompter.choose(f"Which {what}?", names, preferred)]


def _server_choice(
    prompter: Prompter,
    env: Mapping[str, str],
    base_url: str,
    fetch: Callable[[str, str | None], tuple[str, str, list[str]]],
) -> Choice | None:
    """The model to use on the server at `base_url`, or None (it said why)."""
    key = stored = None
    try:
        try:
            kind, address, names = fetch(base_url, None)
        except NeedsKey:
            prompter.say("The server wants a key.")
            stored, key = _ask_key(prompter, env)
            if not key:
                return None
            kind, address, names = fetch(base_url, key)
        else:
            if kind == "openai":
                stored, key = _ask_key(prompter, env)
    except NeedsKey:
        prompter.say("The server refused the key.")
        return None
    except ServerError as exc:
        prompter.say(f"No model server answered at {base_url} ({exc}). Check the address.")
        return None
    if not names:
        prompter.say(f"The server at {address} has no models yet.")
        return None
    if kind == "ollama":
        ollama = next(p for p in load_providers() if p.id == "ollama")
        name = _pick(prompter, names, _preferred_installed(ollama, names), "installed model")
        return Choice(
            f"ollama/{name}",
            f"{name} on Ollama at {address}",
            base_url=address,
            timeout_seconds=LOCAL_TIMEOUT_SECONDS,
        )
    name = _pick(prompter, names, 0, "model")
    return Choice(
        f"hosted_vllm/{name}",
        f"{name} at {address}",
        base_url=address,
        api_key=stored,
        timeout_seconds=LOCAL_TIMEOUT_SECONDS,
    )


def _local_choice(
    prompter: Prompter,
    env: Mapping[str, str],
    fetch_ollama: Callable[[str], list[str]],
    fetch_server: Callable[[str, str | None], tuple[str, str, list[str]]],
    also: bool,
) -> Choice | None:
    """Step 3: a local model, or None."""
    try:
        here = fetch_ollama(OLLAMA_HERE)
    except (OSError, ValueError):
        here = []
    options = []
    if here:
        options.append(f"Ollama on this computer ({len(here)} model{'s' * (len(here) != 1)})")
    options += ["A model server at an address (Ollama, vLLM, LM Studio...)", "No"]
    question = "Do you also use a local model?" if also else "Do you use a local model?"
    index = prompter.choose(question, options, len(options) - 1 if also else 0)
    if options[index] == "No":
        return None
    if here and index == 0:
        ollama = next(p for p in load_providers() if p.id == "ollama")
        name = _pick(prompter, here, _preferred_installed(ollama, here), "installed model")
        return Choice(
            f"ollama/{name}",
            f"{name} on Ollama on this computer",
            base_url=OLLAMA_HERE,
            timeout_seconds=LOCAL_TIMEOUT_SECONDS,
        )
    address = prompter.ask("Address (for example http://192.168.1.20:11434)")
    if not address:
        return None
    return _server_choice(prompter, env, address, fetch_server)


def _choose_models(prompter: Prompter, provider: Provider, models: list[str]) -> list[str]:
    """Some of the provider's models, the recommended one ticked: the
    first ones, all of them one choice away, or ids typed."""
    question = f"Which {_name(provider)} models?"
    shown = models[:SHOWN_MODELS]
    more = [f"All {len(models)} models"] if len(models) > len(shown) else []
    options = [*shown, *more, TYPE_ID]
    picked = prompter.choose_many(question, options, {0})
    listed, typed_at = shown, len(options) - 1
    if more and len(shown) in picked:
        ticked = {i for i in picked if i < len(shown)}
        picked = prompter.choose_many(question, [*models, TYPE_ID], ticked)
        listed, typed_at = models, len(models)
    result = [listed[i] for i in picked if i < len(listed)]
    if typed_at in picked:
        result.append(_with_prefix(provider, prompter.ask("Model id", provider.model)))
    return list(dict.fromkeys(result))


def _other_choice(prompter: Prompter) -> Choice | None:
    """Any LiteLLM model id, with its key and address if it needs them."""
    model = ""
    while not model:
        model = prompter.ask("LiteLLM model id (for example deepseek/deepseek-chat)")
    key = prompter.secret("API key (hidden, Enter to skip)") or None
    base_url = prompter.ask("Base URL (Enter to skip)")
    base_url = normalize_base_url(base_url) if base_url else None
    timeout = LOCAL_TIMEOUT_SECONDS if base_url else None
    return Choice(model, model, base_url=base_url, api_key=key, timeout_seconds=timeout)


def _provider_choices(
    prompter: Prompter,
    env: Mapping[str, str],
    provider: Provider,
    list_fn: Callable[[Provider, str], list[str]],
) -> list[Choice]:
    """A provider's key, then the models it can use that the user ticks."""
    say = prompter.say
    name, key_env = _name(provider), provider.key_env or ""
    value = (env.get(key_env) or "").strip()
    stored = None
    if not value:
        where = f" Get one at {provider.key_url}" if provider.key_url else ""
        say(f"Certo needs your {name} API key.{where}")
        stored, value = _ask_key(prompter, env, f"Your {name} key:", optional=False)
        if not value:
            say(f"No key given, so {name} is left out. /setup can add it later.")
            return []
    try:
        models = usable(provider, list_fn(provider, value))
    except KeyRefused as exc:
        whose = f"the key in {key_env}" if stored is None else "the key you gave"
        say(f"{name} refused {whose} ({exc}), so it is left out. /setup can add it later.")
        return []
    except ListError as exc:
        say(f"Couldn't read {name}'s list of models ({exc}).")
        models = []
    if models:
        picked = _choose_models(prompter, provider, models)
    else:
        picked = [_with_prefix(provider, prompter.ask("Model", provider.model))]
    if not picked:
        say(f"No {name} model chosen.")
    return [Choice(model, f"{name}: {model}", api_key=stored) for model in picked]


def _cloud_choices(
    prompter: Prompter,
    env: Mapping[str, str],
    providers: list[Provider],
    list_fn: Callable[[Provider, str], list[str]],
) -> list[Choice]:
    """Step 2: the cloud providers the user ticks (those with a key found
    ticked already), and the models of each; [] for only a local model."""
    menu = provider_menu(providers, env)
    found = {i for i, (p, _l) in enumerate(menu) if (env.get(p.key_env or "") or "").strip()}
    options = [label for _p, label in menu] + [ANOTHER]
    picked = prompter.choose_many(
        "Which model providers do you use? (none: only a local model)", options, found
    )
    chosen: list[Choice] = []
    for index in picked:
        if index == len(menu):
            other = _other_choice(prompter)
            if other is not None:
                chosen.append(other)
        else:
            chosen += _provider_choices(prompter, env, menu[index][0], list_fn)
    return chosen


def _save(choice: Choice, path: str, use: bool) -> None:
    save_model(
        choice.model,
        base_url=choice.base_url,
        api_key=choice.api_key,
        timeout_seconds=choice.timeout_seconds,
        use=use,
        path=path,
    )


def quick_setup(
    prompter: Prompter,
    *,
    env: Mapping[str, str] | None = None,
    path: str | None = None,
    old_path: str | None = None,
    fetch_models: Callable[[str], list[str]] | None = None,
    fetch_server: Callable[[str, str | None], tuple[str, str, list[str]]] = fetch_server_models,
    list_provider_models: Callable[[Provider, str], list[str]] = list_models,
    check: Callable[[Mapping[str, str] | None, TextIO], bool] = run_check,
    again: str = "certo init",
) -> bool:
    """Ask for the models, save them in config.json (`path`), and test
    them. True when the model in use is saved and its test call passed.
    `again`: what to type to run the setup once more, for the messages."""
    env = os.environ if env is None else env
    path = config_path() if path is None else path
    old_path = user_settings_path() if old_path is None else old_path
    fetch_ollama = fetch_models or (lambda url: fetch_ollama_models(url, OLLAMA_PROBE_SECONDS))
    providers = load_providers()
    say = prompter.say
    chosen: list[Choice] = []
    try:
        existing = read_config_file(path)
        old = _old_settings(old_path) if existing is None else None
        if old is not None and prompter.confirm(f"Use your model from Certo 0.2? {old.label}"):
            chosen.append(old)
        if not chosen:
            chosen += _cloud_choices(prompter, env, providers, list_provider_models)
            local = _local_choice(prompter, env, fetch_ollama, fetch_server, bool(chosen))
            if local is not None:
                chosen.append(local)
        if not chosen:
            say(f"No model was chosen, so nothing was saved. To try again: {again}")
            return False
        in_use = chosen[0]
        if len(chosen) > 1:
            index = prompter.choose(
                "Which one do you want to use now? (/model switches)",
                [c.label for c in chosen],
                0,
            )
            in_use = chosen[index]
    except Cancelled:
        say(f"\nSetup cancelled. Nothing was written. To start it again: {again}")
        return False
    except ConfigError as exc:
        say(f"Error: {exc}")
        return False

    try:
        for choice in chosen:
            _save(choice, path, use=choice is in_use)
        config = read_config_file(path)
    except (ConfigError, OSError) as exc:
        say(f"Error: couldn't save the settings: {exc}")
        return False
    say(f"Saved in {path}")
    if env is os.environ:
        forget_settings_files()  # the next run reads the file again
        _say_what_wins(in_use.model, say)
    ok = True
    for choice in [in_use, *(c for c in chosen if c is not in_use)]:
        values = {"CERTO_LLM_MODEL": choice.model, **llm_values(config, env, choice.model)}
        passed = check(values, prompter.out)
        ok = ok and (passed or choice is not in_use)
        if not passed:
            say(f"Fix what the check says in {path}, or run the setup again: {again}")
    return ok


def _say_what_wins(model: str, say: Callable[[str], None]) -> None:
    """One line when the saved model isn't the one a run here will use:
    the shell or this folder's `.env` sets another, and those come first."""
    try:
        sources = load_settings_files()
    except ConfigError:
        return
    source = sources.get("CERTO_LLM_MODEL")
    using = (os.environ.get("CERTO_LLM_MODEL") or "").strip()
    if source is None or source.kind in ("config", "user", "settings") or using == model:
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
