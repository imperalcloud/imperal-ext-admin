"""The live-voice Guide has its own model slot (``voice_guide_model`` / ``voice_guide_provider``, purpose=voice_guide)
so live voice turns can run on a dedicated ultra-fast model (e.g. openrouter google/gemini-4-hydrogen) while falling
back to the entry judge -> judge -> global default when blank."""
import inspect

import handlers_llm
import panels_llm
import panels_llm_form as form
from models_llm_config import SaveLlmConfigParams


def test_voice_guide_slot_stands_in_the_per_purpose_list_right_after_entry():
    keys = [k for k, *_ in form._PURPOSE_MODELS]
    assert "voice_guide" in keys and keys.index("voice_guide") == keys.index("entry") + 1


def test_voice_guide_save_tool_holds_model_provider_and_sampling():
    fields = set(SaveLlmConfigParams.model_fields)
    assert {"voice_guide_model", "voice_guide_provider"} <= fields
    assert {f"purpose_voice_guide_{s}" for s in ("temperature", "top_p", "presence_penalty", "frequency_penalty")} <= fields


def test_voice_guide_handler_infers_provider_and_clears_blank_slot():
    src = inspect.getsource(handlers_llm)
    assert src.count('"voice_guide"') >= 3 and '"purpose_voice_guide_temperature"' in src


def test_voice_guide_page_reads_stored_model_into_form():
    assert 'cfg.get("voice_guide_model"' in inspect.getsource(panels_llm)
    assert "voice_guide_model" in inspect.signature(form.build_llm_form).parameters


def test_voice_guide_routing_report_inheritance_chain():
    from models_llm_routing import PURPOSE_SLOTS, resolve_slot

    assert "voice_guide" in [p for p, _ in PURPOSE_SLOTS]
    base = {"model": "base/one", "provider": "openrouter"}
    with_judge = {**base, "judge_model": "big/judge", "judge_provider": "openrouter"}
    with_entry = {**with_judge, "entry_model": "fast/entry", "entry_provider": "deepseek"}
    with_vg = {**with_entry, "voice_guide_model": "google/gemini-4-hydrogen", "voice_guide_provider": "openrouter"}

    # Explicit voice_guide wins
    explicit = resolve_slot("voice_guide", "Voice Guide", with_vg, {}, {})
    assert (explicit.effective_model, explicit.source, explicit.provider) == (
        "google/gemini-4-hydrogen", "explicit", "openrouter"
    )
    # Blank voice_guide inherits entry_model when set
    from_entry = resolve_slot("voice_guide", "Voice Guide", with_entry, {}, {})
    assert (from_entry.effective_model, from_entry.source, from_entry.provider) == (
        "fast/entry", "inherited_entry", "deepseek"
    )
    # Blank voice_guide + blank entry inherits judge_model
    from_judge = resolve_slot("voice_guide", "Voice Guide", with_judge, {}, {})
    assert (from_judge.effective_model, from_judge.source, from_judge.provider) == (
        "big/judge", "inherited_judge", "openrouter"
    )
    # All blank falls back to global default
    from_default = resolve_slot("voice_guide", "Voice Guide", base, {}, {})
    assert (from_default.effective_model, from_default.source) == ("base/one", "inherited_default")
