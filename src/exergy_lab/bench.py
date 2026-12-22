"""Live performance and token-budget benchmark suite (`exergy-lab bench`)."""

from __future__ import annotations

import time
from typing import Any

from .decision import decide
from .release import __version__
from .vmcp import create_vmcp_server, list_vmcp_profiles

FULL_BASELINE_TOKENS = 22_900


def run_benchmark() -> dict[str, Any]:
    """Measure live Decision Router latency, vMCP profile init/tokens, and pipeline speed."""
    # 1. Decision Router warm inference latency (10 representative tasks)
    sample_tasks = [
        "Compute thermal exergy of 200 MWh steam at 180 C",
        "Check saturated steam enthalpy and entropy at 10 bar and turbine isentropic expansion",
        "Optimize data center liquid cooling loop PUE and waste heat reuse",
        "Run Linnhoff pinch analysis with condensing steam and HEN match targets",
        "Allocate $500k capex across 3 years using phased MCKP with safety guardrails",
    ]
    # Warm up singleton model once
    decide(sample_tasks[0], top_k=3)
    router_times: list[float] = []
    for task in sample_tasks:
        t0 = time.perf_counter()
        decide(task, top_k=5)
        router_times.append((time.perf_counter() - t0) * 1000.0)

    # 2. vMCP profile init + token budget across all built-in profiles
    profile_rows: list[dict[str, Any]] = []
    for prof in list_vmcp_profiles():
        t0 = time.perf_counter()
        srv = create_vmcp_server(profile=prof.name)
        init_ms = (time.perf_counter() - t0) * 1000.0
        budget = srv.context_budget()
        savings = max(
            0.0, 100.0 * (1.0 - budget["estimated_tokens"] / FULL_BASELINE_TOKENS)
        )
        profile_rows.append(
            {
                "profile": prof.name,
                "tool_count": budget["tool_count"],
                "estimated_tokens": budget["estimated_tokens"],
                "savings_vs_5_server_pct": round(savings, 1),
                "init_ms": round(init_ms, 2),
            }
        )

    # 3. Multi-step cross-layer pipeline execution benchmark (Q&Q -> Imperative)
    router_srv = create_vmcp_server(profile="router")
    t0 = time.perf_counter()
    pipe_resp = router_srv.handle_message(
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
                                "source_c": 180.0,
                                "sink_c": 20.0,
                            },
                        },
                        {
                            "id": "sys",
                            "tool": "exergy-imperative/optimize_system_design",
                            "arguments": {
                                "mode": "parametric",
                                "model": "datacenter_liquid_cooling",
                                "ambient_temp_c": 20.0,
                            },
                        },
                    ]
                },
            },
        }
    )
    pipe_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    pipe_ok = bool(pipe_resp and not pipe_resp.get("result", {}).get("isError", True))

    return {
        "ok": pipe_ok,
        "exergy_lab_version": __version__,
        "router_mean_ms": round(sum(router_times) / len(router_times), 3),
        "router_max_ms": round(max(router_times), 3),
        "pipeline_2step_ms": pipe_ms,
        "pipeline_ok": pipe_ok,
        "profiles": profile_rows,
    }
