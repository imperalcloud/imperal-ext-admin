# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · System Pricing panel — edit per-tier platform fee + $→credit rate.

Prefills from the source via the internal GET endpoints; saves via the
save_platform_fees / save_token_rate handlers.

One source per price (spec v1 §K, owner D1 2026-12-05): every value shown is the gateway's answer. The admin keeps
no defaults of its own -- a copy here drifted from the source (the frame price read 5 while the gateway's is 25), and
a form drawn from a copy saves the copy back. A part the gateway did not answer is said so, with no form to save.
"""
from __future__ import annotations

import asyncio
import logging

import httpx
from imperal_sdk._shared_http import shared_http
from imperal_sdk import ui

from app import AUTH_GW, AUTH_SERVICE_TOKEN

log = logging.getLogger("admin")

FEES_PATH = "/v1/internal/billing/platform-fees"
RATE_PATH = "/v1/internal/billing/token-rate"
CATS_PATH = "/v1/internal/billing/category-defaults"
CODING_PATH = "/v1/internal/billing/coding-pricing"
# the fields each form saves: all of them come from the gateway's answer, or the form is not drawn
FEES_KEYS = ("economy", "standard", "premium", "byollm")
RATE_KEYS = ("token_rate",)
CATS_KEYS = ("read", "write", "destructive")
CODING_KEYS = ("markup", "credits_per_dollar", "min_charge", "grace_cap", "low_warn_threshold", "mcp_frame")


async def _get(path: str) -> dict:
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return {}
    try:
        async with shared_http(timeout=5.0) as client:
            resp = await client.get(
                f"{AUTH_GW.rstrip('/')}{path}",
                headers={"X-Service-Token": AUTH_SERVICE_TOKEN},
            )
        if resp.status_code != 200:
            log.warning("system-pricing _get %s status=%s", path, resp.status_code)
            return {}
        return resp.json()
    except Exception as e:
        log.warning("system-pricing _get %s error: %s: %s", path, type(e).__name__, e)
        return {}


def _read(answer: dict, keys: tuple) -> bool:
    return isinstance(answer, dict) and all(answer.get(k) is not None for k in keys)


def _unread(title: str, path: str) -> object:
    return ui.Alert(title=f"{title}: not read",
                    message=f"The gateway did not answer {path}. Nothing is shown in place of its values, and this "
                            "part cannot be saved until it answers.",
                    type="warning")


TENANT_PATH = "/v1/admin/tenant-defaults?tenant_id=default"
LIMIT_SCOPES = (("turn", "One turn"), ("task", "One task (a session or marathon)"), ("day", "One UTC day"))


def _ceiling_form(tenant: dict) -> object:
    """The owner's spend limit ceiling (billing spec I.2, owner 2026-12-12: no limit by default)."""
    settings = tenant.get("settings") if isinstance(tenant, dict) else None
    if not isinstance(settings, dict):
        return _unread("Spend limit ceiling", TENANT_PATH)
    c = settings.get("spend_limits_ceiling") or {}
    return ui.Form(
        action="set_spend_limit_ceiling",
        submit_label="Save Spend Ceiling",
        defaults={s: ("" if c.get(s) is None else int(c[s])) for s, _ in LIMIT_SCOPES},
        children=[
            ui.Section(title="Ceiling on what users may spend (credits)", children=[
                ui.Text("No limit by default. A user may set lower limits of their own; the lower one is in force. "
                        "At 50% and 80% the user is warned; at 100% the work pauses and asks them. Empty = no "
                        "ceiling for that scope. Counts model calls (extension actions are not counted yet).",
                        variant="caption"),
            ] + [x for s, label in LIMIT_SCOPES for x in (
                ui.Text(label, variant="caption"),
                ui.Input(param_name=s, placeholder="credits, empty = no ceiling"))]),
        ],
    )


async def build_system_pricing(ctx, **kwargs):
    fees, rate, cats, coding, tenant = await asyncio.gather(
        _get(FEES_PATH), _get(RATE_PATH), _get(CATS_PATH), _get(CODING_PATH), _get(TENANT_PATH))

    fees_form = ui.Form(
        action="save_platform_fees",
        submit_label="Save Platform Fees",
        defaults={k: int(fees[k]) for k in FEES_KEYS},
        children=[
            ui.Section(title="Per-action platform fee (credits)", children=[
                ui.Text("Charged per agent action on top of the extension price "
                        "(BYOLLM users pay the BYOLLM platform fee below). Applies within ~1 min.",
                        variant="caption"),
                ui.Text("Economy tier", variant="caption"),
                ui.Input(param_name="economy", placeholder="credits"),
                ui.Text("Standard tier (default model)", variant="caption"),
                ui.Input(param_name="standard", placeholder="credits"),
                ui.Text("Premium tier", variant="caption"),
                ui.Input(param_name="premium", placeholder="credits"),
                ui.Text("BYOLLM (own LLM key)", variant="caption"),
                ui.Input(param_name="byollm", placeholder="credits"),
            ]),
        ],
    ) if _read(fees, FEES_KEYS) else _unread("Platform fees", FEES_PATH)

    rate_form = ui.Form(
        action="save_token_rate",
        submit_label="Save Credit Rate",
        defaults={"token_rate": int(rate["token_rate"])},
        children=[
            ui.Section(title="$ → credit conversion", children=[
                ui.Text("How many credits a customer gets per $1 on top-up. "
                        "Applies within ~1 min.", variant="caption"),
                ui.Text("Credits per $1", variant="caption"),
                ui.Input(param_name="token_rate", placeholder="credits"),
            ]),
        ],
    ) if _read(rate, RATE_KEYS) else _unread("Credit rate", RATE_PATH)

    cats_form = ui.Form(
        action="save_category_defaults",
        submit_label="Save Default Function Prices",
        defaults={k: int(cats[k]) for k in CATS_KEYS},
        children=[
            ui.Section(title="Default base price per action (credits)", children=[
                ui.Text(
                    "The base price charged for an extension function when its developer "
                    "has NOT set an explicit per-function price. Picked by the action's type. "
                    "This is the function's own fee (the developer earns their revenue share of "
                    "it); the platform fee above is added on top separately. Applies within ~1 min.",
                    variant="caption"),
                ui.Text("Read actions (view/list/search)", variant="caption"),
                ui.Input(param_name="read", placeholder="credits"),
                ui.Text("Write actions (create/update)", variant="caption"),
                ui.Input(param_name="write", placeholder="credits"),
                ui.Text("Destructive actions (delete/remove)", variant="caption"),
                ui.Input(param_name="destructive", placeholder="credits"),
            ]),
        ],
    ) if _read(cats, CATS_KEYS) else _unread("Default function prices", CATS_PATH)

    coding_form = ui.Form(
        action="save_coding_pricing",
        submit_label="Save Coding Pricing",
        defaults={"markup": float(coding["markup"]),
                  **{k: int(coding[k]) for k in CODING_KEYS if k != "markup"}},
        children=[
            ui.Section(title="Coding agent (webbee-code terminal) pricing", children=[
                ui.Text("Coding turns charge credits = real LLM cost x markup. grace_cap bounds the "
                        "in-flight overdraft (server-capped at 20000); the user is warned below the "
                        "low-balance threshold. Applies within ~1 min.", variant="caption"),
                ui.Text("Markup (x real LLM cost)", variant="caption"),
                ui.Input(param_name="markup", placeholder="x real LLM cost"),
                ui.Text("Credits per $1", variant="caption"),
                ui.Input(param_name="credits_per_dollar", placeholder="credits"),
                ui.Text("Minimum charge per billed turn (credits)", variant="caption"),
                ui.Input(param_name="min_charge", placeholder="credits"),
                ui.Text("In-flight grace overdraft cap (credits)", variant="caption"),
                ui.Input(param_name="grace_cap", placeholder="credits"),
                ui.Text("Low-balance warn threshold (credits)", variant="caption"),
                ui.Input(param_name="low_warn_threshold", placeholder="credits"),
                ui.Text("imperal-mcp frame price (credits per frame, 0 = free)", variant="caption"),
                ui.Input(param_name="mcp_frame", placeholder="credits"),
            ]),
        ],
    ) if _read(coding, CODING_KEYS) else _unread("Coding pricing", CODING_PATH)

    return ui.Stack(children=[
        ui.Header("System Pricing", level=3),
        ui.Text(
            "Every paid action costs base price + platform fee. The base price is the "
            "extension function's own fee (shared with its developer); the platform fee is "
            "Imperal's LLM-resale markup (kept in full). Set the global defaults here.",
            variant="caption"),
        ui.Card(title="Platform Fee by Tier (LLM resale — Imperal keeps 100%)", content=fees_form),
        ui.Card(title="Default Function Prices (base fee — dev revenue-shared)", content=cats_form),
        ui.Card(title="Credit Rate", content=rate_form),
        ui.Card(title="Coding Agent Pricing (webbee-code terminal)", content=coding_form),
        ui.Card(title="Spend Limit Ceiling (for everyone)", content=_ceiling_form(tenant)),
    ], direction="v", gap=2)
