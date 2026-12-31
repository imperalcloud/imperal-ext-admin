# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · Voice panel — the provider of each voice function, STT/TTS pricing,
global master-switch, per-role access.

Prefills from the gateway internal GET endpoints + /v1/roles; saves via the
save_voice_costs / save_voice_enabled / set_role_voice handlers.
"""
from __future__ import annotations

import asyncio
import logging

from imperal_sdk import ui

from app import _gw_request
from panels_voice_guide import build_voice_guide_card
from panels_voice_provider import build_voice_provider

log = logging.getLogger("admin")

_DEFAULT_COSTS = {"stt": 20, "speak": 15}
VOICE_SCOPE = "voice:use"
CONNECTORS_SCOPE = "connectors:use"


async def _get(path: str) -> dict:
    try:
        result = await _gw_request("GET", path)
        return result if isinstance(result, dict) else {}
    except Exception as e:
        log.warning("voice _get %s error: %s: %s", path, type(e).__name__, e)
        return {}


async def build_voice(ctx, run_test: str = "", **kwargs):
    costs, master, roles, coding, voice_guide_card = await asyncio.gather(
        _get("/v1/internal/billing/voice-costs"),
        _get("/v1/internal/billing/voice-enabled"),
        _gw_request("GET", "/v1/roles"),
        _get("/v1/internal/billing/coding-pricing"),
        build_voice_guide_card(ctx),
    )
    provider = await build_voice_provider(ctx, run_test=run_test, voice_guide_card=voice_guide_card)
    costs = costs or {}
    master = master or {}
    coding = coding or {}
    markup = coding.get("markup")
    markup_str = f"{float(markup):g}x" if isinstance(markup, (int, float)) else "1.4x"
    enabled = bool(master.get("enabled", True))
    roles = roles if isinstance(roles, list) else []

    # ── Pricing ──────────────────────────────────────────────────────────
    costs_form = ui.Form(
        action="save_voice_costs",
        submit_label="Save Minimum Charges",
        defaults={
            "stt": int(costs.get("stt", _DEFAULT_COSTS["stt"])),
            "speak": int(costs.get("speak", _DEFAULT_COSTS["speak"])),
        },
        children=[
            ui.Section(title="Minimum charge per voice call (credits)", children=[
                ui.Text(
                    f"Actual billing = provider cost × system markup (configured in System Pricing → "
                    f"Coding Agent Pricing, currently {markup_str}). The values below are the minimum "
                    "charge (floor) per call. Cached TTS replies are free. Voice uses platform provider "
                    "keys, so it is billed even for BYOLLM users. Applies within ~1 min.",
                    variant="caption",
                ),
                ui.Text("Minimum charge · Speech to text (STT)", variant="caption"),
                ui.Input(param_name="stt", placeholder="e.g. 10"),
                ui.Text("Minimum charge · Text to speech (TTS)", variant="caption"),
                ui.Input(param_name="speak", placeholder="e.g. 5"),
            ]),
        ],
    )
    pricing_card = ui.Card(
        title=f"Voice Billing & Minimum Charges (provider cost × {markup_str})",
        content=ui.Stack(direction="v", gap=2, children=[
            costs_form,
            ui.Stack(direction="h", gap=1, wrap=True, children=[
                ui.Button(
                    label="Adjust markup in System Pricing",
                    variant="ghost",
                    size="sm",
                    on_click=ui.Call("__panel__tools", active="system_pricing", section=""),
                ),
                ui.Button(
                    label="Manage model rates in LLM Pricing",
                    variant="ghost",
                    size="sm",
                    on_click=ui.Call("__panel__tools", active="pricing", section=""),
                ),
            ]),
        ]),
    )

    # ── Global master-switch ─────────────────────────────────────────────
    master_card = ui.Card(
        title="Global voice master-switch",
        content=ui.Stack(direction="v", gap=2, children=[
            ui.Text(f"Voice is currently **{'ON' if enabled else 'OFF'}** platform-wide. "
                    "When OFF, voice is disabled for everyone and the microphone disappears "
                    "from the panel.", variant="caption"),
            ui.Button(
                label=("Turn voice OFF (platform-wide)" if enabled else "Turn voice ON (platform-wide)"),
                variant=("danger" if enabled else "primary"),
                on_click=ui.Call("save_voice_enabled", enabled=(not enabled)),
            ),
        ]),
    )

    # ── Per-role access (voice:use) ──────────────────────────────────────
    access_children = [
        ui.Text("Grant or revoke voice (the voice:use scope) for ANY role/group — including "
                "the system roles (admin / user). For a single user, grant voice:use to them in "
                "the Users panel. To turn voice off for everyone at once, use the master-switch above.",
                variant="caption"),
    ]
    if roles:
        for r in roles:
            rid = r.get("id")
            has = VOICE_SCOPE in (r.get("default_scopes") or [])
            rname = r.get("display_name") or r.get("name") or str(rid)
            access_children.append(ui.Button(
                label=f"{rname}: {'Disable' if has else 'Enable'} voice  ({'ON' if has else 'off'})",
                variant=("danger" if has else "primary"),
                on_click=ui.Call("set_role_voice", role_id=rid, enabled=(not has)),
            ))
    else:
        access_children.append(ui.Text("No roles found.", variant="caption"))

    access_card = ui.Card(
        title="Voice access by role (group)",
        content=ui.Stack(direction="v", gap=1, children=access_children),
    )

    return ui.Stack(direction="v", gap=2, children=[
        ui.Header("Voice", level=3),
        ui.Text("Configure voice keys, speech recognition (including live streaming), spoken replies, "
                "the dedicated Live Voice Webbee model for live conversations, billing minimums, and role access.",
                variant="caption"),
        ui.Header("Providers, models & live voice", level=4),
        *provider,
        ui.Header("Billing & minimum charges", level=4),
        pricing_card,
        ui.Header("Access & availability", level=4),
        master_card,
        access_card,
    ])
