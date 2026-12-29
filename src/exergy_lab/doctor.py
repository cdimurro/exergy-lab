"""Fast local diagnostics and bounded protocol-based release readiness checks."""

from __future__ import annotations

import importlib
import json
import math
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import (
    MCP_LAYERS,
    TOTAL_MCP_TOOLS,
    StackLayer,
    __version__,
    installed_versions,
)
from ._ledger_asset import locate_ledger, verify_ledger
from ._stdio_probe import Probe, open_probe, runtime_version
from .adapters import resolve_server_commands, resolve_uvx_executable
from .release import LEDGER_RECORDS, LEDGER_SPEC
from .setup import resolve_mode

EXIT_CODES = {"ready": 0, "unchecked": 0, "broken": 1, "degraded": 2}


def _call(probe: Probe, name: str, arguments: dict | None = None) -> dict:
    result = probe.request("tools/call", {"name": name, "arguments": arguments or {}})
    if result.get("isError"):
        raise ValueError(f"{name} reported a tool error.")
    data = result.get("structuredContent")
    if data is None:
        content = result.get("content")
        if (
            not isinstance(content, list)
            or len(content) != 1
            or not isinstance(content[0], dict)
            or content[0].get("type") != "text"
            or not isinstance(content[0].get("text"), str)
        ):
            raise ValueError(f"{name} returned no readable result.")
        data = json.loads(content[0]["text"])
    if not isinstance(data, dict) or data.get("ok") is False:
        raise ValueError(f"{name} did not produce a successful result.")
    return data


def _probe_router(probe: Probe) -> None:
    result = _call(
        probe,
        "recommend_exergy_tools",
        {
            "task": "Compute thermal exergy factor of 100 MWh process heat at 150 C",
            "top_k": 3,
        },
    )
    recs = result.get("recommendations")
    if (
        result.get("decision") not in {"use_tools", "use_with_caution"}
        or not isinstance(recs, list)
        or not recs
        or not isinstance(recs[0].get("limitations"), list)
    ):
        raise ValueError(
            "Decision router probe did not return ranked tools with limitations."
        )


def _probe_fluid(probe: Probe) -> None:
    result = _call(
        probe,
        "calculate_stream",
        {
            "request": {
                "stream_type": "fluid",
                "fluid": "IF97::Water",
                "mass": 1.0,
                "pressure_pa": 100_000.0,
                "vapor_quality": 1.0,
                "reference_temperature_c": 20.0,
                "reference_pressure_pa": 101_325.0,
            },
        },
    )
    metadata = result.get("metadata")
    if not isinstance(metadata, dict) or not all(
        isinstance(metadata.get(field), (float, int)) and math.isfinite(metadata[field])
        for field in ("enthalpy_kj_kg", "entropy_kj_kg_k")
    ):
        raise ValueError("Saturated-steam probe did not return CoolProp properties.")


def _probe_ledger(probe: Probe, path: Path) -> None:
    description = _call(probe, "describe_ledger")
    totals, db_path = description.get("totals"), description.get("db_path")
    if (
        description.get("spec_version") != LEDGER_SPEC
        or not isinstance(totals, dict)
        or totals.get("records") != LEDGER_RECORDS
        or not isinstance(db_path, str)
        or Path(db_path).resolve() != path
    ):
        raise ValueError(
            "MCP Ledger did not identify the exact database verified by doctor."
        )
    data = _call(
        probe,
        "query_ledger",
        {
            "geo_code": "DEU",
            "source_id": "SRC-IHEU",
            "carrier": "heat_unspecified",
            "limit": 1,
        },
    )
    rows = data.get("records")
    if (
        data.get("count") != 1
        or not isinstance(rows, list)
        or len(rows) != 1
        or not isinstance(rows[0], dict)
        or rows[0].get("record_id") != "IHEU-01887"
        or rows[0].get("temperature_basis") != "not_stated"
    ):
        raise ValueError("MCP Ledger did not return the expected empirical F0 record.")


