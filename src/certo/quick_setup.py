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
from .config_file import (
    ConfigFile,
    ModelEntry,
    config_path,
    entry_fields,
    expand,
    llm_values,
    read_config_file,
    replace_models,
)
from .provider_models import KeyRefused, ListError, list_models, month, split_versions, usable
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
OLLAMA = "Ollama (local models, no key)"
SERVER = "A model server at an address (vLLM, LM Studio, llama.cpp...)"
ANOTHER = "Another provider (advanced: a LiteLLM model id)"
TYPE_ID = "Another model (type its id)"
ADD_ONE = "Add one (type its LiteLLM id)"
# How a model with no price in LiteLLM's list is marked.
NO_PRICE = "new: no price yet"
# The line that opens a provider's other versions of its models.
MORE_VERSIONS = "{count} more versions (dated copies, audio, search...)"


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


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'s' if count != 1 else ''}"


# --- What the menu lists ------------------------------------------------------


@dataclass(frozen=True)
class Item:
    """A line of the setup's menu: a cloud provider, Ollama, a model
    server at an address, or any LiteLLM id."""

    kind: str  # "provider" | "ollama" | "server" | "other"
    provider: Provider | None = None


def _item_name(item: Item) -> str:
    """A menu line in a few words, for the choices shown above each menu."""
    if item.provider is not None:
        return _name(item.provider)
    return {"ollama": "Ollama", "server": "a model server", "other": "another provider"}[item.kind]


def group_of(model: str, providers: list[Provider]) -> Item:
    """Which line of the menu a model of the file belongs to."""
    prefix = model.split("/", 1)[0] if "/" in model else ""
    if prefix in ("ollama", "ollama_chat"):
        return Item("ollama")
    if prefix == "hosted_vllm":
        return Item("server")
    provider = next((p for p in providers if p.id == prefix and p.key_env and p.model), None)
    return Item("provider", provider) if provider else Item("other")


def provider_menu(providers: list[Provider], env: Mapping[str, str]) -> list[tuple[Provider, str]]:
    """The cloud providers with the label each gets: those whose key is
    exported first, in the providers' order, then the others."""
    cloud = [p for p in providers if p.key_env and p.model]
    found = [p for p in cloud if (env.get(p.key_env or "") or "").strip()]
    return [(p, f"{_name(p)} (key found in {p.key_env})") for p in found] + [
        (p, _name(p)) for p in cloud if p not in found
    ]


def setup_menu(
    providers: list[Provider],
    env: Mapping[str, str],
    existing: dict[str, ModelEntry],
    ollama_here: bool,
) -> tuple[list[Item], list[str], set[int]]:
    """The menu's items, their labels, and the ones ticked at first: the
    lines the file already has models for; with no file yet, the
    providers whose key is exported and Ollama when it runs here."""
    counts: dict[Item, int] = {}
    for model in existing:
        item = group_of(model, providers)
        counts[item] = counts.get(item, 0) + 1
    items, labels, ticked = [], [], set()

    def add(item: Item, label: str, tick: bool) -> None:
        count = counts.get(item, 0)
        if count:
            label += f" · {_plural(count, 'model')} set up"
        if count or tick:
            ticked.add(len(items))
        items.append(item)
        labels.append(label)

    for provider, label in provider_menu(providers, env):
        found = (env.get(provider.key_env or "") or "").strip()
        add(Item("provider", provider), label, bool(found) and not existing)
    add(Item("ollama"), OLLAMA + (" · running on this computer" if ollama_here else ""), False)
    if ollama_here and not existing:
        ticked.add(len(items) - 1)
    add(Item("server"), SERVER, False)
    add(Item("other"), ANOTHER, False)
    return items, labels, ticked


# --- Keys ---------------------------------------------------------------------


def _ask_key(
    prompter: Prompter,
    env: Mapping[str, str],
    question: str = "Does this server need a key?",
    optional: bool = True,
) -> tuple[str | None, str | None]:
    """How a key is kept: (as written in the file, the value to try it
    with). The user chooses between the file and a variable; Enter on an
    empty answer gives no key."""
    options = [
        *(["No key"] if optional else []),
        "Type it: it is saved in the config file (readable only by you)",
        "It is in an environment variable: the file names the variable",
    ]
    index = prompter.choose(question, options, 0) + (0 if optional else 1)
    if index == 0:
        return None, None
    if index == 1:
        key = prompter.secret("Key (hidden, Enter to skip)")
        return (key or None), (key or None)
    while True:
        name = prompter.ask("Variable name (Enter to skip)").strip().lstrip("$").strip("{}")
        if not name:
            return None, None
        value = (env.get(name) or "").strip()
        if value:
            return f"${{{name}}}", value
        prompter.say(f"{name} isn't set in this shell. Export it first, or type another name.")


