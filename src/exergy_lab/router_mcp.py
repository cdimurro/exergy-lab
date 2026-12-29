"""Zero-dependency newline-delimited JSON-RPC 2.0 stdio MCP server for Exergy Lab routing."""

from __future__ import annotations

import json
import sys
from typing import Any, BinaryIO

from .decision import decide, get_model_info, lookup_tool_profiles
from .release import __version__

SERVER_NAME = "Exergy Lab Decision Router"
SUPPORTED_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "recommend_exergy_tools",
        "description": (
            "Instant (<3 ms) trained decision model advisor across all 60 Exergy Lab MCP tools. "
            "Returns ranked tools, physically ordered multi-layer chains (Ledger -> Physics -> "
            "Engineering -> Decision), calibrated confidence, abstention/misuse guards (e.g. "
            "ideal-gas vs CoolProp EOS, (P,s) cycle traps, F0 blind records, out-of-scope), "
            "verified example_args, input_hints, schema_metadata, and per-tool accuracy, latency, and limitations cards."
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
            "required": ["task"],
            "properties": {
                "task": {
                    "type": "string",
                    "description": "Natural-language engineering, physics, ledger, or capital decision task.",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 20,
                    "default": 5,
                    "description": "Maximum number of ranked tools to return (default 5).",
                },
                "layer": {
                    "type": "integer",
                    "enum": [2, 3, 4, 5],
                    "description": "Optional layer filter (2=Q&Q, 3=Ledger, 4=Imperative, 5=InfoPhysics).",
                },
                "offline_only": {
                    "type": "boolean",
                    "default": False,
                    "description": "If true, exclude tools that require external network or SQLite download.",
                },
                "include_limitations": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include valid_domain, limitations, common_pitfalls, schema_metadata (enums/bounds/units), and pairs_with per tool.",
                },
                "include_examples": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include live-verified example_args and concise input_hints for schema-heavy tools.",
                },
            },
        },
    },
    {
        "name": "inspect_exergy_tool_profile",
        "description": (
            "Inspect verified performance, accuracy class, latency, network/cache behavior, "
            "valid domain, required arguments, example_args, input_hints, schema_metadata, "
            "limitations, and common pitfalls for any of the 60 Exergy Lab MCP tools."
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
                    "description": "Tool name, qualified '<server>/<tool>' ID, or keyword query. Omit to list matching tools.",
                },
                "server": {
                    "type": "string",
                    "enum": [
                        "quantity-and-quality",
                        "exergy-ledger",
                        "exergy-imperative",
                        "information-physics",
                    ],
                    "description": "Optional MCP server filter.",
                },
                "accuracy_class": {
                    "type": "string",
                    "description": "Optional accuracy_class filter (e.g. reference_eos, exact_thermodynamic, empirical_sqlite, exact_combinatorial).",
                },
                "offline_only": {
                    "type": "boolean",
                    "default": False,
                    "description": "Return only strictly offline tools.",
                },
            },
        },
    },
]


def _call_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    memory_store: Any | None = None,
) -> dict[str, Any]:
    if name == "recommend_exergy_tools":
        task = arguments.get("task")
        if not isinstance(task, str) or not task.strip():
            raise ValueError("'task' must be a non-empty string.")
        return decide(
            task,
            top_k=int(arguments.get("top_k", 5)),
            layer=arguments.get("layer"),
            offline_only=bool(arguments.get("offline_only", False)),
            include_limitations=bool(arguments.get("include_limitations", True)),
            include_examples=bool(arguments.get("include_examples", True)),
            memory_store=memory_store,
        )
    if name == "inspect_exergy_tool_profile":
        profiles = lookup_tool_profiles(
            arguments.get("tool"),
            server=arguments.get("server"),
            accuracy_class=arguments.get("accuracy_class"),
            offline_only=bool(arguments.get("offline_only", False)),
        )
        return {
            "ok": True,
            "count": len(profiles),
            "profiles": profiles,
            "model": get_model_info(),
        }
    raise KeyError(f"Unknown tool: {name!r}")


def handle_message(
    msg: dict[str, Any],
    *,
    memory_store: Any | None = None,
) -> dict[str, Any] | None:
    """Handle one JSON-RPC 2.0 MCP message and return a response dict (or None for notifications)."""
    method = msg.get("method")
    if "id" not in msg:
        return None
    req_id = msg["id"]
    params = msg.get("params") or {}

    if method == "initialize":
        requested = params.get("protocolVersion")
        negotiated = (
            requested if requested in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[-1]
        )
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}
    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            payload = _call_tool(tool_name, arguments, memory_store=memory_store)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {"type": "text", "text": json.dumps(payload, indent=2)}
                    ],
                    "structuredContent": payload,
                    "isError": False,
                },
            }
        except Exception as exc:
            err_payload = {"ok": False, "error": str(exc)}
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(err_payload)}],
                    "structuredContent": err_payload,
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method!r}"},
    }


def serve_stdio(stdin: BinaryIO | None = None, stdout: BinaryIO | None = None) -> int:
    """Serve newline-delimited JSON-RPC 2.0 MCP messages over stdio until EOF."""
    in_stream = stdin or sys.stdin.buffer
    out_stream = stdout or sys.stdout.buffer
    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except Exception as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_stream.write((json.dumps(err) + "\n").encode("utf-8"))
            out_stream.flush()
            continue
        response = handle_message(msg)
        if response is not None:
            out_stream.write((json.dumps(response) + "\n").encode("utf-8"))
            out_stream.flush()
    return 0


def main() -> int:
    """CLI entrypoint for `exergy-lab-router`."""
    return serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
