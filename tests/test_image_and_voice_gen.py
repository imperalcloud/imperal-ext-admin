"""Unit tests for Admin Image Generation & Voice Generation handlers and panels.

Verifies Vault app-secret declarations, parameter validation & blank coercion,
admin-gated Auth Gateway PUT payloads, error handling, and fail-closed panel rendering
when the gateway does not answer.
"""
from __future__ import annotations

import json

import pytest

import handlers_image as hi
import handlers_voice_gen as hvg
import panels_image as pi
import panels_voice_gen as pvg
from handlers_image import (
    SaveImageCostsParams,
    SaveImageEnabledParams,
    SaveImageProviderParams,
)
from handlers_voice_gen import (
    SaveVoiceGenCostsParams,
    SaveVoiceGenEnabledParams,
    SaveVoiceGenProviderParams,
)


class _Resp:
    def __init__(self, status=200, body=None, text=""):
        self.status_code = status
        self._body = body
        self.text = text or json.dumps(body or {})

    def json(self):
        return self._body


def _nodes(node, out=None):
    if out is None:
        out = []
    out.append(node)
    props = getattr(node, "props", {}) or {}
    for k in ("children", "content"):
        v = props.get(k)
        for c in (v if isinstance(v, list) else [v] if v is not None else []):
            if hasattr(c, "props"):
                _nodes(c, out)
    return out


# ── Vault app-secret declarations ────────────────────────────────────────────


def test_image_and_voice_gen_keys_declared_as_app_secrets():
    from app import ext

    declared = ext.secrets
    for name in ("image_api_key", "voice_gen_api_key"):
        assert name in declared, f"{name} is not declared with @ext.secret"
        assert declared[name].scope == "app"
        assert declared[name].write_mode == "user"

    assert not [f for f in SaveImageProviderParams.model_fields if "key" in f]
    assert not [f for f in SaveVoiceGenProviderParams.model_fields if "key" in f]


# ── Image Generation handlers ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_save_image_provider_sends_canonical_payload_and_custom_model_override(monkeypatch, ctx):
    calls = []

    async def fake_put_checked(path, body, *, acting="", forbidden_message=""):
        calls.append({"path": path, "body": body, "acting": acting})
        return {**body, "key_set": True}, None

    monkeypatch.setattr(hi, "_admin_put_checked", fake_put_checked)
    params = SaveImageProviderParams(
        api="openrouter",
        base_url=" https://openrouter.ai/api/v1 ",
        model="gpt-image-1",
        custom_model="google/gemini-2.5-flash-image-preview",
        default_size="1024x1024",
        default_aspect_ratio="16:9",
        default_quality="high",
        default_style="vivid",
        output_format="webp",
        allow_user_override="false",
        max_per_turn="2",
        max_per_day="",
    )
    out = await hi.fn_save_image_provider(ctx, params)
    assert out.status == "success", getattr(out, "error", None)
    assert len(calls) == 1
    assert calls[0]["path"] == "/v1/internal/billing/image-config"
    assert calls[0]["acting"] == "imp_u_TESTUSER"
    assert calls[0]["body"] == {
        "api": "openrouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "google/gemini-2.5-flash-image-preview",
        "default_size": "1024x1024",
        "default_aspect_ratio": "16:9",
        "default_quality": "high",
        "default_style": "vivid",
        "output_format": "webp",
        "allow_user_override": False,
        "max_per_turn": 2,
    }


@pytest.mark.asyncio
async def test_save_image_costs_and_enabled_handlers(monkeypatch, ctx):
    calls = []

    async def fake_put_checked(path, body, *, acting="", forbidden_message=""):
        calls.append({"path": path, "body": body, "acting": acting})
        return body, None

    async def fake_put(path, body, acting="", timeout=5.0):
        calls.append({"path": path, "body": body, "acting": acting})
        return _Resp(status=200, body=body)

    monkeypatch.setattr(hi, "_admin_put_checked", fake_put_checked)
    monkeypatch.setattr(hi, "_admin_put", fake_put)

    res_costs = await hi.fn_save_image_costs(
        ctx,
        SaveImageCostsParams(
            billing_mode="fixed",
            floor_credits="",
            fixed_credits=75,
            cost_usd_per_image="",
        ),
    )
    assert res_costs.status == "success"
    assert calls[0]["path"] == "/v1/internal/billing/image-costs"
    assert calls[0]["body"] == {"billing_mode": "fixed", "fixed_credits": 75}

    res_toggle = await hi.fn_save_image_enabled(ctx, SaveImageEnabledParams(enabled=False))
    assert res_toggle.status == "success"
    assert calls[1]["path"] == "/v1/internal/billing/image-enabled"
    assert calls[1]["body"] == {"enabled": False}


