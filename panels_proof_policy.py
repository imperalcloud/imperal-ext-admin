"""Admin · Checks & safety -- the platform's answer-check level, the call check and the timings of the agent context,
the agent inbox and the clients.

One policy of the platform (one row of the platform configuration in the database), drawn here from what the gateway
answers: the list of settings, their labels, units, bounds and values are the gateway's, none is written in this file.
Owner, 2026-12-05: "никакого хардкода" -- every setting is seen and set here.
"""
from __future__ import annotations

from imperal_sdk import ui

from app import _acting, _gw_request

SECTION = "proof"
POLICY_PATH = "/v1/internal/proof/policy"
MODES = (("fast", "Fast - checks only what is cheap"), ("normal", "Normal - the default"),
         ("strict", "Strict - every answer is checked before it is shown"))


async def fetch_policy(ctx) -> tuple[dict, str]:
    """The policy as the gateway holds it, or the reason it could not be read."""
    try:
        r = await _gw_request("GET", POLICY_PATH, acting=_acting(ctx))
    except Exception as e:
        return {}, f"{type(e).__name__}: {e}"
    if not isinstance(r, dict) or r.get("error") or not isinstance(r.get("fields"), list):
        return {}, str((r or {}).get("error") if isinstance(r, dict) else "") or "the gateway gave no settings"
    return r, ""


def param_of(field: dict) -> str:
    """The form's name of one setting: its part and key."""
    return f"{field['part']}__{field['key']}"


def _field_nodes(f: dict) -> list:
    """One setting as the gateway describes it: a switch is a choice of its options (read-only: its note only), a
    number is a field with its unit and bounds. Nothing about a setting is written here."""
    if f.get("kind") == "switch":
        value, effective = str(f.get("value", "")), str(f.get("effective", f.get("value", "")))
        head = f"{f.get('label')}: {value}" + (f" (in effect: {effective})" if effective != value else "")
        if f.get("read_only"):
            return [ui.Text(f"{head} - {f.get('note')}", variant="caption")]
        return [ui.Text(f"{head}; default {f.get('default')} - {f.get('note')}", variant="caption"),
                ui.Select(options=[{"value": str(o), "label": str(o)} for o in f.get("options") or []],
                          value=value, param_name=param_of(f))]
    return [ui.Text(f"{f.get('label')} ({f.get('unit')}, {f.get('min')} - {f.get('max')}; default {f.get('default')})",
                    variant="caption"),
            ui.Input(param_name=param_of(f), value=str(f.get("value", "")), placeholder=str(f.get("value", "")))]


def _part_form(title: str, fields: list) -> object:
    children: list = []
    for f in fields:
        children += _field_nodes(f)
    editable = [f for f in fields if not f.get("read_only")]
    if not editable:      # a part with nothing to set draws no save button
        return ui.Section(title=title, children=children)
    return ui.Section(title=title, children=[
        ui.Form(action="save_proof_policy", submit_label=f"Save {title.lower()}",
                defaults={param_of(f): str(f.get("value", "")) for f in editable}, children=children),
    ])


async def build_proof_policy(ctx, **kwargs):
    """The whole policy: the check level, then each part's settings."""
    policy, why = await fetch_policy(ctx)
    children: list = [ui.Header("Checks & safety", level=3,
                                subtitle="How answers are checked, which calls need the person, and the timings")]
    if why:
        children.append(ui.Alert(title="The settings could not be read", message=why, type="error"))
        return ui.Stack(children=children)
    mode = str(policy.get("mode") or "normal")
    children.append(ui.Section(title="Answer check level", children=[
        ui.Text("The lowest level for every answer. A request that needs more is checked more strictly by itself; "
                "it is never checked below this level.", variant="caption"),
        ui.Form(action="save_proof_policy", submit_label="Save level", defaults={"mode": mode}, children=[
            ui.Select(options=[{"value": v, "label": label} for v, label in MODES], value=mode, param_name="mode"),
        ]),
    ]))
    parts: dict = {}
    for f in policy.get("fields") or []:
        if isinstance(f, dict) and f.get("part") and f.get("key"):
            parts.setdefault(str(f.get("part_title") or f["part"]), []).append(f)
    children += [_part_form(title, fields) for title, fields in parts.items()]
    children.append(ui.Text("A change is in force within about a minute: every process reads the settings again "
                            "on its own.", variant="caption"))
    return ui.Stack(children=children)
