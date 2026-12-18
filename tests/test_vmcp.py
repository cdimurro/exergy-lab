"""Tests for the single-process Virtual MCP (vMCP) server, profiles, and setup --vmcp."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from exergy_lab import build_mcp_config, setup_agents
from exergy_lab.cli import main as cli_main
from exergy_lab.vmcp import (
    VMCP_PROFILES,
    create_vmcp_server,
    list_vmcp_profiles,
    load_vmcp_manifest,
    serve_vmcp_stdio,
)
from exergy_lab.vmcp_cli import FULL_BASELINE_TOKENS


def test_all_builtin_profiles_load_and_reduce_context_budget():
    profiles = list_vmcp_profiles()
    assert len(profiles) == 11
    assert set(VMCP_PROFILES.keys()) == {
        "router",
        "physics-core",
        "thermal-pinch",
        "circularity-esg",
        "capital-decision",
        "datacenter-cooling",
        "steam-cycles",
        "hydrogen-ccs",
        "solar-storage",
        "offline-strict",
        "full",
    }

    router_budget = create_vmcp_server(profile="router").context_budget()
    assert router_budget["tool_count"] == 5
    assert router_budget["estimated_tokens"] < 1_500
    assert router_budget["estimated_tokens"] < FULL_BASELINE_TOKENS * 0.10

    for name in (
        "physics-core",
        "thermal-pinch",
        "circularity-esg",
        "capital-decision",
    ):
        budget = create_vmcp_server(profile=name).context_budget()
        assert budget["tool_count"] <= 10
        assert budget["estimated_tokens"] < FULL_BASELINE_TOKENS * 0.30

    full_budget = create_vmcp_server(profile="full").context_budget()
    assert full_budget["tool_count"] == 62
    assert full_budget["estimated_tokens"] < FULL_BASELINE_TOKENS


def test_router_gateway_enforces_open_world_split_and_executes_tools():
    srv = create_vmcp_server(profile="router")
    tools = {t["name"]: t for t in srv.list_tools()}
    assert set(tools.keys()) == {
        "recommend_exergy_tools",
        "inspect_exergy_tool_profile",
        "call_exergy_tool",
        "call_open_world_exergy_tool",
        "run_exergy_pipeline",
    }
    assert tools["call_exergy_tool"]["annotations"]["openWorldHint"] is False
    assert tools["call_exergy_tool"]["annotations"]["readOnlyHint"] is True
    assert tools["call_open_world_exergy_tool"]["annotations"]["openWorldHint"] is True

    # 1. Router recommendation works in-process.
    rec = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "recommend_exergy_tools",
                "arguments": {
                    "task": "Compute thermal exergy of 100 MWh heat at 200 C"
                },
            },
        }
    )
    assert rec is not None
    assert rec["result"]["isError"] is False

    # 2. Offline deterministic tool executes cleanly via call_exergy_tool.
    calc = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "call_exergy_tool",
                "arguments": {
                    "tool": "quantity-and-quality/thermal_exergy",
                    "arguments": {
                        "quantity": 100.0,
                        "source_c": 200.0,
                        "sink_c": 20.0,
                    },
                },
            },
        }
    )
    assert calc is not None
    assert calc["result"]["isError"] is False
    assert "exergy" in json.dumps(calc["result"]).lower()

    # 3. Open-world tool is rejected by call_exergy_tool.
    blocked = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "call_exergy_tool",
                "arguments": {
                    "tool": "exergy-imperative/inspect_catalog",
                    "arguments": {"kind": "open_sources"},
                },
            },
        }
    )
    assert blocked is not None
    assert blocked["result"]["isError"] is True
    assert "openWorldHint=true" in json.dumps(blocked["result"])

    # 4. Offline tool is rejected by call_open_world_exergy_tool.
    wrong_gate = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "call_open_world_exergy_tool",
                "arguments": {
                    "tool": "quantity-and-quality/thermal_exergy",
                    "arguments": {"quantity": 10.0, "source_c": 100.0},
                },
            },
        }
    )
    assert wrong_gate is not None
    assert wrong_gate["result"]["isError"] is True
    assert "call_exergy_tool" in json.dumps(wrong_gate["result"])


def test_offline_strict_blocks_open_world_and_locks_run_workflow_dry_run():
    srv = create_vmcp_server(profile="offline-strict")
    tools = {t["name"]: t for t in srv.list_tools()}
    assert len(tools) == 57
    assert "inspect_catalog" not in tools
    assert "screen_material_circularity_tool" not in tools
    assert "optimize_material_design" not in tools
    assert "run_workflow" not in tools
    assert "run_workflow_dry_run" in tools

    # Locked 'mode' argument must be removed from exposed schema.
    wf_props = tools["run_workflow_dry_run"]["inputSchema"]["properties"]
    assert "mode" not in wf_props
    assert all(t["annotations"]["openWorldHint"] is False for t in tools.values())

    # Attempting to override locked mode='execute' at runtime is rejected.
    override = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "run_workflow_dry_run",
                "arguments": {"mode": "execute"},
            },
        }
    )
    assert override is not None
    assert override["result"]["isError"] is True
    assert "locked" in json.dumps(override["result"]).lower()


def test_custom_json_manifest_virtual_tools_lock_narrow_and_hide(tmp_path: Path):
    manifest_path = tmp_path / "plant-audit.json"
    manifest_path.write_text(
        json.dumps(
            {
                "name": "plant-audit",
                "summary": "Custom plant audit vMCP",
                "instructions": "Use locked T0=20C thermal exergy helper.",
                "passthrough": ["exergy-ledger/verify_notation"],
                "offline_only": True,
                "virtual_tools": [
                    {
                        "name": "plant_thermal_exergy_20c",
                        "target": "quantity-and-quality/thermal_exergy",
                        "description": "Compute thermal exergy locked to T0=20C.",
                        "locked_args": {"sink_c": 20.0},
                        "allowed_values": {"source_c": [80.0, 120.0, 200.0]},
                        "hidden_args": ["unit"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    profile = load_vmcp_manifest(manifest_path)
    assert profile.name == "plant-audit"

    srv = create_vmcp_server(manifest=manifest_path)
    tools = {t["name"]: t for t in srv.list_tools()}
    assert set(tools.keys()) == {"verify_notation", "plant_thermal_exergy_20c"}
    props = tools["plant_thermal_exergy_20c"]["inputSchema"]["properties"]
    assert "sink_c" not in props
    assert "unit" not in props
    assert props["source_c"]["enum"] == [80.0, 120.0, 200.0]

    # Valid narrowed call succeeds with locked sink_c=20.0 injected.
    ok = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "plant_thermal_exergy_20c",
                "arguments": {"quantity": 100.0, "source_c": 200.0},
            },
        }
    )
    assert ok is not None
    assert ok["result"]["isError"] is False

    # Disallowed source_c value is rejected.
    bad = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "plant_thermal_exergy_20c",
                "arguments": {"quantity": 100.0, "source_c": 999.0},
            },
        }
    )
    assert bad is not None
    assert bad["result"]["isError"] is True
    assert "allowed values" in json.dumps(bad["result"]).lower()


def test_stdio_jsonrpc_handshake_and_cli_list_profiles(
    capsys: pytest.CaptureFixture[str],
):
    srv = create_vmcp_server(profile="router")
    requests = (
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25"},
            }
        )
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        + "\n"
    ).encode("utf-8")
    out = io.BytesIO()
    assert serve_vmcp_stdio(srv, stdin=io.BytesIO(requests), stdout=out) == 0
    lines = [json.loads(line) for line in out.getvalue().decode("utf-8").splitlines()]
    assert [m["id"] for m in lines] == [1, 2, 3]
    assert lines[0]["result"]["serverInfo"]["name"] == "Exergy Lab vMCP (router)"
    assert len(lines[2]["result"]["tools"]) == 5

    assert cli_main(["vmcp", "--list-profiles", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["baseline_5_server_tokens"] == FULL_BASELINE_TOKENS
    assert len(payload["profiles"]) == 11


def test_setup_and_mcp_config_support_vmcp_single_server(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    cfg = build_mcp_config(mode="uvx", client="claude", vmcp_profile="thermal-pinch")
    assert list(cfg["mcpServers"].keys()) == ["exergy-lab-vmcp"]
    assert cfg["mcpServers"]["exergy-lab-vmcp"]["args"][-3:] == [
        "exergy-lab-vmcp",
        "--profile",
        "thermal-pinch",
    ]

    assert cli_main(["mcp-config", "--portable", "--format", "codex", "--vmcp"]) == 0
    codex_out = capsys.readouterr().out
    assert '[mcp_servers."exergy-lab-vmcp"]' in codex_out
    assert '"--profile", "router"' in codex_out

    proj = tmp_path / "vmcp-proj"
    proj.mkdir()
    res = setup_agents(
        project_dir=proj,
        mode="uvx",
        vmcp_profile="router",
    )
    assert res["ok"] is True
    assert res["vmcp_profile"] == "router"
    mcp_json = json.loads((proj / ".mcp.json").read_text(encoding="utf-8"))
    assert list(mcp_json["mcpServers"].keys()) == ["exergy-lab-vmcp"]

    assert (
        cli_main(
            [
                "setup",
                "--project",
                str(proj),
                "--mode",
                "uvx",
                "--vmcp",
                "physics-core",
                "--skip-db",
                "--dry-run",
            ]
        )
        == 0
    )
    assert "vmcp=physics-core" in capsys.readouterr().out
