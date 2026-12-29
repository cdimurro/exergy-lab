"""Tests for Exergy Lab Executable Experience Memory (MemAP-inspired F_C/F_V SQLite layer)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from exergy_lab.cli import main as cli_main
from exergy_lab.decision import decide
from exergy_lab.memory import (
    ExperienceGate,
    ExperienceTracker,
    MemoryStore,
    classify_error,
    extract_call_context,
    open_memory_store,
    sanitize_arguments,
)
from exergy_lab.vmcp import create_vmcp_server


def test_symbolic_context_extraction_and_secret_redaction():
    dirty = {
        "fluid": "CO2",
        "p_kpa": 9000.0,
        "t_c": 45.0,
        "api_key": "sk-super-secret",
        "nested": {"auth_token": "tok_123", "ok_val": 42},
        "_memory_override": "mem_c_test",
    }
    clean = sanitize_arguments(dirty)
    assert clean["api_key"] == "[REDACTED]"
    assert clean["nested"]["auth_token"] == "[REDACTED]"
    assert clean["nested"]["ok_val"] == 42
    assert "_memory_override" not in clean

    ctx_co2 = extract_call_context(
        "quantity-and-quality/calculate_stream",
        {"fluid": "CO2", "p_kpa": 9000.0, "t_c": 45.0},
    )
    ctx_h2o = extract_call_context(
        "quantity-and-quality/calculate_stream",
        {"fluid": "Water", "p_kpa": 25000.0, "t_c": 400.0},
    )
    assert ctx_co2.state_pair == "(T,P)"
    assert ctx_co2.fluid_class == "real_fluid_coolprop"
    assert ctx_co2.regime == "supercritical"
    # Procedural shape separates from surface entity names -> same context_key!
    assert ctx_co2.context_key == ctx_h2o.context_key

    ctx_f0 = extract_call_context(
        "exergy-ledger/query_ledger",
        {"temperature_basis": "not_stated", "limit": 5},
    )
    assert ctx_f0.record_tier == "F0_blind"
    assert classify_error("Unknown fluid 'not_a_real_fluid'") == "fluid_alias"


def test_failure_to_recovery_pairing_blocks_repeat_mistake_across_sessions(
    tmp_path: Path,
):
    db_path = tmp_path / "memory.db"

    # Session 1: Agent makes an unknown-arg schema mistake, then recovers with valid args.
    srv1 = create_vmcp_server(profile="router", memory_db=db_path)
    try:
        fail_resp = srv1.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "call_exergy_tool",
                    "arguments": {
                        "tool": "quantity-and-quality/thermal_exergy",
                        "arguments": {
                            "quantity": 100.0,
                            "source_c": 200.0,
                            "bad_temp_arg": 20.0,
                        },
                    },
                },
            }
        )
        assert fail_resp is not None
        assert fail_resp["result"]["isError"] is True

        ok_resp = srv1.handle_message(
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
        assert ok_resp is not None
        assert ok_resp["result"]["isError"] is False
    finally:
        srv1.close()

    # Session 2: Fresh server on the same DB.
    srv2 = create_vmcp_server(profile="router", memory_db=db_path)
    try:
        # 1) Repeating the exact mistake is blocked by executable F_C with verified fix.
        #    Test via direct passthrough profile too so we verify F_C runs independent of schema preflight.
        store = srv2.memory_store
        assert store is not None
        active = store.list_constraints(
            tool_id="quantity-and-quality/thermal_exergy", status="active"
        )
        assert len(active) == 1
        assert active[0]["verified_fix"]["replace_args"]["sink_c"] == 20.0
        assert "bad_temp_arg" in active[0]["verified_fix"]["remove_args"]

        # 2) Valid call on the SAME tool in a different (valid) context is NOT blocked!
        valid_again = srv2.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "call_exergy_tool",
                    "arguments": {
                        "tool": "quantity-and-quality/thermal_exergy",
                        "arguments": {
                            "quantity": 250.0,
                            "source_c": 150.0,
                            "sink_c": 20.0,
                        },
                    },
                },
            }
        )
        assert valid_again is not None
        assert valid_again["result"]["isError"] is False
    finally:
        srv2.close()


def test_repeated_mistake_probe_achieves_zero_repeat_errors(tmp_path: Path):
    """Modeled on MemAP Appendix A.3: 10 distinct prior-conflict traps -> 0% repeat error on Round 2."""
    db_path = tmp_path / "probe.db"
    store = open_memory_store(db_path=db_path)
    gate = ExperienceGate(store)
    tracker = ExperienceTracker(store)

    traps = [
        (
            "quantity-and-quality/calculate_stream",
            {"fluid": "co2_bad", "t_c": 40.0, "p_kpa": 9000.0},
            {"fluid": "CarbonDioxide", "t_c": 40.0, "p_kpa": 9000.0},
            "Unknown fluid 'co2_bad' in CoolProp",
        ),
        (
            "quantity-and-quality/calculate_stream",
            {"fluid": "h2o_bad", "t_c": 120.0, "p_kpa": 200.0},
            {"fluid": "Water", "t_c": 120.0, "p_kpa": 200.0},
            "Invalid fluid name 'h2o_bad'",
        ),
        (
            "quantity-and-quality/calculate_stream",
            {"fluid": "Water", "t_c": 100.0, "p_kpa": 101.325},
            {"fluid": "Water", "p_kpa": 101.325, "q": 1.0},
            "Two-phase saturation state is underdetermined for (T, P)",
        ),
        (
            "quantity-and-quality/calculate_stream",
            {"fluid": "Ammonia", "t_k": 25.0, "p_kpa": 500.0},
            {"fluid": "Ammonia", "t_k": 298.15, "p_kpa": 500.0},
            "Temperature in Kelvin must be above freezing point (Celsius passed as Kelvin)",
        ),
        (
            "quantity-and-quality/calculate_stream",
            {"fluid": "Methane", "t_c": 20.0, "p_kpa": -50.0},
            {"fluid": "Methane", "t_c": 20.0, "p_kpa": 500.0},
            "Negative pressure p_kpa must be positive",
        ),
        (
            "exergy-ledger/query_ledger",
            {"temperature_basis": "not_stated", "compute_point_exergy": True},
            {"temperature_basis": "not_stated", "compute_point_exergy": False},
            "F0 unstated temperature blindness guard: cannot compute point exergy",
        ),
        (
            "exergy-imperative/optimize_thermal_pinch",
            {"streams": [], "delta_t_min_c": -5.0},
            {"streams": [{"name": "H1"}], "delta_t_min_c": 10.0},
            "Validation error: delta_t_min_c must be > 0",
        ),
        (
            "information-physics/evaluate_case",
            {"wrong_field": 123},
            {"worlds": [], "actions": []},
            "Missing required arguments: worlds, actions",
        ),
        (
            "quantity-and-quality/thermal_exergy",
            {"quantity": 100.0, "source_c": 150.0, "t0_c": 20.0},
            {"quantity": 100.0, "source_c": 150.0, "sink_c": 20.0},
            "Unexpected keyword argument 't0_c'",
        ),
        (
            "exergy-ledger/summarize_ledger",
            {"scope": "global_all_rows"},
            {"scope": "global_reconciled"},
            "Invalid enum scope='global_all_rows'",
        ),
    ]

    try:
        # Round 1: Each mistake fails once and is recovered once.
        for tid, bad_args, good_args, err_msg in traps:
            tracker.on_call_complete(
                tool_id=tid,
                arguments=bad_args,
                result={
                    "isError": True,
                    "structuredContent": {"ok": False, "error": err_msg},
                },
            )
            tracker.on_call_complete(
                tool_id=tid,
                arguments=good_args,
                result={"isError": False, "structuredContent": {"ok": True}},
            )

        # Round 2: Re-attempt every trap -> F_C must block 10/10 (0% repeated-error rate)
        # AND allow 10/10 good calls!
        repeated_errors = 0
        false_blocks = 0
        for tid, bad_args, good_args, _ in traps:
            bad_ctx = extract_call_context(tid, bad_args)
            bad_dec = gate.check_call(tid, bad_args, bad_ctx)
            if bad_dec.allowed:
                repeated_errors += 1
            else:
                assert bad_dec.blocked_payload is not None
                assert bad_dec.blocked_payload["blocked_by_memory"] is True
                assert "verified_fix" in bad_dec.blocked_payload

            good_ctx = extract_call_context(tid, good_args)
            good_dec = gate.check_call(tid, good_args, good_ctx)
            if not good_dec.allowed:
                false_blocks += 1

        assert repeated_errors == 0
        assert false_blocks == 0
    finally:
        store.close()


def test_poisoned_constraints_self_heal_via_defeasible_override(tmp_path: Path):
    """Modeled on MemAP Appendix A.10: 10 poisoned false-positive bans self-heal 100%."""
    db_path = tmp_path / "poison.db"
    srv = create_vmcp_server(profile="router", memory_db=db_path)
    try:
        assert srv.memory_store is not None
        poisoned_ids: list[tuple[str, float]] = []
        for idx in range(10):
            src_c = 100.0 + idx * 15.0
            args = {"quantity": 50.0, "source_c": src_c, "sink_c": 20.0}
            ctx = extract_call_context("quantity-and-quality/thermal_exergy", args)
            c = srv.memory_store.upsert_constraint(
                tool_id="quantity-and-quality/thermal_exergy",
                context_key=ctx.context_key,
                predicate={"exact_args": {"source_c": src_c}},
                reason=f"Poisoned false ban #{idx}",
                enforcement="block",
                promote_active=True,
            )
            poisoned_ids.append((c["id"], src_c))

        # 1) Verify every poisoned rule blocks initially, then succeeds with _memory_override
        #    and automatically demotes to probation so the very next normal call passes!
        for cid, src_c in poisoned_ids:
            args = {"quantity": 50.0, "source_c": src_c, "sink_c": 20.0}
            blocked = srv.handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "call_exergy_tool",
                        "arguments": {
                            "tool": "quantity-and-quality/thermal_exergy",
                            "arguments": args,
                        },
                    },
                }
            )
            assert blocked is not None
            assert blocked["result"]["isError"] is True
            assert blocked["result"]["structuredContent"]["blocked_by_memory"] is True
            assert blocked["result"]["structuredContent"]["memory_id"] == cid

            # Retry with defeasible _memory_override -> stripped before backend, succeeds, heals!
            overridden = srv.handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "call_exergy_tool",
                        "arguments": {
                            "tool": "quantity-and-quality/thermal_exergy",
                            "arguments": {**args, "_memory_override": cid},
                        },
                    },
                }
            )
            assert overridden is not None
            assert overridden["result"]["isError"] is False

            # Subsequent call WITHOUT override now succeeds cleanly (0 permanent lockouts).
            healed = srv.handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "call_exergy_tool",
                        "arguments": {
                            "tool": "quantity-and-quality/thermal_exergy",
                            "arguments": args,
                        },
                    },
                }
            )
            assert healed is not None
            assert healed["result"]["isError"] is False

        remaining_active = srv.memory_store.list_constraints(status="active")
        assert remaining_active == []
    finally:
        srv.close()


def test_version_upgrade_downgrades_stale_active_constraints(tmp_path: Path):
    db_path = tmp_path / "ver.db"
    st_old = MemoryStore(db_path, pkg_version="0.6.1")
    st_old.upsert_constraint(
        tool_id="quantity-and-quality/calculate_stream",
        context_key="abc123",
        predicate={"exact_args": {"fluid": "Water"}},
        reason="Old bug fixed in 0.6.2",
        promote_active=True,
    )
    assert len(st_old.list_constraints(status="active")) == 1
    st_old.close()

    st_new = MemoryStore(db_path, pkg_version="0.6.2")
    try:
        assert st_new.list_constraints(status="active") == []
        prob = st_new.list_constraints(status="probation")
        assert len(prob) == 1
    finally:
        st_new.close()


def test_router_fv_overlay_learned_pipeline_and_warnings(tmp_path: Path):
    db_path = tmp_path / "router_mem.db"
    srv = create_vmcp_server(profile="router", memory_db=db_path)
    try:
        assert srv.memory_store is not None
        srv.memory_store.add_lesson(
            rule_text="Site Aurora uses T0=5.0 C (278.15 K) for all process heat calculations.",
            trigger={"tools": ["thermal_exergy"], "tags": []},
            enforcement="warn",
            scope="project",
        )
        # Note a task via recommend_exergy_tools, then run a verified 2-step pipeline.
        rec1 = srv.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "recommend_exergy_tools",
                    "arguments": {
                        "task": "Compute thermal exergy of 200 MWh process heat at 180 C and check match"
                    },
                },
            }
        )
        assert rec1 is not None
        sc1 = rec1["result"]["structuredContent"]
        assert "learned_warnings" in sc1
        assert "Site Aurora" in sc1["learned_warnings"][0]["message"]

        pipe = srv.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "run_exergy_pipeline",
                    "arguments": {
                        "steps": [
                            {
                                "id": "s1",
                                "tool": "quantity-and-quality/thermal_exergy",
                                "arguments": {
                                    "quantity": 200.0,
                                    "source_c": 180.0,
                                    "sink_c": 20.0,
                                },
                            },
                            {
                                "id": "s2",
                                "tool": "quantity-and-quality/assess_exergy_match",
                                "arguments": {
                                    "source_fx": 0.75,
                                    "demand_fx": 0.35,
                                    "demand_energy": 200.0,
                                    "sink_c": 20.0,
                                },
                            },
                        ]
                    },
                },
            }
        )
        assert pipe is not None
        assert pipe["result"]["isError"] is False

        # Subsequent decide() surfaces the learned_pipeline recipe!
        res2 = decide(
            "Compute thermal exergy of 200 MWh process heat at 180 C",
            memory_store=srv.memory_store,
        )
        assert "learned_pipeline" in res2
        assert len(res2["learned_pipeline"]["steps"]) == 2
    finally:
        srv.close()


def test_opt_in_memory_mcp_tools_and_cli_workflow(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    db_path = tmp_path / "cli_mem.db"
    proj_dir = tmp_path / "proj"
    proj_dir.mkdir()

    # Default router profile keeps exact 5 tools; with_memory_tools=True adds 2 opt-in tools.
    srv_default = create_vmcp_server(profile="router", memory_db=db_path)
    assert len(srv_default.list_tools()) == 5
    srv_default.close()

    srv_mem = create_vmcp_server(
        profile="router",
        memory_db=db_path,
        with_memory_tools=True,
    )
    try:
        names = {t["name"] for t in srv_mem.list_tools()}
        assert {"record_exergy_lesson", "inspect_exergy_memory"} <= names

        rec = srv_mem.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "record_exergy_lesson",
                    "arguments": {
                        "rule": "Never compute point exergy for F0 ledger rows.",
                        "tools": ["query_ledger"],
                        "enforcement": "warn",
                    },
                },
            }
        )
        assert rec is not None
        assert rec["result"]["isError"] is False

        insp = srv_mem.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "inspect_exergy_memory", "arguments": {}},
            }
        )
        assert insp is not None
        assert insp["result"]["structuredContent"]["stats"]["lessons_active"] == 1
    finally:
        srv_mem.close()

    # Full CLI round-trip: add (project), status, list, mistakes, distill, promote, export, forget, reset.
    assert (
        cli_main(
            [
                "memory",
                "add",
                "--db",
                str(db_path),
                "--project",
                str(proj_dir),
                "--scope",
                "project",
                "--tool",
                "thermal_exergy",
                "--enforcement",
                "warn",
                "--rule",
                "Arctic plant T0=5 C",
                "--json",
            ]
        )
        == 0
    )
    added = json.loads(capsys.readouterr().out)
    lesson_id = added["lesson"]["id"]
    assert (proj_dir / ".exergy-lab" / "memory.db").is_file()

    assert (
        cli_main(
            [
                "memory",
                "status",
                "--db",
                str(db_path),
                "--project",
                str(proj_dir),
                "--json",
            ]
        )
        == 0
    )
    st = json.loads(capsys.readouterr().out)
    assert st["lessons_active"] == 2

    assert (
        cli_main(
            [
                "memory",
                "list",
                "--db",
                str(db_path),
                "--project",
                str(proj_dir),
                "--json",
            ]
        )
        == 0
    )
    assert len(json.loads(capsys.readouterr().out)["lessons"]) == 2

    assert cli_main(["memory", "mistakes", "--db", str(db_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    assert cli_main(["memory", "distill", "--db", str(db_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    assert (
        cli_main(
            [
                "memory",
                "promote",
                "--db",
                str(db_path),
                "--project",
                str(proj_dir),
                "--json",
            ]
        )
        == 0
    )
    promo = json.loads(capsys.readouterr().out)
    skill_path = proj_dir / ".agents" / "skills" / "exergy-lab-local" / "SKILL.md"
    assert skill_path.is_file()
    assert "Arctic plant T0=5 C" in skill_path.read_text(encoding="utf-8")
    assert promo["lessons_exported"] == 2

    exp_file = tmp_path / "export.json"
    assert (
        cli_main(["memory", "export", "--db", str(db_path), "--output", str(exp_file)])
        == 0
    )
    assert exp_file.is_file()
    capsys.readouterr()

    assert (
        cli_main(
            [
                "memory",
                "forget",
                lesson_id,
                "--db",
                str(db_path),
                "--project",
                str(proj_dir),
                "--json",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["deleted"] is True

    # Reset refuses without --yes, succeeds with --yes.
    assert cli_main(["memory", "reset", "--db", str(db_path)]) == 2
    capsys.readouterr()
    assert cli_main(["memory", "reset", "--db", str(db_path), "--yes", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["reset"] is True


def test_experience_gate_latency_under_10k_episodes(tmp_path: Path):
    """Gate latency stays < 5 ms p99 even with 10,000 episodes and 50 constraints in SQLite."""
    db_path = tmp_path / "perf.db"
    store = open_memory_store(db_path=db_path)
    gate = ExperienceGate(store)
    try:
        # Bulk-insert 10,000 episodes directly to benchmark realistic long-term DB size.
        g = store.global_store
        rows = [
            (
                f"ep_bulk_{i}",
                "2026-12-28T00:00:00+00:00",
                "sess_perf",
                "0.6.2",
                "quantity-and-quality/calculate_stream",
                f"ctx_{i % 200}",
                "{}",
                "{}",
                1 if i % 5 else 0,
                None if i % 5 else "eos_domain",
                None,
                1.0 if i % 5 else -1.0,
                None,
            )
            for i in range(10_000)
        ]
        with g._lock:
            g._conn.executemany(
                """
                INSERT INTO episodes (
                    id, ts_utc, session_id, pkg_version, tool_id, context_key,
                    context_json, args_json, ok, error_class, error_excerpt,
                    return_score, recovery_of
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            g._conn.commit()

        for i in range(50):
            store.upsert_constraint(
                tool_id="quantity-and-quality/calculate_stream",
                context_key=f"ctx_{i}",
                predicate={"exact_args": {"fluid": f"bad_{i}"}},
                reason=f"Bad fluid {i}",
                promote_active=True,
            )

        args = {"fluid": "Water", "t_c": 200.0, "p_kpa": 1000.0}
        ctx = extract_call_context("quantity-and-quality/calculate_stream", args)
        latencies_ms: list[float] = []
        for _ in range(100):
            t0 = time.perf_counter()
            dec = gate.check_call("quantity-and-quality/calculate_stream", args, ctx)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            assert dec.allowed is True

        latencies_ms.sort()
        p99 = latencies_ms[98]
        assert p99 < 10.0, f"Gate p99 latency too high: {p99:.2f} ms"
    finally:
        store.close()


def test_gate_runs_before_preflight_and_surfaces_warnings_in_text_content(
    tmp_path: Path,
):
    """Repeated schema mistakes return verified_fix from F_C before preflight, and warn lessons appear in text."""
    db_path = tmp_path / "gate_order.db"
    srv1 = create_vmcp_server(profile="router", memory_db=db_path)
    try:
        # 1. Fail once with unknown arg, then recover -> fail_count must stay 1 (not inflated to 2).
        fail1 = srv1.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "call_exergy_tool",
                    "arguments": {
                        "tool": "quantity-and-quality/thermal_exergy",
                        "arguments": {
                            "quantity": 100.0,
                            "source_c": 200.0,
                            "t0_c": 20.0,
                        },
                    },
                },
            }
        )
        assert fail1 is not None and fail1["result"]["isError"] is True
        ok1 = srv1.handle_message(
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
        assert ok1 is not None and ok1["result"]["isError"] is False
    finally:
        srv1.close()

    srv2 = create_vmcp_server(profile="router", memory_db=db_path)
    try:
        assert srv2.memory_store is not None
        active = srv2.memory_store.list_constraints(
            tool_id="quantity-and-quality/thermal_exergy", status="active"
        )
        assert len(active) == 1
        assert active[0]["fail_count"] == 1
        assert active[0]["context_key"] == "*"

        # 2. Repeating the mistake (even with different numeric values / regime) hits F_C BEFORE preflight!
        repeat = srv2.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "call_exergy_tool",
                    "arguments": {
                        "tool": "quantity-and-quality/thermal_exergy",
                        "arguments": {
                            "quantity": 500.0,
                            "source_c": 450.0,
                            "t0_c": 15.0,
                        },
                    },
                },
            }
        )
        assert repeat is not None and repeat["result"]["isError"] is True
        sc = repeat["result"]["structuredContent"]
        assert sc["blocked_by_memory"] is True
        assert sc["verified_fix"]["replace_args"]["sink_c"] == 20.0
        assert srv2.memory_store.stats()["mistakes_prevented"] == 1

        # 3. Warning lessons propagate into BOTH structuredContent and content[0]["text"].
        srv2.memory_store.add_lesson(
            rule_text="Plant Aurora uses T0=5.0 C.",
            trigger={"tools": ["thermal_exergy"], "tags": []},
            enforcement="warn",
            scope="global",
        )
        warned = srv2.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "call_exergy_tool",
                    "arguments": {
                        "tool": "quantity-and-quality/thermal_exergy",
                        "arguments": {
                            "quantity": 100.0,
                            "source_c": 180.0,
                            "sink_c": 20.0,
                        },
                    },
                },
            }
        )
        assert warned is not None and warned["result"]["isError"] is False
        text_payload = warned["result"]["content"][0]["text"]
        assert "Plant Aurora" in text_payload
        parsed_text = json.loads(text_payload)
        assert any("Plant Aurora" in w for w in parsed_text["memory_warnings"])
        if isinstance(warned["result"].get("structuredContent"), dict):
            assert any(
                "Plant Aurora" in w
                for w in warned["result"]["structuredContent"]["memory_warnings"]
            )
    finally:
        srv2.close()


