"""Verified 56-tool accuracy, latency, domain, and limitations catalog."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_PROFILES_PATH = Path(__file__).resolve().parents[1] / "data" / "tool_profiles.json"


@lru_cache(maxsize=1)
def _load_raw() -> dict[str, Any]:
    return json.loads(_PROFILES_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_tool_profiles() -> tuple[dict[str, Any], ...]:
    """Return all 56 verified tool profiles in canonical model index order."""
    return tuple(_load_raw()["tools"])


@lru_cache(maxsize=1)
def tool_id_order() -> tuple[str, ...]:
    """Return the 56 canonical `<server>/<name>` tool IDs in model order."""
    return tuple(item["tool_id"] for item in load_tool_profiles())


@lru_cache(maxsize=1)
def profile_by_id() -> dict[str, dict[str, Any]]:
    """Map `<server>/<name>` to its verified profile dict."""
    return {item["tool_id"]: item for item in load_tool_profiles()}


def lookup_tool_profiles(
    query: str | None = None,
    *,
    server: str | None = None,
    accuracy_class: str | None = None,
    offline_only: bool = False,
) -> list[dict[str, Any]]:
    """Return exact or filtered tool profiles across all 56 MCP tools."""
    profiles = list(load_tool_profiles())
    if server:
        profiles = [p for p in profiles if p["server"] == server]
    if accuracy_class:
        profiles = [p for p in profiles if p["accuracy_class"] == accuracy_class]
    if offline_only:
        profiles = [p for p in profiles if p["network_behavior"] == "offline"]
    if not query:
        return profiles

    q = query.strip().lower()
    exact_id = [p for p in profiles if p["tool_id"].lower() == q]
    if exact_id:
        return exact_id
    exact_name = [p for p in profiles if p["name"].lower() == q]
    if exact_name:
        return exact_name
    return [
        p
        for p in profiles
        if q in p["tool_id"].lower()
        or q in p["summary"].lower()
        or q in p["category"].lower()
        or q in p["valid_domain"].lower()
    ]


def tool_prototype_text(profile: dict[str, Any]) -> str:
    """Build canonical grounding text for semantic prototype alignment."""
    return " ".join(
        [
            profile["tool_id"].replace("/", " "),
            profile["server"],
            profile["name"].replace("_", " "),
            profile["category"].replace("_", " "),
            profile["summary"],
            profile["valid_domain"],
            profile["accuracy_class"].replace("_", " "),
            profile["accuracy_notes"],
            " ".join(profile["required_args"]),
            " ".join(profile["optional_args"][:10]),
        ]
    )
