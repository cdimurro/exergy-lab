"""In-process unified backend loader and dispatcher for all 4 Exergy Lab domain servers."""

from __future__ import annotations

import inspect
import json
from typing import Any

from ._schema_cache import load_cached_schemas, save_cached_schemas

DOMAIN_SERVERS: tuple[str, ...] = (
    "quantity-and-quality",
    "exergy-ledger",
    "exergy-imperative",
    "information-physics",
)

_DEFAULT_READONLY_ANNOTATIONS: dict[str, bool] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}


def _normalize_annotations(
    raw: dict[str, Any] | None, *, server_key: str
) -> dict[str, bool]:
    base = dict(_DEFAULT_READONLY_ANNOTATIONS)
    if isinstance(raw, dict):
        for key in (
            "readOnlyHint",
            "destructiveHint",
            "idempotentHint",
            "openWorldHint",
        ):
            if isinstance(raw.get(key), bool):
                base[key] = raw[key]
    if server_key == "quantity-and-quality":
        return dict(_DEFAULT_READONLY_ANNOTATIONS)
    return base


def _run_coro(coro: Any) -> Any:
    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # Fallback when invoked from inside an already-running event loop.
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _extract_mcp_result(raw: Any) -> dict[str, Any]:
    """Normalize FastMCP/low-level SDK or JSON-RPC CallToolResult to a plain dict."""
    if isinstance(raw, dict):
        if "result" in raw and isinstance(raw["result"], dict):
            raw = raw["result"]
        elif "error" in raw and isinstance(raw["error"], dict):
            msg = raw["error"].get("message", "Tool execution error")
            payload = {"ok": False, "error": msg}
            return {
                "content": [{"type": "text", "text": json.dumps(payload)}],
                "structuredContent": payload,
                "isError": True,
            }
        content = raw.get("content") or []
        out: dict[str, Any] = {
            "content": content,
            "isError": bool(raw.get("isError", False)),
        }
        if "structuredContent" in raw and raw["structuredContent"] is not None:
            out["structuredContent"] = raw["structuredContent"]
        return out

    root = raw.root if hasattr(raw, "root") else raw
    if hasattr(root, "model_dump"):
        dumped = root.model_dump(exclude_none=True)
        out = {
            "content": dumped.get("content", []),
            "isError": bool(dumped.get("isError", False)),
        }
        if "structuredContent" in dumped:
            out["structuredContent"] = dumped["structuredContent"]
        return out

    text = json.dumps(raw, default=str)
    return {"content": [{"type": "text", "text": text}], "isError": False}


