"""Admin · Email panel — durable log + per-case template control.

Single source of truth: every read/write goes to the auth-gateway email
endpoints (/v1/internal/email/*); the gateway owns the ONE sender + the
append-only log. Three sub-views switched by the `email_view` kwarg:
  • templates (default) — all cases, enable/disable, open editor
  • edit       — subject/body override + enabled + send-test for ONE case
  • log        — filterable durable log (every send attempt, never deleted)
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from imperal_sdk import ui

from app import _gw_request

log = logging.getLogger("admin")

_STATUS_COLORS = {
    "sent": "green",
    "failed": "red",
    "skipped_disabled": "gray",
    "skipped_dedup": "blue",
    "skipped_routing": "gray",
}


def _label(case: str) -> str:
    return (case or "").replace("_", " ").title()


def _rel_time(ts) -> str:
    if not ts:
        return "—"
    try:
        then = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        diff = datetime.now(timezone.utc) - then
        m = int(diff.total_seconds() // 60)
        if m < 1:
            return "now"
        if m < 60:
            return f"{m}m ago"
        if m < 1440:
            return f"{m // 60}h ago"
        if m < 43200:
            return f"{m // 1440}d ago"
        return then.strftime("%Y-%m-%d")
    except Exception:
        return str(ts)[:19]


def _nav(active_view: str) -> object:
    def _btn(view, label):
        return ui.Button(label=label,
                         variant="primary" if view == active_view else "ghost",
                         on_click=ui.Call("__panel__tools", section="email", email_view=view))
    return ui.Stack(direction="h", gap=1, children=[_btn("templates", "Templates"), _btn("log", "Log")])


async def _fetch(path: str):
    return await _gw_request("GET", path)


# ── Who receives, and the variants of a letter ───────────────────

_LANG_NAMES = {"en": "English", "ru": "Русский", "de": "Deutsch", "es": "Español", "fr": "Français",
               "it": "Italiano", "pt": "Português", "uk": "Українська", "pl": "Polski", "tr": "Türkçe",
               "zh": "中文", "ja": "日本語", "ko": "한국어", "ar": "العربية", "he": "עברית"}


def routing_summary(rule: dict) -> str:
    """PURE. Who receives an event's letters, in words."""
    who = (["the customer"] if rule.get("customer", True) else []) + (["all admins"] if rule.get("admins") else [])
    who += list(rule.get("emails") or [])
    return ", ".join(who) or "nobody"


def variant_label(v: dict) -> str:
    """PURE. One template variant in words: 'Customer · Русский · custom'."""
    aud = "Team copy" if v.get("audience") == "team" else "Customer"
    lang = _LANG_NAMES.get(v.get("lang") or "en", (v.get("lang") or "").upper())
    return f"{aud} · {lang} · {'custom' if v.get('has_custom_body') else 'built-in'}"


def _routing_block(case: str, rule: dict) -> object:
    return ui.Section(title=f"Who receives — {routing_summary(rule)}", children=[
        ui.Form(action="email_set_routing", submit_label="Save who receives",
                defaults={"case": case, "customer": bool(rule.get("customer", True)),
                          "admins": bool(rule.get("admins")), "emails": "\n".join(rule.get("emails") or [])},
                children=[
                    ui.Toggle(label="The customer gets their letter", param_name="customer",
                              value=bool(rule.get("customer", True))),
                    ui.Toggle(label="Every admin gets a team copy", param_name="admins", value=bool(rule.get("admins"))),
                    ui.Text("More addresses for the team copy (one per line)", variant="caption"),
                    ui.TextArea(param_name="emails", value="\n".join(rule.get("emails") or []),
                                placeholder="sales@example.com", rows=3),
                ]),
    ])


def _variants_block(case: str, variants: list) -> object:
    buttons = [ui.Button(label=variant_label(v), variant="ghost",
                         on_click=ui.Call("__panel__tools", section="email", email_view="edit", case=v.get("key")))
               for v in variants if v.get("key")]
    have = {v.get("lang") for v in variants}
    more = [ui.Button(label=f"+ {name}", variant="ghost",
                      on_click=ui.Call("__panel__tools", section="email", email_view="edit", case=f"{case}@{code}"))
            for code, name in _LANG_NAMES.items() if code not in have]
    return ui.Section(title="Templates by audience and language", children=[
        ui.Stack(direction="v", gap=1, children=buttons or [ui.Text("—", variant="caption")]),
        ui.Text("Add the customer letter in another language (any language works: ask in the chat for "
                f"'{case}@<code>' if yours is not listed):", variant="caption"),
        ui.Stack(direction="h", gap=1, children=more),
    ])


# ── Templates overview ────────────────────────────────────────────

