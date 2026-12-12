"""A model's rate row states the provider's price of cached input (2026-11-19).

The kernel prices a call term by term, so a Webbee Code turn costs its real
provider cost x the coding markup. The admin extension is the one writer of the
row: omitted = the row keeps its cached price, empty/null = it states none.
"""
from __future__ import annotations

import asyncio

import pytest

import handlers_pricing
import panels_pricing
from handlers_pricing import SaveLlmModelRateParams


class _Resp:
    status_code = 200
    text = ""
    def json(self): return {"action": "updated"}


class _Client:
    sent: list = []
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def put(self, url, headers=None, json=None):
        _Client.sent.append((url, json))
        return _Resp()


def _save(monkeypatch, **kw):
    _Client.sent = []
    monkeypatch.setattr(handlers_pricing, "shared_http", lambda timeout=5.0: _Client())
    monkeypatch.setattr(handlers_pricing, "AUTH_GW", "http://gw")
    monkeypatch.setattr(handlers_pricing, "AUTH_SERVICE_TOKEN", "t")
    base = dict(model_id="m", tier="economy", input_cost_per_1k=0.000825, output_cost_per_1k=0.004125)
    base.update(kw)
    res = asyncio.run(handlers_pricing.fn_save_llm_model_rate(None, SaveLlmModelRateParams(**base)))
    return res, (_Client.sent[-1][1] if _Client.sent else None)


def test_a_stated_cached_price_is_sent(monkeypatch):
    _, body = _save(monkeypatch, cached_input_cost_per_1k=0.0000825)
    assert body["cached_input_cost_per_1k"] == pytest.approx(0.0000825)


def test_an_omitted_cached_price_is_not_sent_so_the_row_keeps_its_own(monkeypatch):
    _, body = _save(monkeypatch)
    assert "cached_input_cost_per_1k" not in body


def test_an_emptied_field_clears_the_cached_price(monkeypatch):
    for blank in ("", "  ", None):
        _, body = _save(monkeypatch, cached_input_cost_per_1k=blank)
        assert "cached_input_cost_per_1k" in body and body["cached_input_cost_per_1k"] is None


def test_a_form_string_is_read_as_a_number(monkeypatch):
    _, body = _save(monkeypatch, cached_input_cost_per_1k="0.0000825")
    assert body["cached_input_cost_per_1k"] == pytest.approx(0.0000825)


def test_a_cached_price_above_the_input_price_is_refused_before_any_call(monkeypatch):
    _, body = _save(monkeypatch, cached_input_cost_per_1k=0.01)
    assert body is None


def test_prices_are_shown_per_million_without_rounding_small_ones_away():
    assert panels_pricing._per_million(0.0000825) == "$0.0825"
    assert panels_pricing._per_million(0.003) == "$3"
    assert panels_pricing._per_million(0.000825) == "$0.825"
    assert panels_pricing._per_million(None) == "—"
    assert panels_pricing._per_million(0) == "$0"


# Owner 2026-12-12: prices float between upstreams -- the row states the low end
# of its range next to the high end (input/output_cost_per_1k).
def test_the_low_end_of_the_range_is_sent(monkeypatch):
    _, body = _save(monkeypatch, input_cost_min_per_1k="0.0002", output_cost_min_per_1k=0.001)
    assert body["input_cost_min_per_1k"] == pytest.approx(0.0002)
    assert body["output_cost_min_per_1k"] == pytest.approx(0.001)


def test_an_omitted_low_end_is_not_sent_and_an_emptied_one_clears_it(monkeypatch):
    _, body = _save(monkeypatch)
    assert "input_cost_min_per_1k" not in body
    _, body = _save(monkeypatch, output_cost_min_per_1k="")
    assert body["output_cost_min_per_1k"] is None


def test_a_low_end_above_the_high_end_is_refused(monkeypatch):
    res, body = _save(monkeypatch, input_cost_min_per_1k=0.5)
    assert body is None and "above" in str(getattr(res, "error", res))


def test_the_table_shows_a_range_and_every_cache_price():
    assert panels_pricing._range(None, 0.0046) == panels_pricing._per_million(0.0046)
    assert panels_pricing._range(0.0046, 0.0046) == panels_pricing._per_million(0.0046)
    assert panels_pricing._range(0.00025, 0.0046) == "$0.25 – $4.6"


def test_the_spend_card_shows_recorded_calls_dearest_first_and_nothing_invented():
    rows = panels_pricing._spend_rows({"items": [
        {"key": "cheap", "calls": 10, "fresh_in": 1000, "cache_read": 3000, "cache_write": 0, "out": 500,
         "cost_usd": 0.01, "credits": 14},
        {"key": "dear", "calls": 2, "fresh_in": 2000, "cache_read": 0, "cache_write": 0, "out": 100,
         "cost_usd": 0.5, "credits": 700}]})
    assert [r["model"] for r in rows] == ["dear", "cheap"]
    assert rows[1]["cache"] == "75%" and rows[1]["per_call"] == "$0.00100" and rows[0]["credits"] == "700"
    assert panels_pricing._spend_rows(None) == []
    import inspect
    assert "claude-3-7-sonnet" not in inspect.getsource(panels_pricing)
