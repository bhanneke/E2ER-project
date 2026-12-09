"""E2ER_OPENROUTER_BASE and E2ER_REPLAY_REAL_BACKENDS: the end-to-end story E2E-31 runs e2er's real OpenRouter
backend against a local stand-in for OpenRouter (e2er-site tests/e2e/stories/e2e-31-openrouter-key.mjs)."""

from __future__ import annotations

import pytest

from src.modules.llm import openrouter_models as orm


def test_without_a_stand_in_e2er_talks_to_openrouter(monkeypatch):
    monkeypatch.delenv("E2ER_OPENROUTER_BASE", raising=False)
    assert orm.api_base() == "https://openrouter.ai/api/v1"


def test_a_stand_in_takes_every_call_and_nothing_is_cached(monkeypatch):
    monkeypatch.setenv("E2ER_OPENROUTER_BASE", "http://127.0.0.1:9999/api/v1/")
    asked: list[str] = []

    def get_json(url):
        asked.append(url)
        if url.endswith("/models"):
            return {
                "data": [{"id": "fake/m", "supported_parameters": ["tools"], "context_length": 1000, "pricing": {}}]
            }
        return {
            "data": {
                "endpoints": [
                    {
                        "tag": "p",
                        "supported_parameters": ["tools"],
                        "pricing": {"prompt": "0.000001", "completion": "0.000001"},
                    }
                ]
            }
        }

    monkeypatch.setattr(orm, "_get_json", get_json)
    monkeypatch.setattr(orm, "_write_cache", lambda models: pytest.fail("a stand-in's model list was cached"))
    assert orm.api_base() == "http://127.0.0.1:9999/api/v1"
    assert list(orm.load_models()) == ["fake/m"]
    assert orm.provider_order("fake/m") == ["p"]
    assert asked == ["http://127.0.0.1:9999/api/v1/models", "http://127.0.0.1:9999/api/v1/models/fake/m/endpoints"]


def test_the_replay_keeps_a_named_backend_real(monkeypatch):
    from types import SimpleNamespace

    from src.modules.llm import registry
    from tests.replay import harness
    from tests.replay.backend import ReplayBackend

    made: list[str] = []
    monkeypatch.setattr(registry, "get_backend", lambda settings, name=None, **kw: made.append(name) or "real")
    monkeypatch.setenv(harness.ENV_REAL_BACKENDS, "openrouter")
    harness._patch_backend()
    settings = SimpleNamespace(llm_backend="openrouter", default_model_for=lambda b: "m")
    assert registry.get_backend(settings, name="openrouter") == "real" and made == ["openrouter"]
    assert isinstance(registry.get_backend(settings, name="claude_code"), ReplayBackend)


def test_only_the_harness_stand_in_may_get_the_zenodo_token(monkeypatch):
    from src.core import zenodo

    with pytest.raises(zenodo.ZenodoError):
        zenodo.Zenodo("t", base="http://127.0.0.1:8832")
    monkeypatch.setattr(zenodo, "_STAND_IN", "http://127.0.0.1:8832")
    z = zenodo.Zenodo("t", base="http://127.0.0.1:8832/")
    assert z._url("http://127.0.0.1:8832/api/files/b") == "http://127.0.0.1:8832/api/files/b"
    with pytest.raises(zenodo.ZenodoError):
        z._url("http://127.0.0.1:9999/elsewhere")  # another port is another host
    with pytest.raises(zenodo.ZenodoError):
        zenodo.Zenodo("t", base="http://evil.example")
