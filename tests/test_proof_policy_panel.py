"""Checks & safety (2026-12-05, owner: no hardcode): the panel draws the gateway's policy, the save sends numbers."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

import handlers_proof_policy as hp
import panels
import panels_proof_policy as pp

POLICY = {"mode": "normal", "gate": {"confirm_level": 2}, "fields": [
    {"part": "gate", "part_title": "Call check", "key": "confirm_level", "label": "A call at this level",
     "unit": "level 1-4", "min": 1, "max": 4, "default": 2, "value": 2},
    {"part": "frame", "part_title": "Context timing", "key": "p0_chars", "label": "Size of the instant context",
     "unit": "characters", "min": 500, "max": 8000, "default": 2000, "value": 2000}]}


def _dump(node) -> str:
    return json.dumps(node.to_dict() if hasattr(node, "to_dict") else node, default=str)


@pytest.mark.asyncio
async def test_the_panel_draws_every_setting_the_gateway_names():
    with patch.object(pp, "_gw_request", AsyncMock(return_value=POLICY)):
        out = _dump(await pp.build_proof_policy(object()))
    assert "Answer check level" in out and "gate__confirm_level" in out and "frame__p0_chars" in out
    assert "Call check" in out and "Context timing" in out and "save_proof_policy" in out
    assert "proof" in panels._BUILDERS and any(s["id"] == "proof" for s in panels._SECTIONS)


@pytest.mark.asyncio
async def test_an_unread_policy_is_said_and_nothing_is_drawn_to_save():
    with patch.object(pp, "_gw_request", AsyncMock(return_value={"error": "HTTP 502"})):
        out = _dump(await pp.build_proof_policy(object()))
    assert "could not be read" in out and "save_proof_policy" not in out


def test_the_save_sends_only_filled_fields_as_numbers():
    body = hp.body_of(hp.SaveProofPolicyParams(mode="strict", gate__confirm_level="3", frame__full_wait_s="12.5",
                                               client__told_max=""))
    assert body == {"mode": "strict", "gate": {"confirm_level": 3}, "frame": {"full_wait_s": 12.5}}
    assert set(hp.SETTING_PARAMS) == {k for k in hp.SaveProofPolicyParams.model_fields if "__" in k}
