"""Canonical Zero-Worker ViewSpec v1 declarations (Master Spec §5.2).

Pure JSON-serializable ViewSpec contracts rendered natively by @imperal/ui-kit/view-spec
(Panel, Webbee Desktop, Webbee Mobile) without invoking a Python worker per click.
"""
from __future__ import annotations

from typing import Any

VIEW_SPECS: list[dict[str, Any]] = [
    {
        "schema_version": 1,
        "view_id": "admin_sidebar",
        "title": "Administration",
        "subtitle": "Platform stats and health",
        "slot": "left",
        "icon": "Shield",
        "layout": "list",
        "source": {
            "kind": "signal",
            "signal_key": "admin.stats",
            "filters": {}
        },
        "columns": [
            {
                "key": "metric",
                "label": "Metric",
                "kind": "text",
                "sortable": False,
                "align": "left"
            },
            {
                "key": "value",
                "label": "Value",
                "kind": "badge",
                "sortable": False,
                "align": "right"
            }
        ],
        "fields": [],
        "actions": [
            {
                "id": "refresh_stats",
                "label": "Refresh",
                "command": "skeleton_refresh_admin_stats",
                "params": {},
                "variant": "secondary",
                "icon": "RefreshCw",
                "destructive": False,
                "scope": "global"
            }
        ],
        "blocks": [],
        "refresh": "on_signal",
        "refresh_signals": [
            "admin.stats"
        ],
        "center_overlay": False,
        "priority": "critical",
        "skeleton": {
            "variant": "list",
            "rows": 5
        }
    },
    {
        "schema_version": 1,
        "view_id": "admin_dashboard",
        "title": "Admin Dashboard",
        "subtitle": "Users, quotas, models, and platform health",
        "slot": "center",
        "icon": "LayoutDashboard",
        "layout": "dashboard",
        "columns": [],
        "fields": [],
        "actions": [],
        "blocks": [
            {
                "id": "users_table",
                "kind": "table",
                "title": "Platform Users",
                "source": {
                    "kind": "command",
                    "command": "list_users",
                    "filters": {},
                    "limit": 50
                },
                "columns": [
                    {
                        "key": "imperal_id",
                        "label": "User ID",
                        "kind": "code",
                        "sortable": False,
                        "align": "left"
                    },
                    {
                        "key": "email",
                        "label": "Email",
                        "kind": "text",
                        "sortable": True,
                        "align": "left"
                    },
                    {
                        "key": "role",
                        "label": "Role",
                        "kind": "badge",
                        "sortable": False,
                        "align": "left"
                    },
                    {
                        "key": "status",
                        "label": "Status",
                        "kind": "badge",
                        "sortable": False,
                        "align": "left"
                    }
                ],
                "fields": [],
                "actions": [
                    {
                        "id": "create_user",
                        "label": "Create User",
                        "command": "create_user",
                        "params": {},
                        "variant": "primary",
                        "icon": "UserPlus",
                        "destructive": False,
                        "scope": "global"
                    },
                    {
                        "id": "update_user",
                        "label": "Edit",
                        "command": "update_user",
                        "params": {},
                        "variant": "secondary",
                        "destructive": False,
                        "scope": "row"
                    },
                    {
                        "id": "deactivate_user",
                        "label": "Deactivate",
                        "command": "deactivate_user",
                        "params": {},
                        "variant": "danger",
                        "confirm": "Deactivate this user?",
                        "destructive": True,
                        "scope": "row"
                    }
                ],
                "priority": "critical",
                "skeleton": {
                    "variant": "table",
                    "rows": 6,
                    "columns": 4
                }
            }
        ],
        "refresh": "on_signal",
        "refresh_signals": [
            "admin.stats"
        ],
        "center_overlay": False,
        "priority": "normal",
        "skeleton": {
            "variant": "table",
            "rows": 6,
            "columns": 4
        }
    }
]


def register_view_specs(ext: Any) -> list[dict[str, Any]]:
    """Register canonical ViewSpec declarations on ``ext`` when the runtime SDK supports ``ext.views``."""
    try:
        from imperal_sdk.view_spec import validate_view_spec
        validated = [validate_view_spec(item) for item in VIEW_SPECS]
        views_map = getattr(ext, "views", None)
        if isinstance(views_map, dict):
            for spec in validated:
                views_map[spec.view_id] = spec
        return [spec.to_manifest() for spec in validated]
    except Exception:
        # Backward-compatible with pre-6.20 SDK worker venvs during rolling upgrades.
        return [dict(item) for item in VIEW_SPECS]
