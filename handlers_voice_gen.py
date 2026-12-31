# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · Voice Generation handlers - provider/model/voice settings, custom pricing, and global master-switch.

Writes platform/global unified_config via the admin-gated Auth Gateway internal endpoints:
  PUT /v1/internal/billing/voice-gen-config   (api, base_url, model, voice/format/speed defaults, limits)
  PUT /v1/internal/billing/voice-gen-costs    (billing_mode, floor_credits, fixed_credits, cost_usd_per_1k_chars)
  PUT /v1/internal/billing/voice-gen-enabled  (global master-switch)

Optional dedicated API key is stored in Imperal Vault as app-scope secret (`voice_gen_api_key`).
When unset, Auth Gateway falls back to `voice_tts_api_key` or `voice_api_key`.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator

from app import (
    ext,
    chat,
    ActionResult,
    AUTH_GW,
    AUTH_SERVICE_TOKEN,
    _admin_put,
    _admin_put_checked,
    _acting,
)

log = logging.getLogger("admin")


class _Receipt(BaseModel):
    action: str = "saved"


# ── Optional dedicated secret in Imperal Vault ────────────────────────────

VOICE_GEN_API_KEY_SECRET = "voice_gen_api_key"
ext.secret(
    name=VOICE_GEN_API_KEY_SECRET,
    description=(
        "Optional dedicated API key for platform Voice Generation (generate_voice). "
        "Leave empty to reuse voice_tts_api_key / voice_api_key."
    ),
    scope="app",
    max_bytes=400,
)(lambda: None)


# ── Voice generation pricing (provider_cost x markup + floor, OR fixed credits) ──