def _protocol_probe(
    layer: StackLayer,
    command: list[str],
    mode: str,
    timeout: float,
    ledger_path: Path | None,
) -> dict:
    deadline = time.monotonic() + timeout
    result = {"ok": False, "expected_tools": layer.mcp_tool_count}
    env = {**os.environ, "EXERGY_LEDGER_AUTO_DOWNLOAD": "0"}
    env.pop("PYTHONPATH", None)
    try:
        assert layer.pypi
        version = runtime_version(mode, command, layer.pypi, env, deadline)
        result["runtime_version"] = version
        if version != layer.version:
            raise ValueError(
                f"Expected {layer.pypi}=={layer.version}; got {version or 'no version'}."
            )
        with open_probe(command, env, deadline) as probe:
            initialized = probe.initialize(__version__)
            info = initialized.get("serverInfo")
            if not isinstance(info, dict) or info.get("name") != layer.server_name:
                raise ValueError(f"Expected MCP server name {layer.server_name!r}.")
            advertised = info.get("version")
            result["server_version"] = advertised
            if advertised != layer.version:
                raise ValueError(
                    f"Unexpected MCP serverInfo.version: expected {layer.version}."
                )
            result["protocol_version"] = initialized["protocolVersion"]
            listed = probe.request("tools/list")
            tools = listed.get("tools")
            if not isinstance(tools, list) or listed.get("nextCursor"):
                raise ValueError("Expected a single complete tools/list page.")
            names = [
                t.get("name")
                for t in tools
                if isinstance(t, dict)
                and isinstance(t.get("inputSchema"), dict)
                and isinstance(t.get("name"), str)
                and t["name"]
            ]
            result["observed_tools"] = len(tools)
            if (
                len(names) != len(tools)
                or len(set(names)) != layer.mcp_tool_count
                or len(tools) != layer.mcp_tool_count
            ):
                raise ValueError(
                    f"Expected {layer.mcp_tool_count} unique tools with input schemas; got {len(tools)} entries."
                )
            if layer.pypi == "quantity-and-quality":
                _probe_fluid(probe)
                result["fluid_probe"] = "passed"
            elif layer.pypi == "exergy-ledger" and ledger_path is not None:
                _probe_ledger(probe, ledger_path)
                result["query_probe"] = "passed"
            elif layer.mcp_server_key == "exergy-lab-router":
                _probe_router(probe)
                result["router_probe"] = "passed"
            probe.finish()
    except (OSError, ValueError, subprocess.SubprocessError, RecursionError) as exc:
        return {**result, "error": str(exc)}
    return {**result, "ok": True}


def diagnose(*, strict: bool, requested_mode: str, timeout: float) -> dict:
    mode = resolve_mode(requested_mode)
    versions = installed_versions()
    launch_error = None
    try:
        commands = resolve_server_commands(mode)
    except ValueError as exc:
        launch_error = str(exc)
        commands = {}

    packages = []
    for layer in MCP_LAYERS:
        assert layer.pypi and layer.import_name and layer.mcp_server_key
        import_error = None
        if not strict:
            try:
                importlib.import_module(layer.import_name)
            except (ImportError, OSError, RuntimeError) as exc:
                import_error = type(exc).__name__
        packages.append(
            {
                "layer": layer.layer,
                "package": layer.pypi,
                "version": versions[layer.pypi],
                "expected_version": layer.version,
                "import_ok": import_error is None if not strict else None,
                "import_error": import_error,
                "mcp_command": layer.mcp_command,
                "mcp_tool_count": layer.mcp_tool_count,
                "mcp_registry_name": layer.mcp_registry_name,
            }
        )

    try:
        ledger = verify_ledger(locate_ledger(), strict=strict, timeout=min(timeout, 5))
    except (ImportError, AttributeError, OSError, ValueError) as exc:
        ledger = {
            "available": False,
            "verified": False,
            "error": str(exc),
            "records": 0,
        }

    runtimes_ok = not launch_error
    if strict and commands:
        with ThreadPoolExecutor(max_workers=len(MCP_LAYERS)) as pool:
            pending = []
            for layer in MCP_LAYERS:
                cmd, args = commands[layer.mcp_server_key]
                pending.append(
                    pool.submit(
                        _protocol_probe,
                        layer,
                        [cmd, *args],
                        mode,
                        timeout,
                        Path(ledger["path"]) if ledger["verified"] else None,
                    )
                )
            for package, future in zip(packages, pending, strict=True):
                package["protocol"] = future.result()
        runtimes_ok = all(package["protocol"]["ok"] for package in packages)
    elif not strict:
        runtimes_ok = runtimes_ok and all(
            pkg["import_ok"] and pkg["version"] == pkg["expected_version"]
            for pkg in packages
        )

    if not runtimes_ok or (not ledger["available"] and not ledger.get("missing")):
        status = "broken"
    elif not ledger["available"]:
        status = "degraded"
    else:
        status = "ready" if strict else "unchecked"
    return {
        "ok": status in {"ready", "unchecked"},
        "ready": status == "ready",
        "status": status,
        "strict": strict,
        "mode": mode,
        "total_mcp_tools": TOTAL_MCP_TOOLS,
        "uvx_available": resolve_uvx_executable() is not None,
        "launch_error": launch_error,
        "ledger_db": ledger,
        "memory": _inspect_memory_status(),
        "packages": packages,
    }


