"""Admin · the owner's spend limit ceiling (billing spec I.2; owner 2026-12-12: no limit by default).

STORE OF TRUTH: the gateway's tenant defaults (Unified Config Store), ``spend_limits_ceiling``:
credits per turn / task / UTC day, empty = no ceiling for that scope. A user sets their own limits
(``spend_limits``); the lower of the two is in force (gateway app/billing/spend_limits.py). The
gateway refuses a ceiling from the user's door and reads it from the tenant defaults only, so no
user-level value lifts it. The kernel asks ``GET /v1/internal/billing/spend-limits`` before a model
call: 50 / 80% warn, 100% pauses the work with a question.
"""
from __future__ import annotations

from typing import Optional, Union

from pydantic import BaseModel, Field

from app import chat, ActionResult, _acting, _gw_request, _tenant_id
from models_system import SpendLimitsResponse

SCOPES = ("turn", "task", "day")
MAX_LIMIT = 1_000_000_000


class SpendLimitCeilingParams(BaseModel):
    """The owner's ceiling for everyone: credits per turn / task / UTC day; empty = no ceiling."""
    turn: Optional[Union[int, str]] = Field(default=None, description="Credits one turn may spend; empty = none")
    task: Optional[Union[int, str]] = Field(default=None, description="Credits one task (session) may spend; empty = none")
    day: Optional[Union[int, str]] = Field(default=None, description="Credits one UTC day may spend; empty = none")


class SpendLimitReadParams(BaseModel):
    """Read the owner's spend limit ceiling."""


def _limits(params) -> tuple[dict, str]:
    """{scope: int | None} from the form; an empty field is no ceiling."""
    out = {}
    for s in SCOPES:
        v = getattr(params, s)
        if v is None or (isinstance(v, str) and not v.strip()):
            out[s] = None
            continue
        try:
            n = int(float(v))
        except (TypeError, ValueError):
            return {}, f"{s}: a whole number of credits, or empty for no ceiling"
        if not 1 <= n <= MAX_LIMIT:
            return {}, f"{s}: between 1 and {MAX_LIMIT} credits, or empty for no ceiling"
        out[s] = n
    return out, ""


def _summary(c: dict) -> str:
    parts = [f"{s} {c[s]}" for s in SCOPES if c.get(s)]
    return "Spend ceiling: " + (", ".join(parts) + " credits" if parts else "none (no limit for anyone by default)")


@chat.function("set_spend_limit_ceiling", action_type="write", effects=["update:spend_limits"],
               event="spend_limits_set", data_model=SpendLimitsResponse,
               description="Set the owner's ceiling on what one turn, one task or one UTC day may spend for everyone, "
                           "in credits (empty = no ceiling). A user's own lower limit still applies.")
async def fn_set_spend_limit_ceiling(ctx, params: SpendLimitCeilingParams) -> ActionResult:
    """The ceiling for everyone -- verified by reading it back."""
    ceiling, err = _limits(params)
    if err:
        return ActionResult.error(err)
    tenant = _tenant_id(ctx)
    result = await _gw_request("PATCH", f"/v1/admin/tenant-defaults?tenant_id={tenant}",
                               {"spend_limits_ceiling": ceiling}, acting=_acting(ctx))
    if isinstance(result, dict) and result.get("error"):
        return ActionResult.error(result["error"])
    check = await _gw_request("GET", f"/v1/admin/tenant-defaults?tenant_id={tenant}")
    got = ((check.get("settings") or {}).get("spend_limits_ceiling") or {}) \
        if isinstance(check, dict) and not check.get("error") else {}
    for s in SCOPES:
        if got.get(s) != ceiling[s]:
            return ActionResult.error(f"the ceiling did not persist: {s} asked {ceiling[s]!r}, gateway has {got.get(s)!r}")
    return ActionResult.success(data={"tenant_id": tenant, **{s: got.get(s) for s in SCOPES}},
                                summary=_summary(got), refresh_panels=["tools"])


@chat.function("get_spend_limit_ceiling", action_type="read", data_model=SpendLimitsResponse,
               description="Show the owner's spend limit ceiling (credits per turn / task / UTC day).")
async def fn_get_spend_limit_ceiling(ctx, params: SpendLimitReadParams) -> ActionResult:
    tenant = _tenant_id(ctx)
    t = await _gw_request("GET", f"/v1/admin/tenant-defaults?tenant_id={tenant}")
    if isinstance(t, dict) and t.get("error"):
        return ActionResult.error(t["error"])
    c = ((t.get("settings") or {}).get("spend_limits_ceiling") or {}) if isinstance(t, dict) else {}
    return ActionResult.success(data={"tenant_id": tenant, **{s: c.get(s) for s in SCOPES}}, summary=_summary(c))
