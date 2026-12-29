"""Gmail and Calendar through the MCP servers that Google runs itself.

Which of their tools may be used is decided in `core/tool_policy.py`. A
connection counts as one of them by where it goes, so that the same server added
by its address is held to the same rules.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from core.i18n import t

_APPS = {"google-gmail": "gmail", "google-calendar": "calendar"}
_HOSTS = {
    "gmailmcp.googleapis.com": "gmail",
    "calendarmcp.googleapis.com": "calendar",
}


def google_app(row) -> str:
    """"gmail", "calendar" or "" for any other connection."""
    row = row or {}
    endpoint = str((row.get("metadata") or {}).get("endpoint") or "")
    try:
        host = (urlsplit(endpoint).hostname or "").rstrip(".")
    except ValueError:
        host = ""
    return _HOSTS.get(host) or _APPS.get(str(row.get("app_id") or ""), "")


def lost_message() -> str:
    return t(
        "Google no longer lets JARVIS in. Sign in again under Settings, Plugins, Apps."
    )


def inline_refs(schema: Any) -> Any:
    """Google describes nested arguments with references inside the schema, which
    the argument check does not follow, so they are written out here. One that
    cannot be written out stays, and the check refuses it."""
    if not isinstance(schema, dict):
        return schema
    named = schema.get("$defs") or {}
    budget = [2000]

    def walk(node, depth):
        budget[0] -= 1
        if isinstance(node, list):
            return [walk(item, depth) for item in node]
        if not isinstance(node, dict):
            return node
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            target = named.get(ref[len("#/$defs/") :])
            if isinstance(target, dict) and depth < 8 and budget[0] > 0:
                rest = {k: v for k, v in node.items() if k != "$ref"}
                return walk({**target, **rest}, depth + 1)
        return {k: walk(v, depth) for k, v in node.items() if k != "$defs"}

    return walk(schema, 0)