def _inspect_memory_status() -> dict:
    """Read-only check of Executable Experience Memory paths without creating DBs."""
    from .memory import (
        default_memory_db_path,
        discover_project_memory_db,
        is_memory_disabled,
    )

    enabled = not is_memory_disabled()
    try:
        global_path = default_memory_db_path()
        global_exists = global_path.is_file()
        global_str: str | None = str(global_path)
    except (RuntimeError, OSError):
        global_str = None
        global_exists = False
    try:
        proj_path = discover_project_memory_db()
        proj_str: str | None = str(proj_path) if proj_path is not None else None
    except (RuntimeError, OSError):
        proj_str = None
    return {
        "enabled": enabled,
        "global_db": global_str,
        "global_exists": global_exists,
        "project_db": proj_str,
    }


def diagnose_vmcp(
    *, profile: str = "router", ledger_db_path: str | None = None
) -> dict:
    """Validate single-process vMCP v2.0 init latency, schema integrity, and tool dispatch."""
    from .vmcp import create_vmcp_server

    started = time.perf_counter()
    try:
        srv = create_vmcp_server(profile=profile, ledger_db_path=ledger_db_path)
    except Exception as exc:
        return {
            "ok": False,
            "ready": False,
            "status": "broken",
            "profile": profile,
            "error": str(exc),
        }
    try:
        init_ms = round((time.perf_counter() - started) * 1000.0, 2)
        budget = srv.context_budget()
        probe_ok = True
        probe_detail = "catalog_only"
        if srv.profile.active_router_dispatch:
            resp = srv.handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "run_exergy_pipeline",
                        "arguments": {
                            "steps": [
                                {
                                    "id": "th",
                                    "tool": "quantity-and-quality/thermal_exergy",
                                    "arguments": {
                                        "quantity": 100.0,
                                        "source_c": 150.0,
                                        "sink_c": 20.0,
                                    },
                                }
                            ]
                        },
                    },
                }
            )
            probe_ok = bool(resp and not resp.get("result", {}).get("isError", True))
            probe_detail = (
                "pipeline_smoke_passed" if probe_ok else "pipeline_smoke_failed"
            )
        mem_stats = srv.memory_store.stats() if srv.memory_store is not None else None
        return {
            "ok": probe_ok,
            "ready": probe_ok,
            "status": "ready" if probe_ok else "broken",
            "exergy_lab": __version__,
            "profile": srv.profile.name,
            "init_ms": init_ms,
            "tool_count": budget["tool_count"],
            "estimated_tokens": budget["estimated_tokens"],
            "probe": probe_detail,
            "memory": {
                "enabled": mem_stats is not None,
                "db_path": mem_stats["db_path"] if mem_stats else None,
                "constraints_active": mem_stats["constraints_active"]
                if mem_stats
                else 0,
                "lessons_active": mem_stats["lessons_active"] if mem_stats else 0,
            },
        }
    finally:
        srv.close()
