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
    from information_physics import evaluate_case
    from quantity_quality import thermal_exergy_factor_c

    # Assumptions for a separate, hypothetical service, not temperatures or
    # operating conditions imputed to a Ledger record.
    energy_mwh, t0_c, boiler_c, efficiency, cop = 1000.0, 20.0, 900.0, 0.88, 3.2
    low_c, high_c = 80.0, 150.0
    useful_exergy = energy_mwh * thermal_exergy_factor_c(low_c, t0_c)
    boiler_exergy_in = energy_mwh / efficiency * thermal_exergy_factor_c(boiler_c, t0_c)
    pump_exergy_in = energy_mwh / cop  # Ambient heat drawn at T0 adds no exergy.
    plan = optimize_exergy_matching(demand_energy_mwh=energy_mwh, demand_temp_c=low_c)

    def heat_pump_effect(gross_usd: float, limit: str, avoided: float | None) -> dict:
        effect = {
            "party": "operator",
            "kind": "change",
            "capture": {
                "amount": gross_usd,
                "currency": "USD",
                "mechanism": "avoided_fuel_cost",
            },
            "limits": {"compressor_limit": limit},
        }
        if avoided is not None:
            effect["real"] = [
                {
                    "metric": "exergy_destruction_avoided",
                    "amount": avoided,
                    "unit": "MWh_ex",
                    "fidelity": "F1",
                    "direction": "higher_is_better",
                }
            ]
        return effect

    result = evaluate_case(
        {
            "id": "hypothetical-retrofit",
            "currency": "USD",
            "decision_party": "operator",
            "assumptions": [
                f"Demand temperature is {low_c:g} C or {high_c:g} C (60/40), assumed.",
                "Capital, gross payoffs, compressor limit and audit cost are assumed.",
            ],
            "worlds": [
                {"id": "low_T", "probability": 0.6},
                {"id": "high_T", "probability": 0.4},
            ],
            "current_channel": {
                "id": "annual_mwh_meter",
                "kind": "current",
                "observes": {"mode": "blind"},
            },
            "candidate_channels": [
                {
                    "id": "hypothetical_perfect_audit",
                    "kind": "candidate",
                    "cost": {"amount": 2200, "currency": "USD"},
                    "observes": {"mode": "accuracy", "value": 1.0},
                }
            ],
            "actions": [
                {
                    "id": "keep_boiler",
                    "is_baseline": True,
                    "capital": 0,
                    "outcomes_by_world": {"low_T": [], "high_T": []},
                },
                {
                    "id": "install_heat_pump",
                    "capital": 120000,
                    "outcomes_by_world": {
                        "low_T": [
                            heat_pump_effect(
                                280000, "pass", boiler_exergy_in - pump_exergy_in
                            )
                        ],
                        "high_T": [heat_pump_effect(40000, "breach", None)],
                    },
                },
            ],
        }
    )
    print(
        f"Hypothetical {energy_mwh:g} MWh service at {low_c:g} C, T0={t0_c:g} C: "
        f"{useful_exergy:.1f} MWh_ex useful, "
        f"{boiler_exergy_in - useful_exergy:.1f} / "
        f"{pump_exergy_in - useful_exergy:.1f} MWh_ex destroyed (boiler / pump)."
    )
    print(
        f"Separate scenario screens: supply={plan.best_option_name}; "
        f"decision={result['verdict']}."
    )
    print(result["decision_record"]["display"])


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
