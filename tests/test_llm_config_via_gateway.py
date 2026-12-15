"""save_llm_config stores the LLM config only through the Auth Gateway's config door, never by writing a cache
itself; a save the gateway refused is not reported as saved."""
from __future__ import annotations

import asyncio
import inspect
import json

import handlers_llm as HL
from models_llm_config import SaveLlmConfigParams


class _Redis:
    def __init__(self, stored):
        self.stored, self.sets = stored, []

    async def get(self, key):
        return json.dumps(self.stored)

    async def set(self, key, value):
        self.sets.append(key)

    async def publish(self, *a):
        return 0

    async def aclose(self):
        return None


def _run(monkeypatch, answer=None, **sent):
    fake, calls = _Redis({"provider": "openrouter", "model": "a/main", "judge_model": "g/hydrogen"}), []
    import redis.asyncio as aioredis
    monkeypatch.setattr(aioredis, "from_url", lambda *a, **k: fake)

    async def door(method, path, data=None, acting=None, ctx=None):
        calls.append((method, path, data))
        return answer if answer is not None else data["config"]
    monkeypatch.setattr(HL, "_gw_request", door)
    out = asyncio.run(HL.fn_save_llm_config(None, SaveLlmConfigParams(**sent)))
    return out, calls, fake


def test_a_save_goes_through_the_gateway_door_and_never_writes_the_cache(monkeypatch):
    out, calls, fake = _run(monkeypatch, judge_model="minimax/minimax-m3")
    assert out.status == "success", getattr(out, "error", None)
    assert [(m, p) for m, p, _ in calls] == [("PUT", "/v1/internal/config/llm")]
    assert calls[0][2]["config"]["judge_model"] == "minimax/minimax-m3" and calls[0][2]["config"]["model"] == "a/main"
    assert fake.sets == []


def test_a_save_the_gateway_refused_is_not_reported_saved(monkeypatch):
    out, calls, _ = _run(monkeypatch, answer={"error": "HTTP 401: bad token"}, judge_model="minimax/minimax-m3")
    assert out.status != "success" and calls


def test_no_direct_write_of_the_llm_config_cache_is_left():
    src = inspect.getsource(HL)
    assert 'r.set("imperal:config:llm"' not in src and src.count("await _store(ctx, current)") == 3


def test_the_judge_capture_field_is_stored_as_given_and_a_blank_clears_it(monkeypatch):
    pol = '{"users": ["imp_u_x"], "rate": 0.1, "per_schema_day": 150, "until": "2026-12-19"}'
    out, calls, _ = _run(monkeypatch, judge_capture=pol)
    assert calls[0][2]["config"]["judge_capture"] == pol
    out, calls, _ = _run(monkeypatch, judge_capture="")
    assert "judge_capture" not in calls[0][2]["config"]
