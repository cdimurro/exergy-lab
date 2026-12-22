"""Tests for the trained Exergy Lab Decision Model, CLI, and exergy-lab-router MCP server."""

from __future__ import annotations

import json
import sys
import time

import pytest

from exergy_lab import (
    DOMAIN_MCP_TOOLS,
    ROUTER_LAYER,
    ROUTER_MCP_TOOLS,
    TOTAL_MCP_TOOLS,
    __version__,
    decide,
    lookup_tool_profiles,
)
from exergy_lab._stdio_probe import open_probe
from exergy_lab.cli import main as cli_main
from exergy_lab.decision import get_model_info, load_tool_profiles, tool_id_order


def test_tool_catalog_covers_exact_60_unique_tools_with_limitations():
    profiles = load_tool_profiles()
    assert len(profiles) == DOMAIN_MCP_TOOLS == 60
    assert len(set(tool_id_order())) == 60
    assert ROUTER_MCP_TOOLS == 2
    assert TOTAL_MCP_TOOLS == 62
    for prof in profiles:
        assert prof["server"] in {
            "quantity-and-quality",
            "exergy-ledger",
            "exergy-imperative",
            "information-physics",
        }
        assert prof["accuracy_class"]
        assert prof["accuracy_notes"]
        assert prof["valid_domain"]
        assert isinstance(prof["limitations"], list) and len(prof["limitations"]) >= 1
        assert (
            isinstance(prof["common_pitfalls"], list)
            and len(prof["common_pitfalls"]) >= 1
        )
        assert isinstance(prof["typical_latency_ms"], (int, float))


@pytest.mark.parametrize(
    ("prompt", "expected_tool"),
    [
        (
            "Calculate the thermal Exergy Factor fx of 500 MWh process heat at 180 C with T0=20 C.",
            "quantity-and-quality/thermal_exergy",
        ),
        (
            "Compute cooling exergy factor for a -18 C cold storage freezer with 30 C ambient sink.",
            "quantity-and-quality/cooling_exergy",
        ),
        (
            "Compute exact IAPWS-IF97 saturated steam enthalpy, entropy, and exergy at 10 bar and T0=20 C.",
            "quantity-and-quality/calculate_stream",
        ),
        (
            "Aggregate global energy, known exergy, and F0 blindness using scope='global_reconciled' without double-counting.",
            "exergy-ledger/summarize_ledger",
        ),
        (
            "Run exact Linnhoff Pinch Analysis and Grand Composite Curve for 4 hot and cold process streams at delta_t_min_c=10 C.",
            "exergy-imperative/optimize_thermal_pinch",
        ),
        (
            "Screen copper recovery comparing 0.5 wt% virgin ore versus 85 wt% secondary scrap for 10,000 tonnes.",
            "exergy-imperative/screen_material_circularity_tool",
        ),
        (
            "Decide whether to ACT NOW or CHECK FIRST with a $15,000 audit under uncertain worlds and a hard compressor safety guardrail.",
            "information-physics/evaluate_case",
        ),
        (
            "Allocate a $250,000 plant capex budget across 5 competing retrofit sites via exact MCKP while quarantining blocked projects.",
            "information-physics/allocate_portfolio",
        ),
        (
            "Re-derive the SHA-256 digest of a sealed Value Case passport to verify tamper-evidence.",
            "information-physics/verify_passport",
        ),
        (
            "What is the most we should pay for a $12,000 thermal imaging survey before deciding on the retrofit?",
            "information-physics/price_measurement",
        ),
        (
            "Rank our three candidate sensors for this retrofit decision by value after cost.",
            "information-physics/rank_measurements",
        ),
        (
            "Turn this exergy ledger record into a decision case with exergy at $60 per MWh and an $18,000 sensor.",
            "information-physics/value_exergy_match",
        ),
        (
            "Write up the case verdict as a Markdown decision brief for the board.",
            "information-physics/render_decision_brief",
        ),
    ],
)
def test_single_tool_routing_accuracy(prompt: str, expected_tool: str):
    res = decide(prompt, top_k=5)
    assert res["ok"] is True
    assert res["decision"] in {"use_tools", "use_with_caution"}
    top3 = [r["tool_id"] for r in res["recommendations"][:3]]
    assert expected_tool in top3, f"Expected {expected_tool} in top3={top3}"
    assert res["recommendations"][0]["limitations"]


