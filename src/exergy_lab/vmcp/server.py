"""Zero-dependency JSON-RPC 2.0 stdio Virtual MCP (vMCP) server."""

from __future__ import annotations

import fnmatch
import json
import sys
import time
from pathlib import Path
from typing import Any, BinaryIO

from ..memory import (
    ExperienceGate,
    ExperienceTracker,
    is_memory_disabled,
    open_memory_store,
)
from ..memory.mcp_tools import MEMORY_MCP_TOOLS, call_memory_mcp_tool
from ..release import __version__
from ..router_mcp import MCP_TOOLS as ROUTER_MCP_TOOLS
from ..router_mcp import SUPPORTED_PROTOCOLS
from ..router_mcp import handle_message as router_handle_message
from .audit import VmcpAuditLogger
from .backends import DOMAIN_SERVERS, DomainBackendRegistry
from .pipeline import RUN_PIPELINE_TOOL_SPEC, execute_pipeline
from .preflight import (
    pop_memory_override,
    preflight_validate_arguments,
    run_experience_gate,
)
from .profiles import (
    VirtualToolSpec,
    VmcpProfile,
    apply_virtual_tool_spec,
    compact_tool_schema,
    dedupe_shared_schemas,
    get_vmcp_profile,
    load_vmcp_manifest,
)

_CALL_OFFLINE_TOOL: dict[str, Any] = {
    "name": "call_exergy_tool",
    "description": (
        "Invoke any offline, read-only Exergy Lab domain tool by '<server>/<tool>' "
        "(or unique tool name). Call recommend_exergy_tools or inspect_exergy_tool_profile "
        "first to obtain exact arguments. Open-world network tools are blocked here."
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
        "required": ["tool"],
        "properties": {
            "tool": {
                "type": "string",
                "description": "Target tool as '<server>/<tool>' or unique tool name.",
            },
            "arguments": {
                "type": "object",
                "default": {},
                "description": "JSON arguments object for the target domain tool.",
            },
        },
    },
}

_CALL_OPEN_WORLD_TOOL: dict[str, Any] = {
    "name": "call_open_world_exergy_tool",
    "description": (
        "Invoke a live-network or cached-API Exergy Lab tool (openWorldHint=true, "
        "e.g. exergy-imperative/inspect_catalog, screen_material_circularity_tool, "
        "optimize_material_design) by '<server>/<tool>'."
    ),
    "annotations": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
    "inputSchema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["tool"],
        "properties": {
            "tool": {
                "type": "string",
                "description": "Target open-world tool as '<server>/<tool>' or unique name.",
            },
            "arguments": {
                "type": "object",
                "default": {},
                "description": "JSON arguments object for the target tool.",
            },
        },
    },
}


def _matches_any(tool_id: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(tool_id, pat) for pat in patterns)


def _error_result(message: str) -> dict[str, Any]:
    payload = {"ok": False, "error": message}
    return {
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "structuredContent": payload,
        "isError": True,
    }