def _saved_key(
    entries: list[ModelEntry], path: str, env: Mapping[str, str]
) -> tuple[str, str] | None:
    """The key the file already has for these models: (as written, its
    value), or None."""
    for entry in entries:
        if entry.api_key:
            try:
                return entry.api_key, expand(entry.api_key, env, path, "a saved key")
            except ConfigError:
                return None
    return None


# --- Choosing models ----------------------------------------------------------


def _model_label(model: str, recommended: str | None) -> str:
    """A model's line: its name without the provider, its release month
    when known, and whether it is the provider's recommended one."""
    label = model.split("/", 1)[-1]
    released = getattr(model, "released", None)
    if released is not None:
        label += f" · {month(released)}"
    if recommended and model == recommended:
        label += " · recommended"
    if getattr(model, "unpriced", False):
        label += f" · {NO_PRICE}"
    return label


def _choose_models(
    prompter: Prompter,
    question: str,
    models: list[str],
    ticked: list[str],
    type_default: str | None = None,
    recommended: str | None = None,
) -> list[str]:
    """Some of `models`, in the order given (newest first where the
    provider says): the main ones, the other versions (dated copies,
    audio, search...) one choice away, or an id typed. `ticked`: ticked
    at first (the recommended model, else the first, when empty)."""
    models = [*[m for m in ticked if m not in models], *models]
    main, other = split_versions(models)
    main = [*[m for m in ticked if m in other], *main]
    other = [m for m in other if m not in main]
    first = recommended if recommended in models else models[0]
    wanted = set(ticked) or {first}
    more = [MORE_VERSIONS.format(count=len(other))] if other else []

    def labels(listed: list[str]) -> list[str]:
        return [_model_label(m, recommended) for m in listed]

    options = [*labels(main), *more, TYPE_ID]
    picked = prompter.choose_many(question, options, {main.index(m) for m in wanted if m in main})
    listed, typed_at = main, len(options) - 1
    if more and len(main) in picked:
        every = [*main, *other]
        again = {i for i in picked if i < len(main)}
        picked = prompter.choose_many(question, [*labels(every), TYPE_ID], again)
        listed, typed_at = every, len(every)
    result = [listed[i] for i in picked if i < len(listed)]
    if typed_at in picked:
        typed = prompter.ask("Model id (Enter to skip)", type_default)
        if typed:
            result.append(typed)
    return list(dict.fromkeys(result))


def _provider_choices(
    prompter: Prompter,
    env: Mapping[str, str],
    provider: Provider,
    config: ConfigFile | None,
    list_fn: Callable[[Provider, str], list[str]],
) -> list[Choice]:
    """A cloud provider's key (the file's, the environment's, or asked),
    then the models it can use that the user ticks."""
    say = prompter.say
    name, key_env = _name(provider), provider.key_env or ""
    mine = {
        m: e
        for m, e in (config.models.items() if config else ())
        if group_of(m, [provider]).provider is provider
    }
    saved = _saved_key(list(mine.values()), config.path, env) if config else None
    stored, value = saved if saved else (None, (env.get(key_env) or "").strip())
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
        whose = "the key you gave" if stored else f"the key in {key_env}"
        say(f"{name} refused {whose} ({exc}), so it is left out. /setup can add it later.")
        return []
    except ListError as exc:
        say(f"Couldn't read {name}'s list of models ({exc}).")
        models = []
    if not models and not mine:
        typed = prompter.ask("Model (Enter to skip)", provider.model)
        picked = [_with_prefix(provider, typed)] if typed else []
    else:
        picked = _choose_models(
            prompter,
            f"Which {name} models? Newest first",
            models,
            list(mine),
            provider.model,
            provider.model,
        )
        unpriced = [m for m in models if getattr(m, "unpriced", False) and m in picked]
        picked = [_with_prefix(provider, m) for m in picked]
        for model in unpriced:
            say(
                f"{model} is too new for Certo's price list: its cost shows as unknown, "
                "and a cost limit (CERTO_MAX_TASK_COST) can't stop it."
            )
    if not picked:
        say(f"No {name} model chosen, so {name} is left out.")
    return [Choice(model, f"{name}: {model}", api_key=stored) for model in picked]


