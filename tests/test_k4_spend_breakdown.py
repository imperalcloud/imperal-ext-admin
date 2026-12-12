"""Billing spec K.4 (2026-12-12): the admin sees the recorded model calls cut by
model, user, task (purpose), surface, day or session over 1/7/30 days, and
today's reconcile with the provider beside them. No figure is ever guessed."""
from __future__ import annotations

import asyncio
from unittest import mock

import panels_pricing as pp


def test_the_cut_and_window_fall_back_to_model_and_7_days():
    assert pp._spend_choice(None, None) == ("model", 7)
    assert pp._spend_choice("user_id", "30") == ("user_id", 30)
    assert pp._spend_choice("purpose", 1) == ("purpose", 1)
    # anything the gateway does not group by, or an odd window, is the default
    assert pp._spend_choice("email; drop", 7) == ("model", 7)
    assert pp._spend_choice("surface", 9) == ("surface", 7)
    assert pp._spend_choice("day", "x") == ("day", 7)
    assert set(pp.SPEND_GROUPS) == {"model", "user_id", "purpose", "surface", "day", "session_id"}


def test_the_reconcile_line_never_invents_a_figure():
    text, alarm = pp._reconcile_line(None)
    assert not alarm and "$" not in text
    text, alarm = pp._reconcile_line({"recorded_usd": 1.5, "provider_usd": None, "gap_pct": None, "alarm": False})
    assert not alarm and "$1.5000" in text and "not available" in text
    text, alarm = pp._reconcile_line({"recorded_usd": 1.0, "provider_usd": 1.02, "gap_pct": 1.96, "alarm": False})
    assert not alarm and "+1.96%" in text and "Within 3%" in text
    text, alarm = pp._reconcile_line({"recorded_usd": 0.77, "provider_usd": 1.0, "gap_pct": 23.0, "alarm": True})
    assert alarm and text.startswith("ALARM") and "+23.00%" in text


def test_user_rows_read_as_email_and_unknown_ids_stay_as_they_are():
    rows = [{"model": "imp_u_a"}, {"model": "imp_u_b"}, {"model": ""}]
    out = pp._label_rows(rows, {"imp_u_a": "a@x.io (imp_u_a)"})
    assert [r["model"] for r in out] == ["a@x.io (imp_u_a)", "imp_u_b", ""]


def test_user_labels_are_empty_when_the_user_list_is_not_readable():
    with mock.patch.object(pp, "_gw_users_all", mock.AsyncMock(return_value={"error": "HTTP 500"})):
        assert asyncio.run(pp._user_labels()) == {}
    users = [{"imperal_id": "imp_u_a", "email": "a@x.io"}, {"imperal_id": "imp_u_b"}]
    with mock.patch.object(pp, "_gw_users_all", mock.AsyncMock(return_value=users)):
        assert asyncio.run(pp._user_labels()) == {"imp_u_a": "a@x.io (imp_u_a)"}


def _build(**kwargs):
    usage = {"group_by": "user_id", "items": [
        {"key": "imp_u_a", "calls": 3, "fresh_in": 100, "cache_read": 0, "cache_write": 0, "out": 10,
         "cost_usd": 0.3, "credits": 420}],
        "total": {"calls": 3, "cost_usd": 0.3, "credits": 420}}
    fetch_usage = mock.AsyncMock(return_value=usage)
    with mock.patch.object(pp, "_fetch_rates", mock.AsyncMock(return_value=[])), \
         mock.patch.object(pp, "_fetch_usage", fetch_usage), \
         mock.patch.object(pp, "_fetch_reconcile", mock.AsyncMock(return_value={
             "recorded_usd": 0.77, "provider_usd": 1.0, "gap_pct": 23.0, "alarm": True})), \
         mock.patch.object(pp, "_user_labels", mock.AsyncMock(return_value={"imp_u_a": "a@x.io (imp_u_a)"})):
        tree = asyncio.run(pp.build_pricing(None, **kwargs)).to_dict()
    return str(tree), fetch_usage


def test_the_panel_cuts_by_the_chosen_field_and_window_and_shows_the_alarm():
    dumped, fetch_usage = _build(spend_by="user_id", spend_days="30")
    fetch_usage.assert_awaited_once_with(days=30, group_by="user_id")
    assert "a@x.io (imp_u_a)" in dumped
    assert "Model spend by user, last 30 days" in dumped
    assert "ALARM" in dumped
    for label in ("Model", "User", "Task", "Surface", "Day", "Session", "1 day", "7 days", "30 days"):
        assert f"'{label}'" in dumped


def test_the_panel_defaults_to_model_over_7_days():
    _dumped, fetch_usage = _build()
    fetch_usage.assert_awaited_once_with(days=7, group_by="model")
