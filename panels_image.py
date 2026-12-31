# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · Image Generation panel - provider, model, generation defaults, custom pricing, and master-switch.

Prefills from Auth Gateway internal GET endpoints; saves via save_image_config,
save_image_costs, and save_image_enabled handlers. Follows the single-source-of-truth
contract (no local price defaults: unread gateway sections render a warning instead
of saving stale values).
"""
from __future__ import annotations

import asyncio
import logging

from imperal_sdk import ui

from app import _acting, _gw_request

log = logging.getLogger("admin")

CONFIG_PATH = "/v1/internal/billing/image-config"
COSTS_PATH = "/v1/internal/billing/image-costs"
ENABLED_PATH = "/v1/internal/billing/image-enabled"
CODING_PATH = "/v1/internal/billing/coding-pricing"

API_OPTIONS = [
    {"value": "openai", "label": "OpenAI Images API (gpt-image-1, dall-e-3, OpenAI-compatible)"},
    {"value": "gemini", "label": "Google Gemini / Imagen API (gemini-2.5-flash-image, imagen-3.0)"},
    {"value": "openrouter", "label": "OpenRouter (Flux, Gemini Image, GPT Image via one endpoint)"},
]

SIZE_OPTIONS = [
    {"value": "512x512", "label": "512x512 (Compact)"},
    {"value": "1024x1024", "label": "1024x1024 (Square)"},
    {"value": "1536x1024", "label": "1536x1024 (Landscape)"},
    {"value": "1024x1536", "label": "1024x1536 (Portrait)"},
    {"value": "1792x1024", "label": "1792x1024 (Wide)"},
    {"value": "1024x1792", "label": "1024x1792 (Tall)"},
]

QUALITY_OPTIONS = [
    {"value": "auto", "label": "Auto (provider default)"},
    {"value": "standard", "label": "Standard"},
    {"value": "medium", "label": "Medium"},
    {"value": "high", "label": "High"},
    {"value": "hd", "label": "HD"},
    {"value": "low", "label": "Low (fast / economical)"},
]

STYLE_OPTIONS = [
    {"value": "", "label": "Default (none)"},
    {"value": "vivid", "label": "Vivid"},
    {"value": "natural", "label": "Natural"},
]

FORMAT_OPTIONS = [
    {"value": "png", "label": "PNG (lossless)"},
    {"value": "webp", "label": "WebP (compact)"},
    {"value": "jpeg", "label": "JPEG"},
]

ASPECT_OPTIONS = [
    {"value": "1:1", "label": "1:1 (Square)"},
    {"value": "16:9", "label": "16:9 (Widescreen)"},
    {"value": "9:16", "label": "9:16 (Vertical / Mobile)"},
    {"value": "4:3", "label": "4:3"},
    {"value": "3:4", "label": "3:4"},
]

BILLING_MODE_OPTIONS = [
    {"value": "provider_cost", "label": "Provider cost x system markup (with minimum floor)"},
    {"value": "fixed", "label": "Fixed custom price per generated image (credits)"},
]

_BASE_HINTS = {
    "openai": "blank = https://api.openai.com/v1",
    "gemini": "blank = https://generativelanguage.googleapis.com",
    "openrouter": "blank = https://openrouter.ai/api/v1",
}


async def _get(path: str, acting: str = "") -> dict:
    try:
        res = await _gw_request("GET", path, acting=acting or None)
        return res if isinstance(res, dict) else {}
    except Exception as exc:
        log.warning("image-panel _get %s error: %s: %s", path, type(exc).__name__, exc)
        return {}


def _unread(title: str, path: str) -> object:
    return ui.Alert(
        title=f"{title}: not read",
        message=(
            f"The gateway did not answer {path}. Nothing is shown in place of its values, "
            "and this section cannot be saved until it answers."
        ),
        type="warning",
    )


def _key_card(cfg: dict) -> object:
    owner = cfg.get("secret_owner") or "admin"
    secret_name = cfg.get("key_secret") or "image_api_key"
    is_set = bool(cfg.get("key_set"))
    return ui.Card(
        title=f"Image API key  ·  {'set' if is_set else 'NOT SET'}",
        content=ui.Stack(
            direction="v",
            gap=1,
            children=[
                ui.Text(
                    f"Stored in Imperal Vault as the Admin extension app secret '{secret_name}'. "
                    "Never displayed again after saving.",
                    variant="caption",
                ),
                ui.Button(
                    label="Change image API key" if is_set else "Set image API key",
                    variant="secondary" if is_set else "primary",
                    on_click=ui.Navigate(path=f"/ext/{owner}/secrets#{secret_name}"),
                ),
            ],
        ),
    )


def _model_fields(cfg: dict, listing: dict) -> list:
    current = (cfg.get("model") or "").strip()
    models = [m for m in (listing.get("models") or []) if isinstance(m, str) and m.strip()]
    if not models:
        why = listing.get("error") or (
            "set image_api_key to fetch models from provider"
            if not cfg.get("key_set")
            else "enter the exact model id supported by this provider"
        )
        return [
            ui.Text(f"Model id ({why})", variant="caption"),
            ui.Input(param_name="model", value=current, placeholder="e.g. gpt-image-1 or gemini-2.5-flash-image"),
        ]
    if current and current not in models:
        models = [current] + models
    return [
        ui.Text(f"Model - {len(models)} available for this provider", variant="caption"),
        ui.Select(options=[{"value": m, "label": m} for m in models], value=current, param_name="model"),
        ui.Text("...or enter a custom model id (overrides selection above)", variant="caption"),
        ui.Input(param_name="custom_model", value="", placeholder="custom model id (optional)"),
    ]


async def build_image_generation(ctx, **kwargs):
    acting = _acting(ctx)
    cfg, listing, costs, master, coding = await asyncio.gather(
        _get(CONFIG_PATH, acting=acting),
        _get(f"{CONFIG_PATH}/models", acting=acting),
        _get(COSTS_PATH, acting=acting),
        _get(ENABLED_PATH, acting=acting),
        _get(CODING_PATH, acting=acting),
    )

    markup = coding.get("markup")
    markup_str = f"{float(markup):g}x" if isinstance(markup, (int, float)) else "system markup"
    cpd = coding.get("credits_per_dollar")
    cpd_str = f"{int(cpd)} cr/$" if isinstance(cpd, (int, float)) else "system rate"

    # ── Provider & Model Card ────────────────────────────────────────────
    if cfg and "api" in cfg:
        api_kind = str(cfg.get("api") or "openai")
        allow_override = "true" if cfg.get("allow_user_override", True) else "false"
        provider_form = ui.Form(
            action="save_image_provider",
            submit_label="Save Image Model Settings",
            defaults={
                "api": api_kind,
                "base_url": str(cfg.get("base_url") or ""),
                "model": str(cfg.get("model") or ""),
                "custom_model": "",
                "default_size": str(cfg.get("default_size") or "1024x1024"),
                "default_aspect_ratio": str(cfg.get("default_aspect_ratio") or "1:1"),
                "default_quality": str(cfg.get("default_quality") or "auto"),
                "default_style": str(cfg.get("default_style") or ""),
                "output_format": str(cfg.get("output_format") or "png"),
                "allow_user_override": allow_override,
                "max_per_turn": int(cfg.get("max_per_turn") or 4),
                "max_per_day": int(cfg.get("max_per_day") or 0),
            },
            children=[
                ui.Section(
                    title="Provider, model & generation defaults",
                    children=[
                        ui.Text("Provider format", variant="caption"),
                        ui.Select(options=API_OPTIONS, value=api_kind, param_name="api"),
                        ui.Text(
                            f"Base URL ({_BASE_HINTS.get(api_kind, 'blank = provider default')})",
                            variant="caption",
                        ),
                        ui.Input(param_name="base_url", placeholder="https://... (optional)"),
                        *_model_fields(cfg, listing),
                        ui.Text("Default image size", variant="caption"),
                        ui.Select(
                            options=SIZE_OPTIONS,
                            value=str(cfg.get("default_size") or "1024x1024"),
                            param_name="default_size",
                        ),
                        ui.Text("Default aspect ratio (used by Gemini/Imagen & OpenRouter)", variant="caption"),
                        ui.Select(
                            options=ASPECT_OPTIONS,
                            value=str(cfg.get("default_aspect_ratio") or "1:1"),
                            param_name="default_aspect_ratio",
                        ),
                        ui.Text("Default quality", variant="caption"),
                        ui.Select(
                            options=QUALITY_OPTIONS,
                            value=str(cfg.get("default_quality") or "auto"),
                            param_name="default_quality",
                        ),
                        ui.Text("Default style (DALL-E 3 / compatible)", variant="caption"),
                        ui.Select(
                            options=STYLE_OPTIONS,
                            value=str(cfg.get("default_style") or ""),
                            param_name="default_style",
                        ),
                        ui.Text("Output image format", variant="caption"),
                        ui.Select(
                            options=FORMAT_OPTIONS,
                            value=str(cfg.get("output_format") or "png"),
                            param_name="output_format",
                        ),
                        ui.Text("Allow user/tool overrides for size, quality & style", variant="caption"),
                        ui.Select(
                            options=[
                                {"value": "true", "label": "Allowed (Webbee/user can choose size, quality, style)"},
                                {"value": "false", "label": "Locked to admin defaults"},
                            ],
                            value=allow_override,
                            param_name="allow_user_override",
                        ),
                        ui.Text("Max images per single request / turn (1..10)", variant="caption"),
                        ui.Input(param_name="max_per_turn", placeholder="4"),
                        ui.Text("Daily limit per user (0 = unlimited)", variant="caption"),
                        ui.Input(param_name="max_per_day", placeholder="0"),
                    ],
                ),
            ],
        )
        provider_card = ui.Card(title="Model & Provider Configuration", content=provider_form)
        key_card = _key_card(cfg)
    else:
        provider_card = _unread("Image model configuration", CONFIG_PATH)
        key_card = None

    # ── Billing & Custom Pricing Card ────────────────────────────────────
    if costs and "billing_mode" in costs:
        billing_mode = str(costs.get("billing_mode") or "provider_cost")
        costs_form = ui.Form(
            action="save_image_costs",
            submit_label="Save Image Pricing",
            defaults={
                "billing_mode": billing_mode,
                "floor_credits": int(costs.get("floor_credits", 40)),
                "fixed_credits": int(costs.get("fixed_credits", 50)),
                "cost_usd_per_image": float(costs.get("cost_usd_per_image", 0.04)),
            },
            children=[
                ui.Section(
                    title="Billing mode & custom price controls",
                    children=[
                        ui.Text(
                            f"In 'provider_cost' mode each generated image bills "
                            f"max(floor_credits, ceil(cost_usd_per_image x {markup_str} x {cpd_str})). "
                            "In 'fixed' mode each generated image bills exactly fixed_credits. "
                            "Uses platform image provider keys, so BYOLLM users are billed on the same meter.",
                            variant="caption",
                        ),
                        ui.Text("Billing mode", variant="caption"),
                        ui.Select(
                            options=BILLING_MODE_OPTIONS,
                            value=billing_mode,
                            param_name="billing_mode",
                        ),
                        ui.Text("Estimated provider cost per image (USD, used in provider_cost mode)", variant="caption"),
                        ui.Input(param_name="cost_usd_per_image", placeholder="e.g. 0.04"),
                        ui.Text("Minimum charge floor per image (credits, provider_cost mode)", variant="caption"),
                        ui.Input(param_name="floor_credits", placeholder="e.g. 40"),
                        ui.Text("Custom fixed price per image (credits, fixed mode)", variant="caption"),
                        ui.Input(param_name="fixed_credits", placeholder="e.g. 50"),
                    ],
                ),
            ],
        )
        pricing_card = ui.Card(
            title=f"Image Generation Billing ({billing_mode})",
            content=ui.Stack(
                direction="v",
                gap=2,
                children=[
                    costs_form,
                    ui.Button(
                        label="Adjust system markup in System Pricing",
                        variant="ghost",
                        size="sm",
                        on_click=ui.Call("__panel__tools", active="system_pricing", section=""),
                    ),
                ],
            ),
        )
    else:
        pricing_card = _unread("Image pricing", COSTS_PATH)

    # ── Global Master-Switch Card ────────────────────────────────────────
    if master and "enabled" in master:
        enabled = bool(master.get("enabled", True))
        master_card = ui.Card(
            title="Global image generation master-switch",
            content=ui.Stack(
                direction="v",
                gap=2,
                children=[
                    ui.Text(
                        f"Image generation is currently **{'ON' if enabled else 'OFF'}** platform-wide. "
                        "When OFF, Webbee's generate_image tool returns an unavailable notice and no provider calls are made.",
                        variant="caption",
                    ),
                    ui.Button(
                        label=(
                            "Turn image generation OFF (platform-wide)"
                            if enabled
                            else "Turn image generation ON (platform-wide)"
                        ),
                        variant=("danger" if enabled else "primary"),
                        on_click=ui.Call("save_image_enabled", enabled=(not enabled)),
                    ),
                ],
            ),
        )
    else:
        master_card = _unread("Image master-switch", ENABLED_PATH)

    children = [
        ui.Header("Image Generation", level=3),
        ui.Text(
            "Configure the platform image generation provider, model, defaults, billing mode "
            "(real cost x markup with floor, or custom fixed price per image), and global availability.",
            variant="caption",
        ),
    ]
    if key_card is not None:
        children.append(key_card)
    children.extend([
        provider_card,
        pricing_card,
        master_card,
    ])
    return ui.Stack(direction="v", gap=2, children=children)
