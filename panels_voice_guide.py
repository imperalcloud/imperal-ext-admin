# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · Voice · Voice Guide model card.

Configures the dedicated low-latency model for live voice conversations
(purpose=voice_guide -> voice_guide_model / voice_guide_provider in
imperal:config:llm). Text chat uses Entry Judge in LLM Config.
"""
from __future__ import annotations

from imperal_sdk import ui

from app import _gw_request
from panels_llm_models import catalog_to_options, fetch_model_listing

DEFAULT_VOICE_GUIDE_MODEL = "google/gemini-4-hydrogen"


async def build_voice_guide_card(ctx) -> object:
    """Card for configuring the live-voice Guide model inside Admin > Voice."""
    from llm_keys import keys_set

    cfg = await _gw_request("GET", "/v1/internal/config/llm")
    cfg = cfg if isinstance(cfg, dict) and "error" not in cfg else {}
    current = str(cfg.get("voice_guide_model") or "").strip()
    entry_model = str(cfg.get("entry_model") or "").strip()

    try:
        llm_keys = await keys_set(ctx)
        catalog, _notes = await fetch_model_listing(ctx, llm_keys)
    except Exception:
        catalog = {}

    all_models, _ = catalog_to_options(catalog or {})
    options = [{"value": "", "label": f"Inherit Entry Judge ({entry_model or 'global default'})"}]
    seen = {""}
    for pinned in (current, DEFAULT_VOICE_GUIDE_MODEL):
        if pinned and pinned not in seen:
            options.append({"value": pinned, "label": pinned})
            seen.add(pinned)
    for opt in all_models:
        val = str(opt.get("value") or "")
        if val and val not in seen:
            options.append(opt)
            seen.add(val)

    children: list = [
        ui.Text(
            "Dedicated fast model for live voice conversations (voice_mode=live). "
            "Text chat uses Entry Judge in LLM Config. Leave blank to inherit Entry Judge "
            f"(recommended default: {DEFAULT_VOICE_GUIDE_MODEL}).",
            variant="caption",
        ),
        ui.Text("Live Voice Webbee model", variant="caption"),
        ui.Select(
            options=options,
            value=current,
            param_name="voice_guide_model",
            placeholder="Inherit Entry Judge",
        ),
    ]

    status = current or f"inherits Entry Judge ({entry_model or 'default'})"
    return ui.Card(
        title=f"Live Voice Webbee (live conversations)  ·  {status}",
        content=ui.Stack(direction="v", gap=1, children=[
            ui.Form(
                action="save_llm_config",
                submit_label="Save Live Voice Model",
                defaults={"voice_guide_model": current},
                children=children,
            ),
            ui.Button(
                label="Entry Judge & sampling in LLM Config",
                variant="ghost",
                size="sm",
                on_click=ui.Call("__panel__tools", section="llm", active="llm", llm_view="per-purpose-models"),
            ),
        ]),
    )