class VmcpServer:
    """Virtual MCP server exposing a scoped JTBD or active-router subset of Exergy Lab."""

    def __init__(
        self,
        profile: VmcpProfile,
        *,
        compact: bool | None = None,
        ledger_db_path: str | None = None,
        audit_log: str | Path | None = None,
        memory_enabled: bool = True,
        memory_db: str | Path | None = None,
        project_dir: str | Path | None = None,
        with_memory_tools: bool = False,
    ) -> None:
        self.profile = profile
        self.compact = profile.compact_schemas if compact is None else compact
        self.backends = DomainBackendRegistry(ledger_db_path=ledger_db_path)
        self.audit_logger = VmcpAuditLogger(audit_log) if audit_log else None
        self.with_memory_tools = bool(with_memory_tools)
        self.memory_store = (
            open_memory_store(db_path=memory_db, project_dir=project_dir)
            if (memory_enabled and not is_memory_disabled())
            else None
        )
        self.memory_gate = (
            ExperienceGate(self.memory_store) if self.memory_store is not None else None
        )
        self.memory_tracker = (
            ExperienceTracker(self.memory_store)
            if self.memory_store is not None
            else None
        )
        self._exposed_tools: list[dict[str, Any]] = []
        self._dispatch: dict[str, tuple[str, str, VirtualToolSpec | None]] = {}
        self._build_catalog()

    def close(self) -> None:
        if self.memory_store is not None:
            self.memory_store.close()
            self.memory_store = None

    def _needed_servers(self) -> tuple[str, ...]:
        if not self.profile.passthrough and not self.profile.virtual_tools:
            return ()
        needed: list[str] = []
        for server_key in DOMAIN_SERVERS:
            prefix = f"{server_key}/"
            if any(
                pat.startswith(prefix) or pat.startswith("*")
                for pat in self.profile.passthrough
            ) or any(vt.target.startswith(prefix) for vt in self.profile.virtual_tools):
                needed.append(server_key)
        return tuple(needed)

    def _build_catalog(self) -> None:
        tools: list[dict[str, Any]] = []
        dispatch: dict[str, tuple[str, str, VirtualToolSpec | None]] = {}
        seen_names: set[str] = set()

        if self.profile.include_router_tools:
            for rtool in ROUTER_MCP_TOOLS:
                spec = compact_tool_schema(rtool) if self.compact else dict(rtool)
                tools.append(spec)
                dispatch[spec["name"]] = ("exergy-lab-router", rtool["name"], None)
                seen_names.add(spec["name"])

        if self.profile.active_router_dispatch:
            off_spec = (
                compact_tool_schema(_CALL_OFFLINE_TOOL)
                if self.compact
                else dict(_CALL_OFFLINE_TOOL)
            )
            tools.append(off_spec)
            dispatch[off_spec["name"]] = ("__vmcp_dispatch_offline__", "", None)
            seen_names.add(off_spec["name"])
            if not self.profile.offline_only:
                ow_spec = (
                    compact_tool_schema(_CALL_OPEN_WORLD_TOOL)
                    if self.compact
                    else dict(_CALL_OPEN_WORLD_TOOL)
                )
                tools.append(ow_spec)
                dispatch[ow_spec["name"]] = ("__vmcp_dispatch_open_world__", "", None)
                seen_names.add(ow_spec["name"])
            pipe_spec = (
                compact_tool_schema(RUN_PIPELINE_TOOL_SPEC)
                if self.compact
                else dict(RUN_PIPELINE_TOOL_SPEC)
            )
            tools.append(pipe_spec)
            dispatch[pipe_spec["name"]] = ("__vmcp_pipeline__", "", None)
            seen_names.add(pipe_spec["name"])

        by_id: dict[str, tuple[str, dict[str, Any]]] = {}
        for server_key in self._needed_servers():
            for raw in self.backends.list_tools(server_key):
                tool_id = f"{server_key}/{raw['name']}"
                by_id[tool_id] = (server_key, raw)

        # 1. Passthrough tools matching globs and passing exclusions & offline guard.
        for tool_id, (server_key, raw) in by_id.items():
            if not self.profile.passthrough:
                continue
            if not _matches_any(tool_id, self.profile.passthrough):
                continue
            if self.profile.exclude and _matches_any(tool_id, self.profile.exclude):
                continue
            if self.profile.offline_only and raw["annotations"].get("openWorldHint"):
                continue
            exposed = compact_tool_schema(raw) if self.compact else dict(raw)
            name = exposed["name"]
            if name in seen_names:
                name = f"{server_key.replace('-', '_')}__{raw['name']}"
                exposed["name"] = name
            seen_names.add(name)
            tools.append(exposed)
            dispatch[name] = (server_key, raw["name"], None)

        # 2. Virtual tool wrappers (rename, lock args, narrow allowed_values, hide args).
        for vt in self.profile.virtual_tools:
            if vt.target not in by_id:
                raise ValueError(
                    f"Virtual tool {vt.name!r} references unknown target {vt.target!r}."
                )
            server_key, raw = by_id[vt.target]
            if self.profile.offline_only and raw["annotations"].get("openWorldHint"):
                raise ValueError(
                    f"Virtual tool {vt.name!r} targets open-world tool {vt.target!r} "
                    "in an offline-only profile."
                )
            shaped = apply_virtual_tool_spec(raw, vt)
            if self.compact:
                shaped = compact_tool_schema(shaped)
            if shaped["name"] in seen_names:
                raise ValueError(f"Duplicate exposed tool name {shaped['name']!r}.")
            seen_names.add(shaped["name"])
            tools.append(shaped)
            dispatch[shaped["name"]] = (server_key, raw["name"], vt)

        if self.with_memory_tools and self.memory_store is not None:
            for mtool in MEMORY_MCP_TOOLS:
                spec = compact_tool_schema(mtool) if self.compact else dict(mtool)
                if spec["name"] not in seen_names:
                    seen_names.add(spec["name"])
                    tools.append(spec)
                    dispatch[spec["name"]] = ("__vmcp_memory__", mtool["name"], None)

        self._exposed_tools = dedupe_shared_schemas(tools) if self.compact else tools
        self._dispatch = dispatch

    def list_tools(self) -> list[dict[str, Any]]:
        return list(self._exposed_tools)

    def context_budget(self) -> dict[str, Any]:
        """Measure exposed tool count, JSON chars, and estimated prompt tokens."""
        tool_chars = len(json.dumps(self._exposed_tools))
        instr_chars = len(self.profile.instructions)
        est_tokens = round((tool_chars + instr_chars) / 3.8)
        return {
            "profile": self.profile.name,
            "summary": self.profile.summary,
            "tool_count": len(self._exposed_tools),
            "tool_chars": tool_chars,
            "instructions_chars": instr_chars,
            "estimated_tokens": est_tokens,
            "compact_schemas": self.compact,
            "offline_only": self.profile.offline_only,
        }

    def _call_router_dispatch(
        self, arguments: dict[str, Any], *, allow_open_world: bool
    ) -> dict[str, Any]:
        tool_ref = str(arguments.get("tool") or "").strip()
        if not tool_ref:
            return _error_result("Missing required string argument 'tool'.")
        call_args = arguments.get("arguments") or {}
        if not isinstance(call_args, dict):
            return _error_result("'arguments' must be a JSON object.")
        try:
            server_key, tool_name = self.backends.resolve_tool_target(tool_ref)
        except ValueError as exc:
            return _error_result(str(exc))

        spec = next(
            t for t in self.backends.list_tools(server_key) if t["name"] == tool_name
        )
        is_open_world = bool(spec["annotations"].get("openWorldHint", False))
        if is_open_world and not allow_open_world:
            return _error_result(
                f"Tool '{server_key}/{tool_name}' has openWorldHint=true and cannot be "
                "called via call_exergy_tool. Use call_open_world_exergy_tool instead."
            )
        if not is_open_world and allow_open_world:
            return _error_result(
                f"Tool '{server_key}/{tool_name}' is an offline read-only tool; "
                "invoke it via call_exergy_tool."
            )
        return self._execute_domain_tool(
            server_key, tool_name, call_args, input_schema=spec.get("inputSchema")
        )

    @staticmethod
    def _attach_memory_warnings(res: dict[str, Any], warnings: tuple[str, ...]) -> None:
        warn_list = list(warnings)
        if isinstance(res.get("structuredContent"), dict):
            res["structuredContent"]["memory_warnings"] = warn_list
        content = res.get("content")
        if (
            isinstance(content, list)
            and content
            and isinstance(content[0], dict)
            and content[0].get("type") == "text"
            and isinstance(content[0].get("text"), str)
        ):
            raw_text = content[0]["text"]
            try:
                parsed = json.loads(raw_text)
            except Exception:
                parsed = None
            if isinstance(parsed, dict):
                parsed["memory_warnings"] = warn_list
                content[0]["text"] = json.dumps(parsed)
            else:
                suffix = "\n".join(f"- {w}" for w in warn_list)
                content[0]["text"] = f"{raw_text}\n\n[Memory Warnings]\n{suffix}"

    def _execute_domain_tool(
        self,
        server_key: str,
        tool_name: str,
        raw_args: dict[str, Any],
        *,
        input_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        tool_id = f"{server_key}/{tool_name}"
        clean_args, override_id = pop_memory_override(raw_args)

        # Run executable F_C memory gate BEFORE schema preflight so repeated
        # schema/enum/alias mistakes immediately return the learned verified_fix
        # and increment mistakes_prevented instead of a generic preflight error.
        decision = run_experience_gate(
            tool_id,
            clean_args,
            gate=self.memory_gate,
            prev_tool=self.memory_tracker.last_tool() if self.memory_tracker else "",
            session_tools=(
                self.memory_tracker.session_tools() if self.memory_tracker else ()
            ),
            task_hint=(
                self.memory_tracker._last_task_hint if self.memory_tracker else ""
            ),
            override_id=override_id,
        )
        if decision is not None and not decision.allowed and decision.blocked_payload:
            return {
                "content": [
                    {"type": "text", "text": json.dumps(decision.blocked_payload)}
                ],
                "structuredContent": decision.blocked_payload,
                "isError": True,
            }

        if input_schema is not None:
            preflight_err = preflight_validate_arguments(
                tool_id, input_schema, clean_args
            )
            if preflight_err is not None:
                res = {
                    "content": [{"type": "text", "text": json.dumps(preflight_err)}],
                    "structuredContent": preflight_err,
                    "isError": True,
                }
                if self.memory_tracker is not None:
                    self.memory_tracker.on_call_complete(
                        tool_id=tool_id,
                        arguments=clean_args,
                        result=res,
                    )
                return res

        res = self.backends.call_tool(server_key, tool_name, clean_args)
        if self.memory_tracker is not None:
            self.memory_tracker.on_call_complete(
                tool_id=tool_id,
                arguments=clean_args,
                result=res,
                override_id=decision.overridden_id if decision is not None else None,
            )
        if decision is not None and decision.warnings and not res.get("isError"):
            self._attach_memory_warnings(res, decision.warnings)
        return res

    def _call_exposed_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        if name not in self._dispatch:
            return _error_result(
                f"Tool {name!r} is not exposed by vMCP profile {self.profile.name!r}."
            )
        server_key, target_name, vt = self._dispatch[name]
        if server_key == "exergy-lab-router":
            if (
                target_name == "recommend_exergy_tools"
                and self.memory_tracker is not None
                and isinstance(arguments, dict)
            ):
                self.memory_tracker.note_task_hint(str(arguments.get("task") or ""))
            resp = router_handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": target_name, "arguments": arguments},
                },
                memory_store=self.memory_store,
            )
            assert resp is not None
            return resp["result"]
        if server_key == "__vmcp_memory__":
            if self.memory_store is None:
                return _error_result("Exergy Lab memory is disabled on this server.")
            return call_memory_mcp_tool(self.memory_store, target_name, arguments)
        if server_key == "__vmcp_dispatch_offline__":
            return self._call_router_dispatch(arguments, allow_open_world=False)
        if server_key == "__vmcp_dispatch_open_world__":
            return self._call_router_dispatch(arguments, allow_open_world=True)
        if server_key == "__vmcp_pipeline__":
            res = execute_pipeline(
                arguments,
                dispatch_fn=lambda tool_ref, args, allow_ow: self._call_router_dispatch(
                    {"tool": tool_ref, "arguments": args},
                    allow_open_world=allow_ow,
                ),
                offline_only=self.profile.offline_only,
            )
            if self.memory_tracker is not None and isinstance(arguments, dict):
                steps = arguments.get("steps")
                if isinstance(steps, list):
                    self.memory_tracker.on_pipeline_complete(
                        steps=steps, ok=not bool(res.get("isError", False))
                    )
            return res

        call_args = dict(arguments or {})
        if vt is not None:
            for locked_key, locked_val in vt.locked_args.items():
                if locked_key in call_args and call_args[locked_key] != locked_val:
                    return _error_result(
                        f"Argument {locked_key!r} is locked to {locked_val!r} by "
                        f"virtual tool {vt.name!r}."
                    )
                call_args[locked_key] = locked_val
            for allowed_key, allowed_vals in vt.allowed_values.items():
                if (
                    allowed_key in call_args
                    and call_args[allowed_key] not in allowed_vals
                ):
                    return _error_result(
                        f"Argument {allowed_key!r}={call_args[allowed_key]!r} is not "
                        f"in allowed values {list(allowed_vals)!r} for {vt.name!r}."
                    )
            for hidden_key in vt.hidden_args:
                call_args.pop(hidden_key, None)

        return self._execute_domain_tool(server_key, target_name, call_args)

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method")
        req_id = msg.get("id")
        if method == "notifications/initialized" or (
            isinstance(method, str) and method.startswith("notifications/")
        ):
            return None
        params = msg.get("params") or {}
        if method == "initialize":
            requested = params.get("protocolVersion")
            negotiated = (
                requested
                if requested in SUPPORTED_PROTOCOLS
                else SUPPORTED_PROTOCOLS[-1]
            )
            result: dict[str, Any] = {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": f"Exergy Lab vMCP ({self.profile.name})",
                    "version": __version__,
                },
            }
            if self.profile.instructions:
                result["instructions"] = self.profile.instructions
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self._exposed_tools},
            }
        if method == "tools/call":
            tool_name = str(params.get("name") or "")
            arguments = params.get("arguments") or {}
            t0 = time.perf_counter()
            try:
                result = self._call_exposed_tool(tool_name, arguments)
            except Exception as exc:
                result = _error_result(str(exc))
            if self.audit_logger is not None:
                dt_ms = (time.perf_counter() - t0) * 1000.0
                target_info = self._dispatch.get(tool_name)
                target = (
                    f"{target_info[0]}/{target_info[1]}"
                    if target_info and target_info[1]
                    else (target_info[0] if target_info else tool_name)
                )
                self.audit_logger.record(
                    profile=self.profile.name,
                    tool=tool_name,
                    target=target,
                    arguments=arguments if isinstance(arguments, dict) else {},
                    result=result,
                    duration_ms=dt_ms,
                )
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method!r}"},
        }


def create_vmcp_server(
    *,
    profile: str = "router",
    manifest: str | Path | None = None,
    compact: bool | None = None,
    ledger_db_path: str | None = None,
    audit_log: str | Path | None = None,
    memory_enabled: bool = True,
    memory_db: str | Path | None = None,
    project_dir: str | Path | None = None,
    with_memory_tools: bool = False,
) -> VmcpServer:
    spec = load_vmcp_manifest(manifest) if manifest else get_vmcp_profile(profile)
    return VmcpServer(
        spec,
        compact=compact,
        ledger_db_path=ledger_db_path,
        audit_log=audit_log,
        memory_enabled=memory_enabled,
        memory_db=memory_db,
        project_dir=project_dir,
        with_memory_tools=with_memory_tools,
    )


def serve_vmcp_stdio(
    server: VmcpServer,
    *,
    stdin: BinaryIO | None = None,
    stdout: BinaryIO | None = None,
) -> int:
    in_stream = stdin or sys.stdin.buffer
    out_stream = stdout or sys.stdout.buffer
    try:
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
            response = server.handle_message(msg)
            if response is not None:
                out_stream.write((json.dumps(response) + "\n").encode("utf-8"))
                out_stream.flush()
    finally:
        server.close()
    return 0
