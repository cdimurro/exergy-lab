"""Tests for exergy-lab 0.4.0: vMCP v2.0 (pipeline, HTTP, composable profiles, preflight, audit, doctor --vmcp, bench)."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import exergy_lab
from exergy_lab.bench import run_benchmark
from exergy_lab.cli import main as cli_main
from exergy_lab.doctor import diagnose_vmcp
from exergy_lab.vmcp import (
    VMCP_PROFILES,
    create_vmcp_http_server,
    create_vmcp_server,
    get_vmcp_profile,
)


def test_version_and_stack_invariants() -> None:
    assert exergy_lab.__version__ == "0.4.0"
    assert exergy_lab.DOMAIN_MCP_TOOLS == 60
    assert exergy_lab.ROUTER_MCP_TOOLS == 2
    assert exergy_lab.TOTAL_MCP_TOOLS == 62
    for preset in (
        "datacenter-cooling",
        "steam-cycles",
        "hydrogen-ccs",
        "solar-storage",
    ):
        assert preset in VMCP_PROFILES


def test_composable_plus_profiles() -> None:
    merged = get_vmcp_profile("thermal-pinch+capital-decision")
    assert merged.name == "thermal-pinch+capital-decision"
    assert "exergy-imperative/optimize_thermal_pinch" in merged.passthrough
    assert "information-physics/allocate_decision_portfolio" in merged.passthrough
    srv = create_vmcp_server(profile="thermal-pinch+capital-decision")
    names = {t["name"] for t in srv.list_tools()}
    assert "optimize_thermal_pinch" in names
    assert "allocate_decision_portfolio" in names

    with pytest.raises(ValueError, match="Unknown vMCP profile"):
        get_vmcp_profile("thermal-pinch+does-not-exist")


def test_router_pipeline_chaining_with_dollar_bindings() -> None:
    srv = create_vmcp_server(profile="router")
    names = {t["name"] for t in srv.list_tools()}
    assert "run_exergy_pipeline" in names
    assert len(names) == 5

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
                                "quantity": 200.0,
                                "source_c": 180.0,
                                "sink_c": 20.0,
                            },
                        },
                        {
                            "id": "match",
                            "tool": "quantity-and-quality/assess_exergy_match",
                            "arguments": {
                                "source_fx": 0.65,
                                "demand_fx": "$steps.th.fx",
                                "demand_energy": 200.0,
                                "sink_c": 20.0,
                            },
                        },
                    ]
                },
            },
        }
    )
    assert resp is not None
    sc = resp["result"]["structuredContent"]
    assert sc["ok"] is True
    assert sc["step_count"] == 2
    assert sc["steps"][0]["id"] == "th"
    assert sc["steps"][1]["id"] == "match"
    assert sc["steps"][1]["ok"] is True


def test_preflight_schema_validation_returns_did_you_mean_hints() -> None:
    srv = create_vmcp_server(profile="router")
    resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "call_exergy_tool",
                "arguments": {
                    "tool": "quantity-and-quality/thermal_exergy",
                    "arguments": {"quantity": 100.0, "source_c": 150.0, "snik_c": 20.0},
                },
            },
        }
    )
    assert resp is not None
    res = resp["result"]
    assert res["isError"] is True
    sc = res["structuredContent"]
    assert sc["preflight_failed"] is True
    assert any(
        u["argument"] == "snik_c" and "sink_c" in u["did_you_mean"]
        for u in sc["unknown_arguments"]
    )


def test_audit_log_records_jsonl(tmp_path: Path) -> None:
    log_path = tmp_path / "vmcp-audit.jsonl"
    srv = create_vmcp_server(profile="router", audit_log=log_path)
    srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "call_exergy_tool",
                "arguments": {
                    "tool": "quantity-and-quality/thermal_exergy",
                    "arguments": {"quantity": 50.0, "source_c": 120.0, "sink_c": 20.0},
                },
            },
        }
    )
    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["ok"] is True
    assert entry["tool"] == "call_exergy_tool"
    assert entry["profile"] == "router"
    assert len(entry["args_sha256"]) == 64
    assert len(entry["result_sha256"]) == 64


def test_streamable_http_transport_and_bearer_auth() -> None:
    srv = create_vmcp_server(profile="router")
    httpd = create_vmcp_http_server(
        srv, host="127.0.0.1", port=0, auth_token="secret-tok"
    )
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        # 1. GET /health
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            health = json.loads(r.read().decode("utf-8"))
        assert health["ok"] is True
        assert health["transport"] == "streamable-http"
        assert health["tool_count"] == 5

        # 2. Unauthorized POST /mcp rejected
        req_bad = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode(
                "utf-8"
            ),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req_bad, timeout=5)
        assert exc.value.code == 401

        # 3. Authorized POST /mcp succeeds
        req_ok = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode(
                "utf-8"
            ),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer secret-tok",
            },
            method="POST",
        )
        with urllib.request.urlopen(req_ok, timeout=5) as r:
            rpc = json.loads(r.read().decode("utf-8"))
        assert len(rpc["result"]["tools"]) == 5
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def test_doctor_vmcp_and_bench_cli(capsys: pytest.CaptureFixture[str]) -> None:
    report = diagnose_vmcp(profile="router")
    assert report["ok"] is True
    assert report["status"] == "ready"
    assert report["probe"] == "pipeline_smoke_passed"
    assert report["init_ms"] < 200.0

    # Warm schema cache + lazy init check (<50 ms)
    t0 = time.perf_counter()
    create_vmcp_server(profile="router")
    assert (time.perf_counter() - t0) * 1000.0 < 50.0

    bench = run_benchmark()
    assert bench["ok"] is True
    assert bench["pipeline_ok"] is True
    assert len(bench["profiles"]) == len(VMCP_PROFILES)

    rc = cli_main(["doctor", "--vmcp", "router", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ready"
