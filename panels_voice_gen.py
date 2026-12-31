# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · Voice Generation panel - provider, model, voice/format defaults, custom pricing, and master-switch.

Prefills from Auth Gateway internal GET endpoints; saves via save_voice_gen_provider,
save_voice_gen_costs, and save_voice_gen_enabled handlers. Follows the single-source-of-truth
contract (no local price defaults: unread gateway sections render a warning instead
of saving stale values).
"""
from __future__ import annotations

import asyncio
import logging

from imperal_sdk import ui

from app import _acting, _gw_request

log = logging.getLogger("admin")

CONFIG_PATH = "/v1/internal/billing/voice-gen-config"
COSTS_PATH = "/v1/internal/billing/voice-gen-costs"
ENABLED_PATH = "/v1/internal/billing/voice-gen-enabled"
CODING_PATH = "/v1/internal/billing/coding-pricing"

API_OPTIONS = [
    {"value": "openai", "label": "OpenAI Audio Speech API (gpt-4o-mini-tts, tts-1-hd, OpenAI-compatible)"},
    {"value": "gemini", "label": "Google Gemini TTS API (gemini-2.5-flash-preview-tts, gemini-2.5-pro-preview-tts)"},
    {"value": "elevenlabs", "label": "ElevenLabs TTS API (eleven_multilingual_v2, eleven_turbo_v2_5)"},
    {"value": "openrouter", "label": "OpenRouter Audio API"},
]

FORMAT_OPTIONS = [
    {"value": "mp3", "label": "MP3 (universal, compact)"},
    {"value": "opus", "label": "Opus (high efficiency / voice notes)"},
    {"value": "wav", "label": "WAV (uncompressed PCM)"},
    {"value": "aac", "label": "AAC (Apple / mobile friendly)"},
    {"value": "flac", "label": "FLAC (lossless)"},
]

BILLING_MODE_OPTIONS = [
    {"value": "provider_cost", "label": "Provider cost per 1k chars x system markup (with minimum floor)"},
    {"value": "fixed", "label": "Fixed custom price per generated audio clip (credits)"},
]

_BASE_HINTS = {
    "openai": "blank = https://api.openai.com/v1",
    "gemini": "blank = https://generativelanguage.googleapis.com",
    "elevenlabs": "blank = https://api.elevenlabs.io/v1",
    "openrouter": "blank = https://openrouter.ai/api/v1",
}


async def _get(path: str, acting: str = "") -> dict:
    try:
        res = await _gw_request("GET", path, acting=acting or None)
        return res if isinstance(res, dict) else {}
    except Exception as exc:
        log.warning("voice-gen-panel _get %s error: %s: %s", path, type(exc).__name__, exc)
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
    secret_name = cfg.get("key_secret") or "voice_gen_api_key"
    key_source = cfg.get("key_source") or ""
    is_set = bool(cfg.get("key_set"))
    status = f"set ({key_source})" if (is_set and key_source) else ("set" if is_set else "NOT SET")
    return ui.Card(
        title=f"Voice Generation API key  ·  {status}",
        content=ui.Stack(
            direction="v",
            gap=1,
            children=[
                ui.Text(
                    f"Optional dedicated key stored in Imperal Vault as Admin app secret '{secret_name}'. "
                    "When left empty, Auth Gateway falls back to voice_tts_api_key or voice_api_key.",
                    variant="caption",
                ),
                ui.Button(
                    label="Manage voice generation API key" if is_set else "Set voice generation API key",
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
            "set voice_gen_api_key or voice_api_key to fetch models from provider"
            if not cfg.get("key_set")
            else "enter the exact TTS model id supported by this provider"
        )
        return [
            ui.Text(f"Model id ({why})", variant="caption"),
            ui.Input(param_name="model", value=current, placeholder="e.g. gpt-4o-mini-tts or tts-1-hd"),
        ]
    if current and current not in models:
        models = [current] + models
    return [
        ui.Text(f"Model - {len(models)} available for this provider", variant="caption"),
        ui.Select(options=[{"value": m, "label": m} for m in models], value=current, param_name="model"),
        ui.Text("...or enter a custom model id (overrides selection above)", variant="caption"),
        ui.Input(param_name="custom_model", value="", placeholder="custom model id (optional)"),
    ]


async def build_voice_generation(ctx, **kwargs):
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
        voices_raw = cfg.get("voices") or []
        voices_csv = ", ".join(str(v).strip() for v in voices_raw if str(v).strip()) if isinstance(voices_raw, list) else str(voices_raw or "")
        provider_form = ui.Form(
            action="save_voice_gen_provider",
            submit_label="Save Voice Generation Settings",
            defaults={
                "api": api_kind,
                "base_url": str(cfg.get("base_url") or ""),
                "model": str(cfg.get("model") or ""),
                "custom_model": "",
                "default_voice": str(cfg.get("default_voice") or "alloy"),
                "voices_csv": voices_csv,
                "default_format": str(cfg.get("default_format") or "mp3"),
                "default_speed": float(cfg.get("default_speed") or 1.0),
                "default_instructions": str(cfg.get("default_instructions") or ""),
                "allow_user_override": allow_override,
                "max_chars": int(cfg.get("max_chars") or 4000),
                "max_per_turn": int(cfg.get("max_per_turn") or 3),
                "max_per_day": int(cfg.get("max_per_day") or 0),
            },
            children=[
                ui.Section(
                    title="Provider, model, voice & audio defaults",
                    children=[
                        ui.Text("Provider format", variant="caption"),
                        ui.Select(options=API_OPTIONS, value=api_kind, param_name="api"),
                        ui.Text(
                            f"Base URL ({_BASE_HINTS.get(api_kind, 'blank = provider default')})",
                            variant="caption",
                        ),
                        ui.Input(param_name="base_url", placeholder="https://... (optional)"),
                        *_model_fields(cfg, listing),
                        ui.Text("Default voice ID (e.g. alloy, coral, shimmer, Kore, or ElevenLabs voice_id)", variant="caption"),
                        ui.Input(param_name="default_voice", placeholder="alloy"),
                        ui.Text("Allowed voices (comma-separated; leave blank for provider defaults)", variant="caption"),
                        ui.Input(param_name="voices_csv", placeholder="alloy, coral, nova, shimmer"),
                        ui.Text("Default audio format", variant="caption"),
                        ui.Select(
                            options=FORMAT_OPTIONS,
                            value=str(cfg.get("default_format") or "mp3"),
                            param_name="default_format",
                        ),
                        ui.Text("Default speaking speed (0.25 to 4.0, default 1.0)", variant="caption"),
                        ui.Input(param_name="default_speed", placeholder="1.0"),
                        ui.Text("Default voice style / instructions (optional, for gpt-4o-mini-tts / Gemini)", variant="caption"),
                        ui.Input(param_name="default_instructions", placeholder="Warm, clear, natural tone"),
                        ui.Text("Allow user/tool overrides for voice, format, speed & instructions", variant="caption"),
                        ui.Select(
                            options=[
                                {"value": "true", "label": "Allowed (Webbee/user can choose voice, format, speed, style)"},
                                {"value": "false", "label": "Locked to admin defaults"},
                            ],
                            value=allow_override,
                            param_name="allow_user_override",
                        ),
                        ui.Text("Max characters per clip (100..20000)", variant="caption"),
                        ui.Input(param_name="max_chars", placeholder="4000"),
                        ui.Text("Max audio clips per single request / turn (1..10)", variant="caption"),
                        ui.Input(param_name="max_per_turn", placeholder="3"),
                        ui.Text("Daily limit per user (0 = unlimited)", variant="caption"),
                        ui.Input(param_name="max_per_day", placeholder="0"),
                    ],
                ),
            ],
        )
        provider_card = ui.Card(title="Model & Provider Configuration", content=provider_form)
        key_card = _key_card(cfg)
    else:
        provider_card = _unread("Voice generation configuration", CONFIG_PATH)
        key_card = None

    # ── Billing & Custom Pricing Card ────────────────────────────────────
    if costs and "billing_mode" in costs:
        billing_mode = str(costs.get("billing_mode") or "provider_cost")
        costs_form = ui.Form(
            action="save_voice_gen_costs",
            submit_label="Save Voice Generation Pricing",
            defaults={
                "billing_mode": billing_mode,
                "floor_credits": int(costs.get("floor_credits", 15)),
                "fixed_credits": int(costs.get("fixed_credits", 25)),
                "cost_usd_per_1k_chars": float(costs.get("cost_usd_per_1k_chars", 0.015)),
            },
            children=[
                ui.Section(
                    title="Billing mode & custom price controls",
                    children=[
                        ui.Text(
                            f"In 'provider_cost' mode each generated audio clip bills "
                            f"max(floor_credits, ceil((chars / 1000) x cost_usd_per_1k_chars x {markup_str} x {cpd_str})). "
                            "In 'fixed' mode each generated clip bills exactly fixed_credits. "
                            "Uses platform provider keys, so BYOLLM users are billed on the same meter.",
                            variant="caption",
                        ),
                        ui.Text("Billing mode", variant="caption"),
                        ui.Select(
                            options=BILLING_MODE_OPTIONS,
                            value=billing_mode,
                            param_name="billing_mode",
                        ),
                        ui.Text("Estimated provider cost per 1,000 chars (USD, used in provider_cost mode)", variant="caption"),
                        ui.Input(param_name="cost_usd_per_1k_chars", placeholder="e.g. 0.015"),
                        ui.Text("Minimum charge floor per clip (credits, provider_cost mode)", variant="caption"),
                        ui.Input(param_name="floor_credits", placeholder="e.g. 15"),
                        ui.Text("Custom fixed price per clip (credits, fixed mode)", variant="caption"),
                        ui.Input(param_name="fixed_credits", placeholder="e.g. 25"),
                    ],
                ),
            ],
        )
        pricing_card = ui.Card(
            title=f"Voice Generation Billing ({billing_mode})",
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
        pricing_card = _unread("Voice generation pricing", COSTS_PATH)

    # ── Global Master-Switch Card ────────────────────────────────────────
    if master and "enabled" in master:
        enabled = bool(master.get("enabled", True))
        master_card = ui.Card(
            title="Global voice generation master-switch",
            content=ui.Stack(
                direction="v",
                gap=2,
                children=[
                    ui.Text(
                        f"Voice generation (generate_voice) is currently **{'ON' if enabled else 'OFF'}** platform-wide. "
                        "When OFF, Webbee's generate_voice tool returns an unavailable notice and no provider calls are made.",
                        variant="caption",
                    ),
                    ui.Button(
                        label=(
                            "Turn voice generation OFF (platform-wide)"
                            if enabled
                            else "Turn voice generation ON (platform-wide)"
                        ),
                        variant=("danger" if enabled else "primary"),
                        on_click=ui.Call("save_voice_gen_enabled", enabled=(not enabled)),
                    ),
                ],
            ),
        )
    else:
        master_card = _unread("Voice generation master-switch", ENABLED_PATH)

    children = [
        ui.Header("Voice Generation", level=3),
        ui.Text(
            "Configure platform voice / audio generation (generate_voice): provider, model, voices, format, "
            "speed, instructions, billing mode (provider cost x markup with floor, or custom fixed price per clip), "
            "and global availability.",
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
