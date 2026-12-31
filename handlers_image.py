# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · Image Generation handlers - provider/model settings, custom pricing, and global master-switch.

Writes platform/global unified_config via the admin-gated Auth Gateway internal endpoints:
  PUT /v1/internal/billing/image-config   (provider, base_url, model, defaults, limits)
  PUT /v1/internal/billing/image-costs    (billing_mode, floor_credits, fixed_credits, cost_usd_per_image)
  PUT /v1/internal/billing/image-enabled  (global master-switch)

Provider API key is stored exclusively in Imperal Vault as an app-scope secret (`image_api_key`).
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


# ── Image provider secret: app-scope secret in Imperal Vault ─────────────
# Declared here with the SDK, set by an admin in Admin > Secrets, and read by
# Auth Gateway app/image/config.py from the same Vault store.

IMAGE_API_KEY_SECRET = "image_api_key"
ext.secret(
    name=IMAGE_API_KEY_SECRET,
    description=(
        "API key for the Image Generation provider (OpenAI, Gemini/Imagen, or OpenRouter). "
        "Used exclusively by platform image generation."
    ),
    scope="app",
    max_bytes=400,
)(lambda: None)


# ── Image generation pricing (provider_cost x markup + floor, OR fixed credits) ──

class SaveImageCostsParams(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _coerce_blanks(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for k in ("floor_credits", "fixed_credits", "cost_usd_per_image"):
            if out.get(k) == "":
                out[k] = None
        return out

    billing_mode: str = Field(
        default="provider_cost",
        pattern="^(provider_cost|fixed)$",
        description=(
            "Billing mode: 'provider_cost' (real/estimated provider USD cost x system markup, "
            "with floor_credits minimum) or 'fixed' (flat fixed_credits per generated image)."
        ),
    )
    floor_credits: Optional[int] = Field(
        default=None,
        ge=0,
        le=1_000_000,
        description="Minimum credits per generated image in provider_cost mode (floor).",
    )
    fixed_credits: Optional[int] = Field(
        default=None,
        ge=0,
        le=1_000_000,
        description="Flat custom credit price per generated image in fixed mode.",
    )
    cost_usd_per_image: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Reference provider USD cost per image when the provider does not return exact cost.",
    )


@chat.function(
    "save_image_costs",
    action_type="write",
    effects=["update:image_costs"],
    event="image_costs_saved",
    data_model=_Receipt,
    description=(
        "Save Image Generation billing mode and custom pricing (provider_cost with floor + reference USD cost, "
        "or flat fixed_credits per image) to Auth Gateway unified_config."
    ),
)
async def fn_save_image_costs(ctx, params: SaveImageCostsParams) -> ActionResult:
    """Save Image Generation pricing configuration."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump(exclude_none=True)
    payload, error = await _admin_put_checked(
        "/v1/internal/billing/image-costs",
        body,
        acting=_acting(ctx),
        forbidden_message="admin role required to change image generation pricing",
    )
    if error:
        return ActionResult.error(error)
    saved = payload if isinstance(payload, dict) else body
    return ActionResult.success(
        data={**saved, "action": "saved"},
        summary=(
            f"Image generation pricing saved (mode={saved.get('billing_mode')}, "
            f"floor={saved.get('floor_credits')} cr, fixed={saved.get('fixed_credits')} cr, "
            f"ref_usd=${saved.get('cost_usd_per_image')}). Applies immediately."
        ),
        refresh_panels=["tools"],
    )


# ── Image generation provider & model configuration ──────────────────────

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


class SaveImageProviderParams(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _clean_blanks(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for k in ("max_per_turn", "max_per_day"):
            if out.get(k) == "":
                out[k] = None
        if "allow_user_override" in out:
            out["allow_user_override"] = _coerce_bool(out.get("allow_user_override"))
        return out

    api: str = Field(
        default="openai",
        pattern="^(openai|gemini|openrouter)$",
        description="Provider format: 'openai' (OpenAI / OpenAI-compatible Images API), 'gemini' (Google Gemini/Imagen), or 'openrouter'.",
    )
    base_url: str = Field(
        default="",
        description="Custom provider base URL (https). Leave blank to use the provider's canonical endpoint.",
    )
    model: str = Field(
        default="",
        description="Selected model ID (e.g. gpt-image-1, dall-e-3, gemini-2.5-flash-image, imagen-3.0-generate-002).",
    )
    custom_model: str = Field(
        default="",
        description="Optional custom model ID typed by hand; overrides 'model' when provided.",
    )
    default_size: str = Field(
        default="1024x1024",
        pattern="^(512x512|1024x1024|1536x1024|1024x1536|1792x1024|1024x1792)$",
        description="Default output dimensions for OpenAI-compatible models.",
    )
    default_aspect_ratio: str = Field(
        default="1:1",
        pattern="^(1:1|16:9|9:16|4:3|3:4)$",
        description="Default aspect ratio for Gemini/Imagen and OpenRouter models.",
    )
    default_quality: str = Field(
        default="auto",
        pattern="^(auto|low|medium|high|standard|hd)$",
        description="Default image quality preset.",
    )
    default_style: str = Field(
        default="",
        pattern="^(|vivid|natural)$",
        description="Optional default style preset (supported by DALL-E 3 / compatible models).",
    )
    output_format: str = Field(
        default="png",
        pattern="^(png|jpeg|webp)$",
        description="Default output image format.",
    )
    allow_user_override: Optional[bool] = Field(
        default=None,
        description="Whether Webbee/user tool arguments may override default size, aspect_ratio, quality, or style.",
    )
    max_per_turn: Optional[int] = Field(
        default=None,
        ge=1,
        le=10,
        description="Maximum images generated in a single turn (1..10).",
    )
    max_per_day: Optional[int] = Field(
        default=None,
        ge=0,
        le=100_000,
        description="Maximum images generated per user per UTC day (0 = unlimited).",
    )


@chat.function(
    "save_image_provider",
    action_type="write",
    effects=["update:image_provider"],
    event="image_provider_saved",
    data_model=_Receipt,
    description=(
        "Save the platform Image Generation provider, model, base URL, output defaults "
        "(size, aspect_ratio, quality, style, format), and per-turn/daily limits. "
        "API key is configured separately via Admin > Secrets (image_api_key)."
    ),
)
async def fn_save_image_provider(ctx, params: SaveImageProviderParams) -> ActionResult:
    """Save Image Generation provider & model config to Auth Gateway."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    effective_model = (params.custom_model or params.model).strip()
    body: dict[str, Any] = {
        "api": params.api,
        "base_url": params.base_url.strip(),
        "model": effective_model,
        "default_size": params.default_size,
        "default_aspect_ratio": params.default_aspect_ratio,
        "default_quality": params.default_quality,
        "default_style": params.default_style,
        "output_format": params.output_format,
    }
    if params.allow_user_override is not None:
        body["allow_user_override"] = bool(params.allow_user_override)
    if params.max_per_turn is not None:
        body["max_per_turn"] = int(params.max_per_turn)
    if params.max_per_day is not None:
        body["max_per_day"] = int(params.max_per_day)

    payload, error = await _admin_put_checked(
        "/v1/internal/billing/image-config",
        body,
        acting=_acting(ctx),
        forbidden_message="admin role required to change image generation settings",
    )
    if error:
        return ActionResult.error(error)
    saved = payload if isinstance(payload, dict) else body
    key_state = (
        "key set"
        if saved.get("key_set")
        else "NO KEY - set the secret image_api_key in Admin > Secrets"
    )
    return ActionResult.success(
        data={**saved, "action": "saved"},
        summary=(
            f"Image generation provider saved: {saved.get('api')} / {saved.get('model')} "
            f"({saved.get('default_size')}, {saved.get('default_quality')}, {key_state})."
        ),
        refresh_panels=["tools"],
    )


# ── Global master-switch ─────────────────────────────────────────────────

class SaveImageEnabledParams(BaseModel):
    enabled: bool = Field(..., description="Global image generation master-switch (false disables generate_image platform-wide).")


@chat.function(
    "save_image_enabled",
    action_type="write",
    effects=["update:image_settings"],
    event="image_enabled_saved",
    data_model=_Receipt,
    description="Turn platform Image Generation ON or OFF globally.",
)
async def fn_save_image_enabled(ctx, params: SaveImageEnabledParams) -> ActionResult:
    """Toggle global image generation availability."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = {"enabled": bool(params.enabled)}
    try:
        resp = await _admin_put("/v1/internal/billing/image-enabled", body, _acting(ctx))
    except Exception as e:
        return ActionResult.error(f"save HTTP error: {type(e).__name__}: {e}")
    if resp.status_code == 403:
        return ActionResult.error("admin role required to toggle image generation")
    if resp.status_code != 200:
        return ActionResult.error(f"save failed: status={resp.status_code} body={resp.text[:200]}")
    return ActionResult.success(
        data={**body, "action": "saved"},
        summary=(
            "Image generation turned ON platform-wide."
            if params.enabled
            else "Image generation turned OFF platform-wide."
        ),
        refresh_panels=["tools"],
    )
