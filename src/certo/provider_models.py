"""The models a provider's key can use, for the setup's menu (NEXT.md,
slice 1).

Each cloud provider in `starter/providers.toml` with a `models_url` lists
its models there; the key is sent as that provider expects. The list is
cut to what Certo can drive: chat models that LiteLLM's installed price
list knows and marks as able to call tools. No SDK import.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date, datetime, timezone

from .init_cmd import Provider

LIST_TIMEOUT_SECONDS = 10.0


class Listed(str):
    """A model id as the provider lists it, with its release date when the
    provider gives one (`released`, else None). A str, so a plain id works
    wherever one of these does."""

    released: date | None = None
    # True for a model LiteLLM's price list doesn't know yet (see usable).
    unpriced: bool = False

    def __new__(cls, model_id: str, released: date | None = None, unpriced: bool = False) -> Listed:
        item = super().__new__(cls, model_id)
        item.released = released
        item.unpriced = unpriced
        return item


def _date(value: object) -> date | None:
    """A release date from a number of seconds (OpenAI) or an ISO time
    (Anthropic)."""
    try:
        if isinstance(value, int | float):
            return datetime.fromtimestamp(value, tz=timezone.utc).date()
        if isinstance(value, str):
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except (ValueError, OSError, OverflowError):
        pass
    return None


class ListError(Exception):
    """The provider's model list couldn't be read."""


class KeyRefused(ListError):
    """The provider answered 401 or 403: the key is wrong or expired."""


def _headers(provider: Provider, key: str) -> dict[str, str]:
    if provider.models_auth == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    if provider.models_auth == "google":
        return {"x-goog-api-key": key}
    return {"Authorization": f"Bearer {key}"}


def _ids(provider: Provider, data: dict) -> list[Listed]:
    """The model ids of one answer, newest first where the answer says."""
    if provider.models_auth == "google":
        return [
            Listed(m["name"].removeprefix("models/"))
            for m in data.get("models", [])
            if isinstance(m, dict)
            and m.get("name")
            and "generateContent" in (m.get("supportedGenerationMethods") or [])
        ]
    items = [m for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
    # OpenAI says `created` (a number), Anthropic `created_at` (a date);
    # both sort newest first. Others keep the provider's order.
    if items and all(isinstance(m.get("created"), int | float) for m in items):
        items.sort(key=lambda m: m["created"], reverse=True)
    elif items and all(isinstance(m.get("created_at"), str) for m in items):
        items.sort(key=lambda m: m["created_at"], reverse=True)
    return [Listed(m["id"], _date(m.get("created", m.get("created_at")))) for m in items]


def list_models(
    provider: Provider, key: str, timeout: float = LIST_TIMEOUT_SECONDS
) -> list[Listed]:
    """Every model id the provider lists for `key`. Raises KeyRefused when
    the key is refused, ListError when there is no list or no answer."""
    if not provider.models_url:
        raise ListError(f"{provider.label} has no model list Certo can read")
    request = urllib.request.Request(provider.models_url, headers=_headers(provider, key))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise KeyRefused(f"HTTP {exc.code}") from None
        raise ListError(f"HTTP {exc.code}") from None
    except (OSError, ValueError) as exc:
        raise ListError(str(exc)) from None
    if not isinstance(data, dict):
        raise ListError("an answer that isn't a model list")
    return _ids(provider, data)


def _shape(model_id: str) -> str:
    """An id with its numbers blanked: claude-opus-5-6 and claude-opus-5-5
    have the same shape."""
    return re.sub(r"\d+", "#", model_id)


def usable(provider: Provider, ids: list[str]) -> list[Listed]:
    """`ids` as `provider/id`, keeping the chat models Certo can drive, in
    the same order (newest first where the provider says), with their
    release dates. Those LiteLLM's price list marks as able to call tools;
    and, marked `unpriced`, a model it doesn't know yet whose id differs
    from one of those only in its numbers (a provider's newest model,
    claude-opus-5-6 next to claude-opus-5-5). Certo can't count an
    unpriced model's cost."""
    try:
        import litellm

        known = litellm.model_cost
    except ImportError:
        known = {}
    able, unknown = set(), set()
    for model_id in ids:
        info = known.get(f"{provider.id}/{model_id}") or known.get(model_id)
        if info is None:
            unknown.add(model_id)
        elif info.get("mode") in ("chat", "responses") and info.get("supports_function_calling"):
            able.add(model_id)
    shapes = {_shape(m) for m in able}
    return [
        Listed(f"{provider.id}/{m}", getattr(m, "released", None), unpriced=m in unknown)
        for m in ids
        if m in able or (m in unknown and _shape(m) in shapes)
    ]


# A date at the end of an id: a fixed copy of the model the id without it
# names (gpt-5.5-2026-04-23, claude-sonnet-4-5-20250929).
_DATED = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8})$")
# Words in an id that mark a model made for one use, not for coding.
SPECIAL_WORDS = frozenset(
    {"audio", "healthcare", "latest", "realtime", "search", "transcribe", "tts"}
)


def is_other_version(model: str, models: list[str]) -> bool:
    """A dated copy of a model also in `models`, or a model made for one
    use (audio, search, healthcare...): the setup folds these away."""
    name = model.split("/", 1)[-1]
    alias = _DATED.sub("", model)
    if alias != model and alias in models:
        return True
    return bool(SPECIAL_WORDS & set(name.lower().split("-")))


def split_versions(models: list[str]) -> tuple[list[str], list[str]]:
    """`models` as (main, other versions), each in the same order. With
    nothing left in main, all are main."""
    other = [m for m in models if is_other_version(m, models)]
    main = [m for m in models if m not in other]
    return (main, other) if main else (list(models), [])


_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def month(released: date) -> str:
    """ "Dec 2026": the same in every language setting."""
    return f"{_MONTHS[released.month - 1]} {released.year}"
