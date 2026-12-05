"""Admin · Checks & safety -- save the platform's check level and settings (panels_proof_policy)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app import ActionResult, _acting, _gw_request, chat
from panels_proof_policy import POLICY_PATH

# The settings a form may send, as "<part>__<key>". The gateway owns the list, the labels and the bounds and checks
# every value; these are only the names.
SETTING_PARAMS = (
    "gate__confirm_level", "gate__confirm_ttl_s",
    "frame__full_wait_s", "frame__step_frame_wait_s", "frame__repo_pin_ttl_s", "frame__p0_chars",
    "frame__judge_timeout_s",
    "inbox__ack_by_s", "inbox__max_tries", "inbox__dead_ttl_s", "inbox__inflight_ttl_s", "inbox__lease_default_s",
    "inbox__lease_max_s",
    "client__gate_args_chars", "client__gate_timeout_s", "client__hook_frame_chars", "client__told_max",
    "client__told_chars", "client__late_shown", "client__inbox_every_s", "client__no_gate_ttl_s",
    "client__final_deadline_margin_s", "client__config_ttl_s",
)


class SaveProofPolicyParams(BaseModel):
    """Set the platform's check level and settings. A field left blank keeps its value."""
    mode: str = Field(default="", description="The lowest answer check level: fast, normal or strict")
    gate__confirm_level: str = Field(default="", description="A call at this level or above needs the person's code")
    gate__confirm_ttl_s: str = Field(default="", description="How long a confirmation code stays valid, seconds")
    frame__full_wait_s: str = Field(default="", description="How long a full-context request waits, seconds")
    frame__step_frame_wait_s: str = Field(default="", description="How long an answer check waits for its step, seconds")
    frame__repo_pin_ttl_s: str = Field(default="", description="How long a session's repository is remembered, seconds")
    frame__p0_chars: str = Field(default="", description="Size of the instant context, characters")
    frame__judge_timeout_s: str = Field(default="", description="How long the after-delivery check may run, seconds")
    inbox__ack_by_s: str = Field(default="", description="A message not acknowledged by then is delivered again, seconds")
    inbox__max_tries: str = Field(default="", description="Deliveries before a message goes to the dead-letter list")
    inbox__dead_ttl_s: str = Field(default="", description="How long the dead-letter list is kept, seconds")
    inbox__inflight_ttl_s: str = Field(default="", description="How long a message in delivery is kept, seconds")
    inbox__lease_default_s: str = Field(default="", description="A reader's lease when it names none, seconds")
    inbox__lease_max_s: str = Field(default="", description="The longest lease a reader may take, seconds")
    client__gate_args_chars: str = Field(default="", description="A call larger than this asks the person, characters")
    client__gate_timeout_s: str = Field(default="", description="How long a client waits for the call check, seconds")
    client__hook_frame_chars: str = Field(default="", description="Context a client hook may hand over, characters")
    client__told_max: str = Field(default="", description="Notices a client reports per turn")
    client__told_chars: str = Field(default="", description="Length of one reported notice, characters")
    client__late_shown: str = Field(default="", description="Late corrections shown at once")
    client__inbox_every_s: str = Field(default="", description="How often an idle client checks its inbox, seconds")
    client__no_gate_ttl_s: str = Field(default="", description="How long a client remembers a server without the check, seconds")
    client__final_deadline_margin_s: str = Field(default="", description="Margin before a client's answer deadline, seconds")
    client__config_ttl_s: str = Field(default="", description="How long a client keeps these settings, seconds")


class ProofPolicyReceipt(BaseModel):
    mode: str = ""
    saved: dict = Field(default_factory=dict)


def body_of(params: SaveProofPolicyParams) -> dict[str, Any]:
    """PURE. The gateway's PUT body from the filled fields: the mode and each part's numbers. A value that is not a
    number is sent as it was typed -- the gateway refuses it with its reason."""
    body: dict[str, Any] = {}
    mode = str(params.mode or "").strip()
    if mode:
        body["mode"] = mode
    for name in SETTING_PARAMS:
        raw = str(getattr(params, name) or "").strip()
        if not raw:
            continue
        part, key = name.split("__", 1)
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