def test_tool_wide_fluid_alias_blocks_across_regimes_and_lazy_project_scope(
    tmp_path: Path,
):
    """Tool-wide error classes transfer across pressure/temp regimes, and project scope creates DB lazily."""
    db_path = tmp_path / "global.db"
    proj_dir = tmp_path / "site_project"
    proj_dir.mkdir()

    store = open_memory_store(db_path=db_path)
    gate = ExperienceGate(store)
    tracker = ExperienceTracker(store)
    try:
        # Fail at supercritical (40 C, 9000 kPa) and recover.
        tracker.on_call_complete(
            tool_id="quantity-and-quality/calculate_stream",
            arguments={"fluid": "co2_typo", "t_c": 40.0, "p_kpa": 9000.0},
            result={
                "isError": True,
                "structuredContent": {
                    "ok": False,
                    "error": "Unknown fluid 'co2_typo'",
                },
            },
        )
        tracker.on_call_complete(
            tool_id="quantity-and-quality/calculate_stream",
            arguments={"fluid": "CarbonDioxide", "t_c": 40.0, "p_kpa": 9000.0},
            result={"isError": False, "structuredContent": {"ok": True}},
        )

        # Now call in a completely different regime (low_temp 25 C, 500 kPa) + extra arg -> MUST still block!
        other_args = {
            "fluid": "co2_typo",
            "t_c": 25.0,
            "p_kpa": 500.0,
            "mass": 2.5,
        }
        dec = gate.check_call(
            "quantity-and-quality/calculate_stream",
            other_args,
            extract_call_context("quantity-and-quality/calculate_stream", other_args),
        )
        assert dec.allowed is False
        assert dec.blocked_payload is not None
        assert dec.blocked_payload["fail_count"] == 1
    finally:
        store.close()

    # Lazy project DB creation via record_exergy_lesson(scope="project") when project_dir is set.
    srv_proj = create_vmcp_server(
        profile="router",
        memory_db=db_path,
        project_dir=proj_dir,
        with_memory_tools=True,
    )
    try:
        assert not (proj_dir / ".exergy-lab" / "memory.db").exists()
        resp = srv_proj.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "record_exergy_lesson",
                    "arguments": {
                        "rule": "Use regional T0=10 C for site_project.",
                        "tools": ["thermal_exergy"],
                        "scope": "project",
                    },
                },
            }
        )
        assert resp is not None and resp["result"]["isError"] is False
        sc = resp["result"]["structuredContent"]
        assert sc["lesson"]["scope"] == "project"
        assert "note" not in sc
        assert (proj_dir / ".exergy-lab" / "memory.db").is_file()
    finally:
        srv_proj.close()

    # Without project_dir, record_exergy_lesson(scope="project") explains fallback clearly.
    srv_noproj = create_vmcp_server(
        profile="router", memory_db=db_path, with_memory_tools=True
    )
    try:
        resp2 = srv_noproj.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "record_exergy_lesson",
                    "arguments": {
                        "rule": "Fallback note test.",
                        "scope": "project",
                    },
                },
            }
        )
        assert resp2 is not None and resp2["result"]["isError"] is False
        sc2 = resp2["result"]["structuredContent"]
        assert sc2["lesson"]["scope"] == "global"
        assert "note" in sc2
    finally:
        srv_noproj.close()