# ── Voice Generation handlers ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_save_voice_gen_provider_parses_voices_csv_and_overrides_model(monkeypatch, ctx):
    calls = []

    async def fake_put_checked(path, body, *, acting="", forbidden_message=""):
        calls.append({"path": path, "body": body, "acting": acting})
        return {**body, "key_set": True, "key_source": "voice_gen_api_key"}, None

    monkeypatch.setattr(hvg, "_admin_put_checked", fake_put_checked)
    params = SaveVoiceGenProviderParams(
        api="openai",
        base_url=" https://api.openai.com/v1 ",
        model="tts-1",
        custom_model="gpt-4o-mini-tts",
        default_voice=" coral ",
        voices_csv="alloy, coral , , shimmer",
        default_format="opus",
        default_speed="1.15",
        default_instructions=" Warm and clear ",
        allow_user_override="true",
        max_chars="5000",
        max_per_turn="2",
        max_per_day="",
    )
    out = await hvg.fn_save_voice_gen_provider(ctx, params)
    assert out.status == "success", getattr(out, "error", None)
    assert len(calls) == 1
    assert calls[0]["path"] == "/v1/internal/billing/voice-gen-config"
    assert calls[0]["acting"] == "imp_u_TESTUSER"
    assert calls[0]["body"] == {
        "api": "openai",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini-tts",
        "default_voice": "coral",
        "voices": ["alloy", "coral", "shimmer"],
        "default_format": "opus",
        "default_instructions": "Warm and clear",
        "default_speed": 1.15,
        "allow_user_override": True,
        "max_chars": 5000,
        "max_per_turn": 2,
    }


@pytest.mark.asyncio
async def test_save_voice_gen_costs_and_enabled_handlers(monkeypatch, ctx):
    calls = []

    async def fake_put_checked(path, body, *, acting="", forbidden_message=""):
        calls.append({"path": path, "body": body, "acting": acting})
        return body, None

    async def fake_put(path, body, acting="", timeout=5.0):
        calls.append({"path": path, "body": body, "acting": acting})
        return _Resp(status=403, body={"detail": "forbidden"})

    monkeypatch.setattr(hvg, "_admin_put_checked", fake_put_checked)
    monkeypatch.setattr(hvg, "_admin_put", fake_put)

    res_costs = await hvg.fn_save_voice_gen_costs(
        ctx,
        SaveVoiceGenCostsParams(
            billing_mode="provider_cost",
            floor_credits=15,
            fixed_credits="",
            cost_usd_per_1k_chars=0.015,
        ),
    )
    assert res_costs.status == "success"
    assert calls[0]["path"] == "/v1/internal/billing/voice-gen-costs"
    assert calls[0]["body"] == {
        "billing_mode": "provider_cost",
        "floor_credits": 15,
        "cost_usd_per_1k_chars": 0.015,
    }

    res_forbidden = await hvg.fn_save_voice_gen_enabled(ctx, SaveVoiceGenEnabledParams(enabled=True))
    assert res_forbidden.status == "error"
    assert "admin role" in str(res_forbidden.error)


# ── Panels: live gateway prefill & unread fail-closed behavior ───────────────


