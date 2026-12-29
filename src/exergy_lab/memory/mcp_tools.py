"""Optional opt-in MCP tool specs and dispatcher for agent-driven memory inspection/lessons."""

from __future__ import annotations

import json
from typing import Any

from .layered import LayeredMemoryStore

MEMORY_MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "record_exergy_lesson",
        "description": (
            "Record an explicit user-correction or site/project rule into Exergy Lab "
            "Executable Experience Memory (e.g., site T0=5 C, never assume F0 temperature, "
            "preferred workflow). Scoped to global or project memory."
        ),
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["rule"],
            "properties": {
                "rule": {
                    "type": "string",
                    "description": "Concise actionable rule to remember.",
                },
                "tools": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["*"],
                    "description": "Tool IDs or names this lesson applies to (default: ['*']).",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                    "description": "Optional domain/context tags (e.g. 'domain:f0_blindness').",
                },
                "enforcement": {
                    "type": "string",
                    "enum": ["warn", "block", "hint"],
                    "default": "warn",
                    "description": "Whether matching calls emit a warning, block, or router hint.",
                },
                "scope": {
                    "type": "string",
                    "enum": ["global", "project"],
                    "default": "global",
                    "description": "Memory scope (global or project).",
                },
            },
        },
    },
    {
        "name": "inspect_exergy_memory",
        "description": (
            "Inspect Exergy Lab Executable Experience Memory: statistics, active mistake-prevention "
            "constraints (F_C), recorded user lessons, and recent failures."
        ),
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "tool": {
                    "type": "string",
                    "description": "Optional tool ID filter for active constraints.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "default": 10,
                },
            },
        },
    },
]


def call_memory_mcp_tool(
    store: LayeredMemoryStore,
    name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Execute one opt-in memory MCP tool and return a normalized MCP result dict."""
    args = arguments if isinstance(arguments, dict) else {}
    if name == "record_exergy_lesson":
        rule = str(args.get("rule") or "").strip()
        if not rule:
            payload = {"ok": False, "error": "'rule' must be a non-empty string."}
            return {
                "content": [{"type": "text", "text": json.dumps(payload)}],
                "structuredContent": payload,
                "isError": True,
            }
        tools = args.get("tools") or ["*"]
        tags = args.get("tags") or []
        requested_scope = str(args.get("scope") or "global")
        lesson = store.add_lesson(
            rule_text=rule,
            trigger={"tools": list(tools), "tags": list(tags)},
            enforcement=str(args.get("enforcement") or "warn"),
            scope=requested_scope,
            source="agent_feedback",
        )
        payload: dict[str, Any] = {"ok": True, "lesson": lesson}
        if requested_scope == "project" and lesson.get("scope") != "project":
            payload["note"] = (
                "No project directory was configured on this server; stored in global memory instead. "
                "Start vMCP with --project-dir <path> to isolate project-scoped lessons."
            )
        return {
            "content": [{"type": "text", "text": json.dumps(payload)}],
            "structuredContent": payload,
            "isError": False,
        }

    if name == "inspect_exergy_memory":
        limit = max(1, min(50, int(args.get("limit") or 10)))
        tool_filter = args.get("tool")
        payload = {
            "ok": True,
            "stats": store.stats(),
            "active_constraints": store.list_constraints(
                tool_id=tool_filter, status="active", limit=limit
            ),
            "lessons": store.list_lessons(active_only=True, limit=limit),
        }
        return {
            "content": [{"type": "text", "text": json.dumps(payload)}],
            "structuredContent": payload,
            "isError": False,
        }

    payload = {"ok": False, "error": f"Unknown memory tool {name!r}."}
    return {
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "structuredContent": payload,
        "isError": True,
    }
