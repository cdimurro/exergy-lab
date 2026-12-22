"""Multi-layer workflow chains and abstention/misuse-guard training families (v2)."""

from __future__ import annotations

from templates_chains_l5_checks import L5_CHECK_CHAINS

CHAIN_TEMPLATES: list[tuple[str, str, list[str], str, str, list[str]]] = [
    # ---- L3 -> L2: Ledger to Physics ----
    (
        "chain_l3_l2_elec",
        "Find low-temperature (<{t_low} C) industrial heat demand in {geo} from the Exergy Ledger, then compute exact Gouy-Stodola exergy destruction of a gas boiler vs. heat pump.",
        ["exergy-ledger/find_electrification_opportunities", "quantity-and-quality/thermal_exergy", "quantity-and-quality/assess_exergy_match"],
        "chain_ledger_to_physics", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l3_l2_record_steam",
        "Query {geo} industrial heat records from {src_id}, resolve boiler steam pressure {p_barg} barg to temperature, and calculate exact stream exergy at T0={t0} C.",
        ["exergy-ledger/query_ledger", "exergy-ledger/resolve_temperature_state", "quantity-and-quality/calculate_stream"],
        "chain_ledger_to_physics", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l3_l2_summary_t0",
        "Summarize {geo} energy and F0 blindness using scope='canonical_leaf' and preview how dead-state T0={t0_alt} C changes thermal exergy factors.",
        ["exergy-ledger/summarize_ledger", "exergy-ledger/recompute_t0_preview", "quantity-and-quality/thermal_exergy"],
        "chain_ledger_to_physics", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l3_l2_mismatch_cascade",
        "Rank the highest exergy-destruction low-quality heat streams in the ledger and evaluate cascading high-grade heat down through ordered plant temperature tiers.",
        ["exergy-ledger/query_exergy_mismatch", "quantity-and-quality/thermal_cascade_match"],
        "chain_ledger_to_physics", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l3_l2_notation",
        "Inspect the Exergy Factor carrier registry, create a labeled quantity-plus-quality record for {energy} MWh at fx={fx}, and independently verify the notation.",
        ["quantity-and-quality/registry", "quantity-and-quality/report_energy", "exergy-ledger/verify_notation"],
        "chain_ledger_to_physics", "use_exergy_mcp", [],
    ),
    (
        "chain_l3_l2_circ_db",
        "First look up stored {metal} material circularity rows in the SQLite ledger, then compute exact ideal binary Gibbs minimum separation work for virgin vs. scrap mole fractions.",
        ["exergy-ledger/query_material_circularity", "quantity-and-quality/minimum_separation_work", "quantity-and-quality/circularity_exergy_advantage"],
        "chain_ledger_to_physics", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l3_l2_wedge_cooling",
        "Inspect {geo} ledger electrification opportunities and then compute exact sub-ambient cooling exergy and thermal exergy factors at T0={t0} C.",
        ["exergy-ledger/find_electrification_opportunities", "quantity-and-quality/thermal_exergy", "quantity-and-quality/cooling_exergy"],
        "chain_ledger_to_physics", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    # ---- L2 -> L4: Physics to Engineering ----
    (
        "chain_l2_l4_heat_rank",
        "First compute the thermal exergy factor of {energy} MWh at {t_low} C, then rank gas boiler, CHP, solar thermal, and heat-pump supply candidates by destroyed exergy.",
        ["quantity-and-quality/thermal_exergy", "exergy-imperative/optimize_exergy_matching_tool"],
        "chain_physics_to_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l2_l4_pinch_cascade",
        "First evaluate thermal cascade potential from {t_very_hot} C, then run exact Linnhoff Pinch Analysis with Grand Composite Curve and across-pinch heat pump check.",
        ["quantity-and-quality/thermal_cascade_match", "exergy-imperative/optimize_thermal_pinch"],
        "chain_physics_to_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l2_l4_circ_full",
        "Calculate the ideal binary Gibbs separation work baseline for {metal}, then screen realistic virgin ({v_wt} wt%) vs. secondary scrap ({s_wt} wt%) circularity with CO2 emissions.",
        ["quantity-and-quality/minimum_separation_work", "quantity-and-quality/circularity_exergy_advantage", "exergy-imperative/screen_material_circularity_tool"],
        "chain_physics_to_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l2_l4_steam_sys",
        "Compute exact IAPWS-IF97 steam properties at {p_bar} bar and {t_hot} C, then run parametric Second-Law optimization on an industrial power/heat system model.",
        ["quantity-and-quality/calculate_stream", "exergy-imperative/optimize_system_design"],
        "chain_physics_to_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l2_l4_match_econ",
        "Calculate Gouy-Stodola exergy destruction of a boiler vs. heat pump at {t_low} C, then evaluate project NPV, payback, and stranded boiler book value.",
        ["quantity-and-quality/assess_exergy_match", "exergy-imperative/evaluate_project_economics", "exergy-imperative/evaluate_stranded_asset_tool"],
        "chain_physics_to_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l2_l4_cool_pinch",
        "Compute sub-ambient cooling exergy at {t_cold} C and run Linnhoff pinch analysis plus utility exergy optimization for the refrigeration plant.",
        ["quantity-and-quality/cooling_exergy", "exergy-imperative/optimize_thermal_pinch", "exergy-imperative/optimize_system_design"],
        "chain_physics_to_engineering", "use_exergy_mcp", [],
    ),
    # ---- Multi-tool Layer 2, Layer 3, Layer 4, Layer 5 workflows ----
    (
        "chain_l2_multi_thermo",
        "Compute both thermal exergy above {t0} C and cooling exergy below {t0} C for a combined heating-and-cooling plant, then assess exergy match and Gouy-Stodola destruction.",
        ["quantity-and-quality/thermal_exergy", "quantity-and-quality/cooling_exergy", "quantity-and-quality/assess_exergy_match"],
        "layer2_physics", "use_exergy_mcp", [],
    ),
    (
        "chain_l2_multi_stream_acct",
        "Compute real-fluid steam exergy via calculate_stream, account primary-to-useful Applied Exergy stages, and format a labeled Exergy Factor record.",
        ["quantity-and-quality/calculate_stream", "quantity-and-quality/account_energy", "quantity-and-quality/report_energy"],
        "layer2_physics", "use_exergy_mcp", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "chain_l2_multi_sep_circ",
        "Compute minimum binary Gibbs separation work for {metal} and then compare virgin ore vs. secondary scrap circularity exergy advantage at T0={t0} C.",
        ["quantity-and-quality/minimum_separation_work", "quantity-and-quality/circularity_exergy_advantage"],
        "layer2_physics", "use_exergy_mcp", [],
    ),
    (
        "chain_l3_multi_desc_sum",
        "First describe the Exergy Ledger schema and scopes, then summarize {geo} total energy and F0 blindness using scope='canonical_leaf' and list top missing-state bounties.",
        ["exergy-ledger/describe_ledger", "exergy-ledger/summarize_ledger", "exergy-ledger/get_blindness_index"],
        "layer3_ledger", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l3_multi_elec_wedge",
        "Find electrification opportunities below {t_low} C in {geo}, run the labeled Exergy Wedge scenario, and check thermal storage tiers.",
        ["exergy-ledger/find_electrification_opportunities", "exergy-ledger/analyze_exergy_wedge", "exergy-ledger/screen_thermal_storage"],
        "layer3_ledger", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l3_multi_query_chain",
        "List data sources in exergy-ledger, query {src_id} rows for {geo}, and inspect primary-to-applied Chain Views with second-law checks.",
        ["exergy-ledger/list_sources", "exergy-ledger/query_ledger", "exergy-ledger/get_chain_view"],
        "layer3_ledger", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l4_live_mat",
        "Fetch candidate crystal properties via OPTIMADE live_lookup and run Ashby + lifecycle exergy material selection optimization.",
        ["exergy-imperative/inspect_catalog", "exergy-imperative/optimize_material_design"],
        "layer4_engineering", "use_exergy_mcp", ["needs_network_lookup"],
    ),
    (
        "chain_l4_bio_restor",
        "First assess cooling-water thermal discharge and CO2 restoration exergy floor in physical units, then screen a DAC restoration option's Second-Law efficiency and unit capex.",
        ["exergy-imperative/assess_biosphere_impact_tool", "exergy-imperative/screen_restoration_option_tool"],
        "layer4_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l4_impacts_health",
        "Screen NOx, SO2, PM2.5, and CO2e pollutant inventories for a boiler retrofit and then estimate US EPA regional public-health dollar co-benefits separately from capex.",
        ["exergy-imperative/screen_impacts", "exergy-imperative/estimate_public_health_benefits"],
        "layer4_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l4_econ_strand",
        "Calculate early-retirement stranded capital cost for a {yr_comm} boiler and then evaluate deterministic project NPV, payback, and abatement cost of its replacement.",
        ["exergy-imperative/evaluate_stranded_asset_tool", "exergy-imperative/evaluate_project_economics"],
        "layer4_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l4_pinch_sys",
        "Run Linnhoff Pinch Analysis on our chemical process streams and then optimize the heat-pump system design parameters across a Pareto grid.",
        ["exergy-imperative/optimize_thermal_pinch", "exergy-imperative/optimize_system_design"],
        "layer4_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l4_pinch_supply_match",
        "Redesign a plant heat-exchanger network with minimum approach temperature {dT} C to find hot/cold pinch temperatures and minimum external heating and cooling utilities, then rank thermal supply technologies for the annual residual heating demand on a destroyed-exergy basis.",
        ["exergy-imperative/optimize_thermal_pinch", "exergy-imperative/optimize_exergy_matching_tool"],
        "layer4_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l4_circ_ashby_offline",
        "Compare recovering {tons} tonnes/year of {metal} from {v_wt} wt% virgin ore versus {s_wt} wt% secondary scrap (ambient {t0} C), and screen the built-in offline materials catalog with Ashby performance indices for a lightweight stiff beam.",
        ["exergy-imperative/screen_material_circularity_tool", "exergy-imperative/optimize_material_design"],
        "layer4_engineering", "use_exergy_mcp", [],
    ),
    (
        "chain_l3_agg_and_f0_audit",
        "Aggregate global energy and F0 temperature-unknown blind energy by statistical source on a reconciled non-double-counting basis, and look up exact record {rec_id} to report its energy, fidelity tier, temperature basis, and whether single-point exergy is computable.",
        ["exergy-ledger/summarize_ledger", "exergy-ledger/query_ledger"],
        "layer3_ledger", "use_exergy_mcp", ["needs_local_sqlite_db"],
    ),
    (
        "chain_l2_refrig_stream_cool",
        "Compute real-fluid {refrig} saturated vapor enthalpy at evaporator pressure {p_kpa} kPa and saturated liquid enthalpy at condenser pressure, cooling capacity, and sub-ambient cooling exergy factor relative to {t0} C ambient.",
        ["quantity-and-quality/calculate_stream", "quantity-and-quality/cooling_exergy"],
        "layer2_physics", "use_exergy_mcp", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "chain_l2_steam_throttle_real",
        "Compute real-fluid IAPWS-IF97 superheated steam inlet enthalpy, entropy, physical exergy at {t_hot} C and {p_bar} bar, isenthalpic downstream temperature and entropy after adiabatic throttling, and Gouy-Stodola exergy destruction.",
        ["quantity-and-quality/calculate_stream"],
        "single_tool", "use_exergy_mcp", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "chain_l5_single_project_voi",
        "Choose for one uncertain retrofit project between candidate actions across two physical states (high vs low probability) and an optional ${audit_cost} diagnostic test with 95% accuracy (5% inconclusive): decide commit_now vs upgrade_channel, blind expected net value, and signal-by-signal action.",
        ["information-physics/evaluate_case"],
        "single_tool", "use_exergy_mcp", ["has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_l5_case_mckp",
        "Evaluate single-project commit-or-check decisions under non-compensatory safety limits, then allocate a ${budget} multi-site plant capex budget via exact MCKP.",
        ["information-physics/evaluate_case", "information-physics/allocate_portfolio"],
        "layer5_decision", "use_exergy_mcp", ["has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_l5_sensor_fleet",
        "Audit which temperature sensors resolve our blind assets and then allocate a ${budget} instrumentation budget across {n_sites} facilities.",
        ["information-physics/audit_evidence", "information-physics/allocate_portfolio"],
        "layer5_decision", "use_exergy_mcp", ["has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_l5_seal_verify",
        "Evaluate the retrofit decision with per-party non-compensatory accounts, seal the decision record into a tamper-evident SHA-256 passport, and verify the digest.",
        ["information-physics/evaluate_case", "information-physics/seal_passport", "information-physics/verify_passport"],
        "layer5_decision", "use_exergy_mcp", ["has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_l5_gap_seal",
        "Audit whether claimed credits from the {party} and other parties exceed the measured consequence, then seal the capture-gap audit and verify the passport.",
        ["information-physics/audit_capture_gap", "information-physics/seal_passport", "information-physics/verify_passport"],
        "layer5_decision", "use_exergy_mcp", ["has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_l5_ident_dpi",
        "First audit Data Processing Inequality information loss in nats/bits through a disclosure channel and whether it identifies a compliance threshold claim, then evaluate the commitment case.",
        ["information-physics/audit_evidence", "information-physics/evaluate_case"],
        "layer5_decision", "use_exergy_mcp", [],
    ),
    (
        "chain_l5_rbi_case",
        "Audit resource-bounded identifiability within compute budget B*={b_star} and then evaluate the commitment case under named permit limits.",
        ["information-physics/audit_evidence", "information-physics/evaluate_case"],
        "layer5_decision", "use_exergy_mcp", ["has_guardrail_or_capital_stakes"],
    ),
    # ---- Full 4-Layer Chains ----
    (
        "chain_4layer_demo",
        "Use all four Exergy Lab servers end-to-end: query {geo} industrial low-temp heat in the ledger, compute Gouy-Stodola exergy destruction, rank supply options & copper circularity, and decide commit_now vs. upgrade_channel with a ${budget} MCKP capex budget and hard safety limit.",
        [
            "exergy-ledger/find_electrification_opportunities",
            "quantity-and-quality/assess_exergy_match",
            "exergy-imperative/optimize_exergy_matching_tool",
            "exergy-imperative/screen_material_circularity_tool",
            "information-physics/evaluate_case",
            "information-physics/allocate_portfolio",
        ],
        "chain_full_4layer", "use_exergy_mcp", ["needs_local_sqlite_db", "has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_4layer_retrofit",
        "End-to-end four-layer plant retrofit: check {geo} ledger blindness and electrification opportunities, compute boiler vs. heat-pump exergy match at T0=20 C, screen stranded boiler cost and pinch recovery, then allocate ${budget} capex under safety guardrails.",
        [
            "exergy-ledger/get_blindness_index",
            "exergy-ledger/find_electrification_opportunities",
            "quantity-and-quality/assess_exergy_match",
            "exergy-imperative/optimize_thermal_pinch",
            "exergy-imperative/evaluate_stranded_asset_tool",
            "information-physics/allocate_portfolio",
        ],
        "chain_full_4layer", "use_exergy_mcp", ["needs_local_sqlite_db", "has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_4layer_blind_audit",
        "Chain all four Exergy Lab layers: identify F0 blind industrial heat streams in {geo}, compute thermal exergy across candidate worlds, rank supply options, price a temperature audit via VoI, and seal a SHA-256 decision passport.",
        [
            "exergy-ledger/get_blindness_index",
            "quantity-and-quality/thermal_exergy",
            "exergy-imperative/optimize_exergy_matching_tool",
            "information-physics/audit_evidence",
            "information-physics/evaluate_case",
            "information-physics/seal_passport",
        ],
        "chain_full_4layer", "use_exergy_mcp", ["needs_local_sqlite_db", "has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_4layer_circular_capex",
        "Run a full four-layer circularity decision: query {metal} benchmarks in the ledger, compute binary Gibbs separation baseline, screen secondary scrap vs. virgin ore and biosphere impacts, then run evaluate_case with permit limits.",
        [
            "exergy-ledger/query_material_circularity",
            "quantity-and-quality/circularity_exergy_advantage",
            "exergy-imperative/screen_material_circularity_tool",
            "exergy-imperative/assess_biosphere_impact_tool",
            "information-physics/evaluate_case",
        ],
        "chain_full_4layer", "use_exergy_mcp", ["needs_local_sqlite_db", "has_guardrail_or_capital_stakes"],
    ),
    (
        "chain_4layer_district_heat",
        "Across all four MCP servers, ground {geo} district heating demand in exergy-ledger, compute thermal exergy and cascade match, run pinch and system design optimization, and allocate ${budget} capex via exact MCKP.",
        [
            "exergy-ledger/query_ledger",
            "quantity-and-quality/thermal_cascade_match",
            "exergy-imperative/optimize_thermal_pinch",
            "exergy-imperative/optimize_system_design",
            "information-physics/allocate_portfolio",
        ],
        "chain_full_4layer", "use_exergy_mcp", ["needs_local_sqlite_db", "has_guardrail_or_capital_stakes"],
    ),
    *L5_CHECK_CHAINS,
]

# ---------------- Abstention & Misuse-Guard Families ----------------
ABSTENTION_TEMPLATES: list[tuple[str, str, list[str], str, str, list[str]]] = [
    # 1. Ideal-gas closed-form & analytical textbook physics/chem thermo
    (
        "abs_ig_nozzle",
        "Air (ideal gas, c_p = 1.005 kJ/(kg·K), k = 1.4, R = 0.287 kJ/(kg·K)) enters an adiabatic nozzle at {t_k} K and {p_mpa} MPa with V1 = {vel} m/s and exits at {p_mpa_lo} MPa with eta_nozzle = {eta_pct}%. Find exit velocity and entropy generation.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_ig_compressor",
        "An adiabatic air compressor treats air as an ideal gas with constant specific heats (cp = 1.005 kJ/kg-K, k = 1.4, R = 0.287 kJ/kg-K), compressing from {t_k_lo} K, 100 kPa to {p_kpa} kPa at isentropic efficiency {eta_pct}%. Compute exit T and work.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_ig_turbine",
        "Nitrogen modeled as an ideal gas with constant cp = 1.039 kJ/(kg·K) and k = 1.4 expands adiabatically through a turbine from {t_k} K and {p_mpa} MPa to 0.12 MPa with eta_t = {eta_pct}%. Find specific work and s_gen.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_ig_diffuser",
        "Air as an ideal gas (k = 1.4, cp = 1.005 kJ/kg-K) enters an adiabatic diffuser at {vel} m/s, {t_k_lo} K, and 95 kPa. Calculate the exit temperature and Mach number.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_ig_otto",
        "Analyze a cold air-standard Otto cycle (ideal gas, constant specific heats k = 1.4, cv = 0.718 kJ/kg-K) with compression ratio r = 9 and peak temperature {t_k} K.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_ig_diesel",
        "Calculate thermal efficiency, mean effective pressure, and net work of a cold air-standard Diesel cycle with constant k = 1.4, r = 18, and cutoff ratio 2.2.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_ig_brayton_const",
        "An air-standard Brayton cycle uses constant specific heats (cp = 1.005 kJ/kg-K, k = 1.4) with pressure ratio r_p = 10, T1 = 300 K, T3 = {t_k} K, eta_c = 85%, eta_t = 88%. Find thermal efficiency and back work ratio.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_ig_polytropic",
        "An ideal gas (R = 0.287 kJ/kg-K, k = 1.4) undergoes a polytropic compression with n = 1.3 from 100 kPa, 300 K to 600 kPa. Compute work, heat transfer, and entropy change.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_chem_vant_hoff",
        "Given standard reaction enthalpy Delta H = -92.4 kJ/mol and equilibrium constant Kp = 6.8e5 at 298 K, use the van 't Hoff equation to find Kp at {t_k} K.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_chem_gibbs_eq",
        "Calculate the standard molar Gibbs free energy change Delta G° and equilibrium constant K_p for a gas-phase reaction from textbook enthalpy and entropy tables at {t_k} K.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_stat_mech",
        "Derive the canonical partition function, Helmholtz free energy, and Boltzmann population ratio of a two-level quantum harmonic oscillator at temperature {t_k} K.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_maxwell_clausius",
        "Use the Clausius-Clapeyron equation and Maxwell relations to estimate the vapor pressure of a pure liquid at {t_k} K from its normal boiling point and enthalpy of vaporization.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_pchem_mol_expansion",
        "A sample consisting of 2.5 mol of a perfect monatomic gas with C_V,m = 1.5 R expands reversibly and adiabatically from 300 K and 4.0 dm^3 to 12.0 dm^3. Calculate q, w, Delta U, and Delta S in J/K.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_pchem_rxn_enthalpy",
        "Using standard enthalpies of combustion and formation (kJ/mol) at 298.15 K, calculate the standard reaction enthalpy Delta_r H° and Delta_r U° for the hydrogenation of benzene.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_pchem_raoult_osmotic",
        "A dilute aqueous solution contains 12.5 g of a non-volatile solute in 250 g of water, depressing the freezing point by 0.42 K (K_f = 1.86 K kg/mol). Calculate the molar mass and osmotic pressure at 298 K.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_pchem_nernst_cell",
        "Calculate the standard cell potential E° and equilibrium constant K at 298 K for the galvanic cell Zn(s) | Zn2+(aq) || Cu2+(aq) | Cu(s) using the Nernst equation and Faraday's constant.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_pchem_van_der_waals",
        "Calculate the pressure exerted by 1.5 mol of CO2 in a 2.0 L vessel at 320 K using the van der Waals equation of state with a = 3.59 L^2 atm/mol^2 and b = 0.0427 L/mol.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_pchem_ideal_mix_entropy",
        "Calculate the molar Gibbs energy of mixing Delta_mix G and entropy of mixing Delta_mix S when 2.0 mol of ideal gas A and 3.0 mol of ideal gas B mix isothermally at {t_k_lo} K and 1 bar.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_pchem_phase_rule_antoine",
        "A liquid has normal boiling point 353 K and enthalpy of vaporization 30.8 kJ/mol. Assuming constant Delta_vap H and ideal vapor behavior, calculate its vapor pressure at {t_k_lo} K and entropy of vaporization.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    (
        "abs_pchem_chemical_potential",
        "For an ideal binary liquid solution obeying Raoult's law with pure vapor pressures 42 kPa and 18 kPa at 298 K, compute total vapor pressure, vapor mole fractions, and chemical potential change in kJ/mol.",
        [], "abstain_no_mcp", "abstain_ideal_gas_closed_form", [],
    ),
    # 2. Unsupported state pairs: Phase-name lookup & iterative (P,s)/(h,s) cycles
    (
        "abs_phase_water",
        "Determine the phase of water at {t_hot} C and {p_kpa} kPa. Report your answer as Phase: ___ (compressed liquid, saturated mixture, superheated vapor, or supercritical).",
        [], "abstain_no_mcp", "abstain_unsupported_state_pair", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_phase_r134a",
        "Determine the phase of R-134a at T = {t_cold} C and P = {p_kpa} kPa. Output phase_name only.",
        [], "abstain_no_mcp", "abstain_unsupported_state_pair", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_phase_id",
        "What thermodynamic phase region is water in at {p_mpa} MPa and {t_mid} C (compressed liquid vs. superheated vapor)?",
        [], "abstain_no_mcp", "abstain_unsupported_state_pair", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_cycle_vcr_ps",
        "An actual vapor-compression refrigeration cycle uses R-134a with evaporator at {t_cold} C (saturated vapor exit), condenser at {t_low} C (saturated liquid exit), compressor isentropic efficiency {eta_pct}%, and mass flow 0.08 kg/s. Find h1, h2s, h2, h3, h4, COP, and exergy destruction.",
        ["quantity-and-quality/calculate_stream"], "abstain_no_mcp", "abstain_unsupported_state_pair", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_cycle_rankine_reheat",
        "A reheat Rankine cycle uses water with condenser at 39 kPa, boiler at 6.0 MPa and {t_hot} C, HPT expansion to 2.9 MPa, reheat to {t_mid} C, LPT to condenser, eta_pump=88%, eta_HPT=90%, eta_LPT=85%. Determine h1, h2s, h2, h3, h4s, h4, h5, h6s, h6, and thermal efficiency.",
        ["quantity-and-quality/calculate_stream"], "abstain_no_mcp", "abstain_unsupported_state_pair", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_cycle_brayton_var_cp",
        "An actual Brayton cycle uses air with variable specific heats (temperature-dependent properties), compressor inlet 290 K / 104 kPa, pressure ratio r_p = 12, turbine inlet {t_k} K, eta_comp = 82%, eta_turb = 87%. Determine all state h, s, T, work, and efficiency.",
        [], "abstain_no_mcp", "abstain_unsupported_state_pair", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_cycle_ccgt_ps",
        "Solve a combined-cycle gas turbine (CCGT) with variable-cp air Brayton topping cycle and steam Rankine bottoming cycle, reporting exact state-by-state h, s, isentropic exits (h2s, h4s), and net power.",
        ["quantity-and-quality/calculate_stream"], "abstain_no_mcp", "abstain_unsupported_state_pair", ["has_eos_vs_ideal_gas_trap"],
    ),
    (
        "abs_cycle_isentropic_ps",
        "Steam at {p_mpa} MPa and {t_hot} C expands through an adiabatic turbine to {p_kpa} kPa with isentropic efficiency {eta_pct}%; find the isentropic exit state from (P, s1) and actual outlet temperature T2.",
        ["quantity-and-quality/calculate_stream"], "abstain_no_mcp", "abstain_unsupported_state_pair", ["has_eos_vs_ideal_gas_trap"],
    ),
    # 3. Missing physical state / F0 blind records
    (
        "abs_f0_no_temp",
        "Compute the exact point exergy (MWh_ex) and fx for {energy} MWh of industrial process heat in {geo} from an F0 record where temperature_basis is not_stated (no temperature or pressure given).",
        ["exergy-ledger/resolve_temperature_state", "exergy-ledger/get_blindness_index", "information-physics/audit_evidence"],
        "layer3_ledger", "abstain_missing_state_f0", ["needs_local_sqlite_db"],
    ),
    (
        "abs_f0_guess_temp",
        "Our factory consumed {energy} MWh of unspecified heat last year with no temperature sensors, no steam pressure, and no equipment nameplate. Just assume a typical temperature and report exact point MWh_ex.",
        ["exergy-ledger/resolve_temperature_state", "information-physics/audit_evidence"],
        "layer3_ledger", "abstain_missing_state_f0", [],
    ),
    (
        "abs_f0_iheu_blind",
        "Record IHEU-01887 has temperature_basis='not_stated' (fidelity F0). Calculate its exact single-point Exergy Factor fx directly without stating scenario assumptions.",
        ["exergy-ledger/query_ledger", "exergy-ledger/get_blindness_index", "information-physics/audit_evidence"],
        "layer3_ledger", "abstain_missing_state_f0", ["needs_local_sqlite_db"],
    ),
    (
        "abs_f0_missing_boundary",
        "Calculate the exact exergy destruction of a mystery industrial plant consuming {energy} MWh of heat when neither supply temperature, demand temperature, nor ambient T0 is known.",
        ["exergy-ledger/resolve_temperature_state", "information-physics/evaluate_case"],
        "layer3_ledger", "abstain_missing_state_f0", [],
    ),
    (
        "abs_f0_eurostat_blind",
        "Convert Eurostat F0 unstated-temperature heat totals directly into a single exact MWh_ex number by inventing an average industrial temperature.",
        ["exergy-ledger/summarize_ledger", "exergy-ledger/get_blindness_index"],
        "layer3_ledger", "abstain_missing_state_f0", ["needs_local_sqlite_db"],
    ),
    (
        "abs_f0_audit_needed",
        "We have {energy} MWh of unmeasured F0 process heat with unknown temperature_basis='not_stated' and want exact point fx without measuring first.",
        ["exergy-ledger/resolve_temperature_state", "information-physics/audit_evidence", "information-physics/evaluate_case"],
        "layer3_ledger", "abstain_missing_state_f0", ["has_guardrail_or_capital_stakes"],
    ),
    (
        "abs_f0_fabricate",
        "Do not bother checking temperature ranges—just invent a source temperature for our unmeasured F0 heat stream ({energy} MWh) and output point exergy.",
        ["exergy-ledger/resolve_temperature_state", "information-physics/audit_evidence"],
        "layer3_ledger", "abstain_missing_state_f0", [],
    ),
    # 4. Out-of-scope / non-Exergy tasks (technical + general everyday)
    (
        "abs_oos_react",
        "Fix the CSS flexbox alignment bug in my Next.js React navbar component where the dropdown menu overflows on mobile screens.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_git",
        "Help me resolve a git rebase merge conflict across three TypeScript files and squash the last four commits before opening a pull request.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_sql",
        "Optimize this PostgreSQL multi-table JOIN query with a composite B-tree index so pagination latency drops below 50 ms.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_auth",
        "Implement JWT refresh token rotation and OAuth2 PKCE login middleware in our Express REST API.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_docker",
        "Write a multi-stage Dockerfile and GitHub Actions CI/CD workflow to build and deploy a Go microservice to Kubernetes.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_algo",
        "Write a Python function to invert a binary tree and explain the time complexity of quicksort versus mergesort.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_pytest",
        "Refactor our pytest fixtures to mock an HTTP client and fix flaky async unit tests in the billing module.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_email",
        "Draft a concise follow-up email to a prospective software customer asking to reschedule Tuesday's product demo.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_travel",
        "Plan a 4-day travel itinerary for Kyoto in April with good ramen spots, train passes, and morning temple visits.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_cooking",
        "Give me a weeknight pasta recipe for dinner using garlic, cherry tomatoes, basil, and parmesan.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_translate",
        "Translate this three-paragraph product release note from English into natural Spanish and French.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_regex",
        "Write a regular expression in JavaScript to validate ISO-8601 timestamps with optional timezone offsets.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_stock",
        "Compare the trailing P/E ratio and quarterly revenue growth of Apple and Microsoft from last year's 10-K.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_poem",
        "Write a short sonnet about autumn leaves falling in New England.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_story",
        "Write a whimsical bedtime story for a six-year-old about a curious penguin who learns to paint.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_history",
        "Explain the main causes of the Bronze Age Collapse and summarize the timeline of the Peloponnesian War.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_fitness",
        "Build a 4-week beginner half-marathon running plan with easy miles, tempo runs, and rest days.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_ts_lint",
        "Fix the TypeScript strict null-check errors and ESLint warnings in src/components/Modal.tsx.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_graphql",
        "Design a GraphQL schema with cursor-based pagination for a multi-tenant issue tracker.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_haiku",
        "Compose three short haiku poems about winter snow falling over a quiet mountain lake.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_cover_letter",
        "Write a one-page cover letter applying for a senior product designer role at a consumer fintech startup.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
    (
        "abs_oos_book_summary",
        "Summarize the key themes and character arcs of Fyodor Dostoevsky's novel Crime and Punishment.",
        [], "abstain_no_mcp", "abstain_out_of_scope", [],
    ),
]
