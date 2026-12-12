"""The owner's spend limit ceiling (billing spec I.2, owner 2026-12-12: no limit by default) writes the tenant
defaults the gateway's limits door reads, as the acting admin, and is verified by reading it back."""
from __future__ import annotations

import asyncio
import json

import pytest

import handlers_spend_limits as hs
import panels_system_pricing as psp
from handlers_spend_limits import SpendLimitCeilingParams

TENANT = "/v1/admin/tenant-defaults"


@pytest.mark.asyncio
async def test_the_ceiling_goes_to_tenant_defaults_as_the_admin(monkeypatch, ctx, spy):
    gw = spy(responses={("GET", TENANT): {"settings": {"spend_limits_ceiling": {"turn": None, "task": 5000, "day": 20000}}}})
    monkeypatch.setattr(hs, "_gw_request", gw)
    out = await hs.fn_set_spend_limit_ceiling(ctx, SpendLimitCeilingParams(turn="", task="5000", day=20000))
    assert out.status == "success", getattr(out, "error", None)
    (patch,) = gw.calls_to(TENANT, "PATCH")
    assert patch["data"] == {"spend_limits_ceiling": {"turn": None, "task": 5000, "day": 20000}}
    assert patch["acting"] == "imp_u_TESTUSER"


@pytest.mark.asyncio
async def test_a_ceiling_that_did_not_land_is_an_error(monkeypatch, ctx, spy):
    gw = spy(responses={("GET", TENANT): {"settings": {"spend_limits_ceiling": {"day": None}}}})
    monkeypatch.setattr(hs, "_gw_request", gw)
    out = await hs.fn_set_spend_limit_ceiling(ctx, SpendLimitCeilingParams(day=100))
    assert out.status == "error"


@pytest.mark.asyncio
async def test_a_bad_value_touches_nothing(monkeypatch, ctx, spy):
    gw = spy()
    monkeypatch.setattr(hs, "_gw_request", gw)
    for bad in ("abc", "0", -5, 10 ** 12):
        assert (await hs.fn_set_spend_limit_ceiling(ctx, SpendLimitCeilingParams(day=bad))).status == "error"
    assert gw.calls == []


def test_the_panel_draws_the_ceiling_from_the_gateway_and_says_when_it_could_not_read_it(monkeypatch):
    async def fake_get(path):
        if path == psp.TENANT_PATH:
            return {"settings": {"spend_limits_ceiling": {"turn": None, "task": 800, "day": None}}}
        return {}
    monkeypatch.setattr(psp, "_get", fake_get)
    page = json.dumps(asyncio.run(psp.build_system_pricing(None)).to_dict(), default=str)
    assert "set_spend_limit_ceiling" in page and "Spend Limit Ceiling" in page and '"task": 800' in page

    async def nothing(path):
        return {}
    monkeypatch.setattr(psp, "_get", nothing)
    page = json.dumps(asyncio.run(psp.build_system_pricing(None)).to_dict(), default=str)
    assert "set_spend_limit_ceiling" not in page and "Spend limit ceiling: not read" in page