async def _build_templates() -> object:
    res = await _fetch("/v1/internal/email/templates")
    items = res.get("items", []) if isinstance(res, dict) else []
    if isinstance(res, dict) and "error" in res:
        return ui.Stack(children=[ui.Header("Email", level=3), _nav("templates"),
                                  ui.Alert(title="Gateway error", message=res["error"], type="error")])

    rows = []
    for t in items:
        case = t.get("case", "")
        enabled = bool(t.get("enabled", True))
        has_body = bool(t.get("has_custom_body"))
        custom_subj = bool(t.get("subject") and t.get("subject") != t.get("default_subject"))
        meta = "custom" if (has_body or custom_subj) else "default"
        expanded = [
            ui.KeyValue(items=[
                {"key": "Subject", "value": t.get("subject") or t.get("default_subject") or "—"},
                {"key": "Custom body", "value": "yes" if has_body else "no (built-in default)"},
                {"key": "Last edit", "value": (f"{t.get('updated_by') or '—'} · {_rel_time(t.get('updated_at'))}"
                                                if t.get("updated_at") else "never")},
            ], columns=1),
            ui.Stack(direction="h", gap=2, children=[
                ui.Button(label="Edit template", icon="Pencil", variant="secondary",
                          on_click=ui.Call("__panel__tools", section="email", email_view="edit", case=case)),
                ui.Button(label=("Disable" if enabled else "Enable"),
                          icon=("BellOff" if enabled else "Bell"),
                          variant=("ghost" if enabled else "primary"),
                          on_click=ui.Call("email_toggle_case", case=case, enabled=(not enabled))),
            ]),
            _routing_block(case, t.get("routing") or {}),
            _variants_block(case, t.get("variants") or []),
        ]
        rows.append(ui.ListItem(
            id=case,
            title=_label(case),
            subtitle=t.get("description") or "",
            badge=ui.Badge("Enabled" if enabled else "Disabled", color="green" if enabled else "red"),
            meta=meta,
            expandable=True,
            expanded_content=expanded,
        ))

    return ui.Stack(gap=2, children=[
        ui.Header("Email", level=3),
        _nav("templates"),
        ui.Text(f"{len(items)} cases · one centralized sender · durable log never deleted", variant="caption"),
        ui.List(items=rows, searchable=True),
    ])


# ── Per-case editor ───────────────────────────────────────────────

async def _build_edit(case: str) -> object:
    if not case:
        return await _build_templates()
    t = await _fetch(f"/v1/internal/email/templates/{case}")
    if isinstance(t, dict) and "error" in t:
        return ui.Stack(children=[ui.Header(f"Edit: {_label(case)}", level=3),
                                  ui.Button(label="← Back", variant="ghost",
                                            on_click=ui.Call("__panel__tools", section="email", email_view="templates")),
                                  ui.Alert(title="Not found", message=t["error"], type="error")])

    default_subject = t.get("default_subject") or ""
    return ui.Stack(gap=2, children=[
        ui.Stack(direction="h", gap=2, children=[
            ui.Button(label="← Templates", variant="ghost",
                      on_click=ui.Call("__panel__tools", section="email", email_view="templates")),
            ui.Header(f"Edit: {_label(case)}", level=3),
            ui.Badge("Enabled" if t.get("enabled", True) else "Disabled",
                     color="green" if t.get("enabled", True) else "red"),
        ]),
        ui.Text(t.get("description") or "", variant="caption"),
        ui.Alert(title="How overrides work",
                 message="Leave a field blank to use the branded built-in default. "
                         "Placeholders like {plan}, {name}, {renews}, {days_left}, {last4} are filled at send time.",
                 type="info"),
        ui.Section(title="Built-in default — what a blank field sends", children=[
            ui.KeyValue(items=[{"key": "Default subject", "value": default_subject or "—"}], columns=1),
            ui.Code(content=(t.get("default_text_preview") or "(no preview available)"), language="text"),
        ]),
        ui.Form(action="email_save_template", submit_label="Save template",
                defaults={"case": case,
                          "subject": t.get("subject") or "",
                          "html_body": t.get("html_body") or "",
                          "text_body": t.get("text_body") or "",
                          "enabled": bool(t.get("enabled", True))},
                children=[
                    ui.Section(title="Template", children=[
                        ui.Text(f"Subject (blank = default: “{default_subject}”)", variant="caption"),
                        ui.Input(param_name="subject", value=t.get("subject") or "", placeholder=default_subject),
                        ui.Text("HTML body (blank = built-in branded template)", variant="caption"),
                        ui.TextArea(param_name="html_body", value=t.get("html_body") or "",
                                    placeholder="(blank = use the built-in default)", rows=10),
                        ui.Text("Plain-text body (blank = built-in default)", variant="caption"),
                        ui.TextArea(param_name="text_body", value=t.get("text_body") or "",
                                    placeholder="(blank = use the built-in default)", rows=4),
                        ui.Toggle(label="Enabled — send this email", param_name="enabled",
                                  value=bool(t.get("enabled", True))),
                    ]),
                ]),
        ui.Divider(),
        ui.Header("Send a test", level=4),
        ui.Form(action="email_send_test", submit_label="Send test", defaults={"case": case}, children=[
            ui.Text("Sends this case with sample data; appears in the log.", variant="caption"),
            ui.Input(param_name="to", placeholder="you@example.com"),
        ]),
    ])


