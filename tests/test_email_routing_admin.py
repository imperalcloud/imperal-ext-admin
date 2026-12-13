"""Who receives what (owner 2026-12-13): the admin sets, per event, the customer and the team copy (all admins and
listed addresses); the Emails tab shows it in words and opens every template variant (audience x language)."""
from __future__ import annotations

import asyncio
import inspect
from types import SimpleNamespace

import handlers_email
import panels_email


def test_addresses_are_read_from_free_text():
    assert handlers_email.emails_of(" A@x.io, b@y.io\nc@z.io; a@x.io ") == ["a@x.io", "b@y.io", "c@z.io"]
    assert handlers_email.emails_of("") == []


def test_saving_who_receives_sends_the_rule(monkeypatch):
    seen = {}

    async def gw(method, path, body=None, acting=None):
        seen.update(method=method, path=path, body=body, acting=acting)
        return {"case": "plan_activated", "rule": {"customer": True, "admins": True, "emails": ["sales@x.io"]}}
    monkeypatch.setattr(handlers_email, "_gw_request", gw)
    monkeypatch.setattr(handlers_email, "_user_id", lambda ctx: "imp_u_ADMIN")
    params = handlers_email._RoutingParams(case="plan_activated", customer=True, admins=True, emails="sales@x.io")
    res = asyncio.run(handlers_email.fn_email_set_routing(SimpleNamespace(), params))
    assert seen["method"] == "PUT" and seen["path"] == "/v1/internal/email/routing/plan_activated"
    assert seen["body"] == {"customer": True, "admins": True, "emails": ["sales@x.io"], "updated_by": "imp_u_ADMIN"}
    assert "all admins" in res.summary and "sales@x.io" in res.summary


def test_who_receives_and_variants_read_in_words():
    assert panels_email.routing_summary({"customer": True, "admins": True, "emails": ["s@x.io"]}) == \
        "the customer, all admins, s@x.io"
    assert panels_email.routing_summary({"customer": False}) == "nobody"
    assert panels_email.variant_label({"audience": "team", "lang": "ru", "has_custom_body": False}) == \
        "Team copy · Русский · built-in"
    assert panels_email.variant_label({"audience": "customer", "lang": "xx", "has_custom_body": True}) == \
        "Customer · XX · custom"


def test_the_new_actions_are_the_decorated_functions():
    """The portal registers what @chat.function wraps (validator V5/V17): no helper sits under a decorator."""
    src = inspect.getsource(handlers_email)
    for name in ("fn_email_get_routing", "fn_email_set_routing"):
        i = src.index(f"async def {name}(")
        assert src[:i].rstrip().endswith(")") and "@chat.function" in src[max(0, i - 700):i]
