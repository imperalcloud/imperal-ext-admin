"""Billing spec F (master 2026-12-12, option 2): LLM Pricing shows each row's golden probe, the form carries the
admin's tick for a provider that does not answer, and a refused save reads as the probe's own words."""
from __future__ import annotations

import asyncio
from unittest import mock

import handlers_pricing
import panels_pricing
from test_llm_pricing_cached_price import _save


def test_the_probe_cell_says_passed_unverified_or_never():
    assert panels_pricing._probe_cell({"probe_status": "passed", "probe_at": "2026-12-12T19:00:05"}) == \
        "Passed 2026-12-12 19:00"
    cell = panels_pricing._probe_cell({"probe_status": "unverified", "probe_at": "2026-12-12T19:00:05",
                                       "probe_reason": "the probe calls got no answer from the provider (HTTP 402)"})
    assert cell.startswith("UNVERIFIED 2026-12-12 19:00") and "HTTP 402" in cell
    assert panels_pricing._probe_cell({}) == "—"


def test_the_tick_is_sent_only_when_ticked(monkeypatch):
    _, body = _save(monkeypatch)
    assert "skip_paid_probe" not in body
    _, body = _save(monkeypatch, skip_paid_probe=True)
    assert body["skip_paid_probe"] is True


class _Refused:
    def __init__(self, status, payload, text=""):
        self.status_code, self._payload, self.text = status, payload, text

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


def test_a_refused_save_reads_as_the_probes_words():
    msg = "The provider did not answer the golden probe (HTTP 402). Tick 'Save without the paid probe' ..."
    assert handlers_pricing._refusal_text(_Refused(422, {"detail": {"error": "probe_unanswered", "message": msg}})) == msg
    assert handlers_pricing._refusal_text(_Refused(422, {"detail": "invalid tier 'x'"})) == "upsert refused: invalid tier 'x'"
    assert handlers_pricing._refusal_text(_Refused(502, None, "bad gateway")).startswith("upsert failed: status=502")


def test_the_save_action_is_the_decorated_function():
    """The portal registers what @chat.function wraps: a helper placed under the decorator took the save's place
    once (validator V5/V17, 2026-12-12) while every direct-call test still passed."""
    import inspect
    src = inspect.getsource(handlers_pricing)
    head = src.index('@chat.function("save_llm_model_rate"')
    after = src[head:]
    assert after[after.index(")\n") + 2:].lstrip().startswith("async def fn_save_llm_model_rate(")


def test_the_table_and_the_form_carry_the_probe():
    with mock.patch.object(panels_pricing, "_fetch_rates", mock.AsyncMock(return_value=[
            {"id": "google/x", "tier": "standard", "input_cost_per_1k": 0.0046, "output_cost_per_1k": 0.01,
             "is_available": True, "probe_status": "unverified", "probe_reason": "HTTP 402",
             "probe_at": "2026-12-12T19:00:00"}])), \
         mock.patch.object(panels_pricing, "_fetch_usage", mock.AsyncMock(return_value=None)), \
         mock.patch.object(panels_pricing, "_fetch_reconcile", mock.AsyncMock(return_value=None)):
        dumped = str(asyncio.run(panels_pricing.build_pricing(None)).to_dict())
    assert "Golden probe" in dumped and "UNVERIFIED 2026-12-12 19:00: HTTP 402" in dumped
    assert "skip_paid_probe" in dumped and "Save without the paid probe" in dumped
