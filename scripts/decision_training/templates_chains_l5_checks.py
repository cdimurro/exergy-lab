"""Multi-step families that use the check-pricing, handoff and brief tools."""

from __future__ import annotations

_STAKES = ["has_guardrail_or_capital_stakes"]

L5_CHECK_CHAINS: list[tuple[str, str, list[str], str, str, list[str]]] = [
    (
        "chain_l5_rank_then_case",
        "Rank the candidate checks for this retrofit, then decide whether to commit now or run the best one first.",
        ["information-physics/rank_measurements", "information-physics/evaluate_case"],
        "layer5_decision",
        "use_exergy_mcp",
        _STAKES,
    ),
    (
        "chain_l5_case_brief",
        "Evaluate the {capex_alt} USD commitment with its permit limits and then write it up as a decision brief.",
        ["information-physics/evaluate_case", "information-physics/render_decision_brief"],
        "layer5_decision",
        "use_exergy_mcp",
        _STAKES,
    ),
    (
        "chain_l5_portfolio_brief",
        "Allocate ${budget} across {n_sites} sites and render the result as an HTML brief.",
        ["information-physics/allocate_portfolio", "information-physics/render_decision_brief"],
        "layer5_decision",
        "use_exergy_mcp",
        _STAKES,
    ),
    (
        "chain_l5_record_to_verdict",
        "Turn ledger record {rec_id} into a decision case using ${price} per MWh_ex, then decide whether to check first.",
        ["information-physics/value_exergy_match", "information-physics/evaluate_case"],
        "layer5_decision",
        "use_exergy_mcp",
        _STAKES,
    ),
    (
        "chain_l5_price_then_brief",
        "Price the temperature audit, then evaluate the case and give me the brief.",
        [
            "information-physics/price_measurement",
            "information-physics/evaluate_case",
            "information-physics/render_decision_brief",
        ],
        "layer5_decision",
        "use_exergy_mcp",
        _STAKES,
    ),
    (
        "chain_l3_l5_match_value",
        "Match {geo} process heat demand to the lowest-destruction supply, then turn that match into value entries and a commitment decision.",
        [
            "quantity-and-quality/assess_exergy_match",
            "information-physics/value_exergy_match",
            "information-physics/evaluate_case",
        ],
        "layer5_decision",
        "use_exergy_mcp",
        _STAKES,
    ),
]