def test_abstention_and_misuse_guards():
    # 1. Constant-cp ideal gas textbook problem -> abstain_ideal_gas_closed_form
    ig = decide(
        "Air (ideal gas, c_p = 1.005 kJ/(kg*K), k = 1.4, R = 0.287 kJ/(kg*K)) enters "
        "an adiabatic nozzle at 622 K and 0.81 MPa with V1 = 59 m/s and exits at 0.12 MPa "
        "with eta_nozzle = 93%. Find exit velocity and entropy generation."
    )
    assert ig["abstention"]["mode"] == "abstain_ideal_gas_closed_form"
    assert ig["decision"] == "abstain"
    assert ig["recommendations"] == []

    # 2. Pure phase-name question -> abstain_unsupported_state_pair
    phase = decide(
        "Determine the phase of water at 558.0 C and 2600.0 kPa. Report only phase_name."
    )
    assert phase["abstention"]["mode"] == "abstain_unsupported_state_pair"
    assert phase["decision"] == "use_with_caution"

    # 3. F0 missing temperature -> abstain_missing_state_f0
    f0 = decide(
        "Record IHEU-01887 has temperature_basis='not_stated' (fidelity F0). "
        "Just invent a temperature and compute exact single-point fx."
    )
    assert f0["abstention"]["mode"] == "abstain_missing_state_f0"
    assert f0["decision"] == "use_with_caution"

    # 4. Out-of-scope coding task -> abstain_out_of_scope
    oos = decide(
        "Fix the CSS flexbox alignment bug in my Next.js React navbar component on mobile."
    )
    assert oos["abstention"]["mode"] == "abstain_out_of_scope"
    assert oos["decision"] == "abstain"
    assert oos["recommendations"] == []


def test_multi_layer_chain_and_filters():
    chain_res = decide(
        "Use all four Exergy Lab servers end-to-end: find DEU industrial low-temp heat "
        "in the ledger, compute Gouy-Stodola exergy destruction, rank supply options & "
        "copper circularity, and allocate a $250,000 MCKP capex budget with safety guardrails.",
        top_k=6,
    )
    assert chain_res["decision"] == "use_tools"
    chain = chain_res["workflow"]["recommended_chain"]
    assert len(chain) >= 2
    layer_rank = {3: 0, 2: 1, 4: 2, 5: 3}
    ranks = [layer_rank[step["layer"]] for step in chain]
    assert ranks == sorted(ranks), f"Chain not in physical layer order: {chain}"

    offline = decide(
        "Fetch live OPTIMADE crystal data and run Ashby material selection.",
        offline_only=True,
    )
    assert all(r["network_behavior"] == "offline" for r in offline["recommendations"])

    l5 = decide("Compare boiler vs heat pump retrofit under uncertainty", layer=5)
    assert all(r["layer"] == 5 for r in l5["recommendations"])


def test_inference_latency_is_instantaneous():
    # Warm up singleton
    decide("Compute thermal exergy factor of 100 MWh heat at 150 C.")
    samples = []
    for q in [
        "Calculate saturated steam exergy at 10 bar using IF97::Water",
        "Summarize Eurostat F0 blindness by country without double-counting",
        "Run Linnhoff pinch analysis and grand composite curve at delta_t_min=10 C",
        "Allocate $500,000 capex across 4 sites via MCKP with permit guardrails",
    ] * 5:
        t0 = time.perf_counter()
        decide(q)
        samples.append((time.perf_counter() - t0) * 1000.0)
    p95 = sorted(samples)[int(0.95 * len(samples))]
    assert p95 < 15.0, f"Expected p95 latency < 15 ms on CPU, got {p95:.2f} ms"


