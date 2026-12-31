"""Admin · SaveLlmConfigParams Pydantic model.

Extracted from handlers_llm.py to keep that file under workspace rule 6
(no god files >300 lines). Defines the typed parameter schema for the
save_llm_config write tool — every field maps to one row in the LLM
configuration form on the LLM tab.
"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator


# Keys the platform no longer reads anywhere (kernel, gateway, panel) -- the
# LLM config audit of 2026-10-19 checked each against the live kernel. The save
# handler drops them from imperal:config:llm on every save, so a stale copy
# cannot linger or come back. Re-adding a setting = a field + a kernel reader
# (tests/test_llm_orphan_readers.py), never an entry here.
DEAD_LLM_KEYS: tuple[str, ...] = (
    "failover",                      # nested {"enabled"}: the switch is failover_enabled
    "custom_model", "failover_custom_model",  # form inputs, not settings
    "extensions",                    # legacy alias of extension_overrides
    "stt_provider", "stt",           # voice has its own page and store (Admin > Voice)
    "tool_picker_max_tokens",        # the tool picker makes no LLM call
    "coding_thread_fold_max_tokens", "coding_thread_fold_retry_max_tokens",
    "coding_thread_time_budget_s",   # coding-thread compaction is mechanical
    "unified_turn_enabled", "unified_turn_coding_enabled", "unified_turn_panel_enabled",
    "history_ttl_days",              # session TTL is fixed in the kernel
    "narration_history_limit",       # lives in tenant-defaults, not here
)


class SaveLlmConfigParams(BaseModel):
    """Save LLM provider/model configuration."""

    # BUG FIX (2026-08-29): every Optional[int]/Optional[bool] field on this
    # model means "blank = inherit" in the form (ui.Input renders a numeric
    # control with NO value when the store has nothing -- an empty string,
    # not a number). Pydantic v2 does not coerce "" -> None for int/bool by
    # itself, so ANY of these fields left untouched by the admin (not just
    # the one they actually edited) throws int_parsing/bool_parsing on every
    # single save. This is the model-level fix: normalise "" -> None for
    # every Optional[int]/Optional[bool] field BEFORE Pydantic's own type
    # validation runs, generically (via model_fields introspection) so a
    # newly added Optional[int]/[bool] field is covered automatically -- no
    # per-field patch needed, no field can ever be missed again.
    @model_validator(mode="before")
    @classmethod
    def _blank_optional_numerics_to_none(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        for name, field in cls.model_fields.items():
            if name not in data or data[name] != "":
                continue
            ann = field.annotation
            args = getattr(ann, "__args__", ())
            if int in args or bool in args or float in args:
                data[name] = None
        return data
    provider: str = Field(default="", description="LLM provider")
    model: str = Field(default="", description="Default model")
    base_url: str = Field(default="", description="Custom base URL for OpenAI-compatible providers")
    code_model: str = Field(default="", description="Coding brain (Webbee Code) model override — drives every terminal coding/marathon turn (purpose=code). Blank = inherit the reasoning tier (resolve/routing cascade).")
    code_provider: str = Field(default="", description="Coding brain provider override (auto-inferred from the model id when left blank)")
    code_fallback_model: str = Field(default="", description="Webbee Code fallback model — used for ONE retry only when the coding-brain primary errors (purpose=code). Blank = no fallback (primary errors surface as today).")
    code_fallback_provider: str = Field(default="", description="Webbee Code fallback provider (auto-inferred from the fallback model id when left blank)")
    # ── Webbee Code model tiers (2026-07-30) — the three named quality tiers
    # the terminal's /model command lets a user pick between. Each tier is a
    # full admin-owned (primary, fallback) pair, same shape/precedent as
    # code_model/code_fallback_model above — NOT a hardcoded model id
    # anywhere in the kernel. Blank primary = tier falls through to the
    # existing code_model/reasoning-tier cascade (never a broken tier).
    # ── Universal Brain reasoning tier (purpose="resolve") ──────────────
    # Read by the kernel's generic flat-key cascade (f"{purpose}_model" /
    # f"{purpose}_provider"), exactly like routing/execution below -- so this
    # needed no kernel change, only a field. It was settable but unlisted,
    # which is how an admin could see a model in automation telemetry that
    # appeared nowhere in this form.
    resolve_model: str = Field(default="", description="Universal Brain reasoning model (purpose=resolve) — the agentic loop behind chat and every automation run. Blank does NOT mean the global default: the kernel makes the brain inherit whatever the ROUTING model is, so leaving this blank lets a routing change silently re-price every automation run. Pick a model explicitly to pin the cost.")
    resolve_provider: str = Field(default="", description="Universal Brain reasoning provider (auto-inferred from the model id when left blank)")
    resolve_fallback_model: str = Field(default="", description="Universal Brain failover model \u2014 used for ONE retry only when the brain's primary errors (purpose=resolve). Applies to chat AND every unattended automation run. Blank = platform reasoning-grade default.")
    resolve_fallback_provider: str = Field(default="", description="Universal Brain failover provider (auto-inferred from the fallback model id when left blank)")
    webbeesmart_model: str = Field(default="", description="Webbee Smart tier — primary model. Default suggestion: a Sonnet-class model.")
    webbeesmart_provider: str = Field(default="", description="Webbee Smart tier — primary provider (auto-inferred from the model id when left blank)")
    webbeesmart_fallback_model: str = Field(default="", description="Webbee Smart tier — fallback model, used for ONE retry only when the primary errors. Blank = no fallback.")
    webbeesmart_fallback_provider: str = Field(default="", description="Webbee Smart tier — fallback provider (auto-inferred from the fallback model id when left blank)")
    supersmart_model: str = Field(default="", description="Webbee SuperSmart tier — primary model. Default suggestion: an Opus-class model.")
    supersmart_provider: str = Field(default="", description="Webbee SuperSmart tier — primary provider (auto-inferred from the model id when left blank)")
    supersmart_fallback_model: str = Field(default="", description="Webbee SuperSmart tier — fallback model, used for ONE retry only when the primary errors. Blank = no fallback.")
    supersmart_fallback_provider: str = Field(default="", description="Webbee SuperSmart tier — fallback provider (auto-inferred from the fallback model id when left blank)")
    ultrasmart_model: str = Field(default="", description="Webbee UltraSmart tier — primary model (top-of-line reasoning model).")
    ultrasmart_provider: str = Field(default="", description="Webbee UltraSmart tier — primary provider (auto-inferred from the model id when left blank)")
    ultrasmart_fallback_model: str = Field(default="", description="Webbee UltraSmart tier — fallback model, used for ONE retry only when the primary errors. Blank = no fallback.")
    ultrasmart_fallback_provider: str = Field(default="", description="Webbee UltraSmart tier — fallback provider (auto-inferred from the fallback model id when left blank)")
    routing_model: str = Field(default="", description="Routing model override")
    routing_provider: str = Field(default="", description="Routing provider override")
    routing_fallback_model: str = Field(default="", description="Routing fallback model — used for ONE retry only when routing primary errors (e.g. z-ai/glm-5.3)")
    routing_fallback_provider: str = Field(default="", description="Routing fallback provider (auto-inferred from model id when left blank)")
    execution_model: str = Field(default="", description="Execution model override")
    execution_provider: str = Field(default="", description="Execution provider override")
    navigate_model: str = Field(default="", description="Navigate model override")
    navigate_provider: str = Field(default="", description="Navigate provider override")
    chain_narrative_model: str = Field(default="", description="Chain narrator model override (Sprint 2)")
    chain_narrative_provider: str = Field(default="", description="Chain narrator provider override (Sprint 2)")
    judge_model: str = Field(default="", description="Judge model override (Sprint 2)")
    judge_provider: str = Field(default="", description="Judge provider override (Sprint 2)")
    entry_model: str = Field(default="", description="Entry judge model (purpose=entry): reads every message of a person before the turn starts and says what the turn needs. Blank = the judge model.")
    entry_provider: str = Field(default="", description="Entry judge provider (inferred from the model id when left blank)")
    voice_guide_model: str = Field(default="", title="Webbee Live Voice Model", description="Webbee Live Voice model (purpose=voice_guide): reads live voice messages (voice_mode=live) before the turn starts. Blank = Entry Judge -> Judge model.")
    voice_guide_provider: str = Field(default="", title="Webbee Live Voice Provider", description="Webbee Live Voice provider (inferred from the model id when left blank)")
    # ── Federalization 2026-05-19 (Sprint 2 fixes #26+) — every kernel LLM
    # purpose now has an admin-tunable model + provider field. Empty string
    # = inherit global default (model + provider). Resolver cascade reads
    # via `f"{purpose}_model"` flat-key in llm/provider.py:866.
    conversational_model: str = Field(default="", description="Conversational (chitchat fall-through) model override")
    conversational_provider: str = Field(default="", description="Conversational provider override")
    step_reclassify_model: str = Field(default="", description="Two-Phase Sprint 1 per-step re-classifier model (was env IMPERAL_STEP_RECLASSIFY_MODEL). Default Sonnet 4.6 — reliable arg-binding on large prior step data.")
    step_reclassify_provider: str = Field(default="", description="Step re-classifier provider override")
    tool_picker_model: str = Field(default="", description="Chain executor LLM tool picker (action_plan=null disambiguation path) model")
    tool_picker_provider: str = Field(default="", description="Tool picker provider override")
    action_narrator_model: str = Field(default="", description="Action data narrator (post-tool prose) model override")
    action_narrator_provider: str = Field(default="", description="Action narrator provider override")
    # ── Feature flags (were env-only, now admin-tunable) ──
    step_reclassify_enabled: Optional[bool] = Field(
        default=None,
        description=(
            "BOOLEAN. Two-Phase Sprint 1 per-step re-classifier ON/OFF. "
            "When True, each write/destructive chain step runs through a focused "
            "Sonnet LLM that binds args from prior step results before dispatch "
            "(was env IMPERAL_STEP_RECLASSIFY_ENABLED). Default True (Sprint 2 "
            "production). Disable for cost optimization or A/B testing legacy "
            "_apply_target_hint_post_ref + _verify_user_named_container_intent "
            "path. Reads at orchestration/chain_executor.py:_read_step_reclassify_flag."
        ),
    )
    judge_enabled: Optional[bool] = Field(
        default=None,
        description=(
            "BOOLEAN. Federal prose-judge anti-fabrication Gate 6 ON/OFF "
            "(was env IMPERAL_JUDGE_ENABLED). When True, every narrator output "
            "is reviewed by a judge LLM that flags fabricated entities/IDs. "
            "Default False (opt-in). Reads at responses/judge.py:is_judge_enabled."
        ),
    )
    # ── ORPHAN READER FIXES · kernel feature flags (2026-08-18) ──────────────
    # All three were read by the kernel through the SAME
    # get_admin_llm_config_field cascade as judge_enabled above, but had NO
    # panel field -- so the store key never existed and the kernel always fell
    # through to its env/literal default. Unreachable from the panel, which is
    # exactly how knowledge_pick_max_tokens silently broke search_docs.
    #
    # Each one is store -> env -> literal, and reads `None` as "not set", so
    # leaving these blank keeps today's behaviour byte-for-byte.
    hub_brain_first_enabled: Optional[bool] = Field(
        default=None,
        description=(
            "BOOLEAN. hub-brain-first-v1 routing kill-switch: when True an "
            "interactive turn with no open confirmation card may skip the "
            "classify_intent LLM gate and go straight to the brain (lower "
            "latency, one less LLM call). BYOLLM tenants always keep the "
            "classifier regardless. Kernel default True; env fallback "
            "IMPERAL_HUB_BRAIN_FIRST_ENABLED. Flipping this rolls routing back "
            "within 60s with NO redeploy -- it is the runtime kill-switch. "
            "Reads at activities/brain_first.py:_read_brain_first_flag."
        ),
    )
    panel_diet_enabled: Optional[bool] = Field(
        default=None,
        description=(
            "BOOLEAN. Panel-diet tool-catalogue trimming: when True the agentic "
            "catalogue sent to the brain is slimmed for panel turns (fewer "
            "prompt tokens per turn). Kernel default True; env fallback. "
            "Fail-soft -- any resolver error also lands on True. Reads at "
            "activities/agentic_catalog.py:107."
        ),
    )
    frame_v2_enabled: Optional[bool] = Field(
        default=None,
        description=(
            "BOOLEAN. Facts-only frame-v2 DUAL emission (I-FRAMES-FACTS-ONLY): "
            "when True, surfaces whose profile declares frame_version='v2' also "
            "receive the new v2 frame alongside the existing v1 one. Kernel "
            "default False (opt-in); env fallback IMPERAL_FRAME_V2_ENABLED. A "
            "config hiccup can only ever suppress the NEW twin, never the v1 "
            "emit clients rely on. Reads at "
            "activities/agentic_catalog.py:_read_frame_v2_flag."
        ),
    )
    failover_enabled: Optional[bool] = Field(default=None, description="Enable failover")
    failover_provider: str = Field(default="", description="Failover provider")
    failover_model: str = Field(default="", description="Failover model")
    failover_custom_model: str = Field(default="", description="Manual custom model id for failover when not in dropdown")
    failover_base_url: str = Field(default="", description="Failover base URL (endpoint for custom or OpenAI-compatible failover provider)")
    custom_model: str = Field(default="", description="Manual custom model id for primary provider when not in dropdown")
    set_extension_override: str = Field(default="", description="Extension ID to set override for")
    override_model: str = Field(default="", description="Model for extension override")
    override_provider: str = Field(default="", description="Provider for extension override")
    reset_extension_override: str = Field(default="", description="Extension ID to remove override for")
    # ── Token Budget Controls (TBC, Phase 16 federal refactor 2026-05-17) ──
    # All fields admin-tunable; sourced from user_settings via Auth GW tenant-defaults.
    # Every field has explicit UNIT in description: tokens / chars / turns / count.
    # Max bounds raised to fit modern 200K-context models (Sonnet/Opus 4.x).

    narration_history_limit: Optional[int] = Field(
        default=None, ge=4, le=200,
        description=(
            "UNIT: turns. How many recent conversation turns the narrator LLM "
            "sees when composing replies. Higher = better continuity, more "
            "tokens per call. Default 12. Affects narration prompt context "
            "window in chain_renderer.py."
        ),
    )
    confirmation_card_tokens: Optional[int] = Field(
        default=None, ge=200, le=8000,
        description=(
            "UNIT: tokens. max_tokens cap for the LLM that summarizes write/"
            "destructive actions on confirmation cards. Default 300. Higher = "
            "more detailed card text, slightly more cost per confirmation. "
            "Reads at safety/confirmation.py:340."
        ),
    )
    judge_digest_chars: Optional[int] = Field(
        default=None, ge=2000, le=128000,
        description=(
            "UNIT: characters. Cap on audit-judge digest of tool results before "
            "LLM critique runs. Default 8000. Higher = judge sees more raw data, "
            "more cost per audit. Reads at responses/judge.py:151."
        ),
    )
    chain_prior_step_max_chars: Optional[int] = Field(
        default=None, ge=500, le=128000,
        description=(
            "UNIT: characters. Per-step truncation cap of prior step output that "
            "subsequent chain steps see in their context. Default 8000. Higher = "
            "next step has more context, more LLM tokens. Reads at "
            "chain_executor.py:_summarise_prior_steps."
        ),
    )
    chain_prior_total_max_chars: Optional[int] = Field(
        default=None, ge=3000, le=500000,
        description=(
            "UNIT: characters. Total budget across ALL prior-step summaries fed to "
            "current step (max sum of per-step caps). Default 64000. Higher = "
            "richer cross-step context but bigger prompt. Reads at "
            "chain_executor.py:_summarise_prior_steps."
        ),
    )
    hub_dispatch_max_depth: Optional[int] = Field(
        default=None, ge=0, le=9,
        description=(
            "UNIT: count. Max nested inter-extension delegation depth a single turn "
            "may chain (root excluded; N = N nested hops). Default 6. 0 disables "
            "multi-step chains entirely. Reads at "
            "orchestration/hub_dispatch_handler.py:_check_depth."
        ),
    )

    # ── max_tokens caps for kernel-internal LLM purposes ──
    automation_main_max_tokens: Optional[int] = Field(
        default=None, ge=256, le=32000,
        description=(
            "UNIT: tokens. max_tokens for automation rule plan-parser LLM that "
            "decodes user prompt into structured rule definition. Default 4096. "
            "Reads at activities/automation.py:358."
        ),
    )
    automation_condition_max_tokens: Optional[int] = Field(
        default=None, ge=10, le=4096,
        description=(
            "UNIT: tokens. max_tokens for automation condition-eval LLM that "
            "decides whether an event matches a rule condition. Default 50 "
            "(small — yes/no answers). Reads at activities/automation.py:448."
        ),
    )
    intent_classifier_planner_max_tokens: Optional[int] = Field(
        default=None, ge=256, le=32000,
        description=(
            "UNIT: tokens. max_tokens for intent classifier (Haiku) that routes "
            "every user turn. Default 4096. Includes chain plans + action_plans. "
            "Reads at hub/intent_classifier.py:881."
        ),
    )
    prose_judge_max_tokens: Optional[int] = Field(
        default=None, ge=256, le=32000,
        description=(
            "UNIT: tokens. max_tokens for prose-judge LLM (federal Gate 6 anti-"
            "fabrication review of every narrator output). Default 4096. Reads "
            "at narration/prose_judge.py:234."
        ),
    )
    system_handlers_max_tokens: Optional[int] = Field(
        default=None, ge=256, le=32000,
        description=(
            "UNIT: tokens. max_tokens for kernel system_chat handler (the LLM "
            "that answers free-form 'what can you do' / capability questions). "
            "Default 4096. Reads at pipeline/system_handlers.py:300."
        ),
    )
    responses_judge_max_tokens: Optional[int] = Field(
        default=None, ge=256, le=32000,
        description=(
            "UNIT: tokens. max_tokens for audit-judge LLM (federal post-action "
            "review that records pass/fail in audit ledger). Default 4096. "
            "Reads at responses/judge.py:163."
        ),
    )
    rule_engine_max_tokens: Optional[int] = Field(
        default=None, ge=10, le=4096,
        description=(
            "UNIT: tokens. max_tokens for rule-engine eval LLM (one-shot "
            "trigger/condition matchers). Default 50. Reads at "
            "services/rule_engine.py:182."
        ),
    )

    # ── Per-purpose max_tokens for kernel LLM purposes (federal Sprint 2 #26) ──
    # Resolver cascade reads via `_extract_per_purpose_admin` flat-key
    # `f"{purpose}_max_tokens"` in llm/provider.py:733. NULL = inherit
    # quality_ceiling_tokens. Previously hardcoded in code; now admin-tunable.
    # Universal Brain reasoning tier. The kernel floors this at
    # IMPERAL_RESOLVE_MAX_TOKENS_FLOOR (default 4096) via
    # _floor_resolve_max_tokens -- reasoning models count reasoning against
    # the completion cap, so a too-small value here cannot starve the brain.
    # Coding brain (purpose=code). The form has always rendered a budget row
    # for it (the loop iterates _PURPOSE_MODELS), but the field was never
    # declared, so that input silently discarded whatever the admin typed.
    # The kernel reads it generically via _extract_per_purpose_admin, so
    # declaring it is all that was missing.
    code_max_tokens: Optional[int] = Field(
        default=None,
        description=(
            "UNIT: tokens. max_tokens for the coding brain (purpose=code) — "
            "every Webbee Code terminal and marathon turn. NULL = inherit."
        ),
    )
    # ── Thinking & Reasoning Governance (ICNLI Multi-Model) ─────────
    thinking_mode: Optional[str] = Field(
        default=None,
        description="Extended thinking mode: 'auto' (default) | 'on' (force deep reasoning) | 'off' (disable reasoning for maximum speed)",
    )
    thinking_effort: Optional[str] = Field(
        default=None,
        description="Global reasoning effort: 'none' | 'low' | 'medium' | 'high' | 'max' (OpenAI o-series / GPT-5 / Claude 3.7 / Gemini 2.5+ / Qwen / DeepSeek).",
    )
    thinking_budget: Optional[int] = Field(
        default=None,
        ge=0,
        le=64000,
        description="Global thinking budget tokens cap for models supporting extended thinking (Anthropic Claude 3.7 / Gemini / OpenAI o-series). NULL = inherit model default.",
    )
    code_thinking_effort: Optional[str] = Field(
        default=None,
        description="Coding brain reasoning effort (purpose=code): 'none' | 'low' | 'medium' | 'high' | 'max'. Default high/max for deep reasoning.",
    )
    code_thinking_budget: Optional[int] = Field(
        default=None,
        ge=0,
        le=64000,
        description="Coding brain thinking budget tokens cap (purpose=code). Higher = deep reasoning and plan verification before executing file/terminal actions.",
    )
    judge_thinking_effort: Optional[str] = Field(
        default=None,
        description="Truth judge reasoning effort (purpose=judge: the final's claim check, the step review): "
                    "'low' | 'medium' | 'high' | 'max'. Blank = global. Live 2026-11-14: medium thought 2800-3300 "
                    "tokens on a batch and took 20-24 s, past the 25 s deadline; low thinks ~0 on a classification.",
    )
    judge_capture: Optional[str] = Field(
        default=None,
        description="Model evaluation sampling for the Judge slot. JSON: {\"users\": [\"imp_u_...\"], \"rate\": 0.1, "
                    "\"per_schema_day\": 150, \"until\": \"YYYY-MM-DD\"}. Blank = off.",
    )
    judge_max_tokens: Optional[int] = Field(
        default=None,
        ge=256,
        le=64000,
        description="Judge answer room in tokens (purpose=judge: every check of the Judge slot). Blank = the kernel default "
                    "1024. A model that thinks before it answers needs more room for its answer.",
    )
    judge_thinking_budget: Optional[int] = Field(
        default=None,
        ge=0,
        le=64000,
        description="Truth judge thinking budget tokens (purpose=judge). Blank = by the effort.",
    )
    panel_thinking_effort: Optional[str] = Field(
        default=None,
        description="Panel UI agent reasoning effort: 'none' | 'low' | 'medium' | 'high' | 'max'. Default 'max' for deepest reasoning on web-panel.",
    )
    panel_thinking_budget: Optional[int] = Field(
        default=None,
        ge=0,
        le=64000,
        description="Panel UI agent thinking budget tokens cap. NULL = inherits maximum reasoning budget.",
    )
    webbeesmart_thinking_effort: Optional[str] = Field(
        default=None,
        description="Webbee Smart tier reasoning effort ('low' | 'medium' | 'high' | 'max').",
    )
    webbeesmart_thinking_budget: Optional[int] = Field(
        default=None,
        ge=0,
        le=64000,
        description="Webbee Smart tier thinking budget tokens.",
    )
    supersmart_thinking_effort: Optional[str] = Field(
        default=None,
        description="Webbee SuperSmart tier reasoning effort ('low' | 'medium' | 'high' | 'max').",
    )
    supersmart_thinking_budget: Optional[int] = Field(
        default=None,
        ge=0,
        le=64000,
        description="Webbee SuperSmart tier thinking budget tokens.",
    )
    ultrasmart_thinking_effort: Optional[str] = Field(
        default=None,
        description="Webbee UltraSmart tier reasoning effort ('low' | 'medium' | 'high' | 'max'). Default 'max'.",
    )
    ultrasmart_thinking_budget: Optional[int] = Field(
        default=None,
        ge=0,
        le=64000,
        description="Webbee UltraSmart tier thinking budget tokens. Default top reasoning budget.",
    )
    resolve_max_tokens: Optional[int] = Field(
        default=None,
        description=(
            "UNIT: tokens. max_tokens for the Universal Brain reasoning LLM "
            "(purpose=resolve) — the agentic loop behind chat and automations. "
            "Floored at 4096 by the kernel. NULL = inherit the global default."
        ),
    )
    routing_max_tokens: Optional[int] = Field(
        default=None, ge=512, le=32000,
        description=(
            "UNIT: tokens. max_tokens for classifier/routing LLM (every user turn). "
            "Default 4096 (was structured_gen 1024 — truncated 6+ step chain JSON). "
            "Raise to 8000+ for reliable 10-step chain planning. Reads at "
            "hub/intent_classifier.py:_call_structured_gen via purpose=routing."
        ),
    )
    execution_max_tokens: Optional[int] = Field(
        default=None, ge=512, le=32000,
        description=(
            "UNIT: tokens. max_tokens for extension dispatch LLM (BYOLLM router "
            "inside @chat.function tool routing). Default inherits from "
            "quality_ceiling_tokens. Reads at llm/provider.py purpose=execution."
        ),
    )
    navigate_max_tokens: Optional[int] = Field(
        default=None, ge=512, le=32000,
        description=(
            "UNIT: tokens. max_tokens for hub navigator LLM (offer/clarify "
            "follow-up prose). Default inherits from quality_ceiling_tokens. "
            "Reads at llm/provider.py purpose=navigate."
        ),
    )
    chain_narrative_max_tokens: Optional[int] = Field(
        default=None, ge=512, le=32000,
        description=(
            "UNIT: tokens. max_tokens for chain narrator LLM (multi-step "
            "result rendering). Default 8000 (Sprint 2 fix #12 — long mail "
            "body markdown). Reads at hub/chain_renderer.py purpose=chain_narrative."
        ),
    )
    conversational_max_tokens: Optional[int] = Field(
        default=None, ge=512, le=32000,
        description=(
            "UNIT: tokens. max_tokens for conversational LLM (chitchat / "
            "empty-apps fallback). Default 4096. Reads at "
            "hub/conversational.py purpose=conversational."
        ),
    )
    step_reclassify_max_tokens: Optional[int] = Field(
        default=None, ge=2048, le=32000,
        description=(
            "UNIT: tokens. max_tokens for Two-Phase Sprint 1 per-step "
            "re-classifier LLM (Sonnet) that binds args from prior step "
            "data. Default 8000 (Sprint 2 fix #20 — long mail.body markdown "
            "synthesis from web-tools 3-5KB JSON). Reads at "
            "hub/step_classifier.py:_call_provider."
        ),
    )
    chain_arg_refs_max_tokens: Optional[int] = Field(
        default=None, ge=512, le=16000,
        description=(
            "UNIT: tokens. max_tokens for chain $REF formatter LLM (BUG-M "
            "JSON-dict → markdown narration for content-shaped fields like "
            "mail.body, notes.content_text). Default 2000. Reads at "
            "orchestration/chain_arg_refs.py:format_complex_content_fields_async."
        ),
    )
    semantic_verifier_max_tokens: Optional[int] = Field(
        default=None, ge=64, le=2048,
        description=(
            "UNIT: tokens. max_tokens for semantic verifier LLM (post-action "
            "yes/no schema-validity check). Default 128 (binary answer). "
            "Reads at safety/semantic_verifier.py:191."
        ),
    )
    action_narrator_max_tokens: Optional[int] = Field(
        default=None, ge=256, le=16000,
        description=(
            "UNIT: tokens. max_tokens for action data narrator LLM (was env "
            "IMPERAL_ACTION_NARRATOR_MAX_TOKENS). Default 1024. Reads at "
            "workflows/action_data_narrator.py:42."
        ),
    )

    # ── Default user limits (admin sets tenant baseline; users can override) ──
    default_max_response_tokens: Optional[int] = Field(
        default=None, ge=256, le=32000,
        description=(
            "UNIT: tokens. Default max_tokens for chat narration in new "
            "user accounts. Default 1024. Higher = longer detailed answers, "
            "more cost per response. Reads at kctx.max_response_tokens."
        ),
    )
    default_max_tool_rounds: Optional[int] = Field(
        default=None, ge=1, le=100,
        description=(
            "UNIT: count. How many sequential tool-call rounds the SDK chat "
            "handler may execute per turn (chain depth ceiling). Default 10. "
            "Higher = deeper auto-iteration, more cost. Reads at SDK "
            "chat/handler.py:252."
        ),
    )
    default_routing_context: Optional[int] = Field(
        default=None, ge=4, le=200,
        description=(
            "UNIT: turns. How many recent conversation turns the classifier "
            "LLM (Haiku, every turn) sees for context. Default 20. Higher = "
            "better anaphora resolution, more tokens. Reads at "
            "kctx.routing_context."
        ),
    )
    default_kav_max_retries: Optional[int] = Field(
        default=None, ge=0, le=50,
        description=(
            "UNIT: retries. How many times KAV (Kernel Action Validator) "
            "retries a tool call before reporting fail. Default 2. Higher = "
            "more resilient on transient errors, slower failure surface. "
            "Reads at kctx.kav_max_retries."
        ),
    )
    default_confirmation_enabled: Optional[bool] = Field(
        default=None,
        description=(
            "UNIT: boolean. Whether new users get write/destructive 2-step "
            "confirmation cards by default. Default false (admin tenants "
            "typically opt in via Settings). Reads at kctx.confirmation_enabled."
        ),
    )

    # ── Phase 16 NEW (wired previously-orphan System tab knobs) ──
    narrator_structured_data_chars: Optional[int] = Field(
        default=None, ge=1000, le=200000,
        description=(
            "UNIT: characters. Cap on JSON-serialized ActionResult.data shown "
            "to single-step narrator. Default 8000. Higher = narrator sees more "
            "raw tool data, can enumerate more items (e.g. show all 50 emails "
            "instead of first 5 + placeholders). Reads at "
            "chain_renderer.py:_synth_chain_prose."
        ),
    )
    default_max_result_tokens: Optional[int] = Field(
        default=None, ge=500, le=200000,
        description=(
            "UNIT: tokens. Cap on per-tool response/output text shown to "
            "narrator prose block (distinct from cross-step context cap and "
            "JSON data cap). Default 3000 tokens. Higher = narrator sees "
            "more verbose tool outputs."
        ),
    )
    list_truncate_items: Optional[int] = Field(
        default=None, ge=5, le=1000,
        description=(
            "UNIT: count. Max items rendered when $REF resolver shows a "
            "list as markdown bullets/table rows. Default 50. Higher = "
            "longer tables in chat, more output tokens. Reads at "
            "chain_arg_refs.py:_md_target_list."
        ),
    )
    classifier_fact_ledger_window: Optional[int] = Field(
        default=None, ge=1, le=200,
        description=(
            "UNIT: turns. How many recent assistant turns get their "
            "data_facts_json (FACTS:) rendered into the classifier prompt "
            "for cross-turn anaphora resolution. Default 20 (was hardcoded "
            "5). Higher = better long-conversation memory ('which emails did I "
            "send a couple turns ago'), more classifier tokens per call. "
            "Cap mirrors SessionMemory.MAX_TURNS=50 with headroom. Reads at "
            "hub/classifier/input_builder.py:build_classifier_input."
        ),
    )
    chain_max_refs_per_args: Optional[int] = Field(
        default=None, ge=1, le=200,
        description=(
            "UNIT: count. Federal I-REF-CAP-PER-ARGS (2026-05-28). Max "
            "$REF tokens allowed inside a single ActionPlan.args payload. "
            "Default 20. resolve_arg_refs counts $REF substrings in the "
            "JSON-serialised args BEFORE the resolver loop; exceeding the "
            "cap returns REF_COUNT_EXCEEDS_CAP failure (caller aborts via "
            "UNRESOLVED_REFS). Anti-spam guard against runaway $REF blobs. "
            "Reads at orchestration/chain_arg_refs.py:resolve_arg_refs."
        ),
    )
    cross_turn_max_refs: Optional[int] = Field(
        default=None, ge=1, le=50,
        description=(
            "UNIT: turns. Federal I-REF-CAP-CROSS-TURN (2026-05-28). Max "
            "depth of cross-turn $REF lookup ($REF:prior_turn[-N].<app>...) "
            "against SessionMemory.turns. Default 5 (= legacy "
            "_CROSS_TURN_MAX_BACK). Lower = tighter context isolation; "
            "higher = deeper conversation memory for refs. Bound applied "
            "BEFORE len(SM) check, so admin tightening fires even on "
            "long histories. Reads at orchestration/chain_arg_refs.py:"
            "_resolve_explicit_cross_turn."
        ),
    )
    classifier_data_facts_chars: Optional[int] = Field(
        default=None, ge=200, le=200000,
        description=(
            "UNIT: characters. Federal I-NO-HARDCODED-DIGEST-CAPS (2026-05-29). "
            "Per-tool-call cap on the classifier-facing data_facts_json stored "
            "in each SessionMemory turn digest (was hardcoded 1500). This is "
            "what the classifier SEES of a prior tool result in the FACTS "
            "section. Higher = classifier sees more of large lists/results for "
            "cross-turn references, more classifier tokens. Reads at "
            "core/session_memory.py:build_turn_digest_from_er."
        ),
    )
    cross_turn_facts_full_cap_bytes: Optional[int] = Field(
        default=None, ge=1000, le=2000000,
        description=(
            "UNIT: bytes. Federal I-NO-HARDCODED-DIGEST-CAPS (2026-05-29). "
            "Cap on the UNTRUNCATED data_facts_full_json stored per tool call "
            "(was hardcoded 50000 / 50KB). This is the source the cross-turn "
            "$REF resolver pipes into note/email content. Higher = larger "
            "prior results (long task lists, reports) can be put verbatim into "
            "a note or email; payloads over the cap are dropped and the "
            "resolver returns cross_turn_data_exceeds_cap. Reads at "
            "core/session_memory.py:build_turn_digest_from_er."
        ),
    )
    classifier_turn_facts_agg_chars: Optional[int] = Field(
        default=None, ge=300, le=500000,
        description=(
            "UNIT: characters. Federal I-NO-HARDCODED-DIGEST-CAPS (2026-05-29). "
            "Per-TURN aggregate cap on total data_facts_json across all tool "
            "calls in one turn (was hardcoded 3000). Binding constraint for "
            "multi-tool turns — re-trims pro-rata when exceeded. Raise together "
            "with classifier_data_facts_chars for large-context work. Reads at "
            "core/session_memory.py:build_turn_digest_from_er."
        ),
    )
    quality_ceiling_tokens: Optional[int] = Field(
        default=None, ge=1024, le=500000,
        description=(
            "UNIT: tokens. Federal hard cap on max_tokens for ANY LLM call "
            "regardless of per-purpose setting. Default 50000. Protects "
            "against cost runaway. Reads at llm/provider.py:create_message."
        ),
    )
    string_truncate_chars: Optional[int] = Field(
        default=None, ge=200, le=50000,
        description=(
            "UNIT: characters. Cap on message/response preview length stored "
            "in SessionMemory turn digest (was hardcoded 1500). Default 1500. "
            "Higher = richer history context but more Redis storage. Reads at "
            "core/session_memory.py:_truncate_preview."
        ),
    )

    # ── Webbee Code coding-thread retention (I-CODING-THREAD-COMPACTION-ADMIN-TUNABLE,
    # 2026-07-31) -- Snapshot-First mechanical retention (I-ZERO-LLM-COMPACTION-LAG).
    coding_thread_window_budget_chars: Optional[int] = Field(
        default=None, ge=20_000, le=2_000_000,
        description=(
            "UNIT: characters. Active thread history budget before older spans stream "
            "to snapshot archive. Default 250000. Lower = streams earlier (leaner active "
            "window, faster turns); higher = keeps more verbatim history in the live active thread. "
            "Reads at core/coding_thread.py:THREAD_WINDOW_BUDGET_CHARS via activities/coding_thread.py."
        ),
    )
    # ── Progress control of a long run (spec v1 §K): the kernel reads these six from this store
    # (core/progress_facts.py ADMIN_FIELDS via get_admin_llm_config_field). Blank = the kernel's own value; a value
    # is bounded exactly as the kernel bounds it (ProgressParams.from_values), so the panel never accepts a number
    # the kernel would silently change.
    lyapunov_exploration_steps: Optional[int] = Field(
        default=None, ge=2,
        description="UNIT: steps. How long exploration may run before it must pay off. Blank = twice the turn's own "
                    "step cap (the kernel derives it per turn).")
    lyapunov_change_credit: Optional[float] = Field(
        default=None, ge=0.0, le=0.9,
        description="Share of the remaining gap a verified change closes. Blank = the kernel's value.")
    lyapunov_drift_rate: Optional[float] = Field(
        default=None, ge=0.01, le=0.9,
        description="How fast drift grows over wasted steps. Blank = the kernel's value (drift reaches ~2/3 after "
                    "one window of wasted steps).")
    lyapunov_window_steps: Optional[int] = Field(
        default=None, ge=2,
        description="UNIT: steps. The loop window the run is judged over. Blank = the kernel's value.")
    lyapunov_runaway_turns: Optional[int] = Field(
        default=None, ge=1,
        description="UNIT: turns. Turns without proven progress before a long run parks. Blank = the kernel's value.")
    lyapunov_max_turns: Optional[int] = Field(
        default=None, ge=1,
        description="UNIT: turns. The hard cap on a long run's turns. Blank = the kernel's value.")
    coding_thread_keep_recent: Optional[int] = Field(
        default=None, ge=4, le=200,
        description=(
            "UNIT: messages. How many of the MOST RECENT messages always survive "
            "verbatim in the live window (never archived). Default 20. Higher = "
            "more recent context stays exact, more chars per step; lower = "
            "tighter recent window. Reads at core/coding_thread.py:THREAD_KEEP_RECENT."
        ),
    )
    coding_thread_input_cap: Optional[int] = Field(
        default=None, ge=5_000, le=500_000,
        description=(
            "UNIT: characters. Max serialized size of the OLDEST span folded into "
            "ONE digest LLM call (progressive folding -- a huge backlog folds over "
            "several rounds, never one giant unbounded call). Default 120000. "
            "Higher = fewer rounds needed but a heavier/slower single fold call. "
            "Reads at core/coding_thread.py:COMPACT_INPUT_CHAR_CAP."
        ),
    )
    coding_thread_max_rounds: Optional[int] = Field(
        default=None, ge=1, le=30,
        description=(
            "UNIT: rounds. Max fold rounds ONE compact_coding_thread activity call "
            "may run (catch-up folding: keeps compacting until under budget or this "
            "cap). Kernel default 12. Higher = a badly-behind thread converges fully "
            "in one call; lower = spreads catch-up over more activity invocations. "
            "Reads at activities/coding_thread.py:_COMPACT_MAX_ROUNDS."
        ),
    )
    # le raised 16000 -> 65536 (2026-08-18): the kernel's own constant is
    # 24576, so the OLD ceiling made the real running value impossible to
    # enter -- a panel bound that silently contradicted the kernel.
    # ORPHAN READER FIX (2026-08-18): the 7th coding-thread knob. Its six
    # sisters all got a panel field when the section shipped; this one was
    # missed, so the retry cap stayed frozen at the kernel literal while the
    # base cap next to it was tunable -- the exact asymmetry that makes a
    # "raise the fold budget" change behave unpredictably.

    # ── Docs knowledge retrieval (2026-08-18) ────────────────────────────────
    # ORPHAN READER FIX: the kernel has read this knob since the knowledge
    # subsystem shipped (activities/knowledge.py:131 via
    # get_admin_llm_config_field) but NO panel field ever wrote it, so the
    # hardcoded fallback (_DEFAULT_PICK_MAX_TOKENS = 200) was the only value
    # search_docs ever ran with -- unreachable from the panel entirely.
    #
    # WHY 200 BREAKS IT (measured live, 2026-08-18): the Stage-1 "which doc
    # sections answer this?" router runs on purpose="routing", currently a
    # REASONING model (gpt-5-mini). Reasoning tokens count against max_tokens,
    # so when they consume the whole 200-token budget the reply carries NO text
    # block at all: content=[], stop_reason='end_turn', no exception, nothing
    # logged. _pick_llm returns "" -> parse_picked_ids -> [] -> the activity
    # returns None -> the brain is told "no documentation found" while the
    # section exists. 12 identical probes for "Webbee Code": 9 OK, 3 empty
    # (out_tokens exactly 200 on every failure) == ~25% silent blindness.
    knowledge_pick_max_tokens: Optional[int] = Field(
        default=None, ge=200, le=8000,
        description=(
            "UNIT: tokens. max_tokens for the Stage-1 docs ROUTER LLM that "
            "picks which documentation sections answer a question "
            "(search_docs). Kernel fallback when unset: 200 -- too small for "
            "a reasoning model, whose thinking tokens then eat the whole "
            "budget and the reply arrives with an EMPTY text block (measured "
            "~25% of calls -> 'no documentation found' on docs that exist). "
            "Recommended 1500. Reads at activities/knowledge.py:_pick_llm."
        ),
    )
    chat_max_input_chars: Optional[int] = Field(
        default=None, ge=1024, le=200000,
        description=(
            "UNIT: characters. Maximum length of an incoming user chat message "
            "accepted by the chat ingress and kernel turn dispatcher. "
            "Default 32768 (raised from legacy 8192). Reads at "
            "imperal-auth-gateway app/chat/router.py and kernel turn ingress."
        ),
    )
    max_micro_context_bytes: Optional[int] = Field(
        default=None, ge=2048, le=256000,
        description=(
            "UNIT: bytes. Maximum micro-step context payload budget in "
            "TenantVaultTurnBridge. Kernel fallback when unset: 32768. "
            "Reads at workflows/tenant_vault_turn_bridge.py:MAX_MICRO_CONTEXT_BYTES."
        ),
    )

    # ── Per-purpose AI params (LCU-4, 2026-04-30) — empty string = inherit
    purpose_code_temperature: str = Field(default="", description="Per-purpose temperature for code (coding brain; blank = inherit)")
    purpose_code_top_p: str = Field(default="", description="Per-purpose top_p for code")
    purpose_code_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for code")
    purpose_code_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for code")
    purpose_resolve_temperature: str = Field(default="", description="Per-purpose temperature for resolve (Universal Brain reasoning tier; blank = inherit)")
    purpose_resolve_top_p: str = Field(default="", description="Per-purpose top_p for resolve")
    purpose_resolve_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for resolve")
    purpose_resolve_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for resolve")
    purpose_routing_temperature: str = Field(default="", description="Per-purpose temperature for routing (blank = inherit)")
    purpose_routing_top_p: str = Field(default="", description="Per-purpose top_p for routing")
    purpose_routing_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for routing")
    purpose_routing_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for routing")
    purpose_execution_temperature: str = Field(default="", description="Per-purpose temperature for execution")
    purpose_execution_top_p: str = Field(default="", description="Per-purpose top_p for execution")
    purpose_execution_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for execution")
    purpose_execution_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for execution")
    purpose_navigate_temperature: str = Field(default="", description="Per-purpose temperature for navigate")
    purpose_navigate_top_p: str = Field(default="", description="Per-purpose top_p for navigate")
    purpose_navigate_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for navigate")
    purpose_navigate_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for navigate")
    purpose_chain_narrative_temperature: str = Field(default="", description="Per-purpose temperature for chain_narrative")
    purpose_chain_narrative_top_p: str = Field(default="", description="Per-purpose top_p for chain_narrative")
    purpose_chain_narrative_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for chain_narrative")
    purpose_chain_narrative_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for chain_narrative")
    purpose_judge_temperature: str = Field(default="", description="Per-purpose temperature for judge")
    purpose_judge_top_p: str = Field(default="", description="Per-purpose top_p for judge")
    purpose_judge_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for judge")
    purpose_judge_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for judge")
    purpose_entry_temperature: str = Field(default="", description="Per-purpose temperature for the entry judge")
    purpose_entry_top_p: str = Field(default="", description="Per-purpose top_p for the entry judge")
    purpose_entry_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for the entry judge")
    purpose_entry_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for the entry judge")
    purpose_voice_guide_temperature: str = Field(default="", title="Webbee Live Voice Temperature", description="Per-purpose temperature for Webbee Live Voice")
    purpose_voice_guide_top_p: str = Field(default="", title="Webbee Live Voice Top P", description="Per-purpose top_p for Webbee Live Voice")
    purpose_voice_guide_presence_penalty: str = Field(default="", title="Webbee Live Voice Presence Penalty", description="Per-purpose presence_penalty for Webbee Live Voice")
    purpose_voice_guide_frequency_penalty: str = Field(default="", title="Webbee Live Voice Frequency Penalty", description="Per-purpose frequency_penalty for Webbee Live Voice")
    # Federalization 2026-05-19 — per-purpose AI params for new purposes
    purpose_conversational_temperature: str = Field(default="", description="Per-purpose temperature for conversational (chitchat)")
    purpose_conversational_top_p: str = Field(default="", description="Per-purpose top_p for conversational")
    purpose_conversational_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for conversational")
    purpose_conversational_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for conversational")
    purpose_step_reclassify_temperature: str = Field(default="", description="Per-purpose temperature for step_reclassify (Two-Phase Sprint 1)")
    purpose_step_reclassify_top_p: str = Field(default="", description="Per-purpose top_p for step_reclassify")
    purpose_step_reclassify_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for step_reclassify")
    purpose_step_reclassify_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for step_reclassify")
    purpose_tool_picker_temperature: str = Field(default="", description="Per-purpose temperature for tool_picker (chain disambiguation)")
    purpose_tool_picker_top_p: str = Field(default="", description="Per-purpose top_p for tool_picker")
    purpose_tool_picker_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for tool_picker")
    purpose_tool_picker_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for tool_picker")
    purpose_action_narrator_temperature: str = Field(default="", description="Per-purpose temperature for action_narrator (post-tool prose)")
    purpose_action_narrator_top_p: str = Field(default="", description="Per-purpose top_p for action_narrator")
    purpose_action_narrator_presence_penalty: str = Field(default="", description="Per-purpose presence_penalty for action_narrator")
    purpose_action_narrator_frequency_penalty: str = Field(default="", description="Per-purpose frequency_penalty for action_narrator")


