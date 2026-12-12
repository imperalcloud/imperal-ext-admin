"""Admin · LLM Pricing panel — CRUD UI for llm_model_rates table (Sprint 4).

Reads via auth-gw GET /v1/internal/billing/model-rates.
Saves/deletes via handlers_pricing.py action handlers.
"""
from __future__ import annotations

import logging

import httpx
from imperal_sdk._shared_http import shared_http
from imperal_sdk import ui

from app import AUTH_GW, AUTH_SERVICE_TOKEN

log = logging.getLogger("admin")


_TIER_OPTIONS = [
    {"value": "economy",  "label": "Economy"},
    {"value": "standard", "label": "Standard"},
    {"value": "premium",  "label": "Premium"},
]


async def _fetch_rates() -> list[dict]:
    """Fetch all rates (including unavailable) for admin display."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return []
    url = (
        f"{AUTH_GW.rstrip('/')}"
        "/v1/internal/billing/model-rates?include_unavailable=true"
    )
    try:
        async with shared_http(timeout=5.0) as client:
            resp = await client.get(
                url, headers={"X-Service-Token": str(AUTH_SERVICE_TOKEN)},
            )
        if resp.status_code != 200:
            log.warning("_fetch_rates: status=%s", resp.status_code)
            return []
        return resp.json()
    except Exception as e:
        log.warning("_fetch_rates HTTP error: %s: %s", type(e).__name__, e)
        return []


def _per_million(per_1k) -> str:
    """A per-1k USD price shown per 1M tokens -- the unit providers publish, and
    one that does not round a small price away ($0.0000825 per 1k = $0.0825 per 1M)."""
    if per_1k is None:
        return "—"
    return f"${float(per_1k) * 1000:.4f}".rstrip("0").rstrip(".")


async def _fetch_usage(days: int = 7) -> dict | None:
    """The gateway's recorded model calls grouped by model; None = not readable."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return None
    url = (f"{AUTH_GW.rstrip('/')}/v1/internal/billing/llm-usage"
           f"?days={int(days)}&group_by=model")
    try:
        async with shared_http(timeout=5.0) as client:
            resp = await client.get(
                url, headers={"X-Service-Token": str(AUTH_SERVICE_TOKEN)},
            )
        if resp.status_code != 200:
            log.warning("_fetch_usage: status=%s", resp.status_code)
            return None
        return resp.json()
    except Exception as e:
        log.warning("_fetch_usage HTTP error: %s: %s", type(e).__name__, e)
        return None


def _spend_rows(usage: dict | None) -> list[dict]:
    """One table row per model, dearest first; plain strings only (DataTable)."""
    rows = []
    for it in sorted((usage or {}).get("items") or [],
                     key=lambda i: -float(i.get("cost_usd") or 0)):
        calls = int(it.get("calls") or 0)
        fresh, cread = int(it.get("fresh_in") or 0), int(it.get("cache_read") or 0)
        cwrite, out = int(it.get("cache_write") or 0), int(it.get("out") or 0)
        cost = float(it.get("cost_usd") or 0)
        all_in = fresh + cread + cwrite
        rows.append({
            "model": it.get("key") or "(none)",
            "calls": str(calls),
            "cost": f"${cost:.4f}",
            "per_call": f"${cost / calls:.5f}" if calls else "—",
            "credits": str(int(it.get("credits") or 0)),
            "tokens": f"{(fresh + cwrite) / 1000:.1f} / {cread / 1000:.1f} / {out / 1000:.1f}",
            "cache": f"{100 * cread / all_in:.0f}%" if all_in else "—",
        })
    return rows


def _range(low_per_1k, high_per_1k) -> str:
    """A price range per 1M tokens: "low – high", or the one price when the row
    states no low end (owner 2026-12-12: prices float between upstreams)."""
    if low_per_1k is None or high_per_1k is None or float(low_per_1k) == float(high_per_1k):
        return _per_million(high_per_1k)
    return f"{_per_million(low_per_1k)} – {_per_million(high_per_1k)}"


