"""Tests for canonical billing policy & full 5-plan CRUD in imperal-ext-admin."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers_plans as hp
import handlers_system_pricing as hsp
import panels_plans as pp
import panels_system_pricing as psp


def _resp(status: int, payload: dict):
    return SimpleNamespace(
        status_code=status,
        text=json.dumps(payload),
        json=lambda: payload,
    )


def _walk_nodes(node, out):
    out.append(node)
    props = getattr(node, "props", {}) or {}
    for k in ("children", "content", "expanded_content", "items"):
        v = props.get(k)
        for c in (v if isinstance(v, list) else [v] if v is not None else []):
            if hasattr(c, "props"):
                _walk_nodes(c, out)
    return out


@pytest.mark.asyncio
async def test_save_billing_policy_sends_put_and_coerces_form_strings(ctx, monkeypatch):
    sent = {}

    async def fake_put(path, body, acting="", timeout=5.0):
        sent["path"] = path
        sent["body"] = body
        sent["acting"] = acting
        return _resp(200, {
            "starter_grant_tokens": 3000,
            "starter_unlock_requires_card": False,
            "topup_credits_rollover": True,
            "requires_plan": False,
            "action": "saved",
        })

    monkeypatch.setattr(hsp, "_admin_put", fake_put)
    monkeypatch.setattr(hsp, "AUTH_GW", "http://gw")
    monkeypatch.setattr(hsp, "AUTH_SERVICE_TOKEN", "tok")

    params = hsp.SaveBillingPolicyParams(
        starter_grant_tokens="3000",
        starter_unlock_requires_card="false",
        topup_credits_rollover="true",
        requires_plan="0",
    )
    res = await hsp.fn_save_billing_policy(ctx, params)
    assert res.status == "success"
    assert sent["path"] == "/v1/internal/billing/policy"
    assert sent["body"] == {
        "starter_grant_tokens": 3000,
        "starter_unlock_requires_card": False,
        "topup_credits_rollover": True,
        "requires_plan": False,
    }
    assert res.data["starter_unlock_requires_card"] is False
    assert "starter_grant=3000" in res.summary


@pytest.mark.asyncio
async def test_save_billing_policy_handles_403_and_empty_body(ctx, monkeypatch):
    monkeypatch.setattr(hsp, "AUTH_GW", "http://gw")
    monkeypatch.setattr(hsp, "AUTH_SERVICE_TOKEN", "tok")

    empty = await hsp.fn_save_billing_policy(ctx, hsp.SaveBillingPolicyParams())
    assert empty.status == "error"

    monkeypatch.setattr(hsp, "_admin_put", AsyncMock(return_value=_resp(403, {"detail": "forbidden"})))
    res = await hsp.fn_save_billing_policy(ctx, hsp.SaveBillingPolicyParams(starter_unlock_requires_card=False))
    assert res.status == "error"
    assert "admin role required" in (res.error or "")


@pytest.mark.asyncio
async def test_save_plan_config_sends_full_canonical_fields(ctx, monkeypatch):
    sent = {}

    async def fake_put(path, body, acting="", timeout=5.0):
        sent["path"] = path
        sent["body"] = body
        return _resp(200, {"id": "plan-v1", "name": "vault_1gb", **body, "action": "saved"})

    monkeypatch.setattr(hp, "_admin_put", fake_put)
    monkeypatch.setattr(hp, "AUTH_GW", "http://gw")
    monkeypatch.setattr(hp, "AUTH_SERVICE_TOKEN", "tok")

    params = hp.SavePlanConfigParams(
        plan_id="plan-v1",
        display_name="Vault 1 GB",
        price="29",
        included_tokens="20000",
        balance_cap="60000",
        storage_bytes="1073741824",
        storage_label="1 GB",
        is_public="true",
        is_active="true",
        credits_rollover="false",
        limits='{"max_sessions": 20}',
        trial_days="",
    )
    res = await hp.fn_save_plan_config(ctx, params)
    assert res.status == "success"
    assert sent["path"] == "/v1/internal/billing/plans/plan-v1"
    assert sent["body"]["price"] == 29.0
    assert sent["body"]["included_tokens"] == 20000
    assert sent["body"]["storage_bytes"] == 1073741824
    assert sent["body"]["is_public"] is True
    assert sent["body"]["credits_rollover"] is False
    assert sent["body"]["limits"] == {"max_sessions": 20}
    assert "trial_days" not in sent["body"]


@pytest.mark.asyncio
async def test_create_plan_posts_and_handles_conflict(ctx, monkeypatch):
    monkeypatch.setattr(hp, "AUTH_GW", "http://gw")
    monkeypatch.setattr(hp, "AUTH_SERVICE_TOKEN", "tok")

    sent = {}

    async def fake_post(path, body, acting="", timeout=5.0):
        sent["path"] = path
        sent["body"] = body
        return _resp(201, {"id": "p-new", **body, "action": "created"})

    monkeypatch.setattr(hp, "_admin_post", fake_post)
    res = await hp.fn_create_plan(
        ctx,
        hp.CreatePlanParams(name="vault_25gb", display_name="Vault 25 GB", price=299, included_tokens=250000),
    )
    assert res.status == "success"
    assert sent["path"] == "/v1/internal/billing/plans"
    assert sent["body"]["name"] == "vault_25gb"

    monkeypatch.setattr(hp, "_admin_post", AsyncMock(return_value=_resp(409, {"detail": "exists"})))
    conflict = await hp.fn_create_plan(ctx, hp.CreatePlanParams(name="vault_1gb"))
    assert conflict.status == "error"
    assert "already exists" in (conflict.error or "")


@pytest.mark.asyncio
async def test_build_plans_renders_all_five_canonical_plans_with_forms_and_no_emdash(monkeypatch):
    five_plans = [
        {"id": "p1", "name": "free", "display_name": "Free", "price": 0, "included_tokens": 0,
         "storage_bytes": 104857600, "storage_label": "100 MB", "is_public": True, "is_active": True,
         "credits_rollover": False, "features": {"coding": True}, "limits": {}},
        {"id": "p2", "name": "vault_1gb", "display_name": "Vault 1 GB", "price": 29, "included_tokens": 20000,
         "storage_bytes": 1073741824, "storage_label": "1 GB", "is_public": True, "is_active": True,
         "credits_rollover": False, "features": {"coding": True, "voice": True}, "limits": {}},
        {"id": "p3", "name": "vault_5gb", "display_name": "Vault 5 GB", "price": 79, "included_tokens": 40000,
         "storage_bytes": 5368709120, "storage_label": "5 GB", "is_public": True, "is_active": True,
         "credits_rollover": False, "features": {"coding": True, "voice": True}, "limits": {}},
        {"id": "p4", "name": "vault_10gb", "display_name": "Vault 10 GB", "price": 140, "included_tokens": 100000,
         "storage_bytes": 10737418240, "storage_label": "10 GB", "is_public": True, "is_active": True,
         "credits_rollover": False, "features": {"coding": True, "voice": True}, "limits": {}},
        {"id": "p5", "name": "enterprise", "display_name": "Enterprise", "price": 0, "included_tokens": 0,
         "storage_bytes": 0, "storage_label": "Custom", "is_public": False, "is_active": True,
         "credits_rollover": False, "features": {"coding": True, "voice": True}, "limits": {}},
    ]
    monkeypatch.setattr(pp, "_fetch_admin_plans", AsyncMock(return_value=five_plans))
    monkeypatch.setattr(pp, "_fetch_users", AsyncMock(return_value=[{"plan": "vault_1gb"}, {"plan": "enterprise"}]))

    tree = await pp.build_plans(None)
    raw_json = json.dumps(tree.to_dict(), default=str)
    assert "—" not in raw_json
    assert "vault_1gb" in raw_json and "vault_5gb" in raw_json and "vault_10gb" in raw_json
    assert "enterprise" in raw_json and "contract-only" in raw_json

    nodes = _walk_nodes(tree, [])
    forms = [n for n in nodes if getattr(n, "type", "") == "Form"]
    save_forms = [f for f in forms if f.props.get("action") == "save_plan_config"]
    create_forms = [f for f in forms if f.props.get("action") == "create_plan"]
    assert len(save_forms) == 5
    assert len(create_forms) == 1


@pytest.mark.asyncio
async def test_system_pricing_has_no_emdash_and_policy_unread_alert(monkeypatch):
    async def fake_get(path):
        if path.endswith("/policy"):
            return {}
        return {
            "/platform-fees": {"economy": 60, "standard": 250, "premium": 2200, "byollm": 60},
            "/token-rate": {"token_rate": 1000},
            "/category-defaults": {"read": 0, "write": 0, "destructive": 0},
            "/coding-pricing": {"markup": 1.4, "credits_per_dollar": 1000, "min_charge": 0, "grace_cap": 2000,
                                "low_warn_threshold": 5000, "mcp_frame": 25, "byollm_frame": 25, "byollm_turn_min": 5},
        }.get("/" + path.split("/")[-1], {})

    monkeypatch.setattr(psp, "_get", fake_get)
    tree = await psp.build_system_pricing(None)
    raw_json = json.dumps(tree.to_dict(), default=str)
    assert "—" not in raw_json
    assert "Billing policy: not read" in raw_json
