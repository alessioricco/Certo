"""provider_models.py: the models a key can use. No network: urlopen is
replaced by a fake that records the request and returns a set answer."""

from __future__ import annotations

import io
import json
import urllib.error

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


def test_only_models_certo_can_drive_are_kept_the_recommended_first():
    openai = _provider("openai")
    kept = pm.usable(openai, ["o4-mini", "whisper-1", "made-up-model", "gpt-6.1-sol"])
    assert kept == ["openai/gpt-6.1-sol", "openai/o4-mini"]
