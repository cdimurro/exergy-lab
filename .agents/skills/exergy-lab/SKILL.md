---
name: exergy-lab
description: End-to-end 4-layer Exergy Lab workflow for energy, thermodynamics, physical-state data, 15 keyless open scientific APIs, material design, thermal pinch, system design optimization, circularity/byproduct valorization, biosphere screening, and real-world capital allocation decisions across all 60 read-only MCP tools (quantity-and-quality, exergy-ledger, exergy-imperative, information-physics).
---

# Exergy Lab Agent Skill (60 MCP Tools Across 4 Servers)

Use this skill whenever a user asks about energy efficiency, electrification,
industrial heat, cooling, thermodynamic limits, material design or selection,
live scientific/materials/climate/grid/emissions API lookups, pinch analysis,
system/cycle/electrochemical/synfuel/biofuel optimization, material circularity
or industrial byproduct valorization, decarbonization trade-offs, sensor/audit
ROI, or real-world energy capital allocation. Never guess thermodynamic quality
(`fx`), never invent temperatures for `F0` blind records, and never blend
dollars with physical units or safety guardrails.

## The 4-Layer Tool Chain (60 Tools Exact)

Chain the four MCP servers in physical-to-economic order:

### 1. Ground Empirical Physical State — `exergy-ledger` (18 tools)
- Start with `describe_ledger` or `summarize_ledger` (use `scope="global_reconciled"`
  or `"canonical_leaf"` to avoid double-counting).
- Query rows with `query_ledger`, `find_electrification_opportunities`,
  `get_blindness_index`, `analyze_exergy_wedge`, `match_symbiosis`,
  `query_material_circularity`, `query_biosphere_restoration`,
  `query_exergy_mismatch`, and `evaluate_accounting_case`.
- **Rule**: Keep empirical rows separate from `reference_calculation` rows, preserve
  interval bounds (including open-ended `>1000 C` bins), and **never invent a
  temperature for an `F0` (`temperature_basis = not_stated`) row** — carry the
  candidate physical states into Layer 5 as uncertain `worlds`.

### 2. Compute Exact Thermodynamics — `quantity-and-quality` (14 tools)
- Use `thermal_exergy`, `cooling_exergy`, `calculate_stream`, and `account_energy`
  to compute exact Exergy Factor (`fx`) and accessible exergy (`MWh_ex`) at
  canonical `T0 = 20.0 C` (293.15 K).
- Use `assess_exergy_match` and `thermal_cascade_match` to compute Gouy-Stodola
  exergy destruction ($X_{\text{dest}} = T_0 S_{\text{gen}}$ in `MWh_ex` and `MJ/K`).
- For IAPWS-IF97 / CoolProp fluid-state physical exergy (steam, water, R134a),
  call `calculate_stream` with `request={"stream_type": "fluid", "fluid": "IF97::Water",
  "mass": 1.0, "temperature_c": ..., "pressure_pa": ..., "reference_temperature_c": ...,
  "reference_pressure_pa": ...}` (or `vapor_quality: 0|1` for saturated states; `metadata` returns exact CoolProp `enthalpy_kj_kg`, `entropy_kj_kg_k`, `reference_enthalpy_kj_kg`, and `reference_entropy_kj_kg_k`).
- Use `minimum_separation_work` and `circularity_exergy_advantage` for material
  recycling vs. virgin ore thermodynamic baselines (full binary Gibbs separation
  work including both target and gangue/solvent terms, never simplified $RT_0 \ln(1/x)$).

### 3. Optimize Engineering, Material & System Design + Live Open Scientific Data — `exergy-imperative` (18 tools)
- Call `capabilities` and `inspect_catalog` (`kind="profiles" | "datasets" |
  "technology_packs" | "pack_coverage" | "health_factors" | "materials" |
  "system_models" | "open_sources" | "live_lookup" | "byproducts" | "workflow" |
  "search"`) for discovery, and `run_workflow` (with optional `outputs={...}`)
  for recipes and reports (prefer `validate-only` or `dry-run` before `execute`).
