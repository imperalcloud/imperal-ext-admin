"""Admin v5.9.1 · Platform administration for Imperal Cloud."""
from __future__ import annotations

import sys, os
_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _dir)
# Force re-import of every admin module on each load — otherwise the validator's
# double-load pass (used by the Dev Portal's `validate_extension_deep.py`) sees
# cached @chat.function decorators bound to a stale ChatExtension, and the new
# Extension's `_chat_extensions[*]._functions` is missing those entries, which
# surfaces as a spurious "In manifest but not code" drift warning. Wildcard
# match keeps the clearing list automatically in sync with new modules.
for _m in [k for k in list(sys.modules) if k == "app" or k.startswith(("handlers_", "panels_", "models_", "skeleton"))]:
    del sys.modules[_m]
for _m in ("handlers", "panels", "view_specs", "skeleton"):
    sys.modules.pop(_m, None)

from app import ext, chat  # noqa: F401

import handlers_users          # noqa: F401
import handlers_bulk           # noqa: F401  # Bulk user ops: deactivate/activate, credit, reset — many users, one call
import handlers_roles          # noqa: F401
import handlers_rbac           # noqa: F401
import handlers_extensions     # noqa: F401
import handlers_ext_settings   # noqa: F401
import handlers_system         # noqa: F401
import handlers_proactivity    # noqa: F401  # Webbee's proactivity: tenant default, per-user switch, the admin's lock
import handlers_llm            # noqa: F401
import handlers_pricing        # noqa: F401  # Sprint 4 LLM rate CRUD
import panels_pricing          # noqa: F401  # Sprint 4 LLM Pricing panel
import handlers_system_pricing  # noqa: F401  # System Pricing: fee + credit-rate write handlers
import handlers_spend_limits    # noqa: F401  # the owner's spend limit ceiling (billing spec I.2, 2026-12-12)
import panels_system_pricing    # noqa: F401  # System Pricing panel
import handlers_voice          # noqa: F401  # Voice: pricing/master/role-access handlers
import panels_voice            # noqa: F401  # Voice panel
import handlers_image          # noqa: F401  # Image Generation: provider/model/pricing/master handlers
import panels_image            # noqa: F401  # Image Generation panel
import handlers_voice_gen      # noqa: F401  # Voice Generation: provider/model/voice/pricing/master handlers
import panels_voice_gen        # noqa: F401  # Voice Generation panel
import handlers_billing        # noqa: F401
import handlers_plans          # noqa: F401  # Full plan CRUD (price, credits, storage, caps, rollover, public/active)
import handlers_billing_mode   # noqa: F401  # Manual billing control: HOW/WHEN a customer pays (card|manual|free, contract amount)
import handlers_payment        # noqa: F401
import handlers_developer      # noqa: F401
import handlers_admin_reads    # noqa: F401  # Webbee read-gaps: payments/cards/limits/agencies/pending-apps/pending-payouts
import handlers_user_search    # noqa: F401  # Find a person by id/email/name/company/role/country/status
import handlers_user_profile_360  # noqa: F401  # Full 360° user profile + per-user audit activity
import handlers_email          # noqa: F401  # Email tab: durable log + per-case template control + test send
import handlers_model_governance  # noqa: F401  # WHICH model runs per purpose + extension model-pin audit/reset
import handlers_proof_policy   # noqa: F401  # Checks & safety: the answer check level, the call check, timings
import skeleton                # noqa: F401
import panels                  # noqa: F401

from view_specs import register_view_specs  # noqa: E402
register_view_specs(ext)
