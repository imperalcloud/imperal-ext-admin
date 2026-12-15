"""Shared fixtures for admin-extension unit tests — no network, no DB.

The admin extension imports its gateway helper as ``_gw_request`` INTO each
handler module (``from app import ... _gw_request ...``). Tests therefore
monkeypatch the name on the HANDLER module (where it is called), never on
``app`` (where it is merely defined) — patching the wrong one lets the real
helper run and hit the live Auth GW during a test run.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from imperal_sdk.testing import MockContext  # noqa: E402


class GatewaySpy:
    """Records every ``_gw_request`` call and replays canned responses.

    Assertions can then be made about WHICH endpoint was hit, with WHICH
    method and body — not merely about the handler's return value. A test
    that only checks the return value passes even when the handler writes
    to the wrong store, which is exactly the class of bug this suite exists
    to catch.
    """

    def __init__(self, responses: dict | None = None, default: dict | None = None):
        # responses: {(METHOD, path_substring): response_dict}
        self.responses = responses or {}
        self.default = default if default is not None else {}
        self.calls: list[dict] = []

    async def __call__(self, method, path, data=None, acting=None):
        self.calls.append(
            {"method": method.upper(), "path": path, "data": data, "acting": acting}
        )
        for (m, frag), resp in self.responses.items():
            if m.upper() == method.upper() and frag in path:
                return resp
        return self.default

    # ── query helpers ────────────────────────────────────────────────── #

    def calls_to(self, fragment: str, method: str | None = None) -> list[dict]:
        return [
            c
            for c in self.calls
            if fragment in c["path"]
            and (method is None or c["method"] == method.upper())
        ]

    def hit(self, fragment: str, method: str | None = None) -> bool:
        return bool(self.calls_to(fragment, method))

    @property
    def summary(self) -> str:
        return " | ".join(f"{c['method']} {c['path']}" for c in self.calls) or "(no calls)"


@pytest.fixture(autouse=True)
def _service_token_of_the_tests(monkeypatch):
    """Every test runs with a token that is NOT a real one.

    Found 2026-11-23: nine voice tests passed on the worker only because its
    shell carried the production AUTH_SERVICE_TOKEN (the handlers refuse to
    work without a token) and failed in a clean shell. A test must neither
    need the production token nor be able to use it: a call that escapes its
    stub now reaches the gateway with a token it refuses.
    """
    monkeypatch.setenv("AUTH_SERVICE_TOKEN", "test-token-not-a-real-one")
    monkeypatch.delenv("IMPERAL_SERVICE_TOKEN", raising=False)
    monkeypatch.delenv("SERVICE_TOKEN", raising=False)


@pytest.fixture
def ctx():
    """MockContext whose ``_tenant_id(ctx)`` resolves to 'default'."""
    return MockContext(user_id="imp_u_TESTUSER")


@pytest.fixture
def spy():
    return GatewaySpy


@pytest.fixture(autouse=True)
def _llm_config_door_writes_the_test_cache(monkeypatch):
    """handlers_llm stores the LLM config only through the gateway's door (_store). In tests that door writes the
    test's own fake store (the one aioredis.from_url gives), so a test reads back what a save stored."""
    try:
        import handlers_llm as _HL
    except Exception:  # noqa: BLE001 -- a test that does not load the handler needs no door
        return

    async def door(method, path, data=None, acting=None, ctx=None):
        if method == "PUT" and path == "/v1/internal/config/llm":
            import json as _json
            import redis.asyncio as _aioredis
            r = _aioredis.from_url("redis://tests", decode_responses=True)
            await r.set("imperal:config:llm", _json.dumps(data["config"]))
            return data["config"]
        return {"error": "no gateway in tests"}
    monkeypatch.setattr(_HL, "_gw_request", door)
