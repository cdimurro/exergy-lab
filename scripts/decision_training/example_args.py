"""Live-verified example arguments and concise input contracts for schema-heavy MCP tools."""

from __future__ import annotations

from typing import Any

# Every example_args entry below is verified directly against the live MCP servers.
TOOL_INPUT_SPECS: dict[str, dict[str, Any]] = {
    "quantity-and-quality/calculate_stream": {
        "input_hints": [
            "Pass flat fields inside `request` (never nested state dicts). Single-state lookup needs only `stream_type='fluid'`, `fluid`, `mass` (kg), and either (`temperature_c`, `pressure_pa`) or (`pressure_pa`, `vapor_quality`).",
            "Units: pressure in Pa (1 bar = 100000 Pa, 1 kPa = 1000 Pa), temperature in C, mass in kg (`mass_unit` accepts mass units like 'kg'/'t', NOT 'kg/s'; use `mass_flow_kg_s` for flowrate).",
            "Single-state response exposes `metadata.enthalpy_kj_kg`, `metadata.entropy_kj_kg_k`, `metadata.reference_enthalpy_kj_kg`, and `metadata.reference_entropy_kj_kg_k`.",
            "For two-state heat transfer, add `inlet_*` and `outlet_*` flat fields plus `reported_energy_basis='enthalpy_change'` and `output_unit='kWh'`.",
            "For a single (P,h) throttling or (P,s) isentropic state inversion, run 2-3 secant `(T_guess, P2)` single-state calls and interpolate T in a local script/calculator.",
        ],
        "example_args": {
            "request": {
                "stream_type": "fluid",
                "fluid": "Water",
                "mass": 1.0,
                "temperature_c": 450.0,
                "pressure_pa": 4000000.0,
                "reference_temperature_c": 20.0,
            }
        },
        "secondary_example_args": {
            "request": {
                "stream_type": "fluid",
                "fluid": "R134a",
                "mass": 1.0,
                "pressure_pa": 200000.0,
                "vapor_quality": 1.0,
                "reference_temperature_c": 20.0,
            }
        },
    },
    "quantity-and-quality/account_energy": {
        "input_hints": [
            "Pass stage objects (`primary`, `secondary`, `final`, `useful`) inside `request`, each with `quantity`, `unit`, and `exergy_factor` (or `applied_exergy`). Do not pass `method` or `stages`.",
        ],
        "example_args": {
            "request": {
                "primary": {"quantity": 100.0, "unit": "MWh", "exergy_factor": 1.0},
                "useful": {"quantity": 85.0, "unit": "MWh", "exergy_factor": 0.25},
                "output_exergy_unit": "MWh_ex",
            }
        },
    },
    "quantity-and-quality/thermal_exergy": {
        "input_hints": [
            "Units: `source_c` and `sink_c` in degrees C (`sink_c` defaults to 20.0 C); `source_c` must be above `sink_c` (use `cooling_exergy` for sub-ambient).",
        ],
        "example_args": {
            "quantity": 500.0,
            "source_c": 180.0,
            "sink_c": 20.0,
            "unit": "MWh_th",
        },
    },
    "quantity-and-quality/cooling_exergy": {
        "input_hints": [
            "Units: `cold_service_c` and `ambient_sink_c` in degrees C; `cold_service_c` must be strictly below `ambient_sink_c`.",
        ],
        "example_args": {
            "quantity": 100.0,
            "cold_service_c": -10.0,
            "ambient_sink_c": 20.0,
            "unit": "kW_cooling",
        },
    },
    "quantity-and-quality/assess_exergy_match": {
        "input_hints": [
            "Supply dimensionless `source_fx` and `demand_fx` in (0, 1], plus either `first_law_efficiency` (0-1) or `cop` (>0) and `demand_energy`.",
        ],
        "example_args": {
            "source_fx": 1.0,
            "demand_fx": 0.25,
            "demand_energy": 100.0,
            "first_law_efficiency": 0.9,
            "sink_c": 20.0,
            "unit": "MWh",
        },
    },
    "quantity-and-quality/thermal_cascade_match": {
        "input_hints": [
            "`demands` is a list of `[temp_c, energy]` two-element numeric arrays (NOT dicts), ordered from high to low temperature.",
        ],
        "example_args": {
            "source_temp_c": 600.0,
            "demands": [[200.0, 100.0], [80.0, 150.0]],
            "sink_c": 20.0,
            "unit": "MWh",
        },
    },
    "exergy-ledger/summarize_ledger": {
        "input_hints": [
            "Use `scope='global_reconciled'` (default) or `'canonical_leaf'` for non-double-counting totals; `group_by` supports `source_id`, `geo_code`, `sector_code`, `carrier`, `stage`, `fidelity_tier`.",
        ],
        "example_args": {
            "group_by": "source_id",
            "scope": "global_reconciled",
            "limit": 20,
        },
    },
    "exergy-ledger/query_ledger": {
        "input_hints": [
            "Pass exact `record_id` (e.g. `'IHEU-01887'`) for single-row audit, or filter by `source_id`/`geo_code`/`sector_code`/`fidelity_tier`. Unknown F0 temperatures stay null.",
        ],
        "example_args": {
            "record_id": "IHEU-01887",
        },
    },
    "exergy-ledger/resolve_temperature_state": {
        "input_hints": [
            "Supply measured `source_c`, steam pressure (`pressure_bar_gauge`, `pressure_bar_abs`, or `pressure_psi_g`), nameplate temps, or `process_key`. Never invent a temperature for F0 rows.",
        ],
        "example_args": {
            "energy_mwh": 1000.0,
            "carrier": "steam",
            "pressure_bar_gauge": 6.0,
            "sink_c": 20.0,
        },
    },
    "exergy-imperative/optimize_thermal_pinch": {
        "input_hints": [
            "Each stream dict in `streams` MUST use exact keys `name`, `t_in_c`, `t_out_c`, `cp_kw_per_k` (NOT `supply_temp_c` or `heat_capacity_flowrate_kw_per_k`). Hot vs cold is inferred from `t_in_c > t_out_c` (optional `kind`: `'hot'`/`'cold'`).",
        ],
        "example_args": {
            "streams": [
                {"name": "H1", "t_in_c": 170.0, "t_out_c": 60.0, "cp_kw_per_k": 3.0},
                {"name": "C1", "t_in_c": 20.0, "t_out_c": 135.0, "cp_kw_per_k": 2.0},
            ],
            "delta_t_min_c": 10.0,
            "ambient_temp_c": 20.0,
        },
    },
    "exergy-imperative/optimize_exergy_matching_tool": {
        "input_hints": [
            "Omit `candidates` to rank the built-in standard thermal supply options (`natural-gas-boiler`, `heat-pump`, `waste-heat-cascade`, `chp`, `solar-thermal`, etc.) by destroyed exergy.",
        ],
        "example_args": {
            "demand_energy_mwh": 160.0,
            "demand_temp_c": 140.0,
            "ambient_temp_c": 20.0,
        },
    },
    "exergy-imperative/optimize_material_design": {
        "input_hints": [
            "Valid `mode`: `'selection'`, `'composite'`, `'thermal_stack'`. Valid `objective` (12): `stiff_tie`, `stiff_beam`, `stiff_panel`, `strong_tie`, `strong_beam`, `strong_panel`, `thermal_insulator`, `light_insulator`, `heat_spreader`, `thermal_storage`, `electrical_conductor`, `specific_energy_electrode`.",
            "Omit `category` to screen ALL built-in materials (there is NO `category='structural'`; valid categories are `structural_metal`, `composite`, `construction`, `thermal_insulation`, `refractory`, `thermal_storage`, `electronics_thermal`, `electrochemical`, `bio_feedstock`, `process_media`).",
            "Omit `live_materials` to stay 100% offline on the bundled catalog.",
        ],
        "example_args": {
            "mode": "selection",
            "objective": "stiff_beam",
        },
    },
    "exergy-imperative/optimize_system_design": {
        "input_hints": [
            "Valid `mode`: `'parametric'` (with `model` and optional `params`/`param_grid`) or `'bottleneck'` (with `components` list).",
            "Valid `model` (18): `steam_cycle`, `brayton_cycle`, `orc_cycle`, `heat_pump`, `multistage_compressor`, `furnace_recuperator`, `heat_exchanger`, `electrolyzer`, `fuel_cell`, `battery_pack`, `electronics_cooling`, `power_to_methanol`, `fischer_tropsch_esaf`, `green_ammonia`, `biofuel_hefa`, `biofuel_ethanol`, `biofuel_btl_gasification`, `biomethane_upgrading`.",
        ],
        "example_args": {
            "mode": "parametric",
            "model": "heat_pump",
            "ambient_temp_c": 20.0,
        },
    },
    "exergy-imperative/screen_material_circularity_tool": {
        "input_hints": [
            "Valid `mode`: `'circularity'` (virgin vs scrap recovery using `material_code` like `'CU'`, `'AL'`, `'FE'`, `'NI'`, `'ZN'`, `'LI'`, `mass_tonnes`, `virgin_grade_wt_pct`, `secondary_grade_wt_pct`) or `'byproduct'` (waste valorization using `pathway_id`/`waste_name`, `moisture_fraction`, `transport_distance_km`).",
            "Supply `material_code` or `molar_mass_g_per_mol` to avoid any live PubChem lookup.",
        ],
        "example_args": {
            "mode": "circularity",
            "material_code": "CU",
            "mass_tonnes": 10000.0,
            "virgin_grade_wt_pct": 0.5,
            "secondary_grade_wt_pct": 85.0,
            "ambient_temp_c": 20.0,
        },
    },
    "exergy-imperative/inspect_catalog": {
        "input_hints": [
            "Valid `kind` enum: `profiles`, `datasets`, `technology_packs`, `pack_coverage`, `health_factors`, `materials`, `system_models`, `byproducts`, `open_sources`, `live_lookup`, `workflow`, `search`.",
        ],
        "example_args": {
            "kind": "materials",
        },
    },
    "information-physics/evaluate_decision_policy": {
        "input_hints": [
            "Each option in `options` MUST use `id`, `upfront_cost_currency` (NOT `upfront_cost`), and `financial_payoff_by_world` (`{world_id: gross_return}`, NOT `outcomes`). Set `is_safe_fallback: true` on a zero-cost do-nothing baseline.",
            "Put unresolved permits/approvals in `case_guardrails` with value `null` (false = breached, true = verified pass). `checks` accepts `{id, cost, accuracy}` or explicit `matrix`.",
        ],
        "example_args": {
            "currency": "USD",
            "worlds": [
                {"id": "high_t", "probability": 0.45},
                {"id": "low_t", "probability": 0.55},
            ],
            "options": [
                {
                    "id": "direct_hx",
                    "upfront_cost_currency": 120000,
                    "financial_payoff_by_world": {"high_t": 450000, "low_t": 40000},
                },
                {
                    "id": "do_nothing",
                    "upfront_cost_currency": 0,
                    "financial_payoff_by_world": {"high_t": 0, "low_t": 0},
                    "is_safe_fallback": True,
                },
            ],
            "checks": [{"id": "downhole_log", "cost": 18000, "accuracy": 0.95}],
        },
    },
    "information-physics/allocate_decision_portfolio": {
        "input_hints": [
            "Each entry in `projects` has the same schema as `evaluate_decision_policy` (`case_id`, `worlds`, `options` with `upfront_cost_currency` + `financial_payoff_by_world`, and `case_guardrails` where unresolved permits are `null` and failed safety limits are `false`).",
            "Use `optimizer='exact_mckp'` and `budget_currency` (USD/EUR) for globally optimal discrete selection.",
        ],
        "example_args": {
            "budget_currency": 280000,
            "optimizer": "exact_mckp",
            "projects": [
                {
                    "case_id": "SITE-A",
                    "worlds": [{"id": "base", "probability": 1.0}],
                    "options": [
                        {
                            "id": "a_hp",
                            "upfront_cost_currency": 120000,
                            "financial_payoff_by_world": {"base": 365000},
                        }
                    ],
                    "case_guardrails": {"safety_limit": True},
                }
            ],
        },
    },
    "information-physics/price_measurement": {
        "input_hints": [
            "Each world in `worlds` requires `id` and `exergy_destroyed_mwh` (avoidable exergy destruction in MWh_ex) plus `probability`. Supply `candidate_measurements` (`{id, cost, accuracy}`) and `exergy_price_per_mwh_ex`.",
        ],
        "example_args": {
            "worlds": [
                {"id": "hot", "probability": 0.5, "exergy_destroyed_mwh": 400.0},
                {"id": "mild", "probability": 0.5, "exergy_destroyed_mwh": 120.0},
            ],
            "candidate_measurements": [
                {"id": "temp_meter", "cost": 5000, "accuracy": 0.95}
            ],
            "exergy_price_per_mwh_ex": 80.0,
        },
    },
}
