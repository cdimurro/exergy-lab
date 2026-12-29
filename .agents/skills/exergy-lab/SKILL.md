---
name: exergy-lab
description: End-to-end 4-layer Exergy Lab workflow for energy, thermodynamics, physical-state data, 15 keyless open scientific APIs, material design, thermal pinch, system design optimization, circularity/byproduct valorization, biosphere screening, and real-world capital allocation decisions across all 60 MCP tools (quantity-and-quality, exergy-ledger, exergy-imperative, information-physics).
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

### 0. Instant Decision Router & Limitations Advisor — `exergy-lab-router` (2 tools)
- Call `recommend_exergy_tools(task=...)` (or run `exergy-lab decide "<task>"` in the CLI; <3 ms pure-NumPy inference) **first** on lightweight/fast models, multi-layer workflows, or any unfamiliar schema-heavy tool. On frontier models, invoke it selectively when chaining layers, checking exact fluid/state-pair arguments, or verifying whether a task belongs in CoolProp vs. analytical ideal-gas math.
- It returns ranked tools, physically ordered multi-layer chains (Ledger -> Physics -> Engineering -> Decision), live-verified `example_args` and `input_hints` (`include_examples=True` by default) to prevent first-call schema errors, calibrated confidence, explicit abstention/misuse guards (ideal-gas constant-$c_p$ vs. CoolProp real-fluid EOS, `(P,s)`/`(P,h)` state-pair limits, `F0` unstated-temperature records, out-of-scope tasks), and per-tool accuracy, latency, and limitations cards.
- Call `inspect_exergy_tool_profile(tool=...)` (or `exergy-lab profile <tool>`) to inspect exact required arguments, `example_args`, accuracy class, network/cache behavior, and common pitfalls for any of the 60 tools.
- **Virtual MCP (vMCP v2.0) gateway mode**: When mounted via `exergy-lab vmcp --profile router` (`exergy-lab setup --vmcp router`), all 60 domain tools are accessed through 5 tools (~94% fewer tokens than the 5-server baseline): call `recommend_exergy_tools` / `inspect_exergy_tool_profile`, execute single tools via `call_exergy_tool` / `call_open_world_exergy_tool`, or chain multi-step workflows in one call via `run_exergy_pipeline` (with `$steps.<id>.<field>` / `$prev.<field>` bindings). Supports Streamable HTTP (`--transport http`), `--audit-log`, schema preflight repair hints, 10 JTBD profiles (`router`, `physics-core`, `thermal-pinch`, `circularity-esg`, `capital-decision`, `datacenter-cooling`, `steam-cycles`, `hydrogen-ccs`, `solar-storage`, `offline-strict`, `full`), and composable `+` profiles (e.g. `thermal-pinch+capital-decision`).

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
  candidate physical states into Information Physics as explicitly assumed `worlds`
  with a `blind` current channel.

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
  "search"`) for discovery, and `run_workflow` for recipes and in-response
  reports (prefer `validate-only` or `dry-run` before `execute`). MCP accepts
  `outputs` only as a validate-only/dry-run preflight, never writes an artifact,
  and rejects `execute` with output paths. For an explicitly authorized
  path-based export, use the Imperative Python API or CLI instead.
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
  optimization & sensitivity analysis across 30 Second-Law models (industrial
  thermal/power cycles, electrochemical/electronics loops, and synthetic/biofuel
  processes) or Tsatsaronis/Van Gool flowsheet bottleneck diagnosis (`mode="diagnose"`).
- **Circularity, byproduct valorization & biosphere**: Call
  `optimize_exergy_matching_tool`, `screen_material_circularity_tool` (supports
  auto-resolved molar mass via 92-element Szargut chemistry or PubChem, plus
  `mode="byproduct"` across 18 curated F1 industrial waste/byproduct valorization
  pathways computing drying penalty, transport break-even km, displaced exergy,
  avoided entropy, CO2e, and net `$/t`), `assess_biosphere_impact_tool`,
  `screen_restoration_option_tool`, and `evaluate_stranded_asset_tool`.

### 4. Close the Loop on Real-World Capital Decisions: `information-physics` (10 tools)
- **Blind or weak data (`audit_evidence`)**: Pass `worlds`, the `current_channel`
  (`observes.mode`: `blind`, `partition`, `accuracy` or `matrix`) and optional
  `candidate_channels` and `claim`. It reports which states the data cannot tell
  apart, whether the claim is identified, and which channel would resolve it.
  Price a check in money with `price_measurement`, not from this audit's ranking.
- **Single decision (`evaluate_case`)**: Pass `id` and `actions` (one with
  `is_baseline: true`). Each action maps `outcomes_by_world` to per-party effects:
  `capture` (**gross** money; the engine subtracts `capital`), `real` physical
  metrics with `fidelity`, and named `limits` (`pass`, `breach`, `unverified`).
  Add `case_limits`, `worlds`, `current_channel` and `candidate_channels`.
  Verdicts are `commit_now`, `upgrade_channel` (with a signal-by-signal
  `recommendation.signal_playbook`), `do_not_commit`, `blocked_by_limit` and
  `indeterminate_interval`.
- **What a check is worth (`price_measurement`, `rank_measurements`)**: Pass the
  same case as `case` (with `candidate_channels`; add `channel_id` to price one
  of several). The answer is the most each check is worth paying for, compared
  with acting now. A check whose results could leave no allowed action has no
  price.
- **Multi-project budget (`allocate_portfolio`)**: Pass `cases` (the same objects
  `evaluate_case` takes, unique `id`, one `currency`), `budget_currency`, and
  optional `max_projects`, `capital_basis` (`expected` or `worst_case_peak`) and
  `periods`. Keep `optimizer="exact_mckp"`. Limit-blocked or unverified cases are
  quarantined, never funded.
- **Claimed value (`audit_capture_gap`)**: Compare `capture` with
  `attributed_value`, and a physical `consequence` with parties' `claims`, to
  find over-issued attribution. Every side and claim needs `fidelity`; money sides
  also need matching `unit`, `period`, `basis` and `exclusivity_verified: true`.
  It invents no shadow prices and certifies no legal entitlement.
- **Exergy results into a case (`value_exergy_match`)**: Pass either an exergy
  `match` (returns a `value_vector`) or a `ledger_record` with
  `exergy_price_per_mwh`, `retrofit_capital` and `sensor_cost` (returns a case).
  Review `case.assumptions` before `evaluate_case`; a record with no stated
  temperature stays F0.
- **Brief (`render_decision_brief`)**: Pass an `evaluate_case`,
  `allocate_portfolio` or `audit_capture_gap` result, or a passport sealing one,
  to write it up as Markdown or HTML.
- **Seal and check (`seal_passport`, `verify_passport`)**: Seal the exact `kind`
  and `input` of one of the four calls above; verify recomputes the result and
  the SHA-256 digest. A valid passport does not show the inputs were true.
- **Render the decision record first**: For `evaluate_case` and
  `allocate_portfolio`, show `decision_record.display` verbatim before explaining
  the result. Preserve each named requirement on follow-up. Keep an unresolved
  requirement `unverified`; an unrelated pass or a favorable inspection does not
  verify it. Do not recommend action when the decision record is missing. No
  screening result grants approval or spending authority. Use the
  `information-physics evaluate` or `allocate` CLI to display the deterministic
  record independently of chat.

## Executable Experience Memory (vMCP Gateway)

When running via `exergy-lab vmcp`, Exergy Lab maintains a local SQLite experience
memory (`~/.exergy-lab/memory.db`, optionally layered with `.exergy-lab/memory.db`):

- **Heed `learned_warnings`, `memory_warnings`, and `learned_pipeline`**:
  `recommend_exergy_tools` may return up to two compact `learned_warnings` and a
  verified `learned_pipeline` recipe from past sessions; domain tool calls may also
  attach `memory_warnings` for recorded user/site rules (such as a custom plant `T0`).
- **Apply `verified_fix` on memory blocks**: If a call is rejected with
  `blocked_by_memory: true`, inspect `verified_fix` (`replace_args`, `remove_args`,
  or `use_tool`) and retry with the corrected arguments rather than repeating the
  failed call.
- **Defeasible self-healing (`_memory_override`)**: Pass `"_memory_override": "<memory_id>"`
  in the tool's `arguments` only when the current physical context genuinely differs
  from the blocked rule. A successful overridden call automatically demotes/retires
  the stale guard.
- **Managing memory**: Users can inspect or add rules via `exergy-lab memory status`,
  `exergy-lab memory mistakes`, `exergy-lab memory add`, `exergy-lab memory import`,
  or disable memory with `--no-memory` / `EXERGY_LAB_MEMORY=0`.

## Network, caches and files

Physics and decision calculations return data in the response. Ledger startup
may fetch and cache the released SQLite asset. Imperative live lookups and
calculations that resolve live inputs may contact external services and write
their local caches. A local calculation or a dry-run is not a blanket sandbox
for explicit live-source calls. Do not send private input to public data sources.
Hosted Advisor attachment and file tools are separate from the MCP workflow;
do not infer file, publication or spending authorization from tool availability.

## Non-Negotiable Reporting Rules

1. Always report **energy quantity (`MWh`) and energy quality (`fx`, `MWh_ex`, `T0`,
   `fidelity_tier`)** together.
2. Keep **priced currency (`USD`/`EUR`)**, **unpriced physics (`MWh_ex`, `MJ/K`)**,
   **named safety/permit guardrails**, and **affected parties** strictly separate.
3. Any `breach` or `unverified` limit blocks admissibility regardless of dollar
   ROI. Set a `limit_policies` tolerance only when the user states one.
4. State explicitly that tool outputs are engineering and decision screening,
   not autonomous spending or execution authority.
