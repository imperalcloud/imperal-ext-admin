"""Admin · LLM model rate CRUD handlers (Sprint 4).

Calls into auth-gw internal billing endpoints:
  - GET    /v1/internal/billing/model-rates           (list)
  - GET    /v1/internal/billing/model-rate/{model}    (single, used by kernel)
  - PUT    /v1/internal/billing/model-rates/{model}   (upsert)
  - DELETE /v1/internal/billing/model-rates/{model}   (soft-delete)

Service-token auth via app.AUTH_GW + AUTH_SERVICE_TOKEN.
"""
from __future__ import annotations

import logging
from typing import Optional

import httpx
from imperal_sdk._shared_http import shared_http
from pydantic import BaseModel, Field, field_validator

from app import chat, ActionResult, AUTH_GW, AUTH_SERVICE_TOKEN
from models_records import LLMModelRateReceipt

log = logging.getLogger("admin")

VALID_TIERS = ("economy", "standard", "premium")


class SaveLlmModelRateParams(BaseModel):
    """Save (upsert) a single LLM model rate row."""
    model_id: str = Field(
        ..., min_length=1, max_length=50,
        description="Model identifier (e.g. claude-sonnet-4-20250514)",
    )
    tier: str = Field(..., description="economy | standard | premium")
    input_cost_per_1k: float = Field(
        ..., ge=0, le=1000,
        description="Input cost per 1k tokens, USD",
    )
    output_cost_per_1k: float = Field(
        ..., ge=0, le=1000,
        description="Output cost per 1k tokens, USD",
    )
    # VESTIGIAL: nothing in the billing path reads this column — the real
    # per-action platform fee is PER TIER in System Pricing (unified_config
    # billing.platform_fee). Optional + no upper bound: the old le=100 400'd
    # against rows already holding tier-fee-sized values (60/250/2200), which
    # is how the "Input should be less than or equal to 100" add-model error
    # surfaced live (2026-07-12). Omitted from the panel form entirely.
    platform_fee_default: Optional[int] = Field(
        default=None, ge=0,
        description="Deprecated/unused — per-action fees are per-tier in System Pricing.",
    )
    is_available: bool = Field(default=True)
    # The provider's price of input it serves from its own cache. The kernel
    # prices a call term by term (fresh input, cached input, output), so a
    # coding turn is charged the provider's real cost x the coding markup.
    # Left out = the row keeps what it has; empty/null = the row states none,
    # and the kernel then gives cached input NO discount (never a guessed one).
    cached_input_cost_per_1k: Optional[float] = Field(
        default=None, ge=0, le=1000,
        description=("Provider's price of CACHED input per 1k tokens, USD "
                     "(most providers: one tenth of the input price). Omit to "
                     "keep the row's current value; null clears it."),
    )

    # Billing spec 2026-12-11 (B.2): the provider's price of input WRITTEN to its
    # cache (Anthropic: 5 min x1.25, 1 h x2 of input). Left out = the row keeps
    # what it has; empty/null = a cache write is priced as fresh input.
    cache_write_5m_per_1k: Optional[float] = Field(
        default=None, ge=0, le=1000,
        description="Provider's price of input WRITTEN to its 5-minute cache, per 1k tokens, USD.",
    )
    cache_write_1h_per_1k: Optional[float] = Field(
        default=None, ge=0, le=1000,
        description="Provider's price of input WRITTEN to its 1-hour cache, per 1k tokens, USD.",
    )

    # Owner 2026-12-12: prices float between upstreams. input/output_cost_per_1k
    # are the HIGH end of the range; these are the LOW end. A call is charged the
    # provider's reported cost x markup; the range prices calls with no report
    # (by the high end) and flags a report outside it. Empty = a fixed price.
    input_cost_min_per_1k: Optional[float] = Field(
        default=None, ge=0, le=1000,
        description="Lowest input price per 1k tokens seen among the model's providers, USD.",
    )
    output_cost_min_per_1k: Optional[float] = Field(
        default=None, ge=0, le=1000,
        description="Lowest output price per 1k tokens seen among the model's providers, USD.",
    )

    # Billing spec F (master 2026-12-12, option 2): save although the provider did not answer the golden probe;
    # the gateway then marks the row unverified. A mismatch with the provider is never saved, tick or not.
    skip_paid_probe: bool = Field(
        default=False,
        description="Save without the paid golden probe -- only when the provider does not answer it.",
    )

    @field_validator("cached_input_cost_per_1k", "cache_write_5m_per_1k", "cache_write_1h_per_1k",
                     "input_cost_min_per_1k", "output_cost_min_per_1k", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        # the panel form sends an emptied field as "" -- that is "no cached price"
        return None if isinstance(v, str) and not v.strip() else v


class DeleteLlmModelRateParams(BaseModel):
    """Soft-delete (set is_available=false) a model rate row."""
    model_id: str = Field(..., min_length=1)


class HardDeleteLlmModelRateParams(BaseModel):
    """Permanently delete a model rate row — no soft-delete fallback."""
    model_id: str = Field(..., min_length=1)


def _refusal_text(resp) -> str:
    """The gateway's refusal in words: the golden probe's own message (billing spec F) when it sent one, else the
    status and the start of the body."""
    try:
        detail = resp.json().get("detail")
    except Exception:
        detail = None
    if isinstance(detail, dict) and detail.get("message"):
        return str(detail["message"])
    if isinstance(detail, str) and detail:
        return f"upsert refused: {detail}"
    return f"upsert failed: status={resp.status_code} body={(resp.text or '')[:200]}"


# The gateway runs the golden probe before it saves a row (billing spec F): the OpenRouter catalog and three paid calls,
# one cold and two warm, one after another. Live 2026-12-16 the 5 s this call had cut every save of a thinking model
# (gemini-4-hydrogen, -neon, 3.8-flash) as "ReadTimeout" while the gateway went on and sometimes saved the row. 50 s
# holds three calls of a slow thinking model and stays inside the 60 s the kernel gives one tool call
# (pipeline/executor.py IMPERAL_TOOL_TIMEOUT_S); a provider that does not answer at all is the gateway's
# ProviderSilent, which it answers itself.
UPSERT_TIMEOUT_S = 50.0


# SDL: save/delete_llm_model_rate return a receipt whose runtime keys are
# {model_id, action}. LLMModelRateReceipt mirrors those keys verbatim
# (I-EXT-RECORD-FIELD-NAMING-SYMMETRIC).
@chat.function("save_llm_model_rate", action_type="write", effects=["update:llm_model_rate"],
               event="llm_model_rate_saved",
               data_model=LLMModelRateReceipt,
               description="Save (upsert) an LLM model rate row in llm_model_rates.")
async def fn_save_llm_model_rate(ctx, params: SaveLlmModelRateParams) -> ActionResult:
    """Save (upsert) an LLM model rate row in llm_model_rates."""
    if params.tier not in VALID_TIERS:
        return ActionResult.error(
            f"tier must be one of {VALID_TIERS}, got {params.tier!r}"
        )
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")

    url = f"{AUTH_GW.rstrip('/')}/v1/internal/billing/model-rates/{params.model_id}"
    body = {
        "tier": params.tier,
        "input_cost_per_1k": params.input_cost_per_1k,
        "output_cost_per_1k": params.output_cost_per_1k,
        "is_available": params.is_available,
    }
    if params.platform_fee_default is not None:
        body["platform_fee_default"] = params.platform_fee_default
    if "cached_input_cost_per_1k" in params.model_fields_set:
        if (params.cached_input_cost_per_1k is not None
                and params.cached_input_cost_per_1k > params.input_cost_per_1k):
            return ActionResult.error(
                "cached_input_cost_per_1k is above input_cost_per_1k -- a provider "
                "never charges more for cached input than for new input"
            )
        body["cached_input_cost_per_1k"] = params.cached_input_cost_per_1k
    for _lo, _hi in (("input_cost_min_per_1k", "input_cost_per_1k"),
                     ("output_cost_min_per_1k", "output_cost_per_1k")):
        if getattr(params, _lo) is not None and getattr(params, _lo) > getattr(params, _hi):
            return ActionResult.error(
                f"{_lo} is above {_hi} -- the low end of the price range "
                "cannot be above the high end"
            )
    for _w in ("cache_write_5m_per_1k", "cache_write_1h_per_1k",
               "input_cost_min_per_1k", "output_cost_min_per_1k"):
        if _w in params.model_fields_set:
            body[_w] = getattr(params, _w)
    if params.skip_paid_probe:
        body["skip_paid_probe"] = True
    try:
        async with shared_http(timeout=UPSERT_TIMEOUT_S) as client:
            resp = await client.put(
                url,
                headers={"X-Service-Token": AUTH_SERVICE_TOKEN},
                json=body,
            )
    except Exception as e:
        return ActionResult.error(f"upsert HTTP error: {type(e).__name__}: {e}")

    if resp.status_code != 200:
        return ActionResult.error(_refusal_text(resp))

    action = "saved"
    try:
        action = resp.json().get("action", "saved")
    except Exception:
        pass

    return ActionResult.success(
        data={"model_id": params.model_id, "action": action},
        summary=f"Rate saved for {params.model_id} (tier={params.tier})",
        refresh_panels=["tools"],
    )


async def _call_delete_rate(model_id: str, *, hard: bool) -> tuple[ActionResult | None, str]:
    """Shared DELETE call — soft and hard delete differ only by one query flag.

    Returns (error_result_or_None, resolved_action_string). Kept as ONE helper
    so the two @chat.function handlers below cannot drift into two different
    HTTP-error/status-code handling paths for the same endpoint.
    """
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN"), ""

    url = f"{AUTH_GW.rstrip('/')}/v1/internal/billing/model-rates/{model_id}"
    params = {"hard": "true"} if hard else None
    try:
        async with shared_http(timeout=5.0) as client:
            resp = await client.delete(
                url, headers={"X-Service-Token": AUTH_SERVICE_TOKEN}, params=params,
            )
    except Exception as e:
        return ActionResult.error(f"delete HTTP error: {type(e).__name__}: {e}"), ""

    if resp.status_code == 404:
        return ActionResult.error(f"model {model_id} not found"), ""
    if resp.status_code != 200:
        return ActionResult.error(
            f"delete failed: status={resp.status_code} body={resp.text[:200]}"
        ), ""

    action = "deleted" if hard else "softdeleted"
    try:
        action = resp.json().get("action", action)
    except Exception:
        pass
    return None, action


@chat.function("delete_llm_model_rate", action_type="destructive", effects=["delete:llm_model_rate"],
               event="llm_model_rate_deleted",
               data_model=LLMModelRateReceipt,
               description="Soft-delete (mark unavailable) an LLM model rate row.")
async def fn_delete_llm_model_rate(ctx, params: DeleteLlmModelRateParams) -> ActionResult:
    """Soft-delete (mark unavailable) an LLM model rate row."""
    err, action = await _call_delete_rate(params.model_id, hard=False)
    if err:
        return err
    return ActionResult.success(
        data={"model_id": params.model_id, "action": action},
        summary=f"Rate disabled for {params.model_id}",
        refresh_panels=["tools"],
    )


@chat.function("hard_delete_llm_model_rate", action_type="destructive", effects=["delete:llm_model_rate"],
               event="llm_model_rate_hard_deleted",
               data_model=LLMModelRateReceipt,
               description="Permanently delete an LLM model rate row from llm_model_rates — cannot be undone.")
async def fn_hard_delete_llm_model_rate(ctx, params: HardDeleteLlmModelRateParams) -> ActionResult:
    """Permanently delete an LLM model rate row from llm_model_rates.

    There is deliberately no separate Redis cleanup step: the kernel's own
    billing resolver documents that llm_model_rates has no Redis cache and no
    sync job (imperal_kernel/billing/resolver.py) — the table row IS the only
    copy anywhere in the system. Deleting it here is already a complete,
    guaranteed delete.
    """
    err, action = await _call_delete_rate(params.model_id, hard=True)
    if err:
        return err
    return ActionResult.success(
        data={"model_id": params.model_id, "action": action},
        summary=f"Rate permanently deleted for {params.model_id}",
        refresh_panels=["tools"],
    )
