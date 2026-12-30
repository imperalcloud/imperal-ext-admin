# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin - Plans panel - one canonical control plane for every billing plan.

Manages all plans (public Vault plans + non-public contract enterprise + any
inactive plans) via Auth Gateway:
  - GET  /v1/internal/billing/plans?include_inactive=true  (falls back to public /v1/billing/plans)
  - PUT  /v1/internal/billing/plans/{plan_id}              (save_plan_config)
  - POST /v1/internal/billing/plans                        (create_plan)
  - PUT  /v1/internal/billing/plans/{plan_id}/feature      (set_plan_feature)
"""
from __future__ import annotations

import asyncio
import json
import logging

from imperal_sdk import ui
from imperal_sdk._shared_http import shared_http

from app import AUTH_GW, AUTH_SERVICE_TOKEN
from panels_sections import _fetch_plans, _fetch_users

log = logging.getLogger("admin")

ADMIN_PLANS_PATH = "/v1/internal/billing/plans?include_inactive=true"

# (feature-key, human label) - the order shown per plan.
_FEATURES = [
    ("voice",       "Voice"),
    ("connectors",  "Connectors (Telegram / Discord)"),
    ("coding",      "Webbee Code"),
    ("connections", "Connections (SSH / MCP)"),
    ("file_reader", "File Reader"),
]


async def _fetch_admin_plans() -> list[dict]:
    """Read full plan catalog (including non-public enterprise & inactive plans).

    Uses GET /v1/internal/billing/plans?include_inactive=true when available,
    falling back to public _fetch_plans() during rolling upgrades.
    """
    if AUTH_GW and AUTH_SERVICE_TOKEN:
        try:
            async with shared_http(timeout=5.0) as client:
                resp = await client.get(
                    f"{AUTH_GW.rstrip('/')}{ADMIN_PLANS_PATH}",
                    headers={"X-Service-Token": AUTH_SERVICE_TOKEN},
                )
            if resp.status_code == 200:
                payload = resp.json()
                if isinstance(payload, dict) and isinstance(payload.get("plans"), list):
                    return payload["plans"]
                if isinstance(payload, list):
                    return payload
        except Exception as e:
            log.warning("plans: internal fetch failed, falling back to public plans: %s: %s", type(e).__name__, e)
    return await _fetch_plans()


def _decode_json_dict(raw) -> dict:
    if isinstance(raw, str):
        try:
            val = json.loads(raw)
            return val if isinstance(val, dict) else {}
        except Exception:
            return {}
    return raw if isinstance(raw, dict) else {}


def _plan_features(plan: dict) -> dict:
    return _decode_json_dict(plan.get("features"))


def _plan_limits(plan: dict) -> dict:
    return _decode_json_dict(plan.get("limits"))


def _plan_name_of_user(u: dict) -> str:
    return (
        u.get("plan")
        or (u.get("subscription") or {}).get("plan")
        or (u.get("attributes") or {}).get("plan")
        or "free"
    )


def _format_storage(p: dict) -> str:
    lbl = (p.get("storage_label") or "").strip()
    if lbl:
        return lbl
    b = int(p.get("storage_bytes") or 0)
    if b >= 1024 ** 3:
        return f"{b / (1024 ** 3):.1f} GB"
    if b >= 1024 ** 2:
        return f"{b // (1024 ** 2)} MB"
    return f"{b} B"


def _plan_edit_form(p: dict) -> object:
    pid = str(p.get("id") or "")
    pname = str(p.get("name") or pid)
    limits_dict = _plan_limits(p)
    defaults = {
        "plan_id": pid,
        "display_name": str(p.get("display_name") or pname),
        "price": float(p.get("price") or 0.0),
        "interval": str(p.get("interval") or "monthly"),
        "included_tokens": int(p.get("included_tokens") or 0),
        "balance_cap": int(p.get("balance_cap") or 0),
        "storage_bytes": int(p.get("storage_bytes") or 0),
        "storage_label": str(p.get("storage_label") or ""),
        "sort_order": int(p.get("sort_order") or 0),
        "trial_days": int(p.get("trial_days") or 0),
        "topup_rate": float(p.get("topup_rate") if p.get("topup_rate") is not None else 0.001),
        "discount_annual": float(p.get("discount_annual") if p.get("discount_annual") is not None else 0.15),
        "discount_3yr": float(p.get("discount_3yr") if p.get("discount_3yr") is not None else 0.30),
        "is_public": bool(p.get("is_public", True)),
        "is_active": bool(p.get("is_active", True)),
        "credits_rollover": bool(p.get("credits_rollover", False)),
        "limits": json.dumps(limits_dict, ensure_ascii=False, sort_keys=True),
    }
    return ui.Form(
        action="save_plan_config",
        submit_label=f"Save Plan ({pname})",
        defaults=defaults,
        children=[
            ui.Section(title="Plan Pricing, Credits, Vault Storage & Visibility", children=[
                ui.Text("Display name", variant="caption"),
                ui.Input(param_name="display_name", placeholder="Display title"),
                ui.Text("Monthly price (USD)", variant="caption"),
                ui.Input(param_name="price", placeholder="0"),
                ui.Text("Billing interval (monthly | annual | 3yr)", variant="caption"),
                ui.Input(param_name="interval", placeholder="monthly"),
                ui.Text("Included monthly credits (included_tokens)", variant="caption"),
                ui.Input(param_name="included_tokens", placeholder="0"),
                ui.Text("Subscription balance cap (credits, 0 = no cap)", variant="caption"),
                ui.Input(param_name="balance_cap", placeholder="0"),
                ui.Text("Tenant Vault storage bytes", variant="caption"),
                ui.Input(param_name="storage_bytes", placeholder="104857600"),
                ui.Text("Vault storage label (e.g. 100 MB, 1 GB, 5 GB, 10 GB, Custom)", variant="caption"),
                ui.Input(param_name="storage_label", placeholder="1 GB"),
                ui.Text("Sort order", variant="caption"),
                ui.Input(param_name="sort_order", placeholder="0"),
                ui.Text("Trial days (0 = no trial)", variant="caption"),
                ui.Input(param_name="trial_days", placeholder="0"),
                ui.Text("Top-up USD per credit (e.g. 0.001 = 1000 cr/$1)", variant="caption"),
                ui.Input(param_name="topup_rate", placeholder="0.001"),
                ui.Text("Annual discount fraction (0..0.95)", variant="caption"),
                ui.Input(param_name="discount_annual", placeholder="0.15"),
                ui.Text("3-year discount fraction (0..0.95)", variant="caption"),
                ui.Input(param_name="discount_3yr", placeholder="0.30"),
                ui.Toggle(label="Public plan (shown on imperal.io & signup)", param_name="is_public", value=defaults["is_public"]),
                ui.Toggle(label="Active plan", param_name="is_active", value=defaults["is_active"]),
                ui.Toggle(label="Subscription credits roll over across periods", param_name="credits_rollover", value=defaults["credits_rollover"]),
                ui.Text("Plan limits (JSON object)", variant="caption"),
                ui.TextArea(param_name="limits", value=defaults["limits"], placeholder="{}", rows=3),
            ]),
        ],
    )


def _create_plan_form() -> object:
    return ui.Form(
        action="create_plan",
        submit_label="Create Plan",
        defaults={
            "name": "",
            "display_name": "",
            "price": 0,
            "interval": "monthly",
            "included_tokens": 0,
            "balance_cap": 0,
            "storage_bytes": 104857600,
            "storage_label": "100 MB",
            "sort_order": 50,
            "trial_days": 0,
            "is_public": True,
            "is_active": True,
            "credits_rollover": False,
        },
        children=[
            ui.Section(title="Create a New Billing Plan", children=[
                ui.Text("Canonical slug (e.g. vault_25gb)", variant="caption"),
                ui.Input(param_name="name", placeholder="vault_25gb"),
                ui.Text("Display name", variant="caption"),
                ui.Input(param_name="display_name", placeholder="Vault 25 GB"),
                ui.Text("Monthly price (USD)", variant="caption"),
                ui.Input(param_name="price", placeholder="0"),
                ui.Text("Included monthly credits", variant="caption"),
                ui.Input(param_name="included_tokens", placeholder="0"),
                ui.Text("Subscription balance cap (credits, 0 = no cap)", variant="caption"),
                ui.Input(param_name="balance_cap", placeholder="0"),
                ui.Text("Tenant Vault storage bytes", variant="caption"),
                ui.Input(param_name="storage_bytes", placeholder="104857600"),
                ui.Text("Vault storage label", variant="caption"),
                ui.Input(param_name="storage_label", placeholder="25 GB"),
                ui.Text("Sort order", variant="caption"),
                ui.Input(param_name="sort_order", placeholder="50"),
                ui.Toggle(label="Public plan", param_name="is_public", value=True),
                ui.Toggle(label="Active plan", param_name="is_active", value=True),
                ui.Toggle(label="Subscription credits roll over", param_name="credits_rollover", value=False),
            ]),
        ],
    )


async def build_plans(ctx, **kwargs):
    """Plans management: full control over all canonical plans (public + enterprise) + feature toggles."""
    plans, users = await asyncio.gather(_fetch_admin_plans(), _fetch_users())

    counts: dict[str, int] = {}
    for u in users:
        counts[_plan_name_of_user(u)] = counts.get(_plan_name_of_user(u), 0) + 1

    if not plans:
        return ui.Stack(children=[
            ui.Header("Plans", level=3, subtitle="Billing plans, Vault storage, credits, and features"),
            ui.Empty(message="No plans found. Auth Gateway may be unreachable.", icon="Layers"),
            ui.Card(title="Create Plan", content=_create_plan_form()),
        ])

    items: list = []
    for p in plans:
        pid = p.get("id")
        pname = p.get("name") or str(pid)
        dname = p.get("display_name") or pname
        feats = _plan_features(p)
        n_users = counts.get(pname, 0)
        price_val = float(p.get("price") or 0.0)
        inc_tok = int(p.get("included_tokens") or 0)
        stor_lbl = _format_storage(p)
        vis_lbl = "public" if p.get("is_public", True) else "contract-only"
        act_lbl = "active" if p.get("is_active", True) else "inactive"

        on_keys = [label for key, label in _FEATURES if bool(feats.get(key))]
        toggles: list = [
            ui.Text("Feature gates (additive OR with per-role grants and per-user overrides):", variant="caption"),
        ]
        for key, label in _FEATURES:
            on = bool(feats.get(key))
            toggles.append(ui.Button(
                label=f"{label}: {'Disable' if on else 'Enable'}  ({'ON' if on else 'off'})",
                variant=("danger" if on else "primary"),
                on_click=ui.Call("set_plan_feature", plan_id=pid, feature=key, enabled=(not on)),
            ))

        title = f"{dname} ({pname})" if dname != pname else pname
        sub_parts = [
            f"${price_val:g}/mo",
            f"{inc_tok:,} cr/mo",
            stor_lbl,
            vis_lbl,
            act_lbl,
        ]
        if on_keys:
            sub_parts.append("features: " + ", ".join(on_keys))

        items.append(ui.ListItem(
            id=str(pname),
            title=title,
            subtitle=" - ".join(sub_parts),
            meta=f"{n_users} users",
            expandable=True,
            expanded_content=[
                ui.Stack(direction="v", gap=2, children=[
                    _plan_edit_form(p),
                    ui.Stack(direction="v", gap=1, children=toggles),
                ]),
            ],
        ))

    return ui.Stack(children=[
        ui.Header("Plans", level=3, subtitle="Canonical billing plans, Vault storage, credits, and features"),
        ui.Text(
            "Single admin control plane for all plans (4 public Vault tiers + non-public contract enterprise). "
            "Edit price, monthly credits, balance cap, Tenant Vault storage, rollover, visibility, limits, and feature gates.",
            variant="caption",
        ),
        ui.List(items=items, searchable=True),
        ui.Card(title="Create New Plan", content=_create_plan_form()),
    ], direction="v", gap=2)
