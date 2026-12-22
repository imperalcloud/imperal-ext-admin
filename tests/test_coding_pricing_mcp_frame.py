"""The imperal-mcp frame price is edited with the rest of the coding pricing (one place for prices)."""
import pytest

import handlers_system_pricing as hsp


@pytest.mark.asyncio
async def test_save_coding_pricing_sends_the_mcp_frame_price(ctx, monkeypatch):
    sent = {}

    async def fake_put(path, body, acting=None, forbidden_message=""):
        sent[path] = body
        return {"action": "saved"}, None

    monkeypatch.setattr(hsp, "_admin_put_checked", fake_put)
    monkeypatch.setattr(hsp, "AUTH_GW", "http://gw")
    monkeypatch.setattr(hsp, "AUTH_SERVICE_TOKEN", "t")
    res = await hsp.fn_save_coding_pricing(ctx, hsp.SaveCodingPricingParams(
        markup=3.0, credits_per_dollar=1000, min_charge=0, grace_cap=1000, low_warn_threshold=500, mcp_frame=5))
    assert sent["/v1/internal/billing/coding-pricing"]["mcp_frame"] == 5
    assert res.data["mcp_frame"] == 5 and "frame 5" in res.summary


def test_a_negative_mcp_frame_price_is_refused():
    with pytest.raises(Exception):
        hsp.SaveCodingPricingParams(markup=3.0, credits_per_dollar=1000, min_charge=0, grace_cap=1000,
                                    low_warn_threshold=500, mcp_frame=-1)


def test_the_panel_form_carries_the_mcp_frame_price():
    import inspect
    import panels_system_pricing as psp
    src = inspect.getsource(psp)
    assert 'param_name="mcp_frame"' in src and "mcp_frame" in psp.CODING_KEYS


@pytest.mark.asyncio
async def test_a_save_without_the_frame_price_leaves_it_alone(ctx, monkeypatch):
    """Review I5: "set markup to 2.5" through chat must not reset an admin's frame price to the default."""
    sent = {}

    async def fake_put(path, body, acting=None, forbidden_message=""):
        sent[path] = body
        return {"action": "saved"}, None
    monkeypatch.setattr(hsp, "_admin_put_checked", fake_put)
    monkeypatch.setattr(hsp, "AUTH_GW", "http://gw")
    monkeypatch.setattr(hsp, "AUTH_SERVICE_TOKEN", "t")
    res = await hsp.fn_save_coding_pricing(ctx, hsp.SaveCodingPricingParams(
        markup=2.5, credits_per_dollar=1000, min_charge=0, grace_cap=1000, low_warn_threshold=500))
    assert "mcp_frame" not in sent["/v1/internal/billing/coding-pricing"] and "frame kept" in res.summary
    assert "byollm_frame" not in sent["/v1/internal/billing/coding-pricing"]
    assert "byollm_turn_min" not in sent["/v1/internal/billing/coding-pricing"]
    assert "byollm_frame kept" in res.summary and "byollm_turn_min kept" in res.summary


@pytest.mark.asyncio
async def test_save_coding_pricing_sends_byollm_frame_and_turn_min(ctx, monkeypatch):
    sent = {}

    async def fake_put(path, body, acting=None, forbidden_message=""):
        sent[path] = body
        return {"action": "saved"}, None

    monkeypatch.setattr(hsp, "_admin_put_checked", fake_put)
    monkeypatch.setattr(hsp, "AUTH_GW", "http://gw")
    monkeypatch.setattr(hsp, "AUTH_SERVICE_TOKEN", "t")
    res = await hsp.fn_save_coding_pricing(ctx, hsp.SaveCodingPricingParams(
        markup=1.4, credits_per_dollar=1000, min_charge=0, grace_cap=1000,
        low_warn_threshold=500, mcp_frame=25, byollm_frame=25, byollm_turn_min=5))
    body = sent["/v1/internal/billing/coding-pricing"]
    assert body["byollm_frame"] == 25 and body["byollm_turn_min"] == 5
    assert res.data["byollm_frame"] == 25 and res.data["byollm_turn_min"] == 5
    assert "byollm_frame 25" in res.summary and "byollm_turn_min 5" in res.summary


def test_byollm_pricing_bounds_and_min_markup():
    for bad in (
        {"markup": 1.0, "credits_per_dollar": 1000, "min_charge": 0, "grace_cap": 1000, "low_warn_threshold": 500},
        {"markup": 1.4, "credits_per_dollar": 1000, "min_charge": 0, "grace_cap": 1000, "low_warn_threshold": 500, "byollm_frame": -1},
        {"markup": 1.4, "credits_per_dollar": 1000, "min_charge": 0, "grace_cap": 1000, "low_warn_threshold": 500, "byollm_turn_min": -1},
    ):
        with pytest.raises(Exception):
            hsp.SaveCodingPricingParams(**bad)


def test_the_panel_form_carries_byollm_engine_fields():
    import inspect
    import panels_system_pricing as psp
    src = inspect.getsource(psp)
    assert 'param_name="byollm_frame"' in src and "byollm_frame" in psp.CODING_KEYS
    assert 'param_name="byollm_turn_min"' in src and "byollm_turn_min" in psp.CODING_KEYS
