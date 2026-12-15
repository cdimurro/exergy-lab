"""Screen independent retrofit scenarios without filling empirical Ledger gaps."""

from __future__ import annotations


def describe_observation(row: dict) -> str:
    record = row["record_id"]
    if row["fidelity_tier"] == "F0" or row["temperature_basis"] == "not_stated":
        return (
            f"Empirical observation {record}: {row['energy_mwh']:,.1f} MWh; "
            "temperature unknown (F0), so no point exergy estimate."
        )
    return f"Empirical observation {record}: {row['energy_mwh']:,.1f} MWh."


def screen_scenario() -> None:
    from exergy_imperative import optimize_exergy_matching
    from information_physics import (
        DecisionOption,
        WorldState,
        evaluate_decision_policy,
        sensor_channel,
    )
    from quantity_quality import thermal_exergy_factor_c

    # Assumptions for a separate, hypothetical service, not temperatures or
    # operating conditions imputed to a Ledger record.
    energy_mwh, t0_c, boiler_c, efficiency, cop = 1000.0, 20.0, 900.0, 0.88, 3.2
    low_c, high_c = 80.0, 150.0
    useful_exergy = energy_mwh * thermal_exergy_factor_c(low_c, t0_c)
    boiler_exergy_in = energy_mwh / efficiency * thermal_exergy_factor_c(boiler_c, t0_c)
    pump_exergy_in = energy_mwh / cop  # Ambient heat drawn at T0 adds no exergy.
    plan = optimize_exergy_matching(demand_energy_mwh=energy_mwh, demand_temp_c=low_c)
    worlds = [
        WorldState("low_T", f"Assumed {low_c:g} C demand", 0.0, 0.6),
        WorldState("high_T", f"Assumed {high_c:g} C demand", 0.0, 0.4),
    ]
    policy = evaluate_decision_policy(
        case_id="hypothetical-retrofit",
        title="Illustrative boiler vs heat-pump retrofit",
        worlds=worlds,
        options=[
            DecisionOption(
                "keep",
                "Keep boiler",
                0.0,
                {"low_T": 0.0, "high_T": 0.0},
                is_safe_fallback=True,
            ),
            DecisionOption(
                "heat_pump",
                "Install heat pump",
                120_000.0,
                {"low_T": 280_000.0, "high_T": 40_000.0},
                exergy_avoided_by_world={"low_T": boiler_exergy_in - pump_exergy_in},
                guardrails_by_world={
                    "low_T": {"compressor_limit": True},
                    "high_T": {"compressor_limit": False},
                },
            ),
        ],
        checks=[
            sensor_channel(
                "hypothetical_perfect_audit", worlds, accuracy=1.0, cost=2_200.0
            )
        ],
    )
    print(
        f"Hypothetical {energy_mwh:g} MWh service at {low_c:g} C, T0={t0_c:g} C: "
        f"{useful_exergy:.1f} MWh_ex useful, "
        f"{boiler_exergy_in - useful_exergy:.1f} / "
        f"{pump_exergy_in - useful_exergy:.1f} MWh_ex destroyed (boiler / pump)."
    )
    print(
        f"Separate scenario screens: supply={plan.best_option_name}; decision={policy.verdict}."
    )


def main() -> None:
    from exergy_ledger.db_cache import ensure_published_db
    from exergy_ledger.storage import query_sqlite

    rows = query_sqlite(
        ensure_published_db(),
        geo_code="DEU",
        source_id="SRC-IHEU",
        carrier="heat_unspecified",
        limit=1,
    )
    if not rows:
        raise SystemExit("No matching Ledger record; confirm the data installation.")
    print(describe_observation(rows[0]))
    screen_scenario()


if __name__ == "__main__":
    main()
