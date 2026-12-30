# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · Billing Plans CRUD handlers.

Single admin control plane over the gateway's canonical plan endpoints:
  PUT  /v1/internal/billing/plans/{plan_id}  (role=admin via X-Acting-User)
  POST /v1/internal/billing/plans            (role=admin via X-Acting-User)
"""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from app import (
    AUTH_GW,
    AUTH_SERVICE_TOKEN,
    ActionResult,
    _acting,
    _admin_post,
    _admin_put,
    chat,
)
from models_records import PlanConfigReceipt

log = logging.getLogger("admin")


def _blank_to_none(v: Any) -> Any:
    if isinstance(v, str) and not v.strip():
        return None
    return v


def _parse_json_dict(v: Any) -> Optional[dict]:
    if v is None:
        return None
    if isinstance(v, dict):
        return v
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        parsed = json.loads(s)
        if not isinstance(parsed, dict):
            raise ValueError("must be a JSON object")
        return parsed
    raise ValueError("must be a dict or JSON object string")


def _parse_optional_bool(v: Any) -> Optional[bool]:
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


class _PlanFieldsMixin(BaseModel):
    display_name: Optional[str] = Field(None, min_length=1, max_length=100, description="Human-readable plan title")
    price: Optional[float] = Field(None, ge=0, le=100_000, description="Monthly price in USD")
    interval: Optional[str] = Field(None, pattern="^(monthly|annual|3yr)$", description="Billing interval: monthly, annual, or 3yr")
    included_tokens: Optional[int] = Field(None, ge=0, le=100_000_000, description="Monthly included subscription credits")
    balance_cap: Optional[int] = Field(None, ge=0, le=100_000_000, description="Optional subscription balance cap (0 = unlimited)")
    storage_bytes: Optional[int] = Field(None, ge=0, description="Vault storage quota in bytes")
    storage_label: Optional[str] = Field(None, max_length=32, description="Human storage label (e.g. 1 GB, 100 MB)")
    is_public: Optional[bool] = Field(None, description="Whether the plan appears in public pricing")
    is_active: Optional[bool] = Field(None, description="Whether the plan is active")
    credits_rollover: Optional[bool] = Field(None, description="Whether unused monthly subscription credits roll over")
    sort_order: Optional[int] = Field(None, ge=0, le=1000, description="Display sort order")
    trial_days: Optional[int] = Field(None, ge=0, le=365, description="Trial length in days (0 = no trial)")
    topup_rate: Optional[float] = Field(None, gt=0, le=1.0, description="USD per 1 credit for top-ups (e.g. 0.001)")
    discount_annual: Optional[float] = Field(None, ge=0, le=0.95, description="Annual discount fraction (0..0.95)")
    discount_3yr: Optional[float] = Field(None, ge=0, le=0.95, description="3-year discount fraction (0..0.95)")
    features: Optional[dict] = Field(None, description="Feature flags object or JSON string")
    limits: Optional[dict] = Field(None, description="Plan limits object or JSON string")

    @field_validator(
        "display_name", "price", "interval", "included_tokens", "balance_cap",
        "storage_bytes", "storage_label", "sort_order", "trial_days",
        "topup_rate", "discount_annual", "discount_3yr",
        mode="before",
    )
    @classmethod
    def _empty_scalar_none(cls, v: Any) -> Any:
        return _blank_to_none(v)

    @field_validator("is_public", "is_active", "credits_rollover", mode="before")
    @classmethod
    def _coerce_bool(cls, v: Any) -> Optional[bool]:
        return _parse_optional_bool(v)

    @field_validator("features", "limits", mode="before")
    @classmethod
    def _coerce_json_dict(cls, v: Any) -> Optional[dict]:
        return _parse_json_dict(v)


class SavePlanConfigParams(_PlanFieldsMixin):
    plan_id: str = Field(..., min_length=1, max_length=64, description="Target plan id or canonical plan name")


class CreatePlanParams(_PlanFieldsMixin):
    name: str = Field(..., min_length=1, max_length=50, description="Unique canonical plan slug (e.g. vault_25gb)")


@chat.function(
    "save_plan_config",
    action_type="write",
    effects=["update:plan_config"],
    event="plan_config_saved",
    data_model=PlanConfigReceipt,
    description="Update any field of a billing plan (price, included_tokens, storage_bytes, storage_label, "
                "balance_cap, is_public, is_active, credits_rollover, interval, trial_days, discounts, features, limits).",
)
async def fn_save_plan_config(ctx, params: SavePlanConfigParams) -> ActionResult:
    """Update a billing plan's canonical parameters via Auth Gateway."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump(exclude={"plan_id"}, exclude_none=True)
    if not body:
        return ActionResult.error("no plan fields provided to update")
    try:
        resp = await _admin_put(f"/v1/internal/billing/plans/{params.plan_id}", body, acting=_acting(ctx))
    except Exception as e:
        return ActionResult.error(f"save HTTP error: {type(e).__name__}: {e}")
    if resp.status_code == 403:
        return ActionResult.error("admin role required to update a billing plan")
    if resp.status_code == 404:
        return ActionResult.error(f"plan not found: {params.plan_id}")
    if resp.status_code != 200:
        return ActionResult.error(f"save failed: status={resp.status_code} body={resp.text[:200]}")
    try:
        payload = resp.json()
    except Exception as e:
        return ActionResult.error(f"save failed: non-JSON response :: {type(e).__name__}: {e}")
    pname = payload.get("name") or params.plan_id
    return ActionResult.success(
        data={**payload, "action": "saved"},
        summary=f"Plan '{pname}' saved ({', '.join(sorted(body.keys()))}). Applies immediately.",
        refresh_panels=["tools"],
    )


@chat.function(
    "create_plan",
    action_type="write",
    effects=["create:plan_config"],
    event="plan_created",
    data_model=PlanConfigReceipt,
    description="Create a new billing plan in the canonical plans table via Auth Gateway.",
)
async def fn_create_plan(ctx, params: CreatePlanParams) -> ActionResult:
    """Create a new billing plan via Auth Gateway."""
    if not AUTH_GW or not AUTH_SERVICE_TOKEN:
        return ActionResult.error("missing AUTH_GW or AUTH_SERVICE_TOKEN")
    body = params.model_dump(exclude_none=True)
    try:
        resp = await _admin_post("/v1/internal/billing/plans", body, acting=_acting(ctx))
    except Exception as e:
        return ActionResult.error(f"create HTTP error: {type(e).__name__}: {e}")
    if resp.status_code == 403:
        return ActionResult.error("admin role required to create a billing plan")
    if resp.status_code == 409:
        return ActionResult.error(f"plan already exists: {params.name}")
    if resp.status_code not in (200, 201):
        return ActionResult.error(f"create failed: status={resp.status_code} body={resp.text[:200]}")
    try:
        payload = resp.json()
    except Exception as e:
        return ActionResult.error(f"create failed: non-JSON response :: {type(e).__name__}: {e}")
    return ActionResult.success(
        data={**payload, "action": "created"},
        summary=f"Plan '{payload.get('name') or params.name}' created.",
        refresh_panels=["tools"],
    )
