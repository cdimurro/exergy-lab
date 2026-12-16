"""Canonical label vocabularies and structured output contracts for the decision model."""

from __future__ import annotations

WORKFLOW_MODES: tuple[str, ...] = (
    "single_tool",
    "layer2_physics",
    "layer3_ledger",
    "layer4_engineering",
    "layer5_decision",
    "chain_ledger_to_physics",
    "chain_physics_to_engineering",
    "chain_full_4layer",
    "abstain_no_mcp",
)

ABSTENTION_MODES: tuple[str, ...] = (
    "use_exergy_mcp",
    "abstain_ideal_gas_closed_form",
    "abstain_missing_state_f0",
    "abstain_unsupported_state_pair",
    "abstain_out_of_scope",
)

RISK_FLAGS: tuple[str, ...] = (
    "needs_network_lookup",
    "needs_local_sqlite_db",
    "has_guardrail_or_capital_stakes",
    "has_eos_vs_ideal_gas_trap",
)

ABSTENTION_GUIDANCE: dict[str, dict[str, str]] = {
    "use_exergy_mcp": {
        "decision": "use_tools",
        "reason": "Task matches deterministic Exergy Lab MCP tool capabilities.",
        "action": (
            "Invoke the top recommended Exergy Lab tool(s) in layer order, following each tool's "
            "example_args, input_hints, unit conventions, and limitations."
        ),
    },
    "abstain_ideal_gas_closed_form": {
        "decision": "abstain",
        "reason": (
            "Task specifies textbook ideal-gas / constant-cp (e.g. cp=1.005, k=1.4, R=0.287) "
            "or analytical chemical/statistical thermodynamics. CoolProp real-fluid EOS in "
            "calculate_stream differs from constant-cp ideal-gas formulas and causes regressions."
        ),
        "action": (
            "Do NOT call real-fluid CoolProp MCP tools (calculate_stream). Solve using closed-form "
            "analytical equations and execute all numerical arithmetic in a local code/calculator tool "
            "(Python or JavaScript) rather than mental math."
        ),
    },
    "abstain_missing_state_f0": {
        "decision": "use_with_caution",
        "reason": (
            "Task involves an F0 / unstated-temperature record or missing boundary state. "
            "Never fabricate a temperature or compute point exergy (fx) without measured or explicitly assumed worlds."
        ),
        "action": (
            "Use exergy-ledger/query_ledger or summarize_ledger to inspect the audited record/totals, "
            "resolve_temperature_state or get_blindness_index for state gaps, and report unknown F0 temperatures "
            "as non-computable for single-point exergy (or carry explicit candidate worlds into price_measurement / evaluate_decision_policy)."
        ),
    },
    "abstain_unsupported_state_pair": {
        "decision": "use_with_caution",
        "reason": (
            "Task asks for canonical phase-region naming or (P,s)/(h,s)/(P,h) state inversions. "
            "quantity-and-quality/calculate_stream only takes flat (T,P), (T,Q), or (P,Q) inputs "
            "and returns enthalpy/entropy in metadata without a phase-region string."
        ),
        "action": (
            "For known (T,P)/(T,Q)/(P,Q) states, call calculate_stream directly with flat fields (mass=1.0 kg). "
            "For a single isenthalpic (P,h) throttling or isentropic (P,s) exit, use 2-3 secant (T_guess, P2) calls "
            "with local script interpolation instead of a 25-call blind bisection loop; for multi-stage cycles use optimize_system_design."
        ),
    },
    "abstain_out_of_scope": {
        "decision": "abstain",
        "reason": "Task is outside Exergy Lab's physical, thermodynamic, circularity, and capital-decision scope.",
        "action": "Do not call any Exergy Lab MCP tool; handle the request directly with standard tools or reasoning.",
    },
}

RISK_WARNINGS: dict[str, str] = {
    "needs_network_lookup": (
        "Live external lookup may contact public scientific APIs and populate local disk cache. "
        "Do not send private or proprietary facility data in live_lookup queries; pass --offline-only, "
        "omit live_materials, or pass explicit local values (e.g. material_code / molar_mass_g_per_mol) to stay offline."
    ),
    "needs_local_sqlite_db": (
        "Requires the local SHA-256-verified Exergy Ledger SQLite cache (20,113 records). "
        "Run 'exergy-lab download-db' if offline, use scope='global_reconciled' or 'canonical_leaf' for totals, and never invent temperatures for F0 rows."
    ),
    "has_guardrail_or_capital_stakes": (
        "High-stakes capital/guardrail workflow: keep currency (USD/EUR), physical exergy (MWh_ex, MJ/K), "
        "affected parties, and named guardrails strictly separate. Keep unresolved approvals null, render decision_record.display verbatim first, and treat outputs as screening (not spending clearance)."
    ),
    "has_eos_vs_ideal_gas_trap": (
        "Real-fluid EOS vs. ideal-gas / state-pair caution: calculate_stream uses CoolProp real-fluid EOS "
        "with flat Pa/(T,P)/(P,Q) inputs and mass in kg (never mass_unit='kg/s'). Do not substitute CoolProp for constant-cp ideal-gas problems; "
        "for a single (P,h) or (P,s) inversion use 2-3 secant (T_guess, P2) evaluations + script interpolation rather than blind bisection."
    ),
}
