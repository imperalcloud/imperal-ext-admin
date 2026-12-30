# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · System Pricing handlers - edit per-tier platform fee + $->credit rate.

Writes the platform/global unified_config via the admin-gated gateway endpoints:
  PUT /v1/internal/billing/platform-fees   (role=admin via X-Acting-User)
  PUT /v1/internal/billing/token-rate      (role=admin via X-Acting-User)
"""
from __future__ import annotations

import logging

import httpx
from typing import Optional
from pydantic import BaseModel, Field

from app import chat, ActionResult, AUTH_GW, AUTH_SERVICE_TOKEN, _admin_put, _admin_put_checked, _acting
from models_records import (
    PlatformFeeReceipt,
    TokenRateReceipt,
    CategoryDefaultsReceipt,
    CodingPricingReceipt,
    BillingPolicyReceipt,
)

log = logging.getLogger("admin")


class SavePlatformFeesParams(BaseModel):
    economy: int = Field(..., ge=0, le=100_000, description="Economy tier platform fee (credits)")
    standard: int = Field(..., ge=0, le=100_000, description="Standard tier platform fee (credits)")
    premium: int = Field(..., ge=0, le=100_000, description="Premium tier platform fee (credits)")
    byollm: Optional[int] = Field(None, ge=0, le=100_000, description="BYOLLM platform fee (credits); leave out to keep it")


class SaveTokenRateParams(BaseModel):
    token_rate: int = Field(..., ge=1, le=1_000_000, description="Credits per $1 (e.g. 1000)")


@chat.function("save_platform_fees", action_type="write", effects=["update:platform_fees"],
               event="platform_fees_saved", data_model=PlatformFeeReceipt,
               description="Save per-tier platform fees (economy/standard/premium/byollm) to the billing config.")
async def fn_save_platform_fees(ctx, params: SavePlatformFeesParams) -> ActionResult:
    """Save per-tier platform fees (economy/standard/premium/byollm) to the billing config."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump(exclude_none=True)
    payload, error = await _admin_put_checked(
        "/v1/internal/billing/platform-fees",
        body,
        acting=_acting(ctx),
        forbidden_message="admin role required to change platform fees",
    )
    if error:
        return ActionResult.error(error)
    byo_txt = str(params.byollm) if params.byollm is not None else "kept"
    return ActionResult.success(
        data={**body, "action": "saved"},
        summary=f"Platform fees saved (economy {params.economy} / standard {params.standard} / premium {params.premium} / byollm {byo_txt} cr). Applies within ~1 min.",
        refresh_panels=["tools"],
    )


@chat.function("save_token_rate", action_type="write", effects=["update:token_rate"],
               event="token_rate_saved", data_model=TokenRateReceipt,
               description="Save the $-to-credit conversion rate (credits per $1) to the billing config.")
async def fn_save_token_rate(ctx, params: SaveTokenRateParams) -> ActionResult:
    """Save the $-to-credit conversion rate (credits per $1) to the billing config."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump()
    payload, error = await _admin_put_checked(
        "/v1/internal/billing/token-rate",
        body,
        acting=_acting(ctx),
        forbidden_message="admin role required to change the credit rate",
    )
    if error:
        return ActionResult.error(error)
    return ActionResult.success(
        data={**body, "action": "saved"},
        summary=f"Credit rate saved: $1 = {params.token_rate} credits. Applies within ~1 min.",
        refresh_panels=["tools"],
    )


class SaveCategoryDefaultsParams(BaseModel):
    read: int = Field(..., ge=0, le=100_000, description="Default base price for READ actions (credits)")
    write: int = Field(..., ge=0, le=100_000, description="Default base price for WRITE actions (credits)")
    destructive: int = Field(..., ge=0, le=100_000, description="Default base price for DESTRUCTIVE actions (credits)")


@chat.function("save_category_defaults", action_type="write", effects=["update:category_defaults"],
               event="category_defaults_saved", data_model=CategoryDefaultsReceipt,
               description="Save the default per-action base prices (read/write/destructive) charged when "
                           "an extension function has no explicit price, to the billing config.")
async def fn_save_category_defaults(ctx, params: SaveCategoryDefaultsParams) -> ActionResult:
    """Save the default per-action base prices (read/write/destructive) charged when an extension function has no explicit price, to the billing config."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump()
    payload, error = await _admin_put_checked(
        "/v1/internal/billing/category-defaults",
        body,
        acting=_acting(ctx),
        forbidden_message="admin role required to change default function prices",
    )
    if error:
        return ActionResult.error(error)
    return ActionResult.success(
        data={**body, "action": "saved"},
        summary=f"Default function prices saved (read {params.read} / write {params.write} / "
                f"destructive {params.destructive} cr). Applies within ~1 min.",
        refresh_panels=["tools"],
    )