def _local_models(
    prompter: Prompter,
    kind: str,
    address: str,
    names: list[str],
    mine: dict[str, ModelEntry],
    stored_key: str | None,
) -> list[Choice]:
    """The models the user ticks among those a local server has."""
    prefix = "ollama" if kind == "ollama" else "hosted_vllm"
    ids = [f"{prefix}/{n}" for n in names]
    ticked = [m for m in mine if m.startswith(prefix + "/")]
    if not ticked and kind == "ollama":
        ollama = next(p for p in load_providers() if p.id == "ollama")
        ticked = [ids[_preferred_installed(ollama, names)]]
    where = "Ollama" if kind == "ollama" else "the server"
    picked = _choose_models(prompter, f"Which models on {where} at {address}?", ids, ticked)
    return [
        Choice(
            m if "/" in m else f"{prefix}/{m}",
            f"{m.split('/', 1)[-1]} at {address}",
            base_url=address,
            api_key=stored_key,
            timeout_seconds=LOCAL_TIMEOUT_SECONDS,
        )
        for m in picked
    ]


def _server_choices(
    prompter: Prompter,
    env: Mapping[str, str],
    kind: str,
    config: ConfigFile | None,
    fetch_server: Callable[[str, str | None], tuple[str, str, list[str]]],
) -> list[Choice]:
    """Ollama (`kind` "ollama") or a model server at an address: the
    address (the file's, or Ollama's usual one, as the default), a key if
    the server wants one, then its models to tick."""
    say = prompter.say
    wanted = "ollama" if kind == "ollama" else "server"
    mine = {
        m: e for m, e in (config.models.items() if config else ()) if group_of(m, []).kind == wanted
    }
    default = next((e.base_url for e in mine.values() if e.base_url), None)
    if kind == "ollama":
        default = default or OLLAMA_HERE
        address = prompter.ask("Ollama's address (Enter for the one shown)", default)
    else:
        address = prompter.ask(
            "The server's address, for example http://192.168.1.20:8001 (Enter to skip)",
            default,
        )
    if not address:
        say("No address given, so no model server is set up.")
        return []
    saved = _saved_key(list(mine.values()), config.path, env) if config else None
    stored, key = saved if saved else (None, None)
    try:
        try:
            found, at, names = fetch_server(address, key)
        except NeedsKey:
            if key:
                raise
            say("The server wants a key.")
            stored, key = _ask_key(prompter, env)
            if not key:
                say("No key given, so the server is left out.")
                return []
            found, at, names = fetch_server(address, key)
        else:
            if found == "openai" and not saved:
                stored, key = _ask_key(prompter, env)
    except NeedsKey:
        say("The server refused the key, so it is left out.")
        return []
    except ServerError as exc:
        if kind == "ollama":
            say(f"Ollama didn't answer at {address} ({exc}), so it is left out.")
        else:
            say(f"Nothing answered at {address} ({exc}), so the server is left out.")
        say("Check the address.")
        if kind == "ollama":
            say("If Ollama runs on another machine, start it there with OLLAMA_HOST=0.0.0.0.")
        return []
    if not names:
        say(f"The server at {at} has no models yet, so it is left out.")
        return []
    return _local_models(prompter, found, at, names, mine, stored)


def _other_choices(prompter: Prompter, config: ConfigFile | None) -> list[Choice]:
    """Any LiteLLM ids: the file's, kept or not, and one more typed."""
    mine = {
        m: e
        for m, e in (config.models.items() if config else ())
        if group_of(m, []).kind == "other"
    }
    # group_of with no providers calls every cloud id "other": keep only
    # ids no provider of the menu takes.
    providers = load_providers()
    mine = {m: e for m, e in mine.items() if group_of(m, providers).kind == "other"}
    kept: list[Choice] = []
    add = True
    if mine:
        names = list(mine)
        picked = prompter.choose_many(
            "Which of these do you keep?", [*names, ADD_ONE], set(range(len(names)))
        )
        kept = [
            Choice(n, n, mine[n].base_url, mine[n].api_key, mine[n].timeout_seconds)
            for i, n in enumerate(names)
            if i in picked
        ]
        add = len(names) in picked
    if not add:
        return kept
    model = prompter.ask("LiteLLM model id, for example mistral/mistral-large (Enter to skip)")
    if not model:
        return kept
    key = prompter.secret("Its API key (hidden, Enter to skip)") or None
    base_url = prompter.ask("Its address, if it has one (Enter to skip)")
    base_url = normalize_base_url(base_url) if base_url else None
    timeout = LOCAL_TIMEOUT_SECONDS if base_url else None
    return [*kept, Choice(model, model, base_url=base_url, api_key=key, timeout_seconds=timeout)]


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