class DomainBackendRegistry:
    """Lazy, single-process bridge to all 4 Exergy Lab domain MCP servers."""

    def __init__(self, *, ledger_db_path: str | None = None) -> None:
        self._ledger_db_path = ledger_db_path
        self._instances: dict[str, Any] = {}
        self._tool_cache: dict[str, list[dict[str, Any]]] = {}

    def _get_instance(self, server_key: str) -> Any:
        if server_key in self._instances:
            return self._instances[server_key]
        if server_key == "quantity-and-quality":
            from quantity_quality.mcp_server import create_mcp_server

            inst = create_mcp_server()
        elif server_key == "exergy-ledger":
            from exergy_ledger.mcp_server import create_mcp_server

            kwargs: dict[str, Any] = {"db_path": self._ledger_db_path}
            if "use_sdk" in inspect.signature(create_mcp_server).parameters:
                kwargs["use_sdk"] = False
            inst = create_mcp_server(**kwargs)
        elif server_key == "exergy-imperative":
            from exergy_imperative.mcp_server import create_mcp_server

            inst = create_mcp_server()
        elif server_key == "information-physics":
            from information_physics.mcp_server import McpSession

            inst = McpSession()
            inst(
                "initialize",
                {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "exergy-lab-vmcp", "version": "1"},
                },
            )
        else:
            raise ValueError(f"Unknown domain server {server_key!r}")
        self._instances[server_key] = inst
        return inst

    def list_tools(self, server_key: str) -> list[dict[str, Any]]:
        """Return normalized tool definitions for one domain MCP server."""
        if server_key in self._tool_cache:
            return self._tool_cache[server_key]

        cached = load_cached_schemas(server_key)
        if cached is not None:
            self._tool_cache[server_key] = cached
            return cached

        inst = self._get_instance(server_key)
        raw_tools: list[dict[str, Any]]
        if server_key == "information-physics":
            raw_tools = list(inst("tools/list", {})["tools"])
        elif hasattr(inst, "handle_message"):
            resp = inst.handle_message(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
            )
            raw_tools = list(resp["result"]["tools"])
        elif hasattr(inst, "request_handlers"):
            import mcp.types as types

            handler = inst.request_handlers[types.ListToolsRequest]
            res = _run_coro(handler(types.ListToolsRequest(method="tools/list")))
            root = res.root if hasattr(res, "root") else res
            raw_tools = [t.model_dump(exclude_none=True) for t in root.tools]
        else:
            raise RuntimeError(f"Unsupported backend server object for {server_key!r}")

        normalized: list[dict[str, Any]] = []
        for spec in raw_tools:
            item = dict(spec)
            item["annotations"] = _normalize_annotations(
                item.get("annotations"), server_key=server_key
            )
            item.setdefault("inputSchema", {"type": "object", "properties": {}})
            normalized.append(item)

        self._tool_cache[server_key] = normalized
        save_cached_schemas(server_key, normalized)
        return normalized

    def list_all_tools(self) -> list[tuple[str, dict[str, Any]]]:
        """Return `(server_key, tool_spec)` pairs across all 4 domain servers."""
        pairs: list[tuple[str, dict[str, Any]]] = []
        for key in DOMAIN_SERVERS:
            for spec in self.list_tools(key):
                pairs.append((key, spec))
        return pairs

    def resolve_tool_target(self, tool_ref: str) -> tuple[str, str]:
        """Resolve `'server/tool'` or unique `'tool'` to `(server_key, tool_name)`."""
        ref = tool_ref.strip()
        if "/" in ref:
            server_key, tool_name = ref.split("/", 1)
            if server_key not in DOMAIN_SERVERS:
                raise ValueError(
                    f"Unknown server {server_key!r}; expected one of {DOMAIN_SERVERS}."
                )
            names = {t["name"] for t in self.list_tools(server_key)}
            if tool_name not in names:
                raise ValueError(
                    f"Tool {tool_name!r} not found in server {server_key!r}."
                )
            return server_key, tool_name

        matches = [
            (key, spec["name"])
            for key, spec in self.list_all_tools()
            if spec["name"] == ref
        ]
        if not matches:
            raise ValueError(f"Unknown Exergy Lab tool {tool_ref!r}.")
        if len(matches) > 1:
            choices = ", ".join(f"{s}/{t}" for s, t in matches)
            raise ValueError(
                f"Ambiguous tool name {tool_ref!r}; specify one of: {choices}."
            )
        return matches[0]

    def call_tool(
        self, server_key: str, tool_name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        """Invoke a domain MCP tool in-process and return normalized MCP result."""
        inst = self._get_instance(server_key)
        args = dict(arguments or {})
        if server_key == "information-physics":
            raw = inst("tools/call", {"name": tool_name, "arguments": args})
            return _extract_mcp_result(raw)
        if hasattr(inst, "handle_message"):
            resp = inst.handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": args},
                }
            )
            return _extract_mcp_result(resp)
        if hasattr(inst, "request_handlers"):
            import mcp.types as types

            handler = inst.request_handlers[types.CallToolRequest]
            req = types.CallToolRequest(
                method="tools/call",
                params=types.CallToolRequestParams(name=tool_name, arguments=args),
            )
            raw = _run_coro(handler(req))
            return _extract_mcp_result(raw)
        raise RuntimeError(f"Unsupported backend server object for {server_key!r}")