class SaveCodingPricingParams(BaseModel):
    markup: float = Field(..., ge=1.01, le=1000, description="Multiplier on the real coding-LLM cost (min 1.01)")
    credits_per_dollar: int = Field(..., ge=1, le=1_000_000, description="Credits per $1 of coding LLM cost")
    min_charge: int = Field(..., ge=0, le=100_000, description="Minimum credits per billed coding turn")
    grace_cap: int = Field(..., ge=0, le=20_000, description="Max in-flight overdraft (credits); server-capped at 20000")
    low_warn_threshold: int = Field(..., ge=0, le=1_000_000, description="Warn the user when balance drops below this")
    mcp_frame: Optional[int] = Field(None, ge=0, le=100_000,
                                     description="Credits per imperal-mcp frame (0 = free); leave out to keep it")
    byollm_frame: Optional[int] = Field(
        None, ge=0, le=100_000,
        description="Credits per engine frame for BYOLLM users across all surfaces (0 = free); leave out to keep it",
    )
    byollm_turn_min: Optional[int] = Field(
        None, ge=0, le=100_000,
        description="Minimum credits per BYOLLM turn across all surfaces (0 = no minimum); leave out to keep it",
    )


@chat.function("save_coding_pricing", action_type="write", effects=["update:coding_pricing"],
               event="coding_pricing_saved", data_model=CodingPricingReceipt,
               description="Save the engine & coding-agent pricing: markup on the real LLM cost (min 1.01), "
                           "$-to-credit rate, minimum charge, in-flight grace overdraft cap, low-balance warn "
                           "threshold, imperal-mcp frame price, BYOLLM engine frame price, and BYOLLM turn minimum.")
async def fn_save_coding_pricing(ctx, params: SaveCodingPricingParams) -> ActionResult:
    """Save the engine & coding-agent pricing: markup on the real LLM cost (min 1.01), $-to-credit rate, minimum charge, in-flight grace overdraft cap, low-balance warn threshold, imperal-mcp frame price, BYOLLM engine frame price, and BYOLLM turn minimum."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump(exclude_none=True)       # omitted optional prices keep the stored values
    payload, error = await _admin_put_checked(
        "/v1/internal/billing/coding-pricing",
        body,
        acting=_acting(ctx),
        forbidden_message="admin role required to change coding pricing",
    )
    if error:
        return ActionResult.error(error)
    return ActionResult.success(
        data={**body, "action": "saved"},
        summary=(
            f"Coding & engine pricing saved (markup x{params.markup} / {params.credits_per_dollar} cr per $ / "
            f"min {params.min_charge} / grace {params.grace_cap} / warn {params.low_warn_threshold} / "
            f"frame {params.mcp_frame if params.mcp_frame is not None else 'kept'} / "
            f"byollm_frame {params.byollm_frame if params.byollm_frame is not None else 'kept'} / "
            f"byollm_turn_min {params.byollm_turn_min if params.byollm_turn_min is not None else 'kept'}). "
            f"Applies within ~1 min."
        ),
        refresh_panels=["tools"],
    )


def _coerce_policy_bool(v):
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


class SaveBillingPolicyParams(BaseModel):
    starter_grant_tokens: Optional[int] = Field(
        None, ge=0, le=1_000_000,
        description="One-time starter grant credits on verified signup (0 disables starter grant)",
    )
    starter_unlock_requires_card: Optional[bool] = Field(
        None,
        description="Whether starter grant unlock requires saving a payment card first (default false)",
    )
    topup_credits_rollover: Optional[bool] = Field(
        None,
        description="Whether purchased top-up credits roll over without expiry (default true)",
    )
    requires_plan: Optional[bool] = Field(
        None,
        description="Whether metered Webbee Code / workspace work requires an active paid plan (default false)",
    )

    @classmethod
    def _clean_int(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    from pydantic import field_validator as _fv

    @_fv("starter_grant_tokens", mode="before")
    @classmethod
    def _v_tokens(cls, v):
        return cls._clean_int(v)

    @_fv("starter_unlock_requires_card", "topup_credits_rollover", "requires_plan", mode="before")
    @classmethod
    def _v_bools(cls, v):
        return _coerce_policy_bool(v)


@chat.function(
    "save_billing_policy",
    action_type="write",
    effects=["update:billing_policy"],
    event="billing_policy_saved",
    data_model=BillingPolicyReceipt,
    description=(
        "Save canonical platform billing policy in Auth Gateway unified_config: "
        "starter_grant_tokens, starter_unlock_requires_card, topup_credits_rollover, and requires_plan."
    ),
)
async def fn_save_billing_policy(ctx, params: SaveBillingPolicyParams) -> ActionResult:
    """Save canonical platform billing policy via PUT /v1/internal/billing/policy."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump(exclude_none=True)
    if not body:
        return ActionResult.error("provide at least one billing policy field to update")
    try:
        resp = await _admin_put("/v1/internal/billing/policy", body, acting=_acting(ctx))
    except Exception as e:
        return ActionResult.error(f"save HTTP error: {type(e).__name__}: {e}")
    if resp.status_code == 403:
        return ActionResult.error("admin role required to change billing policy")
    if resp.status_code != 200:
        return ActionResult.error(f"save failed: status={resp.status_code} body={resp.text[:200]}")
    try:
        payload = resp.json()
    except Exception as e:
        return ActionResult.error(f"save failed: non-JSON response :: {type(e).__name__}: {e}")
    return ActionResult.success(
        data={**payload, "action": "saved"},
        summary=(
            f"Billing policy saved (starter_grant={payload.get('starter_grant_tokens')} cr, "
            f"card_to_unlock={payload.get('starter_unlock_requires_card')}, "
            f"topup_rollover={payload.get('topup_credits_rollover')}, "
            f"requires_plan={payload.get('requires_plan')}). Applies within ~1 min."
        ),
        refresh_panels=["tools"],
    )
