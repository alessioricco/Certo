"""The models a provider's key can use, for the setup's menu (NEXT.md,
slice 1).

Each cloud provider in `starter/providers.toml` with a `models_url` lists
its models there; the key is sent as that provider expects. The list is
cut to what Certo can drive: chat models that LiteLLM's installed price
list knows and marks as able to call tools. No SDK import.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from .init_cmd import Provider

LIST_TIMEOUT_SECONDS = 10.0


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


def _ids(provider: Provider, data: dict) -> list[str]:
    """The model ids of one answer, newest first where the answer says."""
    if provider.models_auth == "google":
        return [
            m["name"].removeprefix("models/")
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
    return [m["id"] for m in items]


def list_models(provider: Provider, key: str, timeout: float = LIST_TIMEOUT_SECONDS) -> list[str]:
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


def usable(provider: Provider, ids: list[str]) -> list[str]:
    """`ids` as `provider/id`, keeping only chat models LiteLLM knows to
    call tools, in the same order; the provider's recommended model first."""
    try:
        import litellm

        known = litellm.model_cost
    except ImportError:
        known = {}
    kept = []
    for model_id in ids:
        full = f"{provider.id}/{model_id}"
        info = known.get(full) or known.get(model_id) or {}
        if info.get("mode") in ("chat", "responses") and info.get("supports_function_calling"):
            kept.append(full)
    if provider.model in kept:
        kept.remove(provider.model)
        kept.insert(0, provider.model)
    return kept
