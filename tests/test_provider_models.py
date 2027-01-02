"""provider_models.py: the models a key can use. No network: urlopen is
replaced by a fake that records the request and returns a set answer."""

from __future__ import annotations

import io
import json
import urllib.error
from datetime import date

import pytest

from certo import provider_models as pm
from certo.init_cmd import load_providers

KEY = "sk-test-SECRET-value-1234"


def _provider(pid):
    return next(p for p in load_providers() if p.id == pid)


def _answer(monkeypatch, body=None, status=None):
    seen = {}

    def urlopen(request, timeout):
        seen["url"], seen["headers"] = request.full_url, dict(request.header_items())
        if status:
            raise urllib.error.HTTPError(request.full_url, status, "no", {}, None)
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(pm.urllib.request, "urlopen", urlopen)
    return seen


def test_openai_lists_newest_first_with_the_key_as_bearer(monkeypatch):
    seen = _answer(
        monkeypatch,
        {"data": [{"id": "gpt-old", "created": 1}, {"id": "gpt-new", "created": 9}]},
    )
    assert pm.list_models(_provider("openai"), KEY) == ["gpt-new", "gpt-old"]
    assert seen["url"] == "https://api.openai.com/v1/models"
    assert seen["headers"]["Authorization"] == f"Bearer {KEY}"


def test_anthropic_sends_its_own_headers(monkeypatch):
    seen = _answer(
        monkeypatch,
        {
            "data": [
                {"id": "claude-a", "created_at": "2026-01-01T00:00:00Z"},
                {"id": "claude-b", "created_at": "2026-06-01T00:00:00Z"},
            ]
        },
    )
    assert pm.list_models(_provider("anthropic"), KEY) == ["claude-b", "claude-a"]
    assert seen["headers"]["X-api-key"] == KEY and "Anthropic-version" in seen["headers"]


def test_gemini_keeps_models_that_generate_content(monkeypatch):
    seen = _answer(
        monkeypatch,
        {
            "models": [
                {"name": "models/gemini-x", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/embed-y", "supportedGenerationMethods": ["embedContent"]},
            ]
        },
    )
    assert pm.list_models(_provider("gemini"), KEY) == ["gemini-x"]
    assert seen["headers"]["X-goog-api-key"] == KEY and KEY not in seen["url"]


@pytest.mark.parametrize(("status", "error"), [(401, pm.KeyRefused), (500, pm.ListError)])
def test_a_refused_key_is_told_apart_from_other_failures(monkeypatch, status, error):
    _answer(monkeypatch, status=status)
    with pytest.raises(error) as err:
        pm.list_models(_provider("openai"), KEY)
    assert str(status) in str(err.value) and KEY not in str(err.value)
    if status == 500:
        assert not isinstance(err.value, pm.KeyRefused)


def test_a_provider_with_no_list_says_so():
    with pytest.raises(pm.ListError):
        pm.list_models(_provider("minimax"), KEY)


def test_only_models_certo_can_drive_are_kept_in_order_with_dates(monkeypatch):
    openai = _provider("openai")
    listed = [
        pm.Listed("o4-mini", date(2025, 4, 16)),
        pm.Listed("whisper-1"),
        pm.Listed("made-up-model"),
        pm.Listed("gpt-6.1-sol", date(2026, 9, 28)),
    ]
    kept = pm.usable(openai, listed)
    assert kept == ["openai/o4-mini", "openai/gpt-6.1-sol"]
    assert [m.released for m in kept] == [date(2025, 4, 16), date(2026, 9, 28)]


def test_the_answer_gives_each_model_its_release_date(monkeypatch):
    _answer(monkeypatch, {"data": [{"id": "gpt-x", "created": 1798761600}]})
    openai_listed = pm.list_models(_provider("openai"), KEY)
    _answer(monkeypatch, {"data": [{"id": "claude-x", "created_at": "2026-06-01T00:00:00Z"}]})
    anthropic_listed = pm.list_models(_provider("anthropic"), KEY)
    assert openai_listed[0].released == date(2027, 1, 1)
    assert anthropic_listed[0].released == date(2026, 6, 1)
    assert pm.month(date(2026, 12, 6)) == "Dec 2026"


def test_dated_copies_and_single_use_models_are_other_versions():
    models = [
        "openai/gpt-6.3-astra",
        "openai/gpt-6.2-sol-healthcare",
        "openai/gpt-5.5-2026-04-23",
        "openai/gpt-5.5",
        "openai/gpt-4o-2024-08-06",  # no gpt-4o here: it stays
        "openai/gpt-audio-mini",
        "openai/gpt-5-search-api",
        "openai/chat-latest",
        "anthropic/claude-sonnet-4-5-20250929",
    ]
    main, other = pm.split_versions(models)
    assert main == [
        "openai/gpt-6.3-astra",
        "openai/gpt-5.5",
        "openai/gpt-4o-2024-08-06",
        "anthropic/claude-sonnet-4-5-20250929",
    ]
    assert other == [
        "openai/gpt-6.2-sol-healthcare",
        "openai/gpt-5.5-2026-04-23",
        "openai/gpt-audio-mini",
        "openai/gpt-5-search-api",
        "openai/chat-latest",
    ]
    assert pm.split_versions(["openai/gpt-audio"]) == (["openai/gpt-audio"], [])


def test_a_model_too_new_for_the_price_list_is_kept_and_marked():
    anthropic = _provider("anthropic")
    kept = pm.usable(anthropic, ["claude-opus-9-9", "claude-opus-5-5", "claude-embed-9"])
    assert kept == ["anthropic/claude-opus-9-9", "anthropic/claude-opus-5-5"]
    assert [m.unpriced for m in kept] == [True, False]
    # Unknown and unlike any model Certo can drive: left out.
    assert pm.usable(_provider("openai"), ["gpt-image-9.9", "gpt-6.1-sol"]) == [
        "openai/gpt-6.1-sol"
    ]
