# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · Tools & prices (spec v1 §D1, owner 2026-12-05): every tool setting and every price in one place.

Three views of what already exists, no store of its own: checks & safety (the proof policy, the pipeline switches and
the budgets, as the gateway lists them), system pricing (fees, function prices, the credit rate, the frame price) and
LLM pricing (model rates). Each view saves through its own handlers, as before.
"""
from __future__ import annotations

from imperal_sdk import ui

from panels_pricing import build_pricing
from panels_proof_policy import build_proof_policy
from panels_system_pricing import build_system_pricing

VIEWS: tuple = (
    ("checks", "Checks & safety", build_proof_policy),
    ("system", "System pricing", build_system_pricing),
    ("llm", "LLM pricing", build_pricing),
)


async def build_tools_prices(ctx, tp_view: str = "", **kwargs):
    current = tp_view if tp_view in {v[0] for v in VIEWS} else VIEWS[0][0]
    nav = ui.Stack(children=[
        ui.Button(label=label, variant="primary" if vid == current else "ghost",
                  on_click=ui.Call("__panel__tools", section="tools_prices", tp_view=vid))
        for vid, label, _b in VIEWS
    ], direction="h", gap=1, wrap=True)
    body = await next(b for vid, _l, b in VIEWS if vid == current)(ctx, **kwargs)
    return ui.Stack(children=[ui.Header("Tools & prices", level=3), nav, body], direction="v", gap=2)