class SaveVoiceGenCostsParams(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _coerce_blanks(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for k in ("floor_credits", "fixed_credits", "cost_usd_per_1k_chars"):
            if out.get(k) == "":
                out[k] = None
        return out

    billing_mode: str = Field(
        default="provider_cost",
        pattern="^(provider_cost|fixed)$",
        description=(
            "Billing mode: 'provider_cost' (real/estimated provider USD cost per 1k chars x system markup, "
            "with floor_credits minimum) or 'fixed' (flat fixed_credits per generated audio clip)."
        ),
    )
    floor_credits: Optional[int] = Field(
        default=None,
        ge=0,
        le=1_000_000,
        description="Minimum credits per generated audio clip in provider_cost mode (floor).",
    )
    fixed_credits: Optional[int] = Field(
        default=None,
        ge=0,
        le=1_000_000,
        description="Flat custom credit price per generated audio clip in fixed mode.",
    )
    cost_usd_per_1k_chars: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Reference provider USD cost per 1,000 input characters when exact cost is not returned.",
    )


@chat.function(
    "save_voice_gen_costs",
    action_type="write",
    effects=["update:voice_gen_costs"],
    event="voice_gen_costs_saved",
    data_model=_Receipt,
    description=(
        "Save Voice Generation billing mode and custom pricing (provider_cost with floor + USD per 1k chars, "
        "or flat fixed_credits per clip) to Auth Gateway unified_config."
    ),
)
async def fn_save_voice_gen_costs(ctx, params: SaveVoiceGenCostsParams) -> ActionResult:
    """Save Voice Generation pricing configuration."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump(exclude_none=True)
    payload, error = await _admin_put_checked(
        "/v1/internal/billing/voice-gen-costs",
        body,
        acting=_acting(ctx),
        forbidden_message="admin role required to change voice generation pricing",
    )
    if error:
        return ActionResult.error(error)
    saved = payload if isinstance(payload, dict) else body
    return ActionResult.success(
        data={**saved, "action": "saved"},
        summary=(
            f"Voice generation pricing saved (mode={saved.get('billing_mode')}, "
            f"floor={saved.get('floor_credits')} cr, fixed={saved.get('fixed_credits')} cr, "
            f"ref_usd=${saved.get('cost_usd_per_1k_chars')}/1k chars). Applies immediately."
        ),
        refresh_panels=["tools"],
    )


# ── Voice generation provider & model configuration ──────────────────────

def _coerce_bool(v: Any) -> Optional[bool]:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        s = v.strip().lower()
        if not s:
            return None
        if s in ("true", "1", "yes", "on"):
            return True
        if s in ("false", "0", "no", "off"):
            return False
    raise ValueError(f"invalid boolean value: {v!r}")


class SaveVoiceGenProviderParams(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _clean_blanks(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for k in ("default_speed", "max_chars", "max_per_turn", "max_per_day"):
            if out.get(k) == "":
                out[k] = None
        if "allow_user_override" in out:
            out["allow_user_override"] = _coerce_bool(out.get("allow_user_override"))
        return out

    api: str = Field(
        default="openai",
        pattern="^(openai|gemini|elevenlabs|openrouter)$",
        description="Provider format: 'openai', 'gemini', 'elevenlabs', or 'openrouter'.",
    )
    base_url: str = Field(
        default="",
        description="Custom provider base URL (https). Leave blank to use the provider's canonical endpoint.",
    )
    model: str = Field(
        default="",
        description="Selected model ID (e.g. gpt-4o-mini-tts, tts-1-hd, gemini-2.5-flash-preview-tts).",
    )
    custom_model: str = Field(
        default="",
        description="Optional custom model ID typed by hand; overrides 'model' when provided.",
    )
    default_voice: str = Field(
        default="alloy",
        description="Default voice ID used when the tool call does not specify a voice.",
    )
    voices_csv: str = Field(
        default="",
        description="Optional comma-separated list of allowed voices (leave blank for provider defaults).",
    )
    default_format: str = Field(
        default="mp3",
        pattern="^(mp3|opus|wav|aac|flac)$",
        description="Default audio output format.",
    )
    default_speed: Optional[float] = Field(
        default=None,
        ge=0.25,
        le=4.0,
        description="Default speaking speed multiplier (0.25..4.0).",
    )
    default_instructions: str = Field(
        default="",
        description="Optional default voice style / speaking instructions passed to compatible models.",
    )
    allow_user_override: Optional[bool] = Field(
        default=None,
        description="Whether Webbee/user tool arguments may override default voice, format, speed, or instructions.",
    )
    max_chars: Optional[int] = Field(
        default=None,
        ge=100,
        le=20_000,
        description="Maximum input text length per voice generation call (100..20000 chars).",
    )
    max_per_turn: Optional[int] = Field(
        default=None,
        ge=1,
        le=10,
        description="Maximum audio clips generated in a single turn (1..10).",
    )
    max_per_day: Optional[int] = Field(
        default=None,
        ge=0,
        le=100_000,
        description="Maximum audio clips generated per user per UTC day (0 = unlimited).",
    )


@chat.function(
    "save_voice_gen_provider",
    action_type="write",
    effects=["update:voice_gen_provider"],
    event="voice_gen_provider_saved",
    data_model=_Receipt,
    description=(
        "Save platform Voice Generation provider, model, base URL, default voice/format/speed/instructions, "
        "and character/turn/daily limits. API key is managed in Admin > Secrets (voice_gen_api_key or voice_api_key)."
    ),
)
async def fn_save_voice_gen_provider(ctx, params: SaveVoiceGenProviderParams) -> ActionResult:
    """Save Voice Generation provider & model config to Auth Gateway."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    effective_model = (params.custom_model or params.model).strip()
    voices = [v.strip() for v in params.voices_csv.split(",") if v.strip()]
    body: dict[str, Any] = {
        "api": params.api,
        "base_url": params.base_url.strip(),
        "model": effective_model,
        "default_voice": params.default_voice.strip() or "alloy",
        "voices": voices,
        "default_format": params.default_format,
        "default_instructions": params.default_instructions.strip(),
    }
    if params.default_speed is not None:
        body["default_speed"] = float(params.default_speed)
    if params.allow_user_override is not None:
        body["allow_user_override"] = bool(params.allow_user_override)
    if params.max_chars is not None:
        body["max_chars"] = int(params.max_chars)
    if params.max_per_turn is not None:
        body["max_per_turn"] = int(params.max_per_turn)
    if params.max_per_day is not None:
        body["max_per_day"] = int(params.max_per_day)

    payload, error = await _admin_put_checked(
        "/v1/internal/billing/voice-gen-config",
        body,
        acting=_acting(ctx),
        forbidden_message="admin role required to change voice generation settings",
    )
    if error:
        return ActionResult.error(error)
    saved = payload if isinstance(payload, dict) else body
    key_state = (
        f"key set ({saved.get('key_source') or 'vault'})"
        if saved.get("key_set")
        else "NO KEY - set voice_gen_api_key or voice_api_key in Admin > Secrets"
    )
    return ActionResult.success(
        data={**saved, "action": "saved"},
        summary=(
            f"Voice generation provider saved: {saved.get('api')} / {saved.get('model')} "
            f"(voice={saved.get('default_voice')}, format={saved.get('default_format')}, {key_state})."
        ),
        refresh_panels=["tools"],
    )


# ── Global master-switch ─────────────────────────────────────────────────

class SaveVoiceGenEnabledParams(BaseModel):
    enabled: bool = Field(..., description="Global voice generation master-switch (false disables generate_voice platform-wide).")


@chat.function(
    "save_voice_gen_enabled",
    action_type="write",
    effects=["update:voice_gen_settings"],
    event="voice_gen_enabled_saved",
    data_model=_Receipt,
    description="Turn platform Voice Generation (generate_voice) ON or OFF globally.",
)
async def fn_save_voice_gen_enabled(ctx, params: SaveVoiceGenEnabledParams) -> ActionResult:
    """Toggle global voice generation availability."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = {"enabled": bool(params.enabled)}
    try:
        resp = await _admin_put("/v1/internal/billing/voice-gen-enabled", body, _acting(ctx))
    except Exception as e:
        return ActionResult.error(f"save HTTP error: {type(e).__name__}: {e}")
    if resp.status_code == 403:
        return ActionResult.error("admin role required to toggle voice generation")
    if resp.status_code != 200:
        return ActionResult.error(f"save failed: status={resp.status_code} body={resp.text[:200]}")
    return ActionResult.success(
        data={**body, "action": "saved"},
        summary=(
            "Voice generation turned ON platform-wide."
            if params.enabled
            else "Voice generation turned OFF platform-wide."
        ),
        refresh_panels=["tools"],
    )
