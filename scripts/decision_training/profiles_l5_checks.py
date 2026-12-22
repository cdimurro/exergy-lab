"""Metadata for the Layer 5 check-pricing, exergy-handoff and brief tools."""

from __future__ import annotations

PROFILES_L5_CHECKS: dict[str, dict] = {
    "information-physics/price_measurement": {
        "layer": 5,
        "category": "measurement_pricing",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Exact Bayesian value of one candidate check compared with acting now, using the same worlds, actions and limits as evaluate_case; returns the most the check is worth paying for ([low, high] when values are ranges) and whether its listed cost is worth it.",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Pricing one measurement, inspection, sensor or audit before buying it: the most it is worth paying for, and whether the quoted cost is worth it.",
        "limitations": [
            "Takes an evaluate_case input with candidate_channels; it does not estimate check accuracy or world probabilities for you.",
            "Gives no price when the check could leave no allowed action or its results cannot be decided from value ranges; screening only, not spending authority.",
        ],
        "common_pitfalls": [
            "Passing net instead of gross capture amounts.",
            "Omitting channel_id when the case has more than one candidate check.",
            "Reading the maximum price as the expected value of the project.",
        ],
        "pairs_with": [
            "information-physics/rank_measurements",
            "information-physics/evaluate_case",
            "information-physics/audit_evidence",
        ],
    },
    "information-physics/rank_measurements": {
        "layer": 5,
        "category": "measurement_ranking",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Ranks every candidate check in one case by value after cost (lowest estimate first) with the most each is worth paying for; checks without a price are listed last.",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Choosing which of several candidate measurements, sensors or audits to buy first for one decision.",
        "limitations": [
            "One decision case at a time; to split a budget across sites use allocate_portfolio.",
            "Ranks single checks, not combinations of checks.",
        ],
        "common_pitfalls": [
            "Adding the values of separate checks as if they were independent.",
            "Sending a case without candidate_channels.",
        ],
        "pairs_with": [
            "information-physics/price_measurement",
            "information-physics/evaluate_case",
        ],
    },
    "information-physics/value_exergy_match": {
        "layer": 5,
        "category": "exergy_decision_bridge",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Deterministic conversion of an exergy match into a Two-Ledger value_vector, or of an exergy ledger record plus exergy price, retrofit capital and sensor cost into an evaluate_case input with its assumptions listed.",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Moving from an exergy result (a match or a ledger record) into a capital decision with evaluate_case.",
        "limitations": [
            "The exergy price, capital and sensor cost are your inputs; none are looked up.",
            "A record with no stated temperature stays unidentified (F0); review case.assumptions before deciding.",
        ],
        "common_pitfalls": [
            "Passing both match and ledger_record.",
            "Treating the generated assumptions as measured facts.",
        ],
        "pairs_with": [
            "information-physics/evaluate_case",
            "exergy-ledger/query_ledger",
            "quantity-and-quality/assess_exergy_match",
        ],
    },
    "information-physics/render_decision_brief": {
        "layer": 5,
        "category": "decision_brief",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Formats an evaluate_case, allocate_portfolio or audit_capture_gap result (or a passport sealing one) as a Markdown or HTML brief without recomputing or changing its numbers.",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Writing a shareable Markdown or HTML brief from a finished case decision, portfolio allocation or capture-gap audit.",
        "limitations": [
            "Formats an existing result; it does not make or check a decision.",
            "Not a certification or an approval document.",
        ],
        "common_pitfalls": [
            "Passing the tool input instead of the tool result.",
            "Rewriting the verdict instead of showing decision_record.display.",
        ],
        "pairs_with": [
            "information-physics/evaluate_case",
            "information-physics/allocate_portfolio",
            "information-physics/seal_passport",
        ],
    },
}