# ── Durable log ───────────────────────────────────────────────────

async def _build_log(kwargs: dict) -> object:
    case_filter = kwargs.get("email_case", "")
    status_filter = kwargs.get("email_status", "")

    tpls = await _fetch("/v1/internal/email/templates")
    cases = [t.get("case", "") for t in (tpls.get("items", []) if isinstance(tpls, dict) else [])]

    try:
        offset = max(0, int(kwargs.get("email_offset", 0)))
    except (TypeError, ValueError):
        offset = 0
    _PAGE = 200
    q = []
    if case_filter:
        q.append(f"case={case_filter}")
    if status_filter:
        q.append(f"status={status_filter}")
    q.append(f"limit={_PAGE}")
    q.append(f"offset={offset}")
    res = await _fetch("/v1/internal/email/log?" + "&".join(q))
    entries = res.get("items", []) if isinstance(res, dict) else []
    more = len(entries) == _PAGE

    # Changing a filter resets to page 1 (email_offset=0).
    filter_bar = ui.Stack(direction="h", gap=2, children=[
        ui.Select(param_name="email_case", value=case_filter,
                  options=[{"value": "", "label": "All cases"}] + [{"value": c, "label": _label(c)} for c in cases],
                  on_change=ui.Call("__panel__tools", section="email", email_view="log", email_status=status_filter, email_offset=0)),
        ui.Select(param_name="email_status", value=status_filter,
                  options=[{"value": "", "label": "All statuses"}] + [
                      {"value": s, "label": s} for s in ("sent", "failed", "skipped_disabled", "skipped_dedup")],
                  on_change=ui.Call("__panel__tools", section="email", email_view="log", email_case=case_filter, email_offset=0)),
    ])

    def _pager():
        btns = []
        if offset > 0:
            btns.append(ui.Button(label="← Newer", variant="ghost",
                        on_click=ui.Call("__panel__tools", section="email", email_view="log",
                                         email_case=case_filter, email_status=status_filter,
                                         email_offset=max(0, offset - _PAGE))))
        if more:
            btns.append(ui.Button(label="Older →", variant="ghost",
                        on_click=ui.Call("__panel__tools", section="email", email_view="log",
                                         email_case=case_filter, email_status=status_filter,
                                         email_offset=offset + _PAGE)))
        return ui.Stack(direction="h", gap=2, children=btns) if btns else ui.Text("", variant="caption")

    if isinstance(res, dict) and "error" in res:
        return ui.Stack(gap=2, children=[ui.Header("Email", level=3), _nav("log"), filter_bar,
                                         ui.Alert(title="Gateway error", message=res["error"], type="error")])
    if not entries:
        msg = "No more entries — you've reached the end." if offset > 0 else "No email log entries match."
        return ui.Stack(gap=2, children=[ui.Header("Email", level=3), _nav("log"), filter_bar,
                                         ui.Empty(message=msg, icon="Mail"), _pager()])

    rows = []
    for e in entries:
        status = e.get("status", "")
        rows.append(ui.ListItem(
            id=str(e.get("id", "")),
            title=_label(e.get("case", "")),
            subtitle=e.get("to_email", "") or "—",
            badge=ui.Badge(status or "?", color=_STATUS_COLORS.get(status, "gray")),
            meta=_rel_time(e.get("created_at")),
            expandable=True,
            expanded_content=[ui.KeyValue(items=[
                {"key": "Sent at", "value": str(e.get("created_at") or "—")},
                {"key": "Recipient", "value": e.get("to_email") or "—"},
                {"key": "User", "value": e.get("user_id") or "—"},
                {"key": "Subject", "value": e.get("subject") or "—"},
                {"key": "Provider msg id", "value": e.get("provider_message_id") or "—"},
                {"key": "Dedup key", "value": e.get("dedup_key") or "—"},
                {"key": "Tag", "value": e.get("tag") or "—"},
                {"key": "Error", "value": e.get("error") or "—"},
            ], columns=1)],
        ))

    caption = (f"showing {offset + 1}–{offset + len(entries)} (newest first)"
               + ("  ·  more older entries below" if more else "  ·  end of log"))
    return ui.Stack(gap=2, children=[
        ui.Header("Email", level=3),
        _nav("log"),
        filter_bar,
        ui.Text(caption, variant="caption"),
        ui.List(items=rows, searchable=True),
        _pager(),
    ])


# ── Entry point ───────────────────────────────────────────────────

async def build_email(ctx, **kwargs) -> object:
    view = kwargs.get("email_view", "templates")
    try:
        if view == "log":
            return await _build_log(kwargs)
        if view == "edit":
            return await _build_edit(kwargs.get("case", ""))
        return await _build_templates()
    except Exception as e:
        log.error("build_email view=%s error=%s", view, e)
        return ui.Alert(title="Error loading Email", message=str(e), type="error")