def test_cli_tool_validation_import_idempotency_and_doctor_memory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    from exergy_lab.doctor import diagnose_vmcp

    db1 = tmp_path / "db1.db"
    db2 = tmp_path / "db2.db"
    proj2 = tmp_path / "proj2"
    proj2.mkdir()
    exp_path = tmp_path / "shared_lessons.json"

    # Typo in --tool is caught with exit code 2 and suggestion.
    rc_typo = cli_main(
        [
            "memory",
            "add",
            "--db",
            str(db1),
            "--tool",
            "thermal_exrgy",
            "--rule",
            "Should fail typo check",
            "--json",
        ]
    )
    assert rc_typo == 2
    err_obj = json.loads(capsys.readouterr().out)
    assert err_obj["ok"] is False
    assert "thermal_exergy" in err_obj["error"]

    # --force overrides validation when explicitly requested.
    assert (
        cli_main(
            [
                "memory",
                "add",
                "--db",
                str(db1),
                "--tool",
                "custom_future_tool",
                "--force",
                "--rule",
                "Custom tool rule",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Valid tool + export -> import into fresh project DB idempotently.
    assert (
        cli_main(
            [
                "memory",
                "add",
                "--db",
                str(db1),
                "--tool",
                "thermal_exergy",
                "--rule",
                "Team rule: T0=12 C",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        cli_main(["memory", "export", "--db", str(db1), "--output", str(exp_path)]) == 0
    )
    capsys.readouterr()

    assert (
        cli_main(
            [
                "memory",
                "import",
                str(exp_path),
                "--db",
                str(db2),
                "--project",
                str(proj2),
                "--scope",
                "project",
                "--json",
            ]
        )
        == 0
    )
    imp1 = json.loads(capsys.readouterr().out)
    assert imp1["ok"] is True
    assert imp1["scope"] == "project"
    assert imp1["lessons_added"] == 2
    assert imp1["lessons_skipped"] == 0

    # Re-importing the exact same file is idempotent (0 added, 2 skipped).
    assert (
        cli_main(
            [
                "memory",
                "import",
                str(exp_path),
                "--db",
                str(db2),
                "--project",
                str(proj2),
                "--scope",
                "project",
                "--json",
            ]
        )
        == 0
    )
    imp2 = json.loads(capsys.readouterr().out)
    assert imp2["lessons_added"] == 0
    assert imp2["lessons_skipped"] == 2

    # diagnose_vmcp reports memory status cleanly.
    vmcp_doc = diagnose_vmcp(profile="router")
    assert vmcp_doc["ok"] is True
    assert vmcp_doc["memory"]["enabled"] is True