def describe_config(config: ConfigFile) -> list[str]:
    """The file's models, one line each, the one in use marked."""
    lines = []
    for model, entry in config.models.items():
        where = f" at {entry.base_url}" if entry.base_url else ""
        mark = " (in use)" if model == config.model else ""
        lines.append(f"  • {model}{where}{mark}")
    return lines


def _entry(choice: Choice) -> dict:
    return entry_fields(ModelEntry(choice.base_url, choice.api_key, choice.timeout_seconds))


# --- The setup ----------------------------------------------------------------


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
    """Show the models set up, let the user tick and untick them, save
    the list in config.json (`path`), and test the new ones. True when
    the model in use works (its test call passed, or it was there
    before). `again`: what to type to run the setup once more."""
    env = os.environ if env is None else env
    path = config_path() if path is None else path
    old_path = user_settings_path() if old_path is None else old_path
    fetch_ollama = fetch_models or (lambda url: fetch_ollama_models(url, OLLAMA_PROBE_SECONDS))
    providers = load_providers()
    say = prompter.say
    chosen: list[Choice] = []
    try:
        config = read_config_file(path)
        old = _old_settings(old_path) if config is None else None
        if old is not None and prompter.confirm(f"Use your model from Certo 0.2? {old.label}"):
            chosen.append(old)
        if not chosen:
            existing = dict(config.models) if config else {}
            if config is not None and existing:
                say(f"Your models now ({path}):")
                for line in describe_config(config):
                    say(line)
                say("Tick or untick below to change them.")
            try:
                ollama_here = bool(fetch_ollama(OLLAMA_HERE))
            except (OSError, ValueError):
                ollama_here = False
            items, labels, ticked = setup_menu(providers, env, existing, ollama_here)
            picked = prompter.choose_many(
                "Which models do you use? Cloud providers and local ones", labels, ticked
            )
            names = [_item_name(items[i]) for i in picked]
            for step, index in enumerate(picked, start=1):
                item = items[index]
                here = f"Now: {names[step - 1]} ({step} of {len(picked)})"
                context = [f"You picked: {', '.join(names)}"]
                with prompter.about(*context, *([here] if len(picked) > 1 else [])):
                    if item.kind == "provider" and item.provider is not None:
                        chosen += _provider_choices(
                            prompter, env, item.provider, config, list_provider_models
                        )
                    elif item.kind in ("ollama", "server"):
                        chosen += _server_choices(prompter, env, item.kind, config, fetch_server)
                    else:
                        chosen += _other_choices(prompter, config)
        chosen = list({c.model: c for c in chosen}.values())
        if not chosen:
            kept = " Your configuration is unchanged." if config is not None else ""
            say(f"No model was chosen, so nothing was saved.{kept} To try again: {again}")
            return False
        current = config.model if config is not None else None
        in_use = next((c for c in chosen if c.model == current), chosen[0])
        if len(chosen) > 1:
            labels = [c.label + (" (in use now)" if c.model == current else "") for c in chosen]
            index = prompter.choose(
                "Which one do you want to use now? (/model switches)",
                labels,
                chosen.index(in_use),
            )
            in_use = chosen[index]
    except Cancelled:
        say(f"\nSetup cancelled. Nothing was written. To start it again: {again}")
        return False
    except ConfigError as exc:
        say(f"Error: {exc}")
        return False

    before = set(config.models) if config is not None else set()
    try:
        replace_models({c.model: _entry(c) for c in chosen}, in_use.model, path)
        saved = read_config_file(path)
    except (ConfigError, OSError) as exc:
        say(f"Error: couldn't save the settings: {exc}")
        return False
    removed = sorted(before - {c.model for c in chosen})
    say(f"Saved in {path}" + (f" (removed: {', '.join(removed)})" if removed else ""))
    if env is os.environ:
        forget_settings_files()  # the next run reads the file again
        _say_what_wins(in_use.model, say)
    ok = True
    new = [c for c in chosen if c.model not in before]
    for choice in sorted(new, key=lambda c: c is not in_use):
        values = {"CERTO_LLM_MODEL": choice.model, **llm_values(saved, env, choice.model)}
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
