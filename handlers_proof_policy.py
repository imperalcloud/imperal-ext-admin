"""Admin · Checks & safety -- save the platform's check level and settings (panels_proof_policy)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app import ActionResult, _acting, _gw_request, chat
from panels_proof_policy import POLICY_PATH

# The settings a form may send arrive as "<part>__<key>", exactly the ones the gateway's GET lists (panels_proof_policy
# draws one field per entry). No list of them lives here: the gateway owns the names, the labels and the bounds and
# refuses what it does not know (owner, 2026-12-06: "БЕЗ ХАРДКОДА").
SEP = "__"


class SaveProofPolicyParams(BaseModel):
    """Set the platform's check level and settings. A field left blank keeps its value. Every other field is one of
    the gateway's settings, named "<part>__<key>" as the form drew it."""
    model_config = ConfigDict(extra="allow")
    mode: str = Field(default="", description="The lowest answer check level: fast, normal or strict")


class ProofPolicyReceipt(BaseModel):
    mode: str = ""
    saved: dict = Field(default_factory=dict)


def body_of(params: SaveProofPolicyParams) -> dict[str, Any]:
    """PURE. The gateway's PUT body from the filled fields: the mode and each part's values. A number is sent as a
    number; anything else (a switch's "old"/"new", or a typo) as it was typed -- the gateway refuses it with its
    reason."""
    body: dict[str, Any] = {}
    mode = str(params.mode or "").strip()
    if mode:
        body["mode"] = mode
    for name, given in (params.model_extra or {}).items():
        raw = str(given if given is not None else "").strip()
        part, sep, key = str(name).partition(SEP)
        if not (raw and sep and part and key):
            continue
        try:
            value: Any = int(raw) if raw.lstrip("-").isdigit() else float(raw)
        except ValueError:
            value = raw
        body.setdefault(part, {})[key] = value
    return body


@chat.function("save_proof_policy", action_type="write", effects=["update:proof_policy"], data_model=ProofPolicyReceipt,
               description="Set the platform's lowest answer check level and the settings of the call check, the agent "
                           "context timing, the agent inbox and the clients.")
async def fn_save_proof_policy(ctx, params: SaveProofPolicyParams) -> ActionResult:
    """Send the fields that were filled to the gateway's policy; it checks each against its bounds."""
    body = body_of(params)
    if not body:
        return ActionResult.error("Nothing to save: every field was blank.")
    result = await _gw_request("PUT", POLICY_PATH, body, acting=_acting(ctx))
    if isinstance(result, dict) and result.get("error"):
        return ActionResult.error(str(result["error"]))
    got = result if isinstance(result, dict) else {}
    changed = sum(len(v) if isinstance(v, dict) else 1 for v in body.values())
    return ActionResult.success(
        data={"mode": str(got.get("mode") or ""), "saved": body},
        summary=f"Checks & safety saved ({changed} changed or confirmed)",
        refresh_panels=["tools"],
    )
