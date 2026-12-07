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
    # reached through "Tools & prices" (spec v1 §D1), its own builder kept for links
    assert "proof" in panels._BUILDERS and any(s["id"] == "tools_prices" for s in panels._SECTIONS)


@pytest.mark.asyncio
async def test_an_unread_policy_is_said_and_nothing_is_drawn_to_save():
    with patch.object(pp, "_gw_request", AsyncMock(return_value={"error": "HTTP 502"})):
        out = _dump(await pp.build_proof_policy(object()))
    assert "could not be read" in out and "save_proof_policy" not in out


def test_the_save_sends_only_filled_fields_as_numbers():
    body = hp.body_of(hp.SaveProofPolicyParams(mode="strict", gate__confirm_level="3", frame__full_wait_s="12.5",
                                               client__told_max=""))
    assert body == {"mode": "strict", "gate": {"confirm_level": 3}, "frame": {"full_wait_s": 12.5}}
    assert not hasattr(hp, "SETTING_PARAMS")          # no list of settings in the extension: the gateway's own


def test_a_setting_the_extension_never_heard_of_is_sent_as_the_gateway_named_it():
    body = hp.body_of(hp.SaveProofPolicyParams(switches__a="new", other__wait_s="45", frame__new_wait_s="8",
                                               junk="x", switches__="y"))
    assert body == {"switches": {"a": "new"}, "other": {"wait_s": 45}, "frame": {"new_wait_s": 8}}


SWITCHES = {"mode": "normal", "fields": [
    {"part": "switches", "part_title": "Switches", "key": "a", "kind": "switch",
     "label": "Feature A", "unit": "", "options": ["old", "new"], "default": "old", "value": "old",
     "effective": "old", "read_only": False, "note": "can be switched back"},
    {"part": "switches", "part_title": "Switches", "key": "b", "kind": "switch",
     "label": "Feature B", "unit": "", "options": ["old", "new"], "default": "new", "value": "new",
     "effective": "new", "read_only": True, "note": "cannot be switched back"}]}


@pytest.mark.asyncio
async def test_a_switch_is_a_choice_and_a_read_only_one_only_says_its_value():
    with patch.object(pp, "_gw_request", AsyncMock(return_value=SWITCHES)):
        node = (await pp.build_proof_policy(object())).to_dict()
    out = json.dumps(node, default=str)
    assert "switches__a" in out and '"new"' in out and "None - None" not in out
    assert "switches__b" not in out and "Feature B: new - cannot be switched back" in out