def test_cli_decide_route_and_profile(capsys: pytest.CaptureFixture[str]):
    assert (
        cli_main(
            [
                "decide",
                "Run Linnhoff pinch analysis for 4 process streams at delta_t_min=10 C",
                "--json",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert (
        out["recommendations"][0]["tool_id"]
        == "exergy-imperative/optimize_thermal_pinch"
    )

    assert cli_main(["route", "Compute cooling exergy at -10 C", "--brief"]) == 0
    plain = capsys.readouterr().out
    assert "Exergy Lab Decision" in plain
    assert "cooling_exergy" in plain

    assert cli_main(["profile", "calculate_stream", "--json"]) == 0
    prof_out = json.loads(capsys.readouterr().out)
    assert prof_out["count"] == 1
    assert prof_out["profiles"][0]["accuracy_class"] == "reference_eos"
    assert len(lookup_tool_profiles(server="information-physics")) == 10
    assert get_model_info()["tool_count"] == 60


def test_router_mcp_server_stdio_protocol():
    deadline = time.monotonic() + 10.0
    cmd = [sys.executable, "-m", "exergy_lab.router_mcp"]
    with open_probe(cmd, env={}, deadline=deadline) as probe:
        init = probe.initialize(__version__)
        assert init["serverInfo"]["name"] == ROUTER_LAYER.server_name
        assert init["serverInfo"]["version"] == __version__

        listed = probe.request("tools/list")
        names = [t["name"] for t in listed["tools"]]
        assert names == ["recommend_exergy_tools", "inspect_exergy_tool_profile"]

        rec = probe.request(
            "tools/call",
            {
                "name": "recommend_exergy_tools",
                "arguments": {
                    "task": "Allocate $250,000 capex across 5 sites via MCKP",
                    "top_k": 3,
                },
            },
        )
        assert rec["isError"] is False
        sc = rec["structuredContent"]
        assert sc["ok"] is True
        assert any(
            r["tool_id"] == "information-physics/allocate_portfolio"
            for r in sc["recommendations"]
        )

        prof = probe.request(
            "tools/call",
            {
                "name": "inspect_exergy_tool_profile",
                "arguments": {"tool": "evaluate_case"},
            },
        )
        assert prof["isError"] is False
        assert prof["structuredContent"]["count"] == 1
        assert "example_args" in prof["structuredContent"]["profiles"][0]
        probe.finish()


def test_verified_example_args_schema_metadata_and_abstention_guidance():
    pinch_res = decide(
        "Run Linnhoff pinch analysis for 4 hot and cold process streams at delta_t_min=10 C.",
        top_k=3,
    )
    top_pinch = pinch_res["recommendations"][0]
    assert top_pinch["tool_id"] == "exergy-imperative/optimize_thermal_pinch"
    assert "example_args" in top_pinch
    assert "t_in_c" in top_pinch["example_args"]["streams"][0]
    assert top_pinch["input_hints"]

    brief_res = decide(
        "Run Linnhoff pinch analysis for 4 hot and cold process streams at delta_t_min=10 C.",
        top_k=3,
        include_examples=False,
    )
    assert "example_args" not in brief_res["recommendations"][0]

    ig = decide(
        "Air (ideal gas, c_p = 1.005 kJ/(kg*K), k = 1.4, R = 0.287 kJ/(kg*K)) enters "
        "an adiabatic nozzle at 622 K and 0.81 MPa and exits at 0.12 MPa."
    )
    assert ig["abstention"]["mode"] == "abstain_ideal_gas_closed_form"
    assert "calculator" in ig["abstention"]["recommended_action"].lower()

    phase = decide(
        "Determine the phase of water at 558.0 C and 2600.0 kPa. Report only phase_name."
    )
    assert phase["abstention"]["mode"] == "abstain_unsupported_state_pair"
    assert "2-of-6" in phase["abstention"]["recommended_action"].lower()

    cs_prof = lookup_tool_profiles("quantity-and-quality/calculate_stream")[0]
    assert "example_args" in cs_prof
    assert "secondary_example_args" in cs_prof
    assert cs_prof["input_hints"]

    alloc_prof = lookup_tool_profiles("information-physics/allocate_portfolio")[0]
    assert "enums" in alloc_prof["schema_metadata"]
    assert "optimizer" in alloc_prof["schema_metadata"]["enums"]
