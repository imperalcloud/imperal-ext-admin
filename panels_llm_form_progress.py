# Copyright (c) 2026 Imperal, Inc., Valentin Scerbacov, and contributors.
# Licensed under the AGPL-3.0 License.
"""Admin · LLM Config · Progress control of a long run (spec v1 §K).

Six settings the kernel reads from the LLM config store (core/progress_facts.py ADMIN_FIELDS). They were read for
months with no field to write them. Each is blank unless the admin set it: blank means the kernel's own value, which
for two of them is derived per turn, so the panel never shows a copy of it.
"""
from __future__ import annotations

from imperal_sdk import ui

# field -> (label, what it does); the bounds live in SaveLlmConfigParams, the kernel's own clamps
PROGRESS_FIELDS: dict[str, tuple[str, str]] = {
    "lyapunov_exploration_steps": ("Exploration steps",
                                   "Steps exploration may take before it must pay off. Blank: twice the turn's step "
                                   "cap. At least 2."),
    "lyapunov_change_credit": ("Credit of a verified change",
                               "Share of the remaining gap one verified change closes. Blank: the kernel's value. "
                               "0 to 0.9."),
    "lyapunov_drift_rate": ("Drift rate",
                            "How fast drift grows over wasted steps. Blank: the kernel's value. 0.01 to 0.9."),
    "lyapunov_window_steps": ("Window (steps)",
                              "The loop window a run is judged over. Blank: the kernel's value. At least 2."),
    "lyapunov_runaway_turns": ("Turns without progress",
                               "Turns with no proven progress before a long run parks. Blank: the kernel's value. "
                               "At least 1."),
    "lyapunov_max_turns": ("Turn cap", "The hard cap on a long run's turns. Blank: the kernel's value. At least 1."),
}


def progress_defaults(cfg: dict | None) -> dict:
    """The stored value of each field, or blank: never a number the store does not hold."""
    src = cfg or {}
    return {k: ("" if src.get(k) in (None, "") else src[k]) for k in PROGRESS_FIELDS}


def build_progress_section(defaults: dict):
    children = [ui.Text("How a long run is judged as moving or stuck. Leave a field blank to use the kernel's own "
                        "value. Applies within 60 s (config cache).", variant="caption")]
    for key, (label, what) in PROGRESS_FIELDS.items():
        children += [ui.Text(f"{label}: {what}", variant="caption"),
                     ui.Input(param_name=key, placeholder="kernel's value")]
    return ui.Section(title="Progress control of a long run", collapsible=True, children=children)