async def build_pricing(ctx, **kwargs):
    """LLM Pricing: DataTable of rates + Form to add/edit a rate.

    kwargs:
        edit_id: model_id selected for edit (form pre-fills its values)
    """
    rates = await _fetch_rates()

    # DataTable cells are PLAIN STRINGS only — a UINode in a cell renders as
    # "[object Object]" (live 2026-07-12). Row actions follow the Payouts
    # pattern instead: on_row_click selects the row -> the form below edits it.
    rows = []
    for r in rates:
        model_id = r.get("id", "")
        rows.append({
            "id": model_id,
            "tier": r.get("tier", ""),
            "input": _range(r.get("input_cost_min_per_1k"), r.get("input_cost_per_1k", 0)),
            "cached": _per_million(r.get("cached_input_cost_per_1k")),
            "write_5m": _per_million(r.get("cache_write_5m_per_1k")),
            "write_1h": _per_million(r.get("cache_write_1h_per_1k")),
            "output": _range(r.get("output_cost_min_per_1k"), r.get("output_cost_per_1k", 0)),
            "available": "Yes" if r.get("is_available", True)
                         else "No (disabled)",
        })

    # Row click (payouts pattern) OR explicit edit_id -> edit mode.
    _clicked = kwargs.get("row")
    edit_id = kwargs.get("edit_id", "") or (
        _clicked.get("id", "") if isinstance(_clicked, dict) else "")
    edit_row = next(
        (r for r in rates if r.get("id") == edit_id), {},
    ) if edit_id else {}

    form = ui.Form(
        action="save_llm_model_rate",
        submit_label="Save Rate" if edit_id else "Add Rate",
        defaults={
            "model_id": edit_row.get("id", ""),
            "tier": edit_row.get("tier", "standard"),
            "input_cost_per_1k": float(edit_row.get("input_cost_per_1k", 0)),
            "output_cost_per_1k": float(edit_row.get("output_cost_per_1k", 0)),
            "cached_input_cost_per_1k": (
                "" if edit_row.get("cached_input_cost_per_1k") is None
                else float(edit_row["cached_input_cost_per_1k"])),
            "cache_write_5m_per_1k": (
                "" if edit_row.get("cache_write_5m_per_1k") is None
                else float(edit_row["cache_write_5m_per_1k"])),
            "cache_write_1h_per_1k": (
                "" if edit_row.get("cache_write_1h_per_1k") is None
                else float(edit_row["cache_write_1h_per_1k"])),
            "input_cost_min_per_1k": (
                "" if edit_row.get("input_cost_min_per_1k") is None
                else float(edit_row["input_cost_min_per_1k"])),
            "output_cost_min_per_1k": (
                "" if edit_row.get("output_cost_min_per_1k") is None
                else float(edit_row["output_cost_min_per_1k"])),
            "is_available": bool(edit_row.get("is_available", True)),
        },
        children=[
            ui.Section(
                title=("Edit Rate" if edit_id else "Add New Rate"),
                children=([
                    # "+ Add New Model" (2026-08-29 owner report): this ONE
                    # form doubles as both Add and Edit -- while editing a
                    # row its submit button reads "Save Rate", so the only
                    # way back to "Add" mode used to be a full page reload
                    # (edit_id resets to "" only via the initial kwargs
                    # default). This button clears the selection with a
                    # normal panel round-trip instead, no reload needed.
                    ui.Button(
                        label="+ Add New Model", variant="ghost", size="sm",
                        on_click=ui.Call("__panel__tools", section="pricing",
                                        edit_id=""),
                    ),
                ] if edit_id else []) + [
                    ui.Text("Model ID", variant="caption"),
                    ui.Input(
                        placeholder="e.g. claude-sonnet-4-20250514",
                        param_name="model_id",
                    ),
                    ui.Text("Tier", variant="caption"),
                    ui.Select(
                        options=_TIER_OPTIONS, param_name="tier",
                    ),
                    ui.Text(
                        "Input cost per 1k tokens (USD) - the HIGHEST price "
                        "among the model's providers. Calls the provider "
                        "reports no cost for are charged by it.",
                        variant="caption",
                    ),
                    ui.Input(
                        param_name="input_cost_per_1k",
                        placeholder="e.g. 0.003  (= $3 per 1M)",
                    ),
                    ui.Text(
                        "Lowest input cost per 1k tokens (USD) - the low end of "
                        "the range. Empty = a fixed price.",
                        variant="caption",
                    ),
                    ui.Input(
                        param_name="input_cost_min_per_1k",
                        placeholder="e.g. 0.00025",
                    ),
                    ui.Text(
                        "Cached input cost per 1k tokens (USD) — the provider's "
                        "price for input it serves from its cache. Empty = no "
                        "cached discount is applied for this model.",
                        variant="caption",
                    ),
                    ui.Input(
                        param_name="cached_input_cost_per_1k",
                        placeholder="e.g. 0.0003  (usually one tenth of input)",
                    ),
                    ui.Text(
                        "Cache WRITE cost per 1k tokens, 5-minute cache (USD) - "
                        "what the provider charges to store input in its cache "
                        "(Anthropic: 1.25 x input). Empty = priced as input.",
                        variant="caption",
                    ),
                    ui.Input(
                        param_name="cache_write_5m_per_1k",
                        placeholder="e.g. 0.00375  (Anthropic: input x 1.25)",
                    ),
                    ui.Text(
                        "Cache WRITE cost per 1k tokens, 1-hour cache (USD) - "
                        "(Anthropic: 2 x input). Empty = priced as input.",
                        variant="caption",
                    ),
                    ui.Input(
                        param_name="cache_write_1h_per_1k",
                        placeholder="e.g. 0.006  (Anthropic: input x 2)",
                    ),
                    ui.Text(
                        "Output cost per 1k tokens (USD) - the HIGHEST price "
                        "among the model's providers.",
                        variant="caption",
                    ),
                    ui.Input(
                        param_name="output_cost_per_1k",
                        placeholder="e.g. 0.015  (= $15 per 1M)",
                    ),
                    ui.Text(
                        "Lowest output cost per 1k tokens (USD) - the low end of "
                        "the range. Empty = a fixed price.",
                        variant="caption",
                    ),
                    ui.Input(
                        param_name="output_cost_min_per_1k",
                        placeholder="e.g. 0.0081",
                    ),
                    ui.Toggle(label="Available", param_name="is_available"),
                ],
            ),
        ],
    )

    edit_actions = None
    if edit_id and edit_row:
        _avail = bool(edit_row.get("is_available", True))
        _buttons = []
        if _avail:
            _buttons.append(ui.Button(
                label="Disable model", variant="danger", size="sm",
                on_click=ui.Call(
                    "delete_llm_model_rate", model_id=edit_id,
                    confirm=(f"Disable the rate row for '{edit_id}'? It stops "
                             "being billable immediately. You can re-enable it "
                             "via Save afterwards."),
                ),
            ))
        else:
            _buttons.append(ui.Text(
                "Model is disabled — re-enable via Save", variant="caption",
            ))
        # Guaranteed hard-delete (2026-08-29): the soft-delete above only ever
        # sets is_available=false — the row (and every stale/wrong rate in
        # it) stays in the table forever, which is exactly what made cleanup
        # here impossible. This actually removes the row. There is no
        # separate Redis step: llm_model_rates has no cache and no sync job
        # (see imperal_kernel/billing/resolver.py), so deleting the one row
        # here already IS the complete, guaranteed delete everywhere.
        _buttons.append(ui.Button(
            label="Delete permanently", variant="danger", size="sm",
            on_click=ui.Call(
                "hard_delete_llm_model_rate", model_id=edit_id,
                confirm=(f"Permanently delete the rate row for '{edit_id}'? "
                         "This removes it from the database for good — "
                         "there is nothing to restore afterwards. If you "
                         "just want to stop a model from being used, use "
                         "\"Disable model\" instead."),
            ),
        ))
        edit_actions = ui.Stack(direction="h", gap=2, children=_buttons)

    # Owner 2026-12-12: the spend card shows the recorded model calls (the rows
    # the money moved by), never sample figures. Latency is not recorded per
    # call, so it is not shown.
    usage = await _fetch_usage(days=7)
    spend_rows = _spend_rows(usage)
    total = (usage or {}).get("total") or {}
    spend_text = (
        "Every model call of the last 7 days as the gateway recorded and "
        "charged it, dearest first. Cache share = tokens read from the "
        "provider's cache / all input tokens."
        if usage is not None else
        "The gateway's call records could not be read now -- no figures "
        "are shown rather than guessed ones.")

    return ui.Stack(children=[
        ui.Header("LLM Pricing & Rate Governance", level=3),
        ui.Card(
            title=("Model spend, last 7 days" + (
                f" -- {int(total.get('calls', 0))} calls, "
                f"${float(total.get('cost_usd', 0)):.2f} provider cost, "
                f"{int(total.get('credits', 0))} credits charged"
                if usage is not None else "")),
            content=ui.Stack(direction="v", gap=2, children=[
                ui.Text(spend_text, variant="caption"),
            ] + ([ui.DataTable(
                    columns=[
                        ui.DataColumn(key="model", label="Model", width=260),
                        ui.DataColumn(key="calls", label="Calls", width=80),
                        ui.DataColumn(key="cost", label="Provider cost $", width=120),
                        ui.DataColumn(key="per_call", label="$ / call", width=100),
                        ui.DataColumn(key="credits", label="Credits", width=100),
                        ui.DataColumn(key="tokens", label="In / cache / out (k)", width=170),
                        ui.DataColumn(key="cache", label="Cache share", width=100),
                    ],
                    rows=spend_rows,
                )] if spend_rows else [])),
        ),
        ui.Card(
            title=f"LLM Model Rates ({len(rates)} total)",
            content=ui.Stack(direction="v", gap=1, children=[
                ui.DataTable(
                    columns=[
                        ui.DataColumn(key="id", label="Model ID", width=280),
                        ui.DataColumn(key="tier", label="Tier", width=110),
                        ui.DataColumn(key="input", label="Input $/1M (min – max)", width=170),
                        ui.DataColumn(key="cached", label="Cache read $/1M", width=130),
                        ui.DataColumn(key="write_5m", label="Cache write 5m $/1M", width=150),
                        ui.DataColumn(key="write_1h", label="Cache write 1h $/1M", width=150),
                        ui.DataColumn(key="output", label="Output $/1M (min – max)", width=170),
                        ui.DataColumn(key="available", label="Available", width=130),
                    ],
                    rows=rows,
                    on_row_click=ui.Call("__panel__tools", section="pricing"),
                ),
                ui.Text(
                    "These rates are the provider's own prices (shown per 1M "
                    "tokens; entered per 1k below) and set the model's TIER. "
                    "A model call is charged the cost its provider reports "
                    "times the markup (System Pricing); a call with no "
                    "reported cost is priced here term by term (fresh input, "
                    "cache read, cache write, output) at the HIGH end. A "
                    "reported cost outside min – max is flagged. Per-action "
                    "platform fees are per tier, also in System Pricing. "
                    "— = not stated (cache read: no discount; cache write: "
                    "priced as input). Click a row to edit it.",
                    variant="caption",
                ),
            ]),
        ),
        form,
    ] + ([edit_actions] if edit_actions else []), direction="v", gap=2)
