"""Accuracy, latency, domain, and limitation metadata for Layer 5 (information-physics 1.1, 6 tools)."""

from __future__ import annotations

PROFILES_L5: dict[str, dict] = {
    "information-physics/audit_evidence": {
        "layer": 5,
        "category": "channel_identifiability",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Exact audit of blind channels (hidden world pairs), Data Processing Inequality nats/bits, claim identification under partial observation, ranked channel upgrades, and resource-bounded identifiability (B*) over integer compute budgets.",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Checking whether current meters, disclosures, or observation channels can distinguish candidate physical worlds or prove a threshold claim, which sensor or audit channel would resolve it, and how much distinguishability a lossy channel loses between distributions p and q.",
        "limitations": [
            "Discrete worlds (or a quantile-discretized continuous_prior) and declared channel models only; does not execute the measurements or simulations.",
            "Identifies and ranks channels; it does not make the capital decision (use evaluate_case).",
        ],
        "common_pitfalls": [
            "Omitting the required current_channel.",
            "Claiming a threshold is proven when the identified interval straddles it.",
            "Assuming extra compute budget can fix physical observation blindness that only a field sensor resolves.",
        ],
        "pairs_with": [
            "information-physics/evaluate_case",
            "exergy-ledger/get_blindness_index",
        ],
    },
    "information-physics/evaluate_case": {
        "layer": 5,
        "category": "capital_decision_gate",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Exact Bayesian commitment gate with value of information, non-compensatory limits and per-limit breach policies, and Two-Ledger per-party accounts (commit_now, upgrade_channel, do_not_commit, blocked_by_limit, indeterminate_interval).",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Single real-world capital or commitment decision under physical uncertainty: competing actions, gross payoffs and physical consequences per affected party, pre-commitment sensors or audits, follow-up observations and limit verifications, and named permit or safety limits.",
        "limitations": [
            "capture.amount must be GROSS; the engine subtracts action capital.",
            "Limits that are breach, unverified, or null block the action; never set an unresolved permit to pass.",
            "Decision screening only, not spending or engineering clearance; show decision_record.display verbatim first.",
        ],
        "common_pitfalls": [
            "Passing net instead of gross capture amounts.",
            "Marking a permit pass after a favorable inspection signal.",
            "Omitting decision_record.display in the user-facing response.",
        ],
        "pairs_with": [
            "information-physics/allocate_portfolio",
            "information-physics/audit_evidence",
            "information-physics/seal_passport",
        ],
    },
    "information-physics/allocate_portfolio": {
        "layer": 5,
        "category": "portfolio_mckp",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Exact Branch-and-Bound Multiple-Choice Knapsack allocation across competing Cases, including check-first options and multi-period schedules, while quarantining limit-blocked cases.",
        "latency_class": "fast_ms",
        "typical_latency_ms": 5,
        "network_behavior": "offline",
        "valid_domain": "Allocating a capex or instrumentation budget (budget_currency, optional max_projects, capital_basis expected or worst_case_peak, optional periods) across multiple sites, projects, or measurement campaigns.",
        "limitations": [
            "Cases must share one currency, have unique ids, and use point capture amounts.",
            "Quarantines limit-blocked cases regardless of return; screening only, not spending authority.",
        ],
        "common_pitfalls": [
            "Ranking by greedy ROI instead of using exact_mckp.",
            "Forgetting capital_basis='worst_case_peak' when a hard cash cap cannot be exceeded after a bad check outcome.",
        ],
        "pairs_with": [
            "information-physics/evaluate_case",
            "information-physics/seal_passport",
        ],
    },
    "information-physics/audit_capture_gap": {
        "layer": 5,
        "category": "capture_gap_attribution",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Conservative interval Capture Gap between captured and attributed value with comparability blockers, plus Attribution Closure that flags claims exceeding the physical consequence (overissuance).",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Auditing how much attributed value is not captured, and whether multiple parties' credit or savings claims add up to more than the measured physical consequence (double counting).",
        "limitations": [
            "Unstated fidelity is F0 and blocks comparison; money sides also need matching unit, period, basis, and exclusivity_verified.",
            "Does not certify legal entitlement and invents no shadow prices.",
        ],
        "common_pitfalls": [
            "Omitting fidelity on claims, which blocks Attribution Closure.",
            "Comparing amounts from different periods or units.",
        ],
        "pairs_with": [
            "information-physics/evaluate_case",
            "information-physics/seal_passport",
        ],
    },
    "information-physics/seal_passport": {
        "layer": 5,
        "category": "audit_passport",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Recomputes the engine result from its input and seals kind, input, result, and parent digest into a canonical v2 SHA-256 passport; forged results are rejected.",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Sealing an evidence audit, case evaluation, portfolio allocation, or capture-gap audit into a tamper-evident, reproducible record with provenance and non-claims.",
        "limitations": [
            "Seals reproducibility and integrity only; does not certify field truth, compliance, or spending approval."
        ],
        "common_pitfalls": [
            "Presenting a sealed passport as regulatory or engineering certification."
        ],
        "pairs_with": [
            "information-physics/verify_passport",
            "information-physics/evaluate_case",
        ],
    },
    "information-physics/verify_passport": {
        "layer": 5,
        "category": "audit_passport",
        "accuracy_class": "exact_combinatorial",
        "accuracy_notes": "Re-derives the SHA-256 digest, re-executes the input to confirm the result reproduces, and checks an optional parent passport chain.",
        "latency_class": "instant_sub_ms",
        "typical_latency_ms": 1,
        "network_behavior": "offline",
        "valid_domain": "Verifying that a received decision or audit passport is untampered, reproducible, and correctly chained to its parent.",
        "limitations": [
            "Digest integrity and reproduction only; does not validate the declared input assumptions."
        ],
        "common_pitfalls": [
            "Treating verification as proof that the inputs were physically measured."
        ],
        "pairs_with": ["information-physics/seal_passport"],
    },
}