- **15 keyless open scientific & engineering APIs (`inspect_catalog`)**:
  Call `inspect_catalog(kind="open_sources")` to list all 15 keyless cached APIs
  with SHA-256 provenance, and `inspect_catalog(kind="live_lookup", source=...,
  query={...})` to fetch normalized Second-Law SI data from Materials Project,
  NIST JARVIS-DFT, Materials Cloud MC3D, NOMAD (OPTIMADE), NIH PubChem, NASA
  POWER, Open-Meteo, EU JRC PVGIS, USGS Water Services, US EPA TRI & GHGRP,
  Fraunhofer ISE Energy-Charts, UK Carbon Intensity, World Bank, and OpenAlex.
- **Material design (`optimize_material_design`)**: Run Ashby structural/thermal/
  electrical/storage selection + lifecycle exergy Pareto optimization
  (`mode="selection"`, with optional `live_materials=[...]` resolved via OPTIMADE
  and 92-element Szargut chemical exergy), Voigt/Reuss/Halpin-Tsai composite
  bounds (`mode="composite"`), or multi-layer conduction/convection thermal
  stacks (`mode="thermal_stack"`).
- **Thermal integration (`optimize_thermal_pinch`)**: Run exact Linnhoff Problem
  Table pinch analysis, Grand Composite Curve, across-pinch heat pump screening,
  and $\Delta T_{\min}$ exergy-vs-area Pareto sweeps.
- **System design (`optimize_system_design`)**: Run constrained parametric
  optimization & sensitivity analysis across 18 Second-Law models (industrial
  thermal/power cycles, electrochemical/electronics loops, and synthetic/biofuel
  processes) or Tsatsaronis/Van Gool flowsheet bottleneck diagnosis (`mode="diagnose"`).
- **Circularity, byproduct valorization & biosphere**: Call
  `optimize_exergy_matching_tool`, `screen_material_circularity_tool` (supports
  auto-resolved molar mass via 92-element Szargut chemistry or PubChem, plus
  `mode="byproduct"` across 18 curated F1 industrial waste/byproduct valorization
  pathways computing drying penalty, transport break-even km, displaced exergy,
  avoided entropy, CO2e, and net `$/t`), `assess_biosphere_impact_tool`,
  `screen_restoration_option_tool`, and `evaluate_stranded_asset_tool`.

### 4. Close the Loop on Real-World Capital Decisions — `information-physics` (10 tools)
- **Single project (`evaluate_decision_policy`)**: Pass uncertain physical `worlds`
  (especially any `F0` states from `exergy-ledger`), competing real-world `options`
  (with `upfront_cost_currency`, **gross** `financial_payoff_by_world`,
  `exergy_avoided_by_world`, named per-world `guardrails`, and optional
  `externalities_by_world`), plus optional pre-commitment `checks` (sensors/audits).
  Returns `act_now`, `check_first` (with exact signal-by-signal contingency
  playbook), `do_not_act`, or `blocked_by_guardrail`.
- **Multi-project budget (`allocate_decision_portfolio`)**: Jointly allocate a
  real capital cap (`budget_currency`, optional `max_projects`,
  `capital_basis="expected"|"worst_case_peak"`) across `act_now` tiers and
  `check_first` playbooks via exact MCKP while quarantining guardrail-blocked projects.
- **Standalone measurement & compute audits**: Use `price_measurement`,
  `rank_measurement_portfolio`, `evaluate_resource_bounded_identifiability`,
  `evaluate_channel_identification`, `compute_channel_projection`, and
  `build_real_value_account`.
- **Audit seal**: Mint and verify tamper-evident SHA-256 passports with
  `export_value_case` and `verify_value_case`.

## Non-Negotiable Reporting Rules

1. Always report **energy quantity (`MWh`) and energy quality (`fx`, `MWh_ex`, `T0`,
   `fidelity_tier`)** together.
2. Keep **priced currency (`USD`/`EUR`)**, **unpriced physics (`MWh_ex`, `MJ/K`)**,
   **named safety/permit guardrails**, and **affected parties** strictly separate.
3. Any breached (`false`) or unverified (`null`) guardrail blocks admissibility
   regardless of dollar ROI.
4. State explicitly that tool outputs are verified engineering/decision support,
   not autonomous spending or execution authority.