@pytest.mark.asyncio
async def test_image_panel_renders_forms_and_fails_closed_when_gateway_unread(monkeypatch, ctx):
    table = {
        "/v1/internal/billing/image-config": {
            "api": "openai",
            "model": "gpt-image-1",
            "default_size": "1024x1024",
            "default_aspect_ratio": "1:1",
            "default_quality": "high",
            "default_style": "",
            "output_format": "png",
            "allow_user_override": True,
            "max_per_turn": 4,
            "max_per_day": 50,
            "key_set": True,
        },
        "/v1/internal/billing/image-config/models": {"models": ["gpt-image-1", "dall-e-3"]},
        "/v1/internal/billing/image-costs": {
            "billing_mode": "provider_cost",
            "floor_credits": 40,
            "fixed_credits": 80,
            "cost_usd_per_image": 0.04,
        },
        "/v1/internal/billing/image-enabled": {"enabled": True},
        "/v1/internal/billing/coding-pricing": {"markup": 1.4, "credits_per_dollar": 1000},
    }

    async def fake_get(path, acting=""):
        return table.get(path, {})

    monkeypatch.setattr(pi, "_get", fake_get)
    nodes = _nodes(await pi.build_image_generation(ctx))
    actions = {n.props["action"] for n in nodes if getattr(n, "type", "") == "Form"}
    assert actions == {"save_image_provider", "save_image_costs"}

    async def empty_get(path, acting=""):
        return {}

    monkeypatch.setattr(pi, "_get", empty_get)
    unread_nodes = _nodes(await pi.build_image_generation(ctx))
    assert not [n for n in unread_nodes if getattr(n, "type", "") == "Form"]
    assert sum(1 for n in unread_nodes if getattr(n, "type", "") == "Alert") == 3


@pytest.mark.asyncio
async def test_voice_gen_panel_renders_forms_and_fails_closed_when_gateway_unread(monkeypatch, ctx):
    table = {
        "/v1/internal/billing/voice-gen-config": {
            "api": "openai",
            "model": "gpt-4o-mini-tts",
            "default_voice": "alloy",
            "voices": ["alloy", "coral"],
            "default_format": "mp3",
            "default_speed": 1.0,
            "default_instructions": "",
            "allow_user_override": True,
            "max_chars": 4000,
            "max_per_turn": 3,
            "max_per_day": 0,
            "key_set": True,
            "key_source": "voice_api_key",
        },
        "/v1/internal/billing/voice-gen-config/models": {"models": ["gpt-4o-mini-tts", "tts-1-hd"]},
        "/v1/internal/billing/voice-gen-costs": {
            "billing_mode": "provider_cost",
            "floor_credits": 15,
            "fixed_credits": 25,
            "cost_usd_per_1k_chars": 0.015,
        },
        "/v1/internal/billing/voice-gen-enabled": {"enabled": True},
        "/v1/internal/billing/coding-pricing": {"markup": 1.4, "credits_per_dollar": 1000},
    }

    async def fake_get(path, acting=""):
        return table.get(path, {})

    monkeypatch.setattr(pvg, "_get", fake_get)
    nodes = _nodes(await pvg.build_voice_generation(ctx))
    actions = {n.props["action"] for n in nodes if getattr(n, "type", "") == "Form"}
    assert actions == {"save_voice_gen_provider", "save_voice_gen_costs"}

    async def empty_get(path, acting=""):
        return {}

    monkeypatch.setattr(pvg, "_get", empty_get)
    unread_nodes = _nodes(await pvg.build_voice_generation(ctx))
    assert not [n for n in unread_nodes if getattr(n, "type", "") == "Form"]
    assert sum(1 for n in unread_nodes if getattr(n, "type", "") == "Alert") == 3


def test_imperal_manifest_contains_image_and_voice_gen_and_no_voice_guide():
    from pathlib import Path

    manifest_path = Path(__file__).resolve().parent.parent / "imperal.json"
    raw = manifest_path.read_text(encoding="utf-8")
    assert "voice guide" not in raw.lower()
    data = json.loads(raw)

    secret_names = {s.get("name") for s in data.get("secrets", []) if isinstance(s, dict)}
    assert {"image_api_key", "voice_gen_api_key"} <= secret_names

    tool_names = {
        tool.get("name")
        for tool in data.get("tools", [])
        if isinstance(tool, dict) and tool.get("name")
    }
    expected_funcs = {
        "save_image_provider",
        "save_image_costs",
        "save_image_enabled",
        "save_voice_gen_provider",
        "save_voice_gen_costs",
        "save_voice_gen_enabled",
    }
    assert expected_funcs <= tool_names

