"""Spec v1 §D1/§K: one "Tools & prices" place; every price is the gateway's; the progress tunables have fields."""
from __future__ import annotations

import inspect

import pytest

import panels
import panels_system_pricing as psp
from models_llm_config import SaveLlmConfigParams
from panels_llm_form_progress import PROGRESS_FIELDS, progress_defaults

FULL = {"/platform-fees": {"economy": 60, "standard": 250, "premium": 2200, "byollm": 60},
        "/token-rate": {"token_rate": 1000},
        "/category-defaults": {"read": 0, "write": 0, "destructive": 0},
        "/coding-pricing": {"markup": 1.4, "credits_per_dollar": 1000, "min_charge": 0, "grace_cap": 2000,
                            "low_warn_threshold": 5000, "mcp_frame": 25, "byollm_frame": 25, "byollm_turn_min": 5},
        "/policy": {"starter_grant_tokens": 3000, "starter_unlock_requires_card": False,
                    "topup_credits_rollover": True, "requires_plan": False}}


def _nodes(node, out):
    out.append(node)
    props = getattr(node, "props", {}) or {}
    for k in ("children", "content"):
        v = props.get(k)
        for c in (v if isinstance(v, list) else [v] if v is not None else []):
            if hasattr(c, "props"):
                _nodes(c, out)
    return out


def _answers(monkeypatch, table):
    async def fake_get(path):
        return next((v for k, v in table.items() if path.endswith(k)), {})
    monkeypatch.setattr(psp, "_get", fake_get)


@pytest.mark.asyncio
async def test_every_price_shown_is_the_gateways_own(monkeypatch):
    _answers(monkeypatch, FULL)
    forms = [n for n in _nodes(await psp.build_system_pricing(None), []) if getattr(n, "type", "") == "Form"]
    coding = next(f for f in forms if f.props["action"] == "save_coding_pricing")
    assert coding.props["defaults"]["mcp_frame"] == 25 and coding.props["defaults"]["markup"] == 1.4
    assert coding.props["defaults"]["byollm_frame"] == 25 and coding.props["defaults"]["byollm_turn_min"] == 5
    policy = next(f for f in forms if f.props["action"] == "save_billing_policy")
    assert policy.props["defaults"]["starter_grant_tokens"] == 3000
    assert policy.props["defaults"]["starter_unlock_requires_card"] is False
    assert policy.props["defaults"]["topup_credits_rollover"] is True
    assert policy.props["defaults"]["requires_plan"] is False
    assert len(forms) == 5


@pytest.mark.asyncio
async def test_a_part_the_gateway_did_not_answer_has_no_form_to_save(monkeypatch):
    _answers(monkeypatch, {k: v for k, v in FULL.items() if k != "/coding-pricing"})
    nodes = _nodes(await psp.build_system_pricing(None), [])
    actions = {n.props["action"] for n in nodes if getattr(n, "type", "") == "Form"}
    assert "save_coding_pricing" not in actions and len(actions) == 4
    assert any(getattr(n, "type", "") == "Alert" and "not read" in n.props.get("title", "") for n in nodes)


def test_the_admin_keeps_no_prices_of_its_own():
    src = inspect.getsource(psp)
    assert "_DEFAULT_" not in src and "e.g." not in src


def test_the_sidebar_keeps_checks_and_both_pricing_entries():
    """The owner's menu (2026-12-07): Checks & Safety (the old/new switches), LLM Pricing and System Pricing stay
    their own entries; 5.30.0 folded them into one, and the switches vanished from the menu."""
    ids = [s["id"] for s in panels._SECTIONS]
    assert {"proof", "pricing", "system_pricing"} <= set(ids) and "tools_prices" not in ids


def test_the_progress_tunables_are_blank_unless_set_and_bounded_as_the_kernel_bounds_them():
    assert set(PROGRESS_FIELDS) == {"lyapunov_exploration_steps", "lyapunov_change_credit", "lyapunov_drift_rate",
                                    "lyapunov_window_steps", "lyapunov_runaway_turns", "lyapunov_max_turns"}
    assert progress_defaults({}) == {k: "" for k in PROGRESS_FIELDS}
    assert progress_defaults({"lyapunov_window_steps": 4})["lyapunov_window_steps"] == 4
    blank = SaveLlmConfigParams(**{k: "" for k in PROGRESS_FIELDS})
    assert all(getattr(blank, k) is None for k in PROGRESS_FIELDS)
    assert SaveLlmConfigParams(lyapunov_change_credit=0.3, lyapunov_window_steps=3).lyapunov_change_credit == 0.3
    for bad in ({"lyapunov_change_credit": 0.95}, {"lyapunov_drift_rate": 0.0}, {"lyapunov_window_steps": 1},
                {"lyapunov_exploration_steps": 1}, {"lyapunov_runaway_turns": 0}):
        with pytest.raises(Exception):
            SaveLlmConfigParams(**bad)
